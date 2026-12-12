# Glossary

Names in Magnus's Blender (Blender Brew). One row per concept. Code names are generic and stable;
UI names can change (keep the old name under Notes). Blender's own terms are not listed.

## Process

| UI name | Code name | Where defined | Notes / old names |
| --- | --- | --- | --- |
| Feature | feature id (`hr_<name>`) | `scripts/startup/hr_features/registry.py` | One thing Magnus asked for that upstream does not have. Has one doc, one switch (if switchable), one package. Avoid: plugin, add-on, mod. |
| Feature doc | `docs/features/<id>.md` | `docs/features/_template.md` | The one place that describes a feature: what, why, files, commits, debug, on sync, remove. |
| Brew Features | `hr_features` | `scripts/startup/hr_features/` | The list at the top of Preferences › Add-ons: one collapsed row per feature (switch, state; expanded: summary, settings, Copy Report). Not a separate Preferences tab (Magnus chose Add-ons, 2026-12-10). |
| Switch | `hr_features.gate()`, `is_on()` | `scripts/startup/hr_features/__init__.py` | Turns a whole feature on or off: off means none of its Python runs and its C++ does nothing on its own. Not the same as a feature's own settings (e.g. "Number Duplicates"). |
| Feature settings | `draw_settings(layout, context)` | the feature's `__init__.py`, passed to `gate()` | Preference-type settings of a feature, drawn in its Brew Features row. Avoid: own Preferences panel. |
| Feature report | `report_text()` | `scripts/startup/hr_features/__init__.py` | "Copy Report": version, commit, states and errors to paste to the AI. |
| Fork marker | `# fork: <id>` / `/* fork: <id> */` | AGENTS.md | Comment on every edit in an upstream file, naming the feature; also the first line of each file of our own (`# fork: <id>. ...`). The check rejects markers without a valid id. |
| Feature trailer | `Feature: <id>` | AGENTS.md | Last line of every commit body; `git log --grep "Feature: <id>"` finds a feature's commits. |
| Upstream | `upstream` remote | `UPSTREAM.md` | The official Blender (github.com/blender/blender). |
| Fork Tooling | `fork_tooling` | `docs/features/fork_tooling.md` | Rules, docs and checks; nothing that runs in Blender. |
| Feature parts | `collect()` / `feature.py files <id>` | `scripts/fork/check_features.py`, `scripts/fork/feature.py` | Everything one feature touches: own files, upstream files with its markers, shared rows, users, commits. What "remove <feature>" works from. |
| Remove checklist | `feature.py checklist <id>` | end of each feature doc › Remove | The machine-made list of files and rows to undo; the check fails if the doc misses one. |
| Removed features | `docs/features/_removed.md` | `scripts/fork/check_features.py` | Log of features taken out; their ids stay valid in old commit trailers. |

## Features

