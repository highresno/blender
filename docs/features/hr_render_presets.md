# Render Presets (`hr_render_presets`)

- Since: 2026-12-12
- Switch: Preferences › Add-ons › Brew Features › Render Presets
- Package: `scripts/startup/hr_render_presets/`
- Depends on: nothing

## What
- **Render tab, first row: Render Preset.** A dropdown with every preset (name, engine on the
  right), **New** (asks for a name; while a camera's own preset is in use, the new preset gets
  the scene's own resolution and format, not the camera's) and **Edit** (Rename Preset…, Update Preset to Current,
  Revert Preset, Delete Preset… with a confirm). A preset holds everything in the Render tab,
  the Output tab's format (resolution, frame rate, file format, encoding) and Color Management.
  Not View Layers / Passes, not the Compositor, not frame range or output path.
- Changing a setting after choosing a preset shows **Name\*** in the dropdown. Update Preset to
  Current saves the changes (library and this file), Revert Preset drops them. While a camera
  preset is in use, a camera switch drops them too.
- **Camera tab › Render** (checkbox in the header, off by default; off = the camera follows the
  scene). Output path (empty: `//render/<camera>/####`), Preset (**Scene Settings** by default,
  remembered on the camera), Resolution, Frame Range (the marker button takes the range from the
  timeline markers bound to the camera: first bound marker to the frame before the next marker
  of another camera), and the **File Format** sub-panel (own checkbox, closed by default). The
  sub-panel shows the real format controls when the camera is the active camera; otherwise a
  Make Active Camera button.
- When a camera with Render on becomes the active camera, its settings are set on the scene, so
  the viewport frame, F12 and Ctrl+F12 use them. A camera with Render off gives the scene its own
  values back. While such a camera rules, Resolution, Frame Range, output path and (with File
  Format on) the format edited in the Output tab are written to the camera.
- **Output tab, top: Render Each Camera…** A dialog lists every camera with a checkbox and a
  summary (preset, size, format, frames, path); Render renders them one after another in
  Blender, each with its own settings (cameras with Render off use the scene's settings but get
  their own folder). Esc in the render window stops the rest. **Ctrl+click: Playblast Each
  Camera** (viewport render through each camera, same format and path as its render).
- Ctrl+F12 with camera markers is untouched: Blender keeps the first camera's resolution; use
  Render Each Camera for that.
- The official Blender 5.3 opening the file renders what was active when it was saved (the
  camera data is kept but ignored there).

## Why
Magnus (2026-12-11/12, research, prototype and grill in the project): one simple, clean way to
keep all render settings as a preset, and per camera the preset and the few output settings
that belong to a shot (size, frames, path, format), so a file with several cameras renders each
one right without touching the panels. Minimal UI, no help text, Blender's own icons.

## Files
- Python: `scripts/startup/hr_render_presets/`
  - `__init__.py`: switch, handlers (`depsgraph_update_post`, `load_post`), 0.5 s timer.
  - `presets.py`: what a preset holds (`STRUCTS`, read from RNA), apply order, library folder,
    file copies.
  - `sync.py`: the ruling camera, baseline, write-back of panel edits, "Name\*" check.
  - `props.py`: `Scene.hr_render_presets`, `Camera.hr_render`.
  - `ops.py`: preset operators. `ui.py`: Render tab row, menus, camera panels.
  - `each_camera.py`: Render Each Camera / Playblast Each Camera, render handlers.
- Upstream edits (`fork: hr_render_presets`):
  - `scripts/startup/bl_ui/properties_output.py`: `RENDER_PT_hr_output_top`, an empty panel
    without header at the top of the Output tab (in `classes` before `RENDER_PT_format`). It only
    shows when something is appended to it; this feature appends the Render Each Camera button.
    Needed because Python panels cannot be ordered before Blender's (`bl_order` is unsigned).
- The Render tab row is prepended to Blender's `RENDER_PT_context` (no upstream edit).
- Settings and data:
  - Library: `%LOCALAPPDATA%\BlenderBrew\presets\render\<name>.json`
    (`{"name", "blender", "data"}`; shared by Stable and Experimental). Without the launcher:
    `<config>/hr_render_presets/`.
  - .blend: `Scene.hr_render_presets` (preset copies, the scene's preset, the ruling camera's
    baseline) and `Camera.hr_render`, as system properties.
- Touches other features: none.

## Commits
`git log --grep "Feature: hr_render_presets"`.

