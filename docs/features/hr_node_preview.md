# Preview Active (`hr_node_preview`)

- Since: 2026-12-04
- Switch: Preferences › Add-ons › Brew Features › Preview Active
- Package: `scripts/startup/hr_node_preview/`
- Depends on: nothing

## What
Alt+V (or the "Preview Active" checkbox in the node editor's Overlays popover) in the Geometry
Nodes and Shader editors turns Preview Active on or off, separately for each editor type (on in Shader does not
turn it on in Geometry Nodes). It is always off at start and after opening a file. Overlays off in a node editor pauses it
there (the viewport shows the normal result, no text); it comes back with the overlays. While on, the viewport shows the output of the active
node, as if the nodes after it were muted, and follows every click; nothing visible changes in the
node tree. Alt+Shift+V shows the node's next output. The viewport shows "Preview: <node> ›
<output>" in the bottom left. Geometry Nodes, a node that gives a value (Math, Vector Math,
fields): its inputs and its result are written in the viewport, the result in large type in the
middle (small in the bottom left when a field is shown as colors on geometry); the values are the
ones the socket tooltips show.

Geometry Nodes: a hidden Viewer node ("HR Preview Viewer") is linked to the active node (a field
output also gets the geometry it is used on); the user's own Viewer is left alone and shown again
afterwards. Shader (materials, top level only): a hidden Material Output ("HR Preview Output",
target = the current engine) becomes the active output, with a hidden Emission ("HR Preview
Emission") for colors, values and vectors; it waits 0.2 s after the last click before the material
recompiles. Off: helpers are deleted and the previous active output comes back. The on/off state
lives only in memory.

After saving (Ctrl+S) the preview pauses (viewport label "paused after saving") until the file
has changes again, for example a click on a node: putting the helpers back is an edit, and the
file would otherwise show as unsaved right after saving (Magnus 2026-12-12). Alt+V also resumes.

Safety: helpers are removed before every save (`save_pre`) and on every file load (`load_post`,
also for autosaves and appended data); copies of materials or node groups made while on are
cleaned; undo/redo re-syncs; a final render (F12, animation) never uses the hidden output
(`G.is_rendering` check in C++), and materials are recompiled after a render. Linked data and node
groups inside materials are not previewed (phase 2: shader node groups, World, Light).

## Why
Magnus wants to see exactly what one node produces without Node Wrangler's visible viewer (which
never links back) and without muting (wrong branch at Join/Mix, black in shaders).
Plan: https://claude.ai/artifact/AFEGGG7wv1ujC9A5LYcr16
2026-12-10: the eye button moved into the Overlays popover, and overlays off pauses the preview
(grill session with Magnus).

## Files
- Python: `scripts/startup/hr_node_preview/__init__.py` (operators, timer, Overlays checkbox through `WindowManager.hr_preview_active`, a boolean with
  get/set on the editor's state, never stored,
  viewport label, handlers, keymap).
- Upstream edits (find all with `git grep -n hr_node_preview`):
  - `scripts/startup/bl_ui/space_node.py`: in `NODE_PT_overlay.draw()`, before the Previews
    block, a loop that calls the functions in `NODE_PT_overlay.hr_draw_funcs` (set by
    `hr_node_preview` and `hr_node_thumbnails` at register). Without the hook the checkboxes are
    missing; Alt+V and Alt+H still work.
  - `source/blender/blenkernel/intern/node.cc`: block before `node_link_is_hidden()` (static
    `hr_node_is_preview_helper`) and two lines inside it: links to or from helper nodes count as
    hidden (drawing, link picking, drop-on-link, copy).
  - `source/blender/editors/space_node/node_draw.cc`: static `hr_node_is_preview_helper` before
    `node_update_nodetree()`, a block at the end of its node loop giving helpers empty
    `draw_bounds` (culled, not clickable/selectable/framed, sockets not pickable), and a skip in
    `find_bounds_by_zone_recursive()` so zones ignore helpers.
  - `source/blender/nodes/shader/node_shader_tree.cc`: `#include "BKE_idprop.hh"` and a skip in
    `ntreeShaderOutputNode()` while `G.is_rendering`.
  - `source/blender/editors/space_node/node_socket_tooltip.cc`: `hr_capture_` member,
    `hr_capture_value()` and guards in the `add_text_field*`/`add_space`/color-field helpers of
    `SocketTooltipBuilder`, and the function `hr_socket_value_text()` at the end: the value part
    of a socket tooltip as plain text.
  - `source/blender/makesrna/intern/rna_node_socket.cc`: `rna_NodeSocket_hr_inspect_value()`
    (before "Standard Node Socket Base Types") and the function
    `NodeSocketStandard.hr_inspect_value()` (before its `draw`), so Python can read evaluated
    socket values.
- Touches other features: `scripts/startup/hr_node_straighten/__init__.py`, `_is_layout_node()`
  skips helpers.
