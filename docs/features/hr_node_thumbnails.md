# Node Previews (`hr_node_thumbnails`)

- Since: 2026-12-09
- Switch: Preferences › Add-ons › Brew Features › Node Previews
- Package: `scripts/startup/hr_node_thumbnails/`
- Depends on: `hr_node_preview` (its C++ `NodeSocket.hr_inspect_value()`, for the Geometry Nodes
  text)

## What
Alt+H (or the "Node Previews" checkbox in the node editor's Overlays popover, under Preview
Active) turns Node Previews on or off, separately in the Geometry Nodes and the Shader editor. It is always off
at start and after opening a file, and hidden while the editor's overlays are off. While on, every node shows its result above it:
- Shader: Blender's own shader node previews (the experimental preference "Shader Node Previews"
  is switched on while in use) on every node. Flat or 3D is Blender's own Flat | 3D row right under the checkbox
  in Overlays (Overlay › Preview Shape; 3D uses the material's preview
  shape, a sphere unless changed in Material › Preview). The material is not changed.
- Geometry Nodes: one line of text above every node: a value ("3.5", "(1.0, 0.0, 2.0)"), a field
  ("Field of Position") or a short geometry summary ("Mesh: 482 verts, 960 faces",
  "Instances: 120"). Taken from the node's first linked output (else its first output), with the
  same text as the socket tooltip; refreshed every 0.25 s; hidden when zoomed far out; cut to the
  node's width.

## Why
Magnus wants to see the whole chain at a glance, not only the active node (that is Preview
Active). Decided in a grill session on 2026-12-09: per editor, off by default, Alt+H, all nodes,
one-line geometry summary, Flat/3D using Blender's own setting. 2026-12-10: the header buttons
moved into the Overlays popover, and overlays off hides the previews.

## Files
- Python: `scripts/startup/hr_node_thumbnails/__init__.py` (operator, Overlays checkbox through `WindowManager.hr_node_previews`, a boolean with get/set on
  the editor's state, never stored, timer,
  node editor draw handler, handlers, keymap).
- Upstream edits: none.
- Settings and data:
  - Shader nodes whose preview flag we turned on carry the custom property `hr_thumb`; the flag
    and the property are removed when turned off, before every save and on every load, so files
    never keep them.
  - `<config>/hr_node_thumbnails.json` exists only while we have switched the experimental
    preference `use_shader_node_previews` on; at the next start (or when turned off) the
    preference is switched back off and the file deleted. The preference is in the channel's own
    settings folder.
  - The node editor's Overlay › Previews is switched on if it was off (not switched back).
- Touches other features: draws its checkbox through the Overlays hook of `hr_node_preview`
  (`scripts/startup/bl_ui/space_node.py`, `NODE_PT_overlay.hr_draw_funcs`); reads `NodeSocket.hr_inspect_value()` (C++ of `hr_node_preview`) and
  skips its helper nodes (`hr_preview`).

## Commits
`git log --grep "Feature: hr_node_thumbnails"`.

## Debug
- Runs: Overlays › Node Previews in the Geometry Nodes / Shader editor; Alt+H. Hidden while
  that editor's overlays are off.
- Errors: Brew Features › Copy Report (timer, draw handler and handlers report there).
- Shader pictures missing: check Preferences › Experimental › Shader Node Previews is on while
  Node Previews is on, the editor's Overlays are on, and the render engine is EEVEE or Cycles
  (Blender renders no previews for other engines).
- Geometry Nodes text missing on a node: that output was not evaluated (no object with the
  modifier in the editor's context, or the node is not used). Text can overlap Blender's own
  warning/timing boxes above nodes.
- Large shader trees get slower while on (every node renders a preview).
- Switch off: nothing of it runs (no C++ of its own).

## On sync
Check that `preferences.experimental.use_shader_node_previews`, `Node.show_preview`,
`SpaceNodeOverlay.show_previews` and `preview_shape` ('FLAT'/'3D') still exist, and that the
socket tooltip still starts geometry with "Geometry components:", fields with "Field depending
on:" and values with "Value:" (`short_text()` parses them). If upstream makes shader node previews
non-experimental, drop the preference handling.

## Remove
Delete `scripts/startup/hr_node_thumbnails/`, its row in `hr_features/registry.py`,
`UPSTREAM.md` and `GLOSSARY.md`, and this file. Optionally switch off Preferences › Experimental ›
Shader Node Previews and delete `hr_node_thumbnails.json` from the config folder. Saved files
never contain anything of it.
