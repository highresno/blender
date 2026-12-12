# Node Snapping (`hr_node_snap`)

- Since: 2026-12-11
- Switch: Preferences › Add-ons › Brew Features › Node Snapping
- Package: `scripts/startup/hr_node_snap/`
- Depends on: `hr_node_straighten` (reads its X/Y Spacing from `WindowManager.hr_straighten`;
  falls back to 40 / 20 px when Node Layout is off or removed)

## What
In every node editor (Geometry Nodes, Shader, Compositor...), when moving nodes by dragging or
with G:
- Plain move is Blender's own: free, or on the grid when the magnet in the header is on.
- Holding Shift (any time, also mid-move) locks the move to X: Y stays where it started; let go
  and the node follows the mouse again. X is on the grid only when the magnet is on. This
  replaces Blender's precision (slow move) in the node editor (Magnus 2026-12-11). No Y lock key:
  Blender's own Y key during the move does that.
- Holding Ctrl snaps to the grid and to guides, also when the magnet is on (Ctrl no longer turns
  snapping off). A guide wins on an axis when it is within Snap Distance (8 screen pixels by
  default); otherwise that axis snaps to the grid.
- Guides: left/center/right and top/center/bottom of every other visible node (not frames, not
  the moved ones); Node Layout's X Spacing beside and Y Spacing above/below a node the block
  overlaps; and socket height, so a link between a moved and an unmoved node is straight (inputs
  and outputs).
- Several selected nodes snap as one block (their outer bounds and center).
- Shift + Ctrl: X lock plus grid and guides on X only (edges, centers, X Spacing).
- Hard stop at Node Layout spacing (Magnus 2026-12-11): with Shift the block stops X Spacing
  from a node at the same height; with Ctrl it never gets closer than X Spacing beside or
  Y Spacing above/below any other node (frames excepted). It stays on the side it came from and
  only jumps to the other side once the mouse is so far past that the block fits there with
  spacing. Nodes already too close when the move starts are ignored until the block is free of
  them. The stop wins over guides. Plain drag has no stop.
- Nearest guide wins; on a tie a socket guide wins. Thin dashed lines (4 px dashes) in the
  theme's selected-node color (orange by default) at 50 % show what it snapped to, only while
  Ctrl is held.
- Setting: node editor sidebar › Tool › Node Snapping › Snap Distance (Magnus 2026-12-11:
  settings where he works, not in Preferences; so this feature has no settings in its Brew
  Features row).

## Why
Magnus wants to line nodes up like in design apps (grill session 2026-12-11): plain drag stays
free, Ctrl gives grid + guides edge to edge (right corner on another node's right corner, and so
on), straight links, and the same spacing as Clean Up.

## Files
- Python: `scripts/startup/hr_node_snap/__init__.py` (switch, Tool-tab panel with the setting, timer that sends the
  settings to C++ every 0.5 s when they change).
- C++ (own files): `source/blender/editors/transform/hr_node_snap.cc`,
  `source/blender/editors/transform/hr_node_snap.hh`
  (state, snapping, guide drawing).
- Upstream edits (`fork: hr_node_snap`):
  - `source/blender/editors/transform/transform_convert_node.cc`: include, and first line of
    `node_snap_grid_apply()` returns when `hr_node_snap_apply()` snapped.
  - `source/blender/editors/transform/transform.cc`: include, and `hr_node_snap_draw(t)` at the
    top of `drawTransformView()`; in `TFM_MODAL_PRECISION` press, `hr_node_snap_uses_shift()`
    keeps the mouse at normal speed.
  - `source/blender/editors/transform/CMakeLists.txt`: the two new files.
  - `source/blender/makesrna/intern/rna_space_api.cc`: `SpaceNodeEditor.hr_snap_set(enabled, distance,
    spacing_x, spacing_y)` (no self, not saved).
- Settings and data: `<config>/hr_node_snap.json` (`{"distance": 8}`). Nothing in .blend files.
- Touches other features: none (reads `WindowManager.hr_straighten` of `hr_node_straighten`).

## Commits
`git log --grep "Feature: hr_node_snap"`.

