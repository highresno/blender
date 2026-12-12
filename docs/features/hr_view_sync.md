# Workspace View Sync (`hr_view_sync`)

- Since: 2026-12-11
- Switch: Preferences › Add-ons › Brew Features › Workspace View Sync
- Package: `scripts/startup/hr_view_sync/`
- Depends on: nothing

## What
The 3D View header (only in the biggest viewport of each window) gets a **lock** button and a
**dropdown arrow**:
- The lock turns all syncing on or off.
- The dropdown is a popover with one row per workspace: a checkbox with the workspace name
  (sync this workspace at all) and four icon buttons on the right:
  **Position, Zoom and Rotation** (view, camera view, lens, clipping), **Shading Mode**
  (Wireframe/Solid/Material/Rendered), **Shading Settings** (everything else in the Shading
  popover) and **Overlays**.
- Every synced workspace shows the same view, shading and overlays. When you change one of them in
  a workspace that syncs it, all other workspaces that sync it follow (also in other windows).
- Shading Settings are shared per shading mode: Solid settings go only to workspaces in Solid,
  Material Preview settings only to Material Preview, and so on. A workspace that switches mode
  receives the shared settings of its new mode (if any workspace has been in that mode).
- A workspace with a button off keeps its own settings for that part (e.g. Shading keeps its own
  lighting). When the button is turned back on, the workspace takes the shared settings; it does
  not send its own to the others.
- Choices are stored by workspace name, so they apply in every .blend file. A workspace that was
  never changed syncs everything.

## Why
Magnus wrote the add-on Workspace View Sync 1.0.0 and wants it built into Brew, with each
workspace able to opt out of single parts (grill session 2026-12-11). Decisions: one row per
workspace with checkbox + 4 icons (no global group buttons; the lock is the global switch),
stored in the Brew config by workspace name, and a button turned back on receives the shared
state.

## Licence
The add-on (`workspace_view_sync-1.0.0`, maintainer Magnus Olsen) is GPL-3.0-or-later. It says it
was inspired by "Synchronize Workspaces" by Michael Soluyanov (GPL-3.0-or-later), rewritten around
one shared state. GPL-3.0-or-later code can be part of Blender (GPL-2.0-or-later, distributed as
GPL-3 as a whole). The files here keep `SPDX-License-Identifier: GPL-3.0-or-later` and the credit.

## Files
- Python: `scripts/startup/hr_view_sync/__init__.py` (header button, popover
  `VIEW3D_PT_hr_view_sync`, properties, timer, Brew Features row), `engine.py` (sync logic, no
  bpy, per-viewport groups), `blender_io.py` (finds the synced viewports, reads/writes view,
  shading and overlays; from the add-on), `settings.py` (JSON file).
- Upstream edits: none.
- Settings and data: `<config>/hr_view_sync.json` (each channel its own): `enabled` (the lock)
  and `workspaces` by name with `on`, `view`, `shading_type`, `shading`, `overlay` (only
  workspaces that differ from "all on"). Properties `WindowManager.hr_view_sync`,
  `WorkSpace.hr_view_sync` and `WorkSpace.hr_view_sync_<group>` use get/set on that file, so
  nothing is stored in the .blend.
- Touches other features: none. Appends to `VIEW3D_HT_header` (Python append, no file edit).

## Commits
`git log --grep "Feature: hr_view_sync"`.

## Debug
- Runs when Workspace View Sync is on in Brew Features and the lock shows in the 3D View header.
- Errors from the timer and header go to Brew Features › Copy Report (each different error
  once).
- How it works: a timer every 0.05 s captures each group (Shading Settings: per shading mode) of the biggest 3D viewport of every
  window whose workspace syncs it. A viewport whose value changed since the last tick becomes the
  source of that group; the others get it applied. Only visible workspaces (one per window) are
  synced, so a workspace catches up when you switch to it.
- Weak spots: quad view is skipped for the view group. Renaming a workspace loses its choices
  (it syncs everything again). Only the biggest 3D viewport of a window syncs. Side views
  (numpad 1/3/7) are reapplied with `view3d.view_axis` so they stay ortho side views.
- If the old add-on Workspace View Sync is also enabled, the Brew Features row and the top of the
  header popover show a warning;
  disable the add-on (two timers and two lock buttons).
- Shading Settings per mode: the engine works on channels (group, variant); `blender_io.variant`
  gives the shading type for the `shading` group, so each mode has its own shared state, and
  `apply` refuses a payload of another mode (a viewport whose mode was just switched gets its new
  mode's settings on the next tick). Side effect: switching mode in a viewport can change
  settings that Blender stores once for all modes (e.g. cavity, outline) to that mode's shared
  values. Shared states live only in memory (gone after restart or file load).
- Side views: `_set_axis_view` runs `view3d.view_axis` from the timer and sets Preferences ›
  Navigation › Smooth View to 0 for the call (then back). That marks the preferences as changed
  (the "*" on Save Preferences when auto-save is off).
- Cost: every tick reads all shading and overlay properties of each window's synced viewport
  (about 150 values, 20 times a second). If Blender feels slower with it on, start here.
- Settings file: a broken `hr_view_sync.json` is reported and replaced by defaults on the next
  click; a file that cannot be written is reported and the choice holds for the session only.
- Window order: when the lock is turned on, the first window's viewport seeds the shared state.
- Not seen on screen when written (built in the cloud): look of the popover rows.
- Switch off: nothing stays active (Python only).

## On sync
Check that `VIEW3D_HT_header` still exists, that `SpaceView3D.region_3d`, `region_quadviews`,
`lens`, `clip_start/end`, `shading`, `overlay` and `RegionView3D.view_*` /
`is_orthographic_side_view` still exist, and that `view3d.view_axis` still takes `type`,
`align_active` and `relative`.

## Remove
Delete `scripts/startup/hr_view_sync/` and this file. Remove the row in
`scripts/startup/hr_features/registry.py`, both rows in `GLOSSARY.md` ("Workspace View Sync" and
"Sync groups") and the row in `UPSTREAM.md` › Local changes. No upstream file has a marker, and no
other feature uses it. Nothing is stored in .blend files: the WorkSpace and WindowManager
properties are Python-only. On Magnus's PC, `<config>/hr_view_sync.json` in each channel may be
deleted (harmless if left). Tried 2026-12-12: these steps leave no `hr_view_sync` in the repo and
`check_features.py` passes.

Checklist (`python3 scripts/fork/feature.py files hr_view_sync` lists the same):
- [ ] Delete own files: `scripts/startup/hr_view_sync/`, `docs/features/hr_view_sync.md`.
- [ ] Remove its rows in `scripts/startup/hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`
  › Local changes.
- [ ] Add a row to `docs/features/_removed.md` (`hr_view_sync` in backticks, date, why), commit,
  then run `python3 scripts/fork/check_features.py`.
