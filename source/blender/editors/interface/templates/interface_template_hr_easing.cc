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

#include <algorithm>
#include <cmath>

#include "DNA_theme_types.h"
#include "DNA_userdef_types.h"

#include "BLI_math_base_c.hh"
#include "BLI_math_color_c.hh"
#include "BLI_rect.hh"
#include "BLI_string_ref.hh"

#include "GPU_immediate.hh"
#include "GPU_immediate_util.hh"
#include "GPU_state.hh"

#include "RNA_access.hh"

#include "WM_api.hh"
#include "WM_types.hh"

#include "UI_interface_layout.hh"
#include "UI_resources.hh"
#include "interface_hr_easing.hh"
#include "interface_intern.hh"

namespace blender::ui {

/* Room around the curve and handles, as a part of the shown value range. */
static constexpr float HR_EASE_MARGIN = 0.12f;
/* Hard limits for a handle's value (y); time (x) is always 0..1. */
static constexpr float HR_EASE_Y_MIN = -1.0f;
static constexpr float HR_EASE_Y_MAX = 2.0f;

bool hr_easing_get(const Button *but, float r_values[4]);

/* The value range shown is zoomed so both handles are always visible (Magnus 2026-12-11). It is
 * kept still while a handle is dragged, so the handle does not run away from the mouse. */
static struct {
  bool frozen = false;
  float ymin = 0.0f, ymax = 1.0f;
} hr_easing_zoom;

static void hr_easing_range(const float v[4], float *r_ymin, float *r_ymax)
{
  if (hr_easing_zoom.frozen) {
    *r_ymin = hr_easing_zoom.ymin;
    *r_ymax = hr_easing_zoom.ymax;
    return;
  }
  const float lo = std::min({0.0f, v[1], v[3]});
  const float hi = std::max({1.0f, v[1], v[3]});
  const float margin = (hi - lo) * HR_EASE_MARGIN;
  *r_ymin = lo - margin;
  *r_ymax = hi + margin;
}

void hr_easing_freeze(const Button *but, const bool freeze)
{
  float v[4] = {0.333f, 0.0f, 0.667f, 1.0f};
  hr_easing_get(but, v);
  hr_easing_zoom.frozen = false;
  if (freeze) {
    hr_easing_range(v, &hr_easing_zoom.ymin, &hr_easing_zoom.ymax);
    hr_easing_zoom.frozen = true;
  }
}

namespace {
/** Maps the unit square (0..1) into a rectangle, zoomed so ymin..ymax fills its height. */
struct EaseView {
  float x0, y0, w, h;

