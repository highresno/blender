# Paint Layers (`hr_paint_layers`)

- Since: 2026-12-11
- Switch: Preferences › Add-ons › Brew Features › Paint Layers
- Package: `scripts/startup/hr_paint_layers/`
- Depends on: nothing

## What
- A new editor, **Layers**, in the Editor Type menu (under General, after Movie Clip Editor).
  Magnus puts it in an area himself; no workspace is changed.
- It shows the paint layers of the active object's active material, like Photoshop's Layers
  panel, and follows the selection. Header: editor type, object name, material name.
- Without layers on the material: **Start Layers** sets up Ucupaint on the material with only
  the Color channel (no dialog).
- Above the list: blend mode (of the layer's Color channel) and Opacity of the active layer.
  Start Layers makes no Alpha channel, and Ucupaint's `get_layer_color_alpha_ch_pairs()` finds
  Color only through Alpha, so `ui._color_channel()` falls back to the first RGB channel.
- One row per layer: eye (hide/show), thumbnail (image; color swatch for fill layers; folder for
  groups), a thumbnail per mask (click to paint the mask; click the layer thumbnail to go back
  to the layer), name (double-click to rename). Layers in a group are indented.
- Below the list: New Paint Layer, New Fill Layer, New Group, Add Mask (white, paint black to
  hide), Move Up, Move Down, Delete. Buttons act at once; Shift+click shows Ucupaint's options.
  Delete asks first only if the layer has unsaved paint. No new shortcuts.
- v1 is Color only (Magnus 2026-12-11): new materials get no Roughness, Metallic, Normal etc.
- Ucupaint: the first time the feature runs, Brew downloads Ucupaint **3.0.2** (pinned) from
  GitHub into this channel's add-ons folder and enables it. If an Ucupaint add-on or extension
  is already enabled, that one is used. Its own panels (Node Editor / 3D View sidebar) stay.

## Why
Magnus wants Substance Painter-like texture painting with a simple Photoshop-like layer panel
(research 2026-12-11; grill session 2026-12-11). Decisions: Ucupaint as the engine (not copied
in, pinned version downloaded by Brew), a real editor of its own (not a sidebar tab), Photoshop
rows with thumbnails, follow the active object (no pin yet), no new keys, arrows instead of drag
and drop in v1, Color only first, workspaces untouched.

## Files
- Python: `scripts/startup/hr_paint_layers/__init__.py` (gate, Brew Features row shows
  Ucupaint's state), `engine.py` (find / download / enable Ucupaint), `ui.py` (header, panel,
  layer list, wrapper operators `brew_layers.*`).
- C++ (own files): `source/blender/editors/space_hr_layers/space_hr_layers.cc` and
  `source/blender/editors/space_hr_layers/CMakeLists.txt`: the editor shell (header region + panel region, redraw on scene, object,
  material, node, image, brush changes). Its space data is a plain `SpaceLink` (no DNA struct).
  When no Python is registered it shows only the editor type menu and "Layers is switched off".
- Upstream edits (`fork: hr_paint_layers`):
  - `source/blender/makesdna/DNA_space_enums.h`: `SPACE_HR_LAYERS = 64` and `SPACE_TYPE_NUM`.
    64, not 25, so a new upstream editor never gets our number.
  - `source/blender/makesrna/intern/rna_space.cc`: `BREW_LAYERS` item ("Layers") in
    `rna_enum_space_type_items` (Editor Type menu, `bl_space_type`).
  - `source/blender/editors/CMakeLists.txt`: `add_subdirectory(space_hr_layers)`.
  - `source/blender/editors/space_api/CMakeLists.txt`: links `bf_editor_space_hr_layers`.
  - `source/blender/editors/space_api/spacetypes.cc`: declares and calls
    `ED_spacetype_hr_layers()`.
  - `source/blender/editors/interface/resources.cc`: the editor uses the Properties theme and
    panel text color.
- Settings and data: Ucupaint in `<scripts>/addons/ucupaint/` (user scripts of this channel,
  e.g. `data\experimental\scripts\addons\ucupaint`) with `.brew_pin.json` (version, URL);
  enabled in this channel's preferences. Layers are Ucupaint data in the material's node tree
  (saved in the .blend). Areas set to Layers are saved in the .blend's screens.
- Touches other features: none.

## Commits
`git log --grep "Feature: hr_paint_layers"`.

## Debug
- Runs when Paint Layers is on in Brew Features; its row there says "Ucupaint: ucupaint
  (3.0.2)" when ready, or the download error with a retry button.
- The editor says "Downloading Ucupaint 3.0.2..." until it is ready; "Ucupaint is not
  available" with the error and **Try Again** if the download or enabling failed (network,
  GitHub, a broken zip). Errors also go to Brew Features › Copy Report.
- Layer buttons call Ucupaint operators (`wm.y_new_layer`, `wm.y_new_layer_mask`,
  `wm.y_remove_layer`, `wm.y_move_layer`, `wm.y_quick_ypaint_node_setup`) with Ucupaint's
  "skip property popups" preference turned on for that one call. If a button does nothing,
  try the same in Ucupaint's own panel to see if it is Ucupaint or us.
