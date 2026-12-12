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

/* Lines of the last snap, drawn while Ctrl is held. Constructed on first use, not as a global:
 * a global Vector is destroyed after Blender's leak detector has run, and freeing its buffer
 * then crashes Blender on quit. */
Vector<GuideLine> &guide_lines()
{
  static Vector<GuideLine> lines;
  return lines;
}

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

/** Hard stop at Node Layout spacing (Shift: X Spacing; Ctrl: X and Y Spacing). */
struct StopState {
  const TransInfo *t = nullptr;
  float2 iloc0 = float2(0.0f);
  /* Block offset of the last update, to know which side of a node the block is on. */
  float2 prev_offset = float2(0.0f);
  /* Nodes already too close at the start; they stop nothing until the block is free of them. */
  Set<const bNode *> ignored;
};

/* Constructed on first use, like guide_lines(). */
StopState &stop_state()
{
  static StopState state;
  return state;
}

constexpr float STOP_EPS = 0.01f;

bool rects_overlap(const rctf &a, const rctf &b)
{
  return a.xmin < b.xmax - STOP_EPS && a.xmax > b.xmin + STOP_EPS && a.ymin < b.ymax - STOP_EPS &&
         a.ymax > b.ymin + STOP_EPS;
}

/** The area around a node the block may not enter. */
rctf stop_zone(const rctf &o, const float spacing_x, const float spacing_y)
{
  rctf zone = o;
  zone.xmin -= spacing_x;
  zone.xmax += spacing_x;
  zone.ymin -= spacing_y;
  zone.ymax += spacing_y;
  return zone;
}

rctf translated(rctf rect, const float2 &offset)
{
  BLI_rctf_translate(&rect, offset.x, offset.y);
  return rect;
}

/** Other nodes that can stop or guide the block. */
Vector<const bNode *> obstacle_nodes(const bNodeTree &ntree, const Set<const bNode *> &moved);

/**
 * Starts the stop state when a new move begins (the nodes already too close are ignored).
 */
void stop_state_ensure(const TransInfo *t,
                       const float2 &iloc0,
                       const Span<const bNode *> others,
                       const rctf &block0,
                       const float spacing_x,
                       const float spacing_y)
{
  if (stop_state().t == t && math::distance(stop_state().iloc0, iloc0) < STOP_EPS) {
    return;
  }
  stop_state().t = t;
  stop_state().iloc0 = iloc0;
  stop_state().prev_offset = float2(0.0f);
  stop_state().ignored.clear();
  for (const bNode *node : others) {
    if (rects_overlap(block0, stop_zone(node->runtime->draw_bounds, spacing_x, spacing_y))) {
      stop_state().ignored.add(node);
    }
  }
}

/**
 * Keeps the block out of every other node's spacing zone, on the side it came from. The block
 * only gets to the other side once it fits there completely. Returns the new offset.
 */