| UI name | Code name | Where defined | Notes / old names |
| --- | --- | --- | --- |
| Updates | `hr_update` | `scripts/startup/hr_update/`, `scripts/fork/hr.ps1` | Round button at the right end of the status bar and its popover. |
| Stable / Experimental | `E.STABLE` / `E.EXPERIMENTAL` (channel) | `scripts/startup/hr_update/engine.py` | Branches `main` / `experimental`. |
| Blender Brew <version> | `BLENDER_HR_APP_NAME` | `scripts/fork/hr.ps1` | App name. Old: BlenderM, Blender HR. |
| Duplicate Names | `hr_naming` | `scripts/startup/hr_naming/` | `Name_01` instead of `Name.001`; Scene Prefix puts the scene's name in front. |
| Scene Prefix | `Scene.hr_scene_prefix`, `ID.hr_prefix`, `scene_prefix.py` | `scripts/startup/hr_naming/` | Switch per scene (Outliner header) that puts the scene's name in front of what belongs only to that scene: `Bad_Cube_01`; follows scene renames. Full Copy switches it on in the copy. Part of Duplicate Names. |
| Node Layout | `hr_node_straighten` | `scripts/startup/hr_node_straighten/` | Shift+E pie in the node editor: Clean Up, Straighten Links, Space Horizontally, Space Vertically. |
| Preview Active | `hr_node_preview` | `scripts/startup/hr_node_preview/` | Alt+V; helper nodes carry `hr_preview`. |
| Node Previews | `hr_node_thumbnails` | `scripts/startup/hr_node_thumbnails/` | Alt+H; picture (Shader) or value text (Geometry Nodes) above every node. Not the same as Preview Active. |
| Node Snapping | `hr_node_snap` | `scripts/startup/hr_node_snap/`, `source/blender/editors/transform/hr_node_snap.cc` | Ctrl while moving nodes: grid plus orange dashed guide lines (edges, centers, Node Layout spacing, straight links). Shift: X only. Both stop at Node Layout spacing next to other nodes. Plain drag stays free. |
| Graph Easing | `hr_graph_easing` | `scripts/startup/hr_graph_easing/`, `source/blender/editors/interface/templates/interface_template_hr_easing.cc` | Graph Editor sidebar › Easing tab: easing graph (Out/In handles, like CSS cubic-bezier), presets as tiles, Copy/Paste Easing (Ctrl+Alt+C/V). Live on selected keys. |
| Easing (Out / In) | `curve` (x1, y1, x2, y2) | `scripts/startup/hr_graph_easing/easing.py` | Out = a key's right handle towards the next key, In = its left handle from the previous key, both measured against that segment as 0..1. Out/In % = how far the handle reaches in time (After Effects: influence). |
| Workspace View Sync | `hr_view_sync` | `scripts/startup/hr_view_sync/` | Lock + popover in the 3D View header. Keeps view, shading mode, shading settings and overlays the same across workspaces; each workspace has a checkbox and four sync buttons (by workspace name, all files). From Magnus's add-on of the same name. |
| Sync groups | `view`, `shading_type`, `shading`, `overlay` | `scripts/startup/hr_view_sync/engine.py` | The four buttons: Position, Zoom and Rotation; Shading Mode; Shading Settings (shared per shading mode); Overlays. |
| Paint Layers | `hr_paint_layers` | `scripts/startup/hr_paint_layers/`, `source/blender/editors/space_hr_layers/` | The feature: Layers editor plus the Ucupaint download. |
| Layers (editor) | `SPACE_HR_LAYERS`, `'BREW_LAYERS'` | `source/blender/editors/space_hr_layers/space_hr_layers.cc` | Editor in the Editor Type menu (General). Photoshop-like list of the active material's paint layers. Not Blender's View Layers or Grease Pencil layers. |
| Paint layer / Fill layer / Group | Ucupaint layer type `IMAGE` / `COLOR` / `GROUP` | `scripts/startup/hr_paint_layers/ui.py` | The three new-layer buttons. Fill layer = one color, add a mask to paint where it shows. |
| Ucupaint | `engine.UCUPAINT_VERSION` | `scripts/startup/hr_paint_layers/engine.py` | Paint engine under Layers (GPL-3 add-on by Yusuf Umar), downloaded pinned into `<scripts>/addons/ucupaint`. |
| Render Presets | `hr_render_presets` | `scripts/startup/hr_render_presets/` | Render tab: save all render settings (Render, Output format, Color Management) as a preset; per-camera Render panel; Render Each Camera. |
| Keymap Tweaks | `hr_keymap_tweaks` | `scripts/startup/hr_keymap_tweaks/` | Ctrl+Space opens the F3 search; Alt+Space maximizes the area. |
| Context Bar | `hr_context_bar` | `scripts/startup/hr_context_bar/` | Floating bar with up to 8 buttons you choose, that follows what is selected. |
| Context key | `context.context_key()` | `scripts/startup/hr_context_bar/context.py` | `EDITOR\|MODE\|TYPE\|COUNT` the Context Bar is in (COUNT: 0, 1 or n selected). Broader keys are its fallback chain. |
| Start button | `START_SETS` | `scripts/startup/hr_context_bar/start_sets.py` | A Context Bar button that ships with Brew. "Touched" once Magnus changes it; updates only improve untouched ones. |
| Pick mode | `hr_cb_pick_begin/exec`, `hr_context_bar.pick` | `editors/interface/templates/interface_template_search_menu_hr_cb.hh` | F3 search that puts the chosen item on a Context Bar button instead of running it. |
| Context Bar script | `scripts.run()` | `scripts/startup/hr_context_bar/scripts.py` | Own .py file in <config>/hr_context_bar/scripts with `run(context)`, usable on many buttons. |
| Icon reference | `"B:NAME"`, `"T:name"`, `"TF:name"`, `"U:file.svg"` | `scripts/startup/hr_context_bar/icons.py` | Blender icon, Tabler outline/filled, own SVG. |
| Render Preset | `presets.capture()` / `apply()`, `Scene.hr_render_presets.items` | `scripts/startup/hr_render_presets/presets.py` | Named set of render settings. Kept in the shared library folder and copied into the .blend; the file's copy wins. "Name*" = changed since applied. |
| Preset library | `presets.library_dir()` | `scripts/startup/hr_render_presets/presets.py` | `%LOCALAPPDATA%\BlenderBrew\presets\render`, one JSON per preset, shared by Stable and Experimental. |
| Scene Settings | `Camera.hr_render.preset == ""` | `scripts/startup/hr_render_presets/props.py` | A camera's preset choice meaning "the scene's own render settings" (it still sets its own resolution, frames and output). |
| Camera Render panel | `Camera.hr_render`, `DATA_PT_hr_camera_render` | `scripts/startup/hr_render_presets/ui.py` | Camera data tab › Render (on/off in the header): output path, Preset, Resolution, Frame Range, File Format sub-panel. Old prototype name: Render Output. |
| Ruling camera | `sync.ruling_camera()`, `Scene.hr_render_presets.applied_cam` | `scripts/startup/hr_render_presets/sync.py` | The active camera when its Render is on: its settings are set on the scene; the scene's own values wait in the baseline. |
| Render Each Camera | `RENDER_OT_hr_render_each_camera` | `scripts/startup/hr_render_presets/each_camera.py` | Output tab, top: renders the chosen cameras one by one with their own settings. Ctrl+click: Playblast Each Camera. |
