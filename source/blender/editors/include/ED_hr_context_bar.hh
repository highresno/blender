/* SPDX-License-Identifier: GPL-2.0-or-later */
/* fork: hr_context_bar. Floating Context Bar region and icon writer. See
 * docs/features/hr_context_bar.md. */

#pragma once

namespace blender {

struct bContext;
struct bScreen;
struct ScrArea;
struct wmWindow;

/** Add the floating Context Bar region type to every editor. Python draws its contents with a
 * `bpy.types.Header` registered for region type `HR_CONTEXT_BAR`. */
void ED_hr_context_bar_register_region_types();

/** Show the bar only in the editor under the mouse. Does nothing unless Python has set
 * `WindowManager["hr_context_bar"]` (the feature is on). */
void ED_hr_context_bar_follow_mouse(bContext *C, wmWindow *win, bScreen *screen, ScrArea *area);

/**
 * Write a square PNG icon from SVG text, or from a built-in icon when `svg` is empty.
 * `fit` crops to the drawing's bounding box, `padding` is in icon pixels out of 16,
 * `color` replaces every pixel's color (alpha kept) unless `keep_colors`.
 */
bool ED_hr_context_bar_icon_write(const char *svg,
                                  int builtin_icon,
                                  const char *filepath,
                                  int size,
                                  bool fit,
                                  float padding,
                                  const float color[4],
                                  bool keep_colors);

}  // namespace blender