float2 apply_stops(const float2 offset,
                   const Span<const bNode *> others,
                   const rctf &block0,
                   const float spacing_x,
                   const float spacing_y,
                   const bool stop_y)
{
  /* Ignored nodes count again once the block is free of them. The set is only compared, never
   * dereferenced: it can hold nodes of an earlier move that were deleted since (a new move with
   * the same TransInfo address and start position keeps the state), so only the live nodes in
   * `others` are read, and pointers that are not among them are dropped. */
  const rctf candidate = translated(block0, offset);
  Set<const bNode *> still_ignored;
  for (const bNode *node : others) {
    if (stop_state().ignored.contains(node) &&
        rects_overlap(candidate, stop_zone(node->runtime->draw_bounds, spacing_x, spacing_y)))
    {
      still_ignored.add(node);
    }
  }
  stop_state().ignored = std::move(still_ignored);

  const rctf prev = translated(block0, stop_state().prev_offset);
  float2 result = offset;
  for (int pass = 0; pass < 4; pass++) {
    bool changed = false;
    for (const bNode *node : others) {
      if (stop_state().ignored.contains(node)) {
        continue;
      }
      /* Shift only stops sideways, against nodes at the same height. */
      const rctf zone = stop_zone(
          node->runtime->draw_bounds, spacing_x, stop_y ? spacing_y : 0.0f);
      const rctf block = translated(block0, result);
      if (!rects_overlap(block, zone)) {
        continue;
      }
      if (prev.xmax <= zone.xmin + STOP_EPS) {
        result.x -= block.xmax - zone.xmin;
      }
      else if (prev.xmin >= zone.xmax - STOP_EPS) {
        result.x += zone.xmax - block.xmin;
      }
      else if (stop_y && prev.ymax <= zone.ymin + STOP_EPS) {
        result.y -= block.ymax - zone.ymin;
      }
      else if (stop_y && prev.ymin >= zone.ymax - STOP_EPS) {
        result.y += zone.ymax - block.ymin;
      }
      else {
        continue;
      }
      changed = true;
    }
    if (!changed) {
      break;
    }
  }
  stop_state().prev_offset = result;
  return result;
}

/** Shift held right now (also when it was already held as the move started). */
bool shift_held(const TransInfo *t)
{
  const wmWindow *win = t->context ? CTX_wm_window(t->context) : nullptr;
  return win && win->runtime && win->runtime->eventstate &&
         (win->runtime->eventstate->modifier & KM_SHIFT);
}

Vector<const bNode *> obstacle_nodes(const bNodeTree &ntree, const Set<const bNode *> &moved)
{
  Vector<const bNode *> nodes;
  for (const bNode *node : ntree.all_nodes()) {
    if (node->is_frame() || is_moved(node, moved) || !rect_is_usable(node->runtime->draw_bounds)) {
      continue;
    }
    nodes.append(node);
  }
  return nodes;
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
    guide_lines().clear();
  }
}