  EaseView(const rctf &r, const float v[4])
  {
    float ymin, ymax;
    hr_easing_range(v, &ymin, &ymax);
    const float pad_x = BLI_rctf_size_x(&r) * HR_EASE_MARGIN / (1.0f + 2.0f * HR_EASE_MARGIN);
    w = BLI_rctf_size_x(&r) - 2.0f * pad_x;
    h = BLI_rctf_size_y(&r) / (ymax - ymin);
    x0 = r.xmin + pad_x;
    y0 = r.ymin - ymin * h;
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

void hr_easing_notify(bContext *C, const char *state)
{
  wmOperatorType *ot = WM_operatortype_find("UI_OT_hr_easing_drag", true);
  if (ot == nullptr) {
    return;
  }
  PointerRNA ptr = WM_operator_properties_create_ptr(ot);
  RNA_string_set(&ptr, "state", state);
  WM_operator_name_call_ptr(C, ot, wm::OpCallContext::ExecDefault, &ptr, nullptr);
  WM_operator_properties_free(&ptr);
}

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
  const EaseView view(but->rect, v);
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
  const EaseView view(but->rect, v);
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
  const EaseView view(rectf, v);
  const bool inactive = (but->flag & (BUT_DISABLED | BUT_INACTIVE)) != 0;

  /* Colors from the theme (Magnus 2026-12-11: light curve, accent handles): background like a
   * slider's track, curve in the regular text color, handles in the slider's fill color. */
  const ThemeUI &tui = theme::theme_get()->tui;
  const uiWidgetColors &slider = tui.wcol_numslider;
  float col_back[4], col_outline[4], col_curve[4], col_accent[4];
  rgba_uchar_to_float(col_back, slider.inner);
  rgba_uchar_to_float(col_outline, wcol->outline);
  rgba_uchar_to_float(col_curve, tui.wcol_regular.text);
  rgba_uchar_to_float(col_accent, slider.item);
  col_curve[3] = inactive ? 0.5f : 1.0f;
  col_accent[3] = inactive ? 0.4f : 1.0f;

  draw_roundbox_corner_set(CNR_ALL);
  draw_roundbox_4fv_ex(
      &rectf, col_back, nullptr, 1.0f, col_outline, U.pixelsize, 4.0f * UI_SCALE_FAC);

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

  /* Grid in quarters over the unit square, its edges (0 and 1) a bit stronger. */
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
  immUniformColor4f(col_curve[0], col_curve[1], col_curve[2], 0.07f);
  immBegin(GPU_PRIM_LINES, 3 * 4);
  for (int i = 1; i <= 3; i++) {
    const float f = i * 0.25f;
    immVertex2f(pos, view.x(f), view.y(0.0f));
    immVertex2f(pos, view.x(f), view.y(1.0f));
    immVertex2f(pos, view.x(0.0f), view.y(f));
    immVertex2f(pos, view.x(1.0f), view.y(f));
  }
  immEnd();
  immUniformColor4f(col_curve[0], col_curve[1], col_curve[2], 0.16f);
  immBegin(GPU_PRIM_LINES, 2 * 4);
  for (int i = 0; i <= 1; i++) {
    const float f = float(i);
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
  immUniformColor4fv(col_accent);
  immUniform1f("lineWidth", 1.5f * U.pixelsize);
  immBegin(GPU_PRIM_LINES, 4);
  immVertex2f(pos, view.x(0.0f), view.y(0.0f));
  immVertex2f(pos, view.x(v[0]), view.y(v[1]));
  immVertex2f(pos, view.x(1.0f), view.y(1.0f));
  immVertex2f(pos, view.x(v[2]), view.y(v[3]));
  immEnd();

  /* The curve. */
  constexpr int segments = 64;
  immUniformColor4fv(col_curve);
  immUniform1f("lineWidth", 2.5f * U.pixelsize);
  immBegin(GPU_PRIM_LINE_STRIP, segments + 1);
  for (int i = 0; i <= segments; i++) {
    float pt[2];
    hr_easing_bezier(v, float(i) / segments, pt);
    immVertex2f(pos, view.x(pt[0]), view.y(pt[1]));
  }
  immEnd();
  immUnbindProgram();

  /* End points, then the two handles: an accent dot with a ring in the background color. */
  immBindBuiltinProgram(GPU_SHADER_2D_POINT_UNIFORM_SIZE_UNIFORM_COLOR_AA);
  GPU_program_point_size(true);
  const float point = max_ff(U.pixelsize * 2.0f,
                             min_ff(UI_SCALE_FAC / but->block->aspect * 6.0f, 20.0f));

  immUniform4fv("color", col_curve);
  immUniform1f("size", point);
  immBegin(GPU_PRIM_POINTS, 2);
  immVertex2f(pos, view.x(0.0f), view.y(0.0f));
  immVertex2f(pos, view.x(1.0f), view.y(1.0f));
  immEnd();

  const float sizes[2] = {point * 2.4f, point * 1.8f};
  const float col_ring[4] = {col_back[0], col_back[1], col_back[2], 1.0f};
  const float *colors[2] = {col_ring, col_accent};
  for (int pass = 0; pass < 2; pass++) {
    immUniform4fv("color", colors[pass]);
    immUniform1f("size", sizes[pass]);
    immBegin(GPU_PRIM_POINTS, 2);
    immVertex2f(pos, view.x(v[0]), view.y(v[1]));
    immVertex2f(pos, view.x(v[2]), view.y(v[3]));
    immEnd();
  }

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
