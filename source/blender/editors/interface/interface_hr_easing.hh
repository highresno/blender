/* SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edinterface
 *
 * fork: hr_graph_easing. The easing graph button (#ButtonType::HrEasing): a cubic-bezier curve
 * from (0, 0) to (1, 1) with two draggable handles, edited through a float[4] RNA property
 * (x1, y1, x2, y2), like CSS `cubic-bezier()`. Python decides what the values mean
 * (scripts/startup/hr_graph_easing/). See docs/features/hr_graph_easing.md.
 */

#pragma once

struct ARegion;
struct bContext;
struct rcti;
struct uiWidgetColors;

namespace blender::ui {

struct Button;

/** Draw the graph of `but` into `rect` (region pixels). */
void hr_easing_draw(ARegion *region, Button *but, const uiWidgetColors *wcol, const rcti *rect);

/**
 * The handle nearest to (mx, my) in block space: 0 = Out (x1, y1), 1 = In (x2, y2).
 * `r_offset` gets the handle position minus the mouse, so a drag does not jump.
 */
int hr_easing_pick(const Button *but, float mx, float my, float r_offset[2]);

/**
 * Move `handle` to (mx, my) + offset in block space and write the property (no RNA update; the
 * button's apply does that). Time (x) stays in 0..1, value (y) may overshoot. `snap` rounds to
 * steps of 0.05. Returns true when the value changed.
 */
bool hr_easing_drag(Button *but, int handle, float mx, float my, const float offset[2], bool snap);

/**
 * The graph zooms so both handles are visible; `freeze` keeps the current zoom while a handle is
 * dragged (true on press, false on release or cancel).
 */
void hr_easing_freeze(const Button *but, bool freeze);

/**
 * Tell Python that a drag starts ("BEGIN") or is cancelled ("CANCEL"), by calling the operator
 * `UI_OT_hr_easing_drag` with `state` set, if it is registered (Graph Easing on). Python keeps
 * each key's own handles on BEGIN and puts them back on CANCEL. Nothing happens when the
 * operator is missing.
 */
void hr_easing_notify(bContext *C, const char *state);

/** Read the four values; false if the property is not a float[4]. */
bool hr_easing_get(const Button *but, float r_values[4]);
/** Write the four values (no RNA update). */
void hr_easing_set(Button *but, const float values[4]);

}  // namespace blender::ui