- Which material: Ucupaint's `get_active_ypaint_node()` (active material, its active Ucupaint
  node), the same one Ucupaint's panels use.
- Weak spots: thumbnails come from Blender's image previews and may lag behind painting; two
  Ucupaint copies (ours and one Magnus installs as an extension later) clash, keep one; Reload
  Scripts turns our Ucupaint off and on again.
- Brew's Ucupaint is enabled in the channel's preferences (saved). With
  `BLENDER_HR_FEATURES_OFF=all` (or ids) Paint Layers does not run, but Blender still loads that
  Ucupaint from the preferences; switching the feature off in Brew Features disables it.
- Ucupaint ships its own updater (Ucupaint's preferences). Updating there replaces the pinned
  3.0.2 code but `.brew_pin.json` still says 3.0.2; don't use it, move the pin instead.
- Which Ucupaint is "ours": the `ucupaint` add-on folder with `.brew_pin.json`
  (`engine.installed_by_brew()`). Only that one is disabled when the feature is switched off.
- Buttons with Shift open Ucupaint's dialog; our wrapper then ends with CANCELLED and Ucupaint's
  operator makes its own undo step on OK.
- C++: `SPACE_HR_LAYERS = 64` is used in `1 << area->spacetype` tool-system masks
  (`wm_toolsystem.cc`, `area.cc`, `wm_draw.cc`, `wm_event_system.cc`): undefined in C++ (shift
  of a 32-bit int by 64). On x64 it gives bit 0 (no tools), which is the wanted answer; see the
  audit report (brew-audit/paint-layers.md) before changing the number.
- Official Blender (5.3) opening a file saved with a Layers area shows that area as a 3D
  Viewport; the file is otherwise fine.
- Not seen on screen when written (built in the cloud): the whole editor's look.
- Switch off: the Python is unregistered and Brew's Ucupaint is disabled (an Ucupaint Magnus
  installed himself stays). The C++ editor stays in the Editor Type menu and only shows how to
  turn the feature on; it does nothing else.

## On sync
Check that `eSpace_Type` in `DNA_space_enums.h` still ends where we add `SPACE_HR_LAYERS` and
that no upstream editor uses 64; that `rna_enum_space_type_items` still has `CLIP_EDITOR`; that
`ED_spacetypes_init()` still calls `ED_spacetype_project()`; that `space_project.cc` (our
template) still uses the same SpaceType callbacks (`create`, `free`, `init`, `duplicate`,
`blend_write`, `ED_region_panels_*`, `ui::template_header`). Ucupaint: check that the pinned
version still supports the new Blender version (its README / releases), and move the pin on
purpose (`UCUPAINT_VERSION` in `engine.py`).

## Remove
Delete `scripts/startup/hr_paint_layers/` (the whole folder, also an untracked `__pycache__`,
or the check reports an unregistered `hr_` package) and `source/blender/editors/space_hr_layers/`,
the `fork: hr_paint_layers` lines in the six upstream files above (no other feature edits them,
so `git checkout <root commit> -- <file>` restores each exactly; or `git revert` the commits),
the row in `hr_features/registry.py`, the row in `UPSTREAM.md`, the four rows in `GLOSSARY.md`
(Paint Layers; Layers (editor); Paint layer / Fill layer / Group; Ucupaint), and this file. The
row in `docs/features/_removed.md` must name the two deleted C++ files by full path
(`source/blender/editors/space_hr_layers/CMakeLists.txt`,
`source/blender/editors/space_hr_layers/space_hr_layers.cc`). Tried 2026-12-12 on a scratch
branch: then `git grep "fork: hr_paint_layers"`, `git grep "SPACE_HR_LAYERS\|BREW_LAYERS"` find
nothing and the check passes. In Blender,
disable and remove the Ucupaint add-on (or delete `<scripts>/addons/ucupaint/`). Saved files:
Layers areas open as 3D Viewports; Ucupaint layer data stays in materials (works as long as
Ucupaint is installed; the material's node setup keeps rendering without it).

Checklist (`python3 scripts/fork/feature.py files hr_paint_layers` lists the same):
- [ ] Delete own files: `scripts/startup/hr_paint_layers/`,
  `source/blender/editors/space_hr_layers/CMakeLists.txt`,
  `source/blender/editors/space_hr_layers/space_hr_layers.cc`, `docs/features/hr_paint_layers.md`.
- [ ] Undo every `fork: hr_paint_layers` edit in: `source/blender/editors/CMakeLists.txt`,
  `source/blender/editors/interface/resources.cc`,
  `source/blender/editors/space_api/CMakeLists.txt`,
  `source/blender/editors/space_api/spacetypes.cc`, `source/blender/makesdna/DNA_space_enums.h`,
  `source/blender/makesrna/intern/rna_space.cc`.
- [ ] Remove its rows in `scripts/startup/hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`
  › Local changes.
- [ ] Add a row to `docs/features/_removed.md` (`hr_paint_layers` in backticks, date, why; name the
  deleted files `source/blender/editors/space_hr_layers/CMakeLists.txt`,
  `source/blender/editors/space_hr_layers/space_hr_layers.cc`), commit, then run `python3
  scripts/fork/check_features.py`.