bool hr_node_snap_apply(TransInfo *t)
{
  guide_lines().clear();
  if (!hr_node_snap_uses_shift(t) || !t->region) {
    return false;
  }
  const bool ctrl = t->modifiers & MOD_SNAP_INVERT;
  const bool shift = shift_held(t);

  SpaceNode *snode = t->area->spacedata.first_as<SpaceNode>();
  bNodeTree *ntree = snode->edittree;
  TransDataContainer *tc = TRANS_DATA_CONTAINER_FIRST_SINGLE(t);
  if (!ntree || tc->data_len == 0) {
    return false;
  }
  const float dpi_fac = UI_SCALE_FAC;
  const float spacing_x = g_config.spacing_x * dpi_fac;
  const float spacing_y = g_config.spacing_y * dpi_fac;

  /* The moved nodes as one block, where they started. */
  Set<const bNode *> moved;
  rctf block0;
  bool has_block = false;
  for (const int i : IndexRange(tc->data_len)) {
    const TransData &td = tc->data[i];
    const bNode *node = static_cast<const bNode *>(td.extra);
    moved.add(node);
    rctf rect = node->runtime->draw_bounds;
    if (!rect_is_usable(rect)) {
      continue;
    }
    const float2 shift = float2(td.iloc) - float2(node->location) * dpi_fac;
    BLI_rctf_translate(&rect, shift.x, shift.y);
    if (has_block) {
      BLI_rctf_union(&block0, &rect);
    }
    else {
      block0 = rect;
      has_block = true;
    }
  }
  const Vector<const bNode *> others = obstacle_nodes(*ntree, moved);
  const float2 iloc0 = float2(tc->data[0].iloc);
  if (has_block) {
    stop_state_ensure(t, iloc0, others, block0, spacing_x, spacing_y);
  }

  if (!ctrl && !shift) {
    stop_state().prev_offset = float2(tc->data[0].loc) - iloc0;
    return false;
  }

  /* Moves every node so the block's offset is `offset`. */
  auto set_offset = [&](const float2 &from, const float2 &to) {
    const float2 delta = to - from;
    for (const int i : IndexRange(tc->data_len)) {
      tc->data[i].loc[0] += delta.x;
      tc->data[i].loc[1] += delta.y;
    }
  };

  /* Shift: move along X only (Y stays where it started). */
  if (shift) {
    for (const int i : IndexRange(tc->data_len)) {
      tc->data[i].loc[1] = tc->data[i].iloc[1];
    }
  }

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
    if (has_block) {
      const float2 offset = float2(tc->data[0].loc) - iloc0;
      set_offset(offset, apply_stops(offset, others, block0, spacing_x, spacing_y, false));
    }
    return true;
  }

  /* The block at the unsnapped target. */
  const rctf block = translated(block0, raw_offset);

  AxisSnap snap_x{g_config.distance_px * ui::view2d_pixel_size_get_x(&v2d)};
  AxisSnap snap_y{g_config.distance_px * ui::view2d_pixel_size_get_y(&v2d)};

  if (has_block) {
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

  /* The stop wins over guides; an axis moved by a stop shows no guide line. */
  const float2 snapped_offset = float2(tc->data[0].loc) - iloc0;
  const float2 stopped_offset = apply_stops(
      snapped_offset, others, block0, spacing_x, spacing_y, !shift);
  set_offset(snapped_offset, stopped_offset);
  const bool stopped_x = std::abs(stopped_offset.x - snapped_offset.x) > STOP_EPS;
  const bool stopped_y = std::abs(stopped_offset.y - snapped_offset.y) > STOP_EPS;

  /* Guide lines at the final position. */
  const float2 adjust = float2(tc->data[0].loc) - (float2(tc->data[0].iloc) + raw_offset);
  rctf final_block = block;
  BLI_rctf_translate(&final_block, adjust.x, adjust.y);

  if (snap_x.found() && !stopped_x) {
    for (const Guide &g : snap_x.guides) {
      const rctf &o = g.other;
      if (g.kind == GuideKind::Align) {
        guide_lines().append({float2(g.value, std::min(final_block.ymin, o.ymin)),
                        float2(g.value, std::max(final_block.ymax, o.ymax))});
      }
      else {
        const float y = (std::max(final_block.ymin, o.ymin) + std::min(final_block.ymax, o.ymax)) *
                        0.5f;
        const float x0 = g.value < 0.0f ? o.xmax : final_block.xmax;
        const float x1 = g.value < 0.0f ? final_block.xmin : o.xmin;
        guide_lines().append({float2(x0, y), float2(x1, y)});
      }
    }
  }
  if (snap_y.found() && !shift && !stopped_y) {
    for (const Guide &g : snap_y.guides) {
      const rctf &o = g.other;
      if (g.kind == GuideKind::Align) {
        guide_lines().append({float2(std::min(final_block.xmin, o.xmin), g.value),
                        float2(std::max(final_block.xmax, o.xmax), g.value)});
      }
      else if (g.kind == GuideKind::Spacing) {
        const float x = (std::max(final_block.xmin, o.xmin) + std::min(final_block.xmax, o.xmax)) *
                        0.5f;
        const float y0 = g.value < 0.0f ? final_block.ymax : o.ymax;
        const float y1 = g.value < 0.0f ? o.ymin : final_block.ymin;
        guide_lines().append({float2(x, y0), float2(x, y1)});
      }
      else {
        const float y = g.other_socket.y;
        guide_lines().append({float2(std::min(g.moved_socket.x + adjust.x, g.other_socket.x), y),
                        float2(std::max(g.moved_socket.x + adjust.x, g.other_socket.x), y)});
      }
    }
  }
  return true;
}

void hr_node_snap_draw(const TransInfo *t)
{
  if (!g_config.enabled || t->spacetype != SPACE_NODE || !t->region || guide_lines().is_empty()) {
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
  for (const GuideLine &line : guide_lines()) {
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
