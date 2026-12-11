/* SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edinterface
 *
 * fork: hr_graph_easing. `layout.template_hr_easing(data, property)`: the easing graph in the
 * Graph Editor's sidebar (Easing tab). One button (#ButtonType::HrEasing) on a float[4]
 * property (x1, y1, x2, y2): draws a cubic-bezier from (0, 0) to (1, 1) with an Out handle at
 * (x1, y1) and an In handle at (x2, y2). Mouse handling is in interface_hr_easing_handler.inc
 * (it needs interface_handlers.cc's static functions). What the values do to keyframes is
 * Python: scripts/startup/hr_graph_easing/. See docs/features/hr_graph_easing.md.
 */

#include <cmath>

#include "DNA_userdef_types.h"

#include "BLI_math_base_c.hh"
#include "BLI_math_color_c.hh"
#include "BLI_rect.hh"
#include "BLI_string_ref.hh"

#include "GPU_immediate.hh"
#include "GPU_immediate_util.hh"
#include "GPU_state.hh"

#include "RNA_access.hh"

#include "UI_interface_layout.hh"
#include "interface_hr_easing.hh"
#include "interface_intern.hh"

namespace blender::ui {

/* Visible value range: the unit square plus room for overshoot above and below. */
static constexpr float HR_EASE_Y_BELOW = 0.25f;
static constexpr float HR_EASE_Y_ABOVE = 0.25f;
/* Hard limits for a handle's value (y); time (x) is always 0..1. */
static constexpr float HR_EASE_Y_MIN = -1.0f;
static constexpr float HR_EASE_Y_MAX = 2.0f;

namespace {
/** Maps the unit square (0..1) to a rectangle. */
struct EaseView {
  float x0, y0, w, h;

