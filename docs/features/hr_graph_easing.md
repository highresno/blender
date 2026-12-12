# Graph Easing (`hr_graph_easing`)

- Since: 2026-12-11
- Switch: Preferences › Add-ons › Brew Features › Graph Easing
- Package: `scripts/startup/hr_graph_easing/`
- Depends on: nothing

## What
Graph Editor › sidebar (N) › **Easing** tab:
- A graph like CSS `cubic-bezier()`: a curve from bottom left to top right with two handles,
  **Out** (bottom left) and **In** (top right). Drag a handle; Ctrl snaps to steps of 0.05; Esc
  or right click while dragging puts every selected key back as it was (each its own handles,
  Magnus 2026-12-12). Handles may go above 1 and below 0 (overshoot,
  anticipation); time stays inside 0–100 %. One undo step per drag. The graph always zooms so
  both handles are visible (Magnus 2026-12-11); the zoom stands still while dragging and
  catches up on release. Colors follow the theme: background like a slider track, curve in the
  text color, handles in the slider fill color (blue by default).
- Live: the graph shows the reference key (the first selected key on the active curve, else the
  first selected key): Out is its right handle; In is the next key's left handle when the next
  key is selected too (so the graph is the segment between them), otherwise the key's own left
  handle. A note under the graph says when the reference key is the first key (In does nothing)
  or the last (Out does nothing). Every change goes straight onto **all selected keys
  on all visible curves**. Dragging one handle changes only that side on every selected key; the
  other side keeps its own value.
- Per key, like After Effects: a selected key gets Out on its right handle (towards the next
  key) and In on its left handle (from the previous key). Two selected neighbours get exactly
  the curve between them; one key changes both sides around it; the first key has no In and the
  last key no Out. Each segment is measured on its own (0..1 in time and value), so channels
  with very different values get the same shape.