- Settings and data: none. Helper nodes carry the custom property `hr_preview` (the C++ only
  checks that key). Nothing in preferences, nothing left in .blend files.

## Commits
`git log --grep "Feature: hr_node_preview"`; before trailers: `4f865cbc` "Alt+V shows the active
node's result in the viewport", `b52032b6` "Preview Active writes the values of Math and other
value nodes in the viewport".

## Debug
- Runs: Overlays › Preview Active in the Geometry Nodes / Shader editor; Alt+V. Nothing happens
  while that editor's overlays are off.
- Known weak spots: the GN viewer is only restored if the user's viewer was linked; shader inside
  node groups is not supported yet.
- Errors in the timer, the save/load/undo handlers and the viewport text go to Brew Features ›
  Copy Report (one tree that fails to clean does not stop the others).
- Switch off: turns preview off and removes helpers. Still active: the C++ that hides nodes with
  `hr_preview` (nothing has it then) and `NodeSocket.hr_inspect_value()` (unused).

## On sync
If one of the C++ files conflicts, re-add the `fork: hr_node_preview` lines. If upstream reworks
`NODE_PT_overlay.draw()` in `scripts/startup/bl_ui/space_node.py`, put the `hr_draw_funcs` loop
back right before Blender's Previews block (Node Previews draws its checkbox through it and relies
on sitting just above Blender's Flat | 3D row). Check that
`node_update_nodetree()` still computes `draw_bounds` before drawing and that culling, selection
and socket picking still use them; that `node_link_is_hidden()` is still the one check for hidden
links; that `ntreeShaderOutputNode()` is still how EEVEE and Cycles pick the output; and that
Python still has `bpy.ops.node.activate_viewer` (with a `node` context member), `viewer_items`,
`links.new(..., handle_dynamic_sockets=True)`, `node_tree_sub_type` and `location_absolute`. If
`SocketTooltipBuilder` changes, keep the capture guards on every function that adds tooltip fields
(the tooltip data is a dummy while capturing). If upstream gets a real shader viewer or its own
"preview active node", consider switching.

## Remove
Delete `scripts/startup/hr_node_preview/`, delete every `fork: hr_node_preview` block (node.cc,
node_draw.cc, node_shader_tree.cc, node_socket_tooltip.cc, rna_node_socket.cc, the line in
hr_node_straighten), remove the row in
`hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`, and delete this file. A marker sits on the first line of each edit (a block can run on for several lines): `git log -p --grep "Feature: hr_node_preview" -- <file>` shows each edit in full. In
`node.cc` and `node_shader_tree.cc` only this feature edits, so they can be checked out from the
release commit; `node_draw.cc` also holds Node Previews' block. Remove the
"Touched by" line in `docs/features/hr_node_straighten.md`. The row in `docs/features/_removed.md`
must name the commits from before trailers (`4f865cbc`, `b52032b6`), or the check fails on them.
Files saved with it never contain helpers; an autosave or crash file made while it was on can, and
after removal they show as ordinary nodes named "HR Preview ..." that can be deleted.
`hr_node_thumbnails` (Node Previews) uses two parts of this feature: `NodeSocket.hr_inspect_value()`
for its Geometry Nodes text, and the Overlays hook in `space_node.py` for its checkbox. If Node
Previews stays, keep that C++ (node_socket_tooltip.cc, rna_node_socket.cc) and the hook, and move
their markers and doc lines to `hr_node_thumbnails` (Files, and its Remove checklist: run
`python3 scripts/fork/feature.py checklist hr_node_thumbnails` again), remove
`uses=("hr_node_preview",)` from its row in `registry.py` and set its Depends on line to nothing
(trial removal 2026-12-12: check passed after these steps). Otherwise remove the hook too (the
`hr_draw_funcs` loop in `NODE_PT_overlay.draw()`) and remove Node Previews as well.

Checklist (`python3 scripts/fork/feature.py files hr_node_preview` lists the same):
- [ ] Delete own files: `scripts/startup/hr_node_preview/`, `docs/features/hr_node_preview.md`.
- [ ] Undo every `fork: hr_node_preview` edit in: `scripts/startup/bl_ui/space_node.py`,
  `scripts/startup/hr_node_straighten/__init__.py`, `source/blender/blenkernel/intern/node.cc`,
  `source/blender/editors/space_node/node_draw.cc`,
  `source/blender/editors/space_node/node_socket_tooltip.cc`,
  `source/blender/makesrna/intern/rna_node_socket.cc`,
  `source/blender/nodes/shader/node_shader_tree.cc`.
- [ ] Remove its rows in `scripts/startup/hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`
  › Local changes.
- [ ] Features that use it (`hr_node_thumbnails`): follow the notes above.
- [ ] Add a row to `docs/features/_removed.md` (`hr_node_preview` in backticks, date, why; list the
  commits without trailer `4f865cbc`, `b52032b6`), commit, then run `python3
  scripts/fork/check_features.py`.
