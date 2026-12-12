# Node Previews (`hr_node_thumbnails`)

- Since: 2026-12-09
- Switch: Preferences › Add-ons › Brew Features › Node Previews
- Package: `scripts/startup/hr_node_thumbnails/`
- Depends on: `hr_node_preview` (its C++ `NodeSocket.hr_inspect_value()`, for the Geometry Nodes
  text)

## What
Alt+H (or the "Node Previews" checkbox in the node editor's Overlays popover, under Preview
Active) turns Node Previews on or off, separately in the Geometry Nodes and the Shader editor. It is always off
at start and after opening a file, and hidden while the editor's overlays are off. After saving
(Ctrl+S) the previews stay away until the file has changes again (a click on a node is enough):
putting them back is an edit, and the file would otherwise show as unsaved right after saving
(Magnus 2026-12-12). While on, every node shows its result above it:
- Shader: Blender's own shader node previews (the experimental preference "Shader Node Previews"
  is switched on while in use) on every node. Flat or 3D is Blender's own Flat | 3D row right under the checkbox
  in Overlays (Overlay › Preview Shape; 3D uses the material's preview
  shape, a sphere unless changed in Material › Preview). The material is not changed.
- Geometry Nodes: one row in Blender's own info frame above every node (the frame Timings and
  warnings use: same font, colour and frame), with an eye icon, always the top row, so Timings sits
  under it: a value ("3.5", "(1.0, 0.0, 2.0)"), a field ("Field of Position") or a short geometry
  summary ("Mesh: 482 verts, 960 faces", "Instances: 120"). Taken from the node's first linked
  output (else its first output), with the same text as the socket tooltip; refreshed every
  0.25 s. Python puts the text on the node as the custom property `hr_thumb_text`; a small C++
  block in `node_get_extra_info()` turns it into the row.

## Why
Magnus wants to see the whole chain at a glance, not only the active node (that is Preview
Active). Decided in a grill session on 2026-12-09: per editor, off by default, Alt+H, all nodes,
one-line geometry summary, Flat/3D using Blender's own setting. 2026-12-10: the header buttons
moved into the Overlays popover, and overlays off hides the previews. 2026-12-11: the Geometry
Nodes text overlapped Timings; it became a row in Blender's info frame (eye icon, above Timings)
instead of our own text drawing.

## Files
- Python: `scripts/startup/hr_node_thumbnails/__init__.py` (operator, Overlays checkbox through `WindowManager.hr_node_previews`, a boolean with get/set on
  the editor's state, never stored, timer, handlers, keymap).
- Upstream edits (marker `fork: hr_node_thumbnails`):
  - `source/blender/editors/space_node/node_draw.cc`: at the end of `node_get_extra_info()`, one
    `NodeExtraInfoRow` (icon `ICON_HIDE_OFF`) from the node's string custom property
    `hr_thumb_text`, only while the editor's overlays are on. Appended last, so it is the top row.
- Settings and data:
  - Shader nodes whose preview flag we turned on carry the custom property `hr_thumb`; the flag
    and the property are removed when turned off, before every save, on every load and after
    undo/redo (an undo step taken while on can bring them back), so files never keep them.
  - Geometry Nodes nodes carry the custom property `hr_thumb_text` (the text shown) while shown;
    removed when turned off, when the tree is no longer shown, before every save, on every
    load and after undo/redo where Node Previews is off. Where it is on, an undo step may bring
    old texts back for up to 0.25 s.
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
- Errors: Brew Features › Copy Report (timer and handlers report there).
- Shader pictures missing: check Preferences › Experimental › Shader Node Previews is on while
  Node Previews is on, the editor's Overlays are on, and the render engine is EEVEE or Cycles
  (Blender renders no previews for other engines).
- Geometry Nodes text missing on a node: that output was not evaluated (no object with the
  modifier in the editor's context, or the node is not used). Check the node has the custom
  property `hr_thumb_text` (N panel › Node › Properties); if it has and no row shows, the C++ block
  in `node_draw.cc` is missing (build not updated).
- Large shader trees get slower while on (every node renders a preview).
- Switch off: all Python is off. The C++ block in `node_draw.cc` stays, but only reads
  `hr_thumb_text`, which nothing sets then (and was removed when turned off).

## On sync
Check that `preferences.experimental.use_shader_node_previews`, `Node.show_preview`,
`SpaceNodeOverlay.show_previews` and `preview_shape` ('FLAT'/'3D') still exist, and that the
socket tooltip still starts geometry with "Geometry components:", fields with "Field depending
on:" and values with "Value:" (`short_text()` parses them). If upstream makes shader node previews
non-experimental, drop the preference handling. In `node_draw.cc`, check `node_get_extra_info()`
still returns `Vector<NodeExtraInfoRow>` drawn bottom-up (last row on top) and keep our block just
before its final `return rows;`.

## Remove
Delete the `fork: hr_node_thumbnails` block in `source/blender/editors/space_node/node_draw.cc`,
`scripts/startup/hr_node_thumbnails/`, its row in `hr_features/registry.py`,
`UPSTREAM.md` and `GLOSSARY.md`, and this file. Optionally switch off Preferences › Experimental ›
Shader Node Previews and delete `hr_node_thumbnails.json` from the config folder. Saved files
never contain anything of it. Leave `scripts/startup/bl_ui/space_node.py` alone: the Overlays hook
there belongs to Preview Active (`hr_node_preview`); our checkbox goes with our package. In
`docs/features/hr_node_preview.md`, drop the lines about Node Previews (Files › the hook, Remove
notes, checklist line "Features that use it"). (Trial removal 2026-12-12: check passed.)

Checklist (`python3 scripts/fork/feature.py files hr_node_thumbnails` lists the same):
- [ ] Delete own files: `scripts/startup/hr_node_thumbnails/`,
  `docs/features/hr_node_thumbnails.md`.
- [ ] Undo every `fork: hr_node_thumbnails` edit in:
  `source/blender/editors/space_node/node_draw.cc`.
- [ ] Remove its rows in `scripts/startup/hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`
  › Local changes.
- [ ] Add a row to `docs/features/_removed.md` (`hr_node_thumbnails` in backticks, date, why),
  commit, then run `python3 scripts/fork/check_features.py`.