- Touched keys get Free handles, and the segments they shape become Bezier (also the previous
  key's segment when In is set).
- Below the graph: the four numbers (`0.33, 0, 0.67, 1`) with a button that copies them as
  text; **Out** and **In** sliders in % (how far the handle reaches in time, After Effects'
  influence); **Copy** / **Paste** easing (also **Ctrl+Alt+C** / **Ctrl+Alt+V** in the Graph
  Editor). Copy takes the reference key's Out and In; Paste puts both on the selected keys.
- **Presets** subpanel: compact buttons in two columns, a small icon of the curve and the name;
  the preset that matches the graph is shown pressed. Click one to put it on the selected keys;
  right-click it for Rename / Delete. No help text (Magnus 2026-12-11). **Save Preset** stores the
  curve in the graph. Starts with Linear, Easy Ease, Ease In, Ease Out and Strong Ease.

## Why
Magnus wants easing as in motion design apps (grill session 2026-12-11, his screenshot): shape
the ease with two handles, keep favourite curves as presets in every file, and copy one key's
ease onto others. Decisions: per key (not per segment), a real C++ widget with draggable handles,
live (no Apply button), own Easing tab, presets in the settings folder as tiles, dragging one
handle changes only that side, Ctrl+Alt+C/V, no F9-style Easy Ease keys, overshoot allowed,
5 starter presets.

## Files
- Python: `scripts/startup/hr_graph_easing/__init__.py` (properties on `WindowManager.hr_graph_easing`, panel,
  operators, keys, right-click menu entries), `easing.py` (reading and writing handles),
  `presets.py` (JSON file, thumbnails). Test without Blender:
  `python3 scripts/fork/test_hr_graph_easing.py` (drag a handle, read it back, per selection;
  Esc restores each key).
- C++ (own files):
  - `source/blender/editors/interface/interface_hr_easing.hh` (declarations),
  - `source/blender/editors/interface/templates/interface_template_hr_easing.cc` (drawing, handle math,
    `template_hr_easing()`),
  - `source/blender/editors/interface/interface_hr_easing_handler.inc` (mouse handling; included by
    `interface_handlers.cc` because it needs that file's static helpers).
- Upstream edits (`fork: hr_graph_easing`):
  - `source/blender/editors/include/UI_interface_c.hh`: `ButtonType::HrEasing` (after `CurveProfile`, before
    `SearchMenu` so it gets undo) and the declaration of `template_hr_easing()`.
  - `source/blender/editors/interface/interface_handlers.cc`: `#include "interface_hr_easing_handler.inc"` above
    `do_button()`, a `case` in `do_button()` calling `do_but_HR_EASING()`, and a `case` label
    next to `ButtonType::Curve` in `apply_but()` (applies like a curve widget: RNA update, undo).
  - `source/blender/editors/interface/interface_widgets.cc`: include of `interface_hr_easing.hh` and a `case` in
    the button draw switch calling `hr_easing_draw()` with the curve widget theme colors.
  - `source/blender/editors/interface/CMakeLists.txt`: the three new files.
  - `source/blender/makesrna/intern/rna_ui_api.cc`: `UILayout.template_hr_easing(data, property)`.
- Settings and data: presets in `<config>/hr_graph_easing.json` (`{"presets": [{"name",
  "curve": [x1, y1, x2, y2]}]}`), each channel its own (`data\stable\config`,
  `data\experimental\config`). Saved through a `.tmp` file that is swapped in, so a crash
  cannot empty it; a file that cannot be read is kept as `hr_graph_easing.json.bad` before the
  starter presets are written. The graph values live on the window
  manager (not saved). Keyframes changed by it are saved in the .blend like any edit.
- Touches other features: none. Adds two entries to Blender's button right-click menu
  (`UI_MT_button_context_menu.append`), shown only on preset tiles.

## Commits
`git log --grep "Feature: hr_graph_easing"`.

## Debug
- Runs when Graph Easing shows as on in Brew Features and the Graph Editor sidebar has an Easing
  tab. "This build has no easing graph yet" in Brew Features: the Python is newer than the
  build; update and restart. The check asks `UILayout.bl_rna.functions` (a first version used
  `hasattr(bpy.types.UILayout, ...)`, which is always False for layout functions).
- Errors from the live update, sliders, undo timer and reading or saving the presets file go
  to Brew Features › Copy Report. Presets suddenly back to the five starters: look for
  `<config>/hr_graph_easing.json.bad` (the old file, which could not be read).
- How live works: the panel's draw reads the reference key and writes it to
  `WindowManager.hr_graph_easing.curve` without applying (a guard flag); the C++ widget writes
  the property on every mouse move and applies it like a curve button, which runs the
  property's update; the update compares with the last values to know which side moved and
  calls `easing.apply()`.
- Esc: on press the widget calls the Python operator `UI_OT_hr_easing_drag` (state `BEGIN`;
  `hr_easing_notify()` in `interface_template_hr_easing.cc`), which keeps every touched key's
  handles, handle types and interpolation (`easing.snapshot()`). On Esc or right click it calls
  it with `CANCEL`: Python puts them back (`easing.restore()`) and sets the graph's last values
  to the start values, so the widget's own cancel apply right after changes nothing. If the
  operator is not registered, the call does nothing.
- Undo: window manager properties have no undo, so the widget sets `BUT_UNDO` itself (one step
  per drag) and the Out/In sliders push one step 0.4 s after they stop (timer).
- First version showed In from the reference key's own left handle even when the next key was
  selected, while dragging In wrote the next key's left handle, so the In dot jumped back
  (fixed; the test above covers it).
- Weak spots: on a flat segment (both keys the same value) a handle cannot go up or down, so
  the graph snaps the handle back to the line. With several keys
  selected the graph shows only the reference key. Keys without a neighbour on a side are
  skipped on that side. NLA time mapping is not an issue (only relative positions are used).
- The Easing tab and Ctrl+Alt+C/V are hidden in the Drivers editor (same editor type, `poll`
  checks `space.mode != 'DRIVERS'`; Magnus 2026-12-12), so driver curves are never reshaped.
- The zoom of the graph is frozen while a handle is dragged (one static value in
  `interface_template_hr_easing.cc`). If a drag ends without release or Esc reaching the button
  (for example the panel is closed mid-drag), the zoom stays frozen until the next click on the
  graph.
- Not seen on screen when written (built in the cloud): look of the widget and tiles.
- Switch off: the C++ button type and `UILayout.template_hr_easing` stay compiled in, but
  nothing uses them, so Blender behaves as without the feature (the widget's call to
  `UI_OT_hr_easing_drag` finds no operator and does nothing).

## On sync
Check that `ButtonType` in `UI_interface_c.hh` still has `CurveProfile` and `SearchMenu` (undo
cut-off), that `do_button()` and `apply_but()` in `interface_handlers.cc` still switch on the
type, that `button_activate_state()`, `numedit_apply()` and `window_to_block()` still exist with
the same arguments (used by the `.inc`), that the draw switch in `interface_widgets.cc` still
passes `tui->wcol_curve`, that `WM_operator_name_call_ptr()` and `wm::OpCallContext::ExecDefault`
still exist (used by `hr_easing_notify()`), that `api_ui_item_rna_common()` still exists in `rna_ui_api.cc`, and
that `context.editable_fcurves` / `active_editable_fcurve` still exist in the Graph Editor.

## Remove
Nothing uses this feature. Tried on a scratch branch 2026-12-12 (check passed afterwards).
1. Delete `scripts/startup/hr_graph_easing/` (whole folder, also `__pycache__`), the three own
   C++ files above, `scripts/fork/test_hr_graph_easing.py` and this file.
2. Undo the upstream edits. Each is a marked line plus the lines that belong to it; nothing
   else of ours is in these five files (`git diff c09c3180 -- <file>` shows exactly these, as
   long as no upstream sync has happened since; after a sync compare with the sync commit):
   - `UI_interface_c.hh`: the `HrEasing,` enum line **and the `/** Easing graph ... */` comment
     line above it** (unmarked), and the marked comment + `template_hr_easing()` declaration.
   - `CMakeLists.txt`: three lines (one `.cc`, one `.hh`, one `.inc`).
   - `interface_handlers.cc`: the `case ButtonType::HrEasing:` label in `apply_but()`, the
     `#include "interface_hr_easing_handler.inc"` line and the blank line after it, and the
     three-line `case` (`case`, `retval = do_but_HR_EASING(...)`, `break;`) in `do_button()`.
   - `interface_widgets.cc`: the `#include "interface_hr_easing.hh"` line, and the `case`,
     `hr_easing_draw(...)`, `break;` and the blank line after them in `draw_button()`.
   - `rna_ui_api.cc`: the marker comment and the `template_hr_easing` block under it (four
     lines) plus its blank line.
   Do not `git revert` the feature's commits: later commits (audit, docs) touch the same doc and
   shared files, so a revert conflicts.
3. Remove the row in `hr_features/registry.py`, **both** rows in `GLOSSARY.md` ("Graph Easing"
   and "Easing (Out / In)") and the row in `UPSTREAM.md` › Local changes.
4. Add a row to `docs/features/_removed.md` with the id in backticks and the three deleted C++
   files by full path in the Why column (the check looks for both there).
5. On Magnus's PC (optional): delete `<config>/hr_graph_easing.json` (and `.bad` / `.tmp` next
   to it, if any) in both channels' config folders. Keys already eased keep their Free handles
   in saved files (plain Blender data).

Checklist (`python3 scripts/fork/feature.py files hr_graph_easing` lists the same):
- [ ] Delete own files: `scripts/fork/test_hr_graph_easing.py`, `scripts/startup/hr_graph_easing/`,
  `source/blender/editors/interface/interface_hr_easing.hh`,
  `source/blender/editors/interface/interface_hr_easing_handler.inc`,
  `source/blender/editors/interface/templates/interface_template_hr_easing.cc`,
  `docs/features/hr_graph_easing.md`.
- [ ] Undo every `fork: hr_graph_easing` edit in:
  `source/blender/editors/include/UI_interface_c.hh`,
  `source/blender/editors/interface/CMakeLists.txt`,
  `source/blender/editors/interface/interface_handlers.cc`,
  `source/blender/editors/interface/interface_widgets.cc`,
  `source/blender/makesrna/intern/rna_ui_api.cc`.
- [ ] Remove its rows in `scripts/startup/hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`
  › Local changes.
- [ ] Add a row to `docs/features/_removed.md` (`hr_graph_easing` in backticks, date, why; name the
  deleted files `scripts/fork/test_hr_graph_easing.py`,
  `source/blender/editors/interface/interface_hr_easing.hh`,
  `source/blender/editors/interface/interface_hr_easing_handler.inc`,
  `source/blender/editors/interface/templates/interface_template_hr_easing.cc`), commit, then run
  `python3 scripts/fork/check_features.py`.