  explicit EaseView(const rctf &r)
  {
    const float pad_x = BLI_rctf_size_x(&r) * 0.08f;
    w = BLI_rctf_size_x(&r) - 2.0f * pad_x;
    h = BLI_rctf_size_y(&r) / (1.0f + HR_EASE_Y_BELOW + HR_EASE_Y_ABOVE);
    x0 = r.xmin + pad_x;
    y0 = r.ymin + HR_EASE_Y_BELOW * h;
  }
  float x(const float u) const
  {
    return x0 + u * w;
  }
  float y(const float v) const
  {
    return y0 + v * h;
  }
};
}  // namespace

bool hr_easing_get(const Button *but, float r_values[4])
{
  PointerRNA ptr = but->rnapoin;
  if (but->rnaprop == nullptr || RNA_property_type(but->rnaprop) != PROP_FLOAT ||
      RNA_property_array_length(&ptr, but->rnaprop) != 4)
  {
    return false;
  }
  RNA_property_float_get_array(&ptr, but->rnaprop, r_values);
  return true;
}

void hr_easing_set(Button *but, const float values[4])
{
  RNA_property_float_set_array(&but->rnapoin, but->rnaprop, values);
}

int hr_easing_pick(const Button *but, const float mx, const float my, float r_offset[2])
{
  float v[4] = {0.333f, 0.0f, 0.667f, 1.0f};
  hr_easing_get(but, v);
  const EaseView view(but->rect);
  const float d_out = square_f(view.x(v[0]) - mx) + square_f(view.y(v[1]) - my);
  const float d_in = square_f(view.x(v[2]) - mx) + square_f(view.y(v[3]) - my);
  const int handle = (d_in < d_out) ? 1 : 0;
  r_offset[0] = view.x(v[handle * 2]) - mx;
  r_offset[1] = view.y(v[handle * 2 + 1]) - my;
  /* Clicking far from a handle grabs it at the mouse instead of keeping the distance. */
  if (std::sqrt(min_ff(d_out, d_in)) > 0.15f * view.w) {
    r_offset[0] = 0.0f;
    r_offset[1] = 0.0f;
  }
  return handle;
}

bool hr_easing_drag(
    Button *but, const int handle, const float mx, const float my, const float offset[2], bool snap)
{
  float v[4];
  if (!hr_easing_get(but, v) || !ELEM(handle, 0, 1)) {
    return false;
  }
  const EaseView view(but->rect);
  if (view.w <= 0.0f || view.h <= 0.0f) {
    return false;
  }
  float u = (mx + offset[0] - view.x0) / view.w;
  float t = (my + offset[1] - view.y0) / view.h;
  if (snap) {
    u = roundf(u * 20.0f) / 20.0f;
    t = roundf(t * 20.0f) / 20.0f;
  }
  u = clamp_f(u, 0.0f, 1.0f);
  t = clamp_f(t, HR_EASE_Y_MIN, HR_EASE_Y_MAX);
  if (v[handle * 2] == u && v[handle * 2 + 1] == t) {
    return false;
  }
  v[handle * 2] = u;
  v[handle * 2 + 1] = t;
  hr_easing_set(but, v);
  return true;
}

static void hr_easing_bezier(const float v[4], const float t, float r_pt[2])
{
  const float s = 1.0f - t;
  const float b1 = 3.0f * s * s * t, b2 = 3.0f * s * t * t, b3 = t * t * t;
  r_pt[0] = b1 * v[0] + b2 * v[2] + b3;
  r_pt[1] = b1 * v[1] + b2 * v[3] + b3;
}

void hr_easing_draw(ARegion *region, Button *but, const uiWidgetColors *wcol, const rcti *rect)
{
  float v[4];
  if (!hr_easing_get(but, v) || BLI_rcti_size_x(rect) < 4 || BLI_rcti_size_y(rect) < 4) {
    return;
  }
  rctf rectf;
  BLI_rctf_rcti_copy(&rectf, rect);
  const EaseView view(rectf);
  const bool inactive = (but->flag & (BUT_DISABLED | BUT_INACTIVE)) != 0;

  /* Background and outline, like the other curve widgets. */
  float col_inner[4], col_outline[4];
  rgba_uchar_to_float(col_inner, wcol->inner);
  rgba_uchar_to_float(col_outline, wcol->outline);
  draw_roundbox_corner_set(CNR_ALL);
  draw_roundbox_4fv_ex(
      &rectf, col_inner, nullptr, 1.0f, col_outline, U.pixelsize, 4.0f * UI_SCALE_FAC);

  int scissor[4];
  GPU_scissor_get(scissor);
  rcti clip = *rect;
  const rcti region_rect = {0, region->winx, 0, region->winy};
  BLI_rcti_isect(&clip, &region_rect, &clip);
  GPU_scissor(clip.xmin, clip.ymin, BLI_rcti_size_x(&clip), BLI_rcti_size_y(&clip));
  GPU_scissor_test(true);
  GPU_blend(GPU_BLEND_ALPHA);

  GPUVertFormat *format = immVertexFormat();
  uint pos = GPU_vertformat_attr_add(format, "pos", gpu::VertAttrType::SFLOAT_32_32);

  /* Grid in quarters over the unit square. */
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
  immUniformColor3ubvAlpha(wcol->outline_sel, 48);
  immBegin(GPU_PRIM_LINES, 5 * 4);
  for (int i = 0; i <= 4; i++) {
    const float f = i * 0.25f;
    immVertex2f(pos, view.x(f), view.y(0.0f));
    immVertex2f(pos, view.x(f), view.y(1.0f));
    immVertex2f(pos, view.x(0.0f), view.y(f));
    immVertex2f(pos, view.x(1.0f), view.y(f));
  }
  immEnd();
  immUnbindProgram();

  float viewport[4];
  GPU_viewport_size_get_f(viewport);
  immBindBuiltinProgram(GPU_SHADER_3D_POLYLINE_UNIFORM_COLOR);
  immUniform2fv("viewportSize", &viewport[2]);

  /* Handle lines. */
  immUniformColor3ubvAlpha(wcol->inner_sel, inactive ? 96 : 255);
  immUniform1f("lineWidth", 1.5f * U.pixelsize);
  immBegin(GPU_PRIM_LINES, 4);
  immVertex2f(pos, view.x(0.0f), view.y(0.0f));
  immVertex2f(pos, view.x(v[0]), view.y(v[1]));
  immVertex2f(pos, view.x(1.0f), view.y(1.0f));
  immVertex2f(pos, view.x(v[2]), view.y(v[3]));
  immEnd();

  /* The curve. */
  constexpr int segments = 64;
  immUniformColor3ubvAlpha(wcol->text, inactive ? 128 : 255);
  immUniform1f("lineWidth", 2.0f * U.pixelsize);
  immBegin(GPU_PRIM_LINE_STRIP, segments + 1);
  for (int i = 0; i <= segments; i++) {
    float pt[2];
    hr_easing_bezier(v, float(i) / segments, pt);
    immVertex2f(pos, view.x(pt[0]), view.y(pt[1]));
  }
  immEnd();
  immUnbindProgram();

  /* End points and the two handles. */
  immBindBuiltinProgram(GPU_SHADER_2D_POINT_UNIFORM_SIZE_UNIFORM_COLOR_AA);
  GPU_program_point_size(true);
  const float point = max_ff(U.pixelsize * 2.0f,
                             min_ff(UI_SCALE_FAC / but->block->aspect * 6.0f, 20.0f));
  float col_end[4], col_handle[4];
  rgba_uchar_to_float(col_end, wcol->text);
  rgba_uchar_to_float(col_handle, wcol->inner_sel);
  col_end[3] = 1.0f;
  col_handle[3] = inactive ? 0.4f : 1.0f;

  immUniform4fv("color", col_end);
  immUniform1f("size", point);
  immBegin(GPU_PRIM_POINTS, 2);
  immVertex2f(pos, view.x(0.0f), view.y(0.0f));
  immVertex2f(pos, view.x(1.0f), view.y(1.0f));
  immEnd();

  immUniform4fv("color", col_handle);
  immUniform1f("size", point * 1.8f);
  immBegin(GPU_PRIM_POINTS, 2);
  immVertex2f(pos, view.x(v[0]), view.y(v[1]));
  immVertex2f(pos, view.x(v[2]), view.y(v[3]));
  immEnd();

  GPU_program_point_size(false);
  immUnbindProgram();

  GPU_blend(GPU_BLEND_NONE);
  /* Restore scissor test (as the other curve widgets do). */
  GPU_scissor_test(false);
  GPU_scissor(UNPACK4(scissor));
}

void template_hr_easing(Layout *layout, PointerRNA *ptr, const StringRefNull propname)
{
  PropertyRNA *prop = RNA_struct_find_property(ptr, propname.c_str());
  if (!prop || RNA_property_type(prop) != PROP_FLOAT ||
      RNA_property_array_length(ptr, prop) != 4)
  {
    RNA_warning("Easing graph needs a float[4] property: %s.%s",
                RNA_struct_identifier(ptr->type),
                propname.c_str());
    return;
  }

  Block *block = layout->block();
  int width = max_ii(layout->width(), UI_UNIT_X);
  width = min_ii(width, int(16.0f * UI_UNIT_X));
  const int height = width;
  layout->row(false);
  Button *but = uiDefButR(block,
                          ButtonType::HrEasing,
                          "",
                          0,
                          0,
                          short(width),
                          short(height),
                          ptr,
                          propname,
                          -1,
                          0.0f,
                          0.0f,
                          std::nullopt);
  /* The property usually lives on the window manager, which has no undo; the drag changes
   * keyframes though, so push one undo step when it ends. */
  if (but) {
    but->flag |= BUT_UNDO;
  }
}

}  // namespace blender::ui