## Debug
- Runs when Node Snapping shows as on in Brew Features; Ctrl-drag a node near another and a
  dashed orange line appears. Lines are hidden while the node editor's overlays are off.
- Lines are drawn first in `drawTransformView()`, before Blender's overlay check, which is always
  false for the node editor (first version drew after it and showed nothing).
- "This build has no node snapping yet" in Brew Features: the Python is newer than the build;
  update and restart.
- Errors from the timer go to Brew Features › Copy Report.
- Shift is read from the window's live key state (`eventstate->modifier`), so it also works when
  Shift was held before the move started.
- The stop keeps state per move (`stop_state()` in hr_node_snap.cc: start position, last offset, ignored
  nodes); a new move is detected by a new TransInfo or start position. The ignored set is only
  compared against the live nodes of the current move, never dereferenced, so a node deleted
  between moves cannot crash it (fixed 2026-12-12; before, G, Esc, delete a nearby node, G again
  could read freed memory).
- Weak spots: guides use each node's bounds and socket positions from the last redraw, so a
  node that was never drawn (just added) only snaps to the grid in the first frame. Links to
  hidden sockets are skipped. Only translation (not R/S) uses it.
- State with heap memory (`guide_lines()`, `stop_state()`) is constructed on first use inside a
  function, never as a global `Vector`/`Set`: a global one is freed after Blender's leak detector
  and crashed Blender on quit (`MEM_lockfree_freeN` › `print_error` in WM_exit).
- Switch off: the C++ stays compiled in but is off (`hr_snap_set(enabled=False)`, also its default
  at start), so Ctrl and Shift behave exactly as in Blender.

## On sync
Check that `node_snap_grid_apply()` in `transform_convert_node.cc` still exists and is where node
grid snapping happens, that `drawTransformView()` (POST_VIEW draw callback) still exists in
`transform.cc`, that `MOD_SNAP_INVERT` is still what Ctrl sets during transform, that Shift is
still `TFM_MODAL_PRECISION` (and sets `t->mouse.precision` there), and that
`bNode::runtime->draw_bounds` and `bNodeSocket::runtime->location` are still view-space.

## Remove
Delete `scripts/startup/hr_node_snap/`, `source/blender/editors/transform/hr_node_snap.cc` and
`.hh`, the `fork: hr_node_snap` edits in `transform.cc`, `transform_convert_node.cc`,
`CMakeLists.txt` and `rna_space_api.cc` (only this feature edits these four files, so they can
be checked out from the release commit; the block in `rna_space_api.cc` is 13 lines under one
marker), the rows in
`hr_features/registry.py`, `GLOSSARY.md`, `UPSTREAM.md`, the hr_node_snap note in
`docs/features/hr_node_straighten.md` › Remove, and this file. Delete
`<config>/hr_node_snap.json`. Nothing is stored in .blend files. In `docs/features/_removed.md`
put the id in backticks (`` `hr_node_snap` ``), as the check looks for it that way, and name
`hr_node_snap.cc` / `hr_node_snap.hh` by full path in the Why column. (Trial
removal 2026-12-12: check passed after these steps.)

Checklist (`python3 scripts/fork/feature.py files hr_node_snap` lists the same):
- [ ] Delete own files: `scripts/startup/hr_node_snap/`,
  `source/blender/editors/transform/hr_node_snap.cc`,
  `source/blender/editors/transform/hr_node_snap.hh`, `docs/features/hr_node_snap.md`.
- [ ] Undo every `fork: hr_node_snap` edit in: `source/blender/editors/transform/CMakeLists.txt`,
  `source/blender/editors/transform/transform.cc`,
  `source/blender/editors/transform/transform_convert_node.cc`,
  `source/blender/makesrna/intern/rna_space_api.cc`.
- [ ] Remove its rows in `scripts/startup/hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`
  › Local changes.
- [ ] Add a row to `docs/features/_removed.md` (`hr_node_snap` in backticks, date, why; name the
  deleted files `source/blender/editors/transform/hr_node_snap.cc`,
  `source/blender/editors/transform/hr_node_snap.hh`), commit, then run `python3
  scripts/fork/check_features.py`.
