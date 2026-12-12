/* SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edinterface
 *
 * fork: hr_graph_easing. Mouse handling of the easing graph button (#ButtonType::HrEasing).
 * Included once by interface_handlers.cc (just above do_button()) because it needs that file's
 * static helpers (button_activate_state, numedit_apply). Drawing and the math are in
 * templates/interface_template_hr_easing.cc. See docs/features/hr_graph_easing.md.
 *
 * Press picks the nearest handle and keeps the zoom still, drag moves it (Ctrl snaps to 0.05
 * steps), release ends, Esc or right click puts the values back (Python restores each key's own
 * handles). Every move applies the button like a curve widget,
 * which runs the property's RNA update (Python moves the keyframes live); undo is pushed once
 * when the drag ends.
 */

/* This file is included inside `namespace blender::ui`, so declare the functions from
 * interface_hr_easing.hh here instead of including it (keep both in sync). */
bool hr_easing_get(const Button *but, float r_values[4]);
void hr_easing_set(Button *but, const float values[4]);
int hr_easing_pick(const Button *but, float mx, float my, float r_offset[2]);
bool hr_easing_drag(Button *but, int handle, float mx, float my, const float offset[2], bool snap);
void hr_easing_freeze(const Button *but, bool freeze);
void hr_easing_notify(bContext *C, const char *state);

namespace {
struct HrEasingDrag {
  int handle = 0;
  float offset[2] = {0.0f, 0.0f};
  float orig[4] = {0.0f, 0.0f, 0.0f, 0.0f};
};
HrEasingDrag hr_easing_state;
}  // namespace

static int do_but_HR_EASING(
    bContext *C, Block *block, Button *but, HandleButtonData *data, const wmEvent *event)
{
  int mx = event->xy[0];
  int my = event->xy[1];
  window_to_block(data->region, block, &mx, &my);

  if (data->state == BUTTON_STATE_HIGHLIGHT) {
    if (event->type == LEFTMOUSE && event->val == KM_PRESS) {
      if (!hr_easing_get(but, hr_easing_state.orig)) {
        return WM_UI_HANDLER_CONTINUE;
      }
      hr_easing_state.handle = hr_easing_pick(but, mx, my, hr_easing_state.offset);
      hr_easing_freeze(but, true);
      /* Python keeps each key's own handles, for Esc. */
      hr_easing_notify(C, "BEGIN");
      data->draglastx = mx;
      data->draglasty = my;
      button_activate_state(C, but, BUTTON_STATE_NUM_EDITING);
      return WM_UI_HANDLER_BREAK;
    }
  }
  else if (data->state == BUTTON_STATE_NUM_EDITING) {
    if (event->type == MOUSEMOVE || ELEM(event->type, EVT_LEFTCTRLKEY, EVT_RIGHTCTRLKEY)) {
      if (mx != data->draglastx || my != data->draglasty || event->type != MOUSEMOVE) {
        data->draglastx = mx;
        data->draglasty = my;
        const bool snap = (event->modifier & KM_CTRL) != 0;
        if (hr_easing_drag(
                but, hr_easing_state.handle, mx, my, hr_easing_state.offset, snap))
        {
          numedit_apply(C, block, but, data);
        }
      }
    }
    else if (ELEM(event->type, EVT_ESCKEY, RIGHTMOUSE)) {
      if (event->val == KM_PRESS) {
        /* Python puts each key's own handles back; the cancel apply below then changes nothing. */
        hr_easing_notify(C, "CANCEL");
        hr_easing_set(but, hr_easing_state.orig);
        hr_easing_freeze(but, false);
        data->cancel = true;
        data->escapecancel = true;
        button_activate_state(C, but, BUTTON_STATE_EXIT);
      }
    }
    else if (event->type == LEFTMOUSE && event->val == KM_RELEASE) {
      hr_easing_freeze(but, false);
      button_activate_state(C, but, BUTTON_STATE_EXIT);
    }
    return WM_UI_HANDLER_BREAK;
  }

  return WM_UI_HANDLER_CONTINUE;
}