## Debug
- Runs: the Render Preset row at the top of the Render tab; Brew Features row shows the library
  folder.
- Errors in handlers, the timer and the camera panel's update callbacks: Brew Features › Copy
  Report. Settings a preset has that this Blender
  does not know are printed to the console once per preset ("Render Presets: '<name>' has N
  setting(s) …"); operators also show "Skipped N settings" in the status bar.
- Scene looks wrong after switching cameras: `Scene.hr_render_presets.applied_cam` names the
  ruling camera, `baseline` holds the scene's own values (JSON). Turning the camera's Render off
  puts the baseline back.
- Weak spots (not seen on screen; built without running Blender):
  - Nothing syncs while rendering, playblasting or playing the timeline; the timer catches up
    within 0.5 s after playback.
  - A preset value the current format does not allow is skipped silently (Blender keeps its own).
  - Curve Mapping (Color Management › Curves) is not in presets.
  - Several scenes: each scene has its own preset copies; Delete removes from all scenes in the
    file.
  - Render Each Camera relies on `render_complete` / `render_cancel`; if a render fails without
    them, the queue waits (Esc stops it).
  - `sync.busy["render"]` is set by `render_init` and cleared by `render_complete` /
    `render_cancel`. If a render ends without either, the timer clears it after 1.5 s without a
    render job (`_clear_stale_render_flag`); Esc does the same in a Render Each Camera queue.
  - The camera is remembered by object name (`applied_cam`): renaming the ruling camera applies
    it again (temporary "Name\*" edits are dropped).
- Switch off: the upstream hook panel stays but is hidden (nothing appended). Every scene a
  camera rules gets its own values back (`baseline`, `_restore_scenes` in `__init__.py`); saved
  camera and scene data stay in the file, and switching on applies the cameras again.

## On sync
- New render settings appear in presets by themselves (RNA). Renamed ones are skipped with the
  console message; check `presets.STRUCTS` and `FIRST` (apply order) against upstream's
  `rna_scene.cc` / `rna_color.cc` (e.g. `media_type` before `file_format`; display before
  view transform before look).
- `properties_output.py`: keep `RENDER_PT_hr_output_top` first in `classes`.
- `RENDER_PT_context` must still exist (Render tab top) for the preset row.
- `invoke_props_dialog(title, confirm_text)` and `invoke_confirm(title, message, confirm_text,
  icon)` are used.

## Remove
1. Delete the whole folder `scripts/startup/hr_render_presets/`, including `__pycache__/` (a
   leftover folder makes the check fail: "not in registry.py").
2. In `scripts/startup/bl_ui/properties_output.py` remove `RENDER_PT_hr_output_top` (the class,
   its comment line and the two blank lines after it, and its line in `classes`). The file is then
   byte-for-byte upstream's again.
3. Remove its row in `hr_features/registry.py` (3 lines), its row in `UPSTREAM.md`, and its 7 rows
   in `GLOSSARY.md` (Render Presets, Render Preset, Preset library, Scene Settings, Camera Render
   panel, Ruling camera, Render Each Camera: `git grep -n hr_render GLOSSARY.md`), and this doc.
4. Add a row to `docs/features/_removed.md` with the id in backticks (`` `hr_render_presets` ``):
   the check only accepts old `Feature: hr_render_presets` trailers when it finds it that way.
5. Commit (with `Feature: hr_render_presets`) before running the check: it compares the
   committed `properties_output.py` with upstream's.
6. Nothing else uses it. Saved files keep `Scene.hr_render_presets` / `Camera.hr_render` as unused
   system properties (harmless). Switch the feature off in Brew Features and save the files
   that matter first: switching off gives each scene its own values back (else a scene keeps the
   values its ruling camera last set). The library folder `BlenderBrew\presets\render` can be
   deleted by hand.
   Tried 2026-12-12 on a scratch branch: steps above leave no `fork: hr_render_presets` and the
   check passes.

Checklist (`python3 scripts/fork/feature.py files hr_render_presets` lists the same):
- [ ] Delete own files: `scripts/startup/hr_render_presets/`, `docs/features/hr_render_presets.md`.
- [ ] Undo every `fork: hr_render_presets` edit in: `scripts/startup/bl_ui/properties_output.py`.
- [ ] Remove its rows in `scripts/startup/hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`
  › Local changes.
- [ ] Add a row to `docs/features/_removed.md` (`hr_render_presets` in backticks, date, why),
  commit, then run `python3 scripts/fork/check_features.py`.
