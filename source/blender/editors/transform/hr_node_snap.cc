/* SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edtransform
 *
 * fork: hr_node_snap. Ctrl while moving nodes: grid snap plus guides. See hr_node_snap.hh and
 * docs/features/hr_node_snap.md.
 *
 * All positions here are in view space (node-tree units times UI_SCALE_FAC), the same space as
 * TransData::loc, bNode::runtime::draw_bounds and bNodeSocket::runtime::location.
 */

#include <cfloat>

#include "BLI_listbase.hh"
#include "BLI_math_vector.hh"
#include "BLI_rect.hh"
#include "BLI_set.hh"
#include "BLI_vector.hh"

#include "DNA_node_types.h"
#include "DNA_space_types.h"
#include "DNA_userdef_types.h"
#include "DNA_windowmanager_types.h"

#include "BKE_context.hh"
#include "BKE_node.hh"
#include "BKE_node_runtime.hh"

#include "ED_node.hh"

#include "GPU_immediate.hh"
#include "GPU_state.hh"

#include "UI_resources.hh"
#include "UI_view2d.hh"

#include "WM_types.hh"

#include "transform.hh"
#include "transform_snap.hh"

#include "hr_node_snap.hh"

namespace blender::ed::transform {

namespace {

struct Config {
  bool enabled = false;
  float distance_px = 8.0f;
  /* Node Layout spacing, node-tree units. */
  float spacing_x = 40.0f;
  float spacing_y = 20.0f;
};

Config g_config;

struct GuideLine {
  float2 a;
  float2 b;
};

/* Lines of the last snap, drawn while Ctrl is held. */
Vector<GuideLine> g_lines;

enum class GuideKind { Align, Spacing, Socket };

/** One way the moved block can line up on one axis. */
struct Guide {
  GuideKind kind;
  /* The other node's bounds (Align, Spacing). */
  rctf other;
  /* Align: the guide coordinate on this axis. Spacing: which side the other node is on
   * (-1 = before the block, +1 = after it). */
  float value;
  /* Socket: the socket on the moved block (before snapping) and the other socket. */
  float2 moved_socket;
  float2 other_socket;
};

/** Best snap found so far on one axis. Nearest wins; a socket wins a tie. */
struct AxisSnap {
  float threshold;
  float delta = FLT_MAX;
  bool socket = false;
  Vector<Guide> guides;

  void add(const float d, const Guide &guide)
  {
    const float dist = std::abs(d);
    if (dist > threshold) {
      return;
    }
    const float best = (delta == FLT_MAX) ? FLT_MAX : std::abs(delta);
    const bool is_socket = guide.kind == GuideKind::Socket;
    const float eps = 0.01f;
    if (dist < best - eps || (dist <= best + eps && is_socket && !socket)) {
      delta = d;
      socket = is_socket;
      guides.clear();
      guides.append(guide);
    }
    else if (dist <= best + eps && is_socket == socket) {
      guides.append(guide);
    }
  }

  bool found() const
  {
    return delta != FLT_MAX;
  }
};

bool rect_is_usable(const rctf &rect)
{
  return BLI_rctf_size_x(&rect) > 0.0f && BLI_rctf_size_y(&rect) > 0.0f;
}

bool is_moved(const bNode *node, const Set<const bNode *> &moved)
{
  for (; node; node = node->parent) {
    if (moved.contains(node)) {
      return true;
    }
  }
  return false;
}

/** Where a link ends at an input socket (same as rna_NodeLink_hr_to_location_get). */
float2 link_to_location(const bNodeLink &link)
{
  const bNodeSocket &socket = *link.tosock;
  float2 location = socket.runtime->location;
  if ((socket.flag & SOCK_MULTI_INPUT) && !(link.tonode->flag & NODE_COLLAPSED)) {
    const float gap = 0.25f * U.widget_unit;
    const int total_inputs = std::max<int>(1, socket.runtime->total_inputs);
    location.y += link.multi_input_sort_id * gap - (total_inputs - 1) * gap * 0.5f;
  }
  return location;
}

/** Shift held right now (also when it was already held as the move started). */
bool shift_held(const TransInfo *t)
{
  const wmWindow *win = t->context ? CTX_wm_window(t->context) : nullptr;
  return win && win->runtime && win->runtime->eventstate &&
         (win->runtime->eventstate->modifier & KM_SHIFT);
}

}  // namespace

bool hr_node_snap_uses_shift(const TransInfo *t)
{
  return g_config.enabled && t->spacetype == SPACE_NODE && t->mode == TFM_TRANSLATION;
}

void hr_node_snap_set(const bool enabled,
                      const float distance_px,
                      const float spacing_x,
                      const float spacing_y)
{
  g_config.enabled = enabled;
  g_config.distance_px = std::max(0.0f, distance_px);
  g_config.spacing_x = std::max(0.0f, spacing_x);
  g_config.spacing_y = std::max(0.0f, spacing_y);
  if (!enabled) {
    g_lines.clear();
  }
}

bool hr_node_snap_apply(TransInfo *t)
{
  g_lines.clear();
  if (!hr_node_snap_uses_shift(t) || !t->region) {
    return false;
  }
  const bool ctrl = t->modifiers & MOD_SNAP_INVERT;
  const bool shift = shift_held(t);
  if (!ctrl && !shift) {
    return false;
  }

  SpaceNode *snode = t->area->spacedata.first_as<SpaceNode>();
  bNodeTree *ntree = snode->edittree;
  TransDataContainer *tc = TRANS_DATA_CONTAINER_FIRST_SINGLE(t);
  if (!ntree || tc->data_len == 0) {
    return false;
  }

  /* Shift: move along X only (Y stays where it started). */
  if (shift) {
    for (const int i : IndexRange(tc->data_len)) {
      tc->data[i].loc[1] = tc->data[i].iloc[1];
    }
  }

  const float dpi_fac = UI_SCALE_FAC;
  const View2D &v2d = t->region->v2d;

  /* Grid, as Blender's own node grid snap (each node keeps its offset to the grid). */
  float2 grid_size = float2(t->snap_spatial);
  if (math::is_zero(grid_size)) {
    grid_size = float2(space_node::grid_size_get());
  }
  /* No precision grid: with this feature Shift is the X lock, not precision. */
  const bool use_grid = !math::is_zero(grid_size);

  const float2 raw_offset = float2(tc->data[0].loc) - float2(tc->data[0].iloc);

  if (!ctrl) {
    /* Shift alone: X on the grid only when Blender's own snapping (the magnet) is on. */
    if (use_grid && transform_snap_is_active(t)) {
      for (const int i : IndexRange(tc->data_len)) {
        TransData &td = tc->data[i];
        td.loc[0] = math::round(td.iloc[0] / grid_size.x) * grid_size.x +
                    math::round(raw_offset.x / grid_size.x) * grid_size.x;
      }
    }
    return true;
  }

  /* The moved nodes as one block, at the unsnapped target. */
  Set<const bNode *> moved;
  rctf block;
  bool has_block = false;
  for (const int i : IndexRange(tc->data_len)) {
    const TransData &td = tc->data[i];
    const bNode *node = static_cast<const bNode *>(td.extra);
    moved.add(node);
    rctf rect = node->runtime->draw_bounds;
    if (!rect_is_usable(rect)) {
      continue;
    }
    const float2 shift = float2(td.loc) - float2(node->location) * dpi_fac;
    BLI_rctf_translate(&rect, shift.x, shift.y);
    if (has_block) {
      BLI_rctf_union(&block, &rect);
    }
    else {
      block = rect;
      has_block = true;
    }
  }

  AxisSnap snap_x{g_config.distance_px * ui::view2d_pixel_size_get_x(&v2d)};
  AxisSnap snap_y{g_config.distance_px * ui::view2d_pixel_size_get_y(&v2d)};

  if (has_block) {
    const float spacing_x = g_config.spacing_x * dpi_fac;
    const float spacing_y = g_config.spacing_y * dpi_fac;
    const float bx[3] = {block.xmin, BLI_rctf_cent_x(&block), block.xmax};
    const float by[3] = {block.ymin, BLI_rctf_cent_y(&block), block.ymax};

    for (const bNode *node : ntree->all_nodes()) {
      if (node->is_frame() || is_moved(node, moved)) {
        continue;
      }
      const rctf &o = node->runtime->draw_bounds;
      if (!rect_is_usable(o) || !BLI_rctf_isect(&o, &v2d.cur, nullptr)) {
        continue;
      }
      const float ox[3] = {o.xmin, BLI_rctf_cent_x(&o), o.xmax};
      const float oy[3] = {o.ymin, BLI_rctf_cent_y(&o), o.ymax};
      for (const int a : IndexRange(3)) {
        for (const int b : IndexRange(3)) {
          snap_x.add(ox[b] - bx[a], Guide{GuideKind::Align, o, ox[b], {}, {}});
          snap_y.add(oy[b] - by[a], Guide{GuideKind::Align, o, oy[b], {}, {}});
        }
      }
      /* Node Layout spacing, only next to nodes the block overlaps on the other axis. */
      if (block.ymin < o.ymax && block.ymax > o.ymin) {
        snap_x.add((o.xmax + spacing_x) - block.xmin, Guide{GuideKind::Spacing, o, -1.0f, {}, {}});
        snap_x.add((o.xmin - spacing_x) - block.xmax, Guide{GuideKind::Spacing, o, 1.0f, {}, {}});
      }
      if (block.xmin < o.xmax && block.xmax > o.xmin) {
        snap_y.add((o.ymin - spacing_y) - block.ymax, Guide{GuideKind::Spacing, o, -1.0f, {}, {}});
        snap_y.add((o.ymax + spacing_y) - block.ymin, Guide{GuideKind::Spacing, o, 1.0f, {}, {}});
      }
    }
  }

  /* Straight links: line up sockets linked between the block and other nodes. */
  auto moved_shift = [&](const bNode *node) -> float2 {
    for (const int i : IndexRange(tc->data_len)) {
      const TransData &td = tc->data[i];
      const bNode *td_node = static_cast<const bNode *>(td.extra);
      for (const bNode *n = node; n; n = n->parent) {
        if (n == td_node) {
          return float2(td.loc) - float2(td_node->location) * dpi_fac;
        }
      }
    }
    return float2(0.0f);
  };
  for (const bNodeLink &link : ntree->links) {
    if (!link.fromnode || !link.tonode || !link.fromsock || !link.tosock ||
        bke::node_link_is_hidden(link))
    {
      continue;
    }
    const bool from_moved = is_moved(link.fromnode, moved);
    const bool to_moved = is_moved(link.tonode, moved);
    if (from_moved == to_moved) {
      continue;
    }
    float2 from = link.fromsock->runtime->location;
    float2 to = link_to_location(link);
    if (math::is_zero(from) || math::is_zero(to)) {
      continue;
    }
    if (from_moved) {
      from += moved_shift(link.fromnode);
      snap_y.add(to.y - from.y, Guide{GuideKind::Socket, {}, 0.0f, from, to});
    }
    else {
      to += moved_shift(link.tonode);
      snap_y.add(from.y - to.y, Guide{GuideKind::Socket, {}, 0.0f, to, from});
    }
  }

  /* Apply: a guide on an axis wins, otherwise the grid. */
  for (const int i : IndexRange(tc->data_len)) {
    TransData &td = tc->data[i];
    const float2 iloc = td.iloc;
    const float2 target = iloc + raw_offset;
    float2 result = target;
    if (use_grid) {
      result = math::round(iloc / grid_size) * grid_size +
               math::round(raw_offset / grid_size) * grid_size;
    }
    if (snap_x.found()) {
      result.x = target.x + snap_x.delta;
    }
    if (shift) {
      result.y = target.y;
    }
    else if (snap_y.found()) {
      result.y = target.y + snap_y.delta;
    }
    td.loc[0] = result.x;
    td.loc[1] = result.y;
  }

  if (!has_block) {
    return true;
  }

  /* Guide lines at the final position. */
  const float2 adjust = float2(tc->data[0].loc) - (float2(tc->data[0].iloc) + raw_offset);
  rctf final_block = block;
  BLI_rctf_translate(&final_block, adjust.x, adjust.y);

  if (snap_x.found()) {
    for (const Guide &g : snap_x.guides) {
      const rctf &o = g.other;
      if (g.kind == GuideKind::Align) {
        g_lines.append({float2(g.value, std::min(final_block.ymin, o.ymin)),
                        float2(g.value, std::max(final_block.ymax, o.ymax))});
      }
      else {
        const float y = (std::max(final_block.ymin, o.ymin) + std::min(final_block.ymax, o.ymax)) *
                        0.5f;
        const float x0 = g.value < 0.0f ? o.xmax : final_block.xmax;
        const float x1 = g.value < 0.0f ? final_block.xmin : o.xmin;
        g_lines.append({float2(x0, y), float2(x1, y)});
      }
    }
  }
  if (snap_y.found() && !shift) {
    for (const Guide &g : snap_y.guides) {
      const rctf &o = g.other;
      if (g.kind == GuideKind::Align) {
        g_lines.append({float2(std::min(final_block.xmin, o.xmin), g.value),
                        float2(std::max(final_block.xmax, o.xmax), g.value)});
      }
      else if (g.kind == GuideKind::Spacing) {
        const float x = (std::max(final_block.xmin, o.xmin) + std::min(final_block.xmax, o.xmax)) *
                        0.5f;
        const float y0 = g.value < 0.0f ? final_block.ymax : o.ymax;
        const float y1 = g.value < 0.0f ? o.ymin : final_block.ymin;
        g_lines.append({float2(x, y0), float2(x, y1)});
      }
      else {
        const float y = g.other_socket.y;
        g_lines.append({float2(std::min(g.moved_socket.x + adjust.x, g.other_socket.x), y),
                        float2(std::max(g.moved_socket.x + adjust.x, g.other_socket.x), y)});
      }
    }
  }
  return true;
}

void hr_node_snap_draw(const TransInfo *t)
{
  if (!g_config.enabled || t->spacetype != SPACE_NODE || !t->region || g_lines.is_empty()) {
    return;
  }
  const SpaceNode *snode = t->area->spacedata.first_as<SpaceNode>();
  if (!(snode->overlay.flag & SN_OVERLAY_SHOW_OVERLAYS)) {
    return;
  }
  const View2D &v2d = t->region->v2d;
  const float px_x = ui::view2d_pixel_size_get_x(&v2d);
  const float px_y = ui::view2d_pixel_size_get_y(&v2d);
  const float half_x = 0.75f * px_x;
  const float half_y = 0.75f * px_y;
  /* Dashes of 4 px with 4 px gaps, in screen pixels at any zoom. */
  const float dash_px = 4.0f;

  /* The theme's color for selected nodes (orange by default), half transparent. */
  uchar col[3];
  ui::theme::get_color_3ubv(TH_SELECT, col);

  GPU_blend(GPU_BLEND_ALPHA);
  const uint pos = GPU_vertformat_attr_add(
      immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
  immUniformColor4ub(col[0], col[1], col[2], 128);
  for (const GuideLine &line : g_lines) {
    const float xmin = std::min(line.a.x, line.b.x);
    const float xmax = std::max(line.a.x, line.b.x);
    const float ymin = std::min(line.a.y, line.b.y);
    const float ymax = std::max(line.a.y, line.b.y);
    if (xmax - xmin < ymax - ymin) {
      const float step = dash_px * px_y;
      for (float y = ymin; y < ymax; y += 2.0f * step) {
        immRectf(pos, xmin - half_x, y, xmin + half_x, std::min(y + step, ymax));
      }
    }
    else {
      const float step = dash_px * px_x;
      for (float x = xmin; x < xmax; x += 2.0f * step) {
        immRectf(pos, x, ymin - half_y, std::min(x + step, xmax), ymin + half_y);
      }
    }
  }
  immUnbindProgram();
  GPU_blend(GPU_BLEND_NONE);
}

}  // namespace blender::ed::transform
