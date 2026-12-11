# Working on Magnus's Blender (Blender Brew)

Read `FORK.md` first (branches, builds, updates, merging). This file is how AI work is organised
so each feature can be found, debugged, switched off and removed on its own. Names: `GLOSSARY.md`.

## Features
- Every change belongs to one feature. Before you start, name it: an existing id from
  `scripts/startup/hr_features/registry.py`, or a new one (`hr_<name>`, a Python package in
  `scripts/startup/`). Say the id to Magnus in one line.
- Work only inside that feature's files (its doc › Files). If you must touch another feature,
  say so, mark the line `fork: <your id>`, and add it to both docs under Files.
- A new feature in the same commit gets: a row in `registry.py`, `docs/features/<id>.md` from
  `docs/features/_template.md`, a row in `UPSTREAM.md` › Local changes and in `GLOSSARY.md`, and
  `register, unregister = hr_features.gate("<id>", _register, _unregister)` at the end of its
  `__init__.py` (unless Magnus says it must always run).
- Every feature has a switch in Brew Features (top of Preferences › Add-ons). Only Magnus can
  make a feature always on (docs/decisions/0002). Off must mean fully off: all its Python is
  unregistered, and its C++ parts do nothing on their own (say what stays under Debug ›
  "Switch off:").
- Settings go in the feature's Brew Features row: `gate(..., draw_settings=_draw_settings)`.
  Never add a Preferences panel, `AddonPreferences` or append to `USERPREF_*`. Controls used while
  working (Overlays, menus, keys) stay where they are used.
- Every edit in an upstream file has a marker naming the feature: `# fork: <id>` or
  `/* fork: <id> */`. Keep C++ edits small and in as few files as possible.
- Every commit body ends with `Feature: <id>` (before the Co-Authored-By lines).
- Keep the feature doc true in the same commit: What, Files, Debug (known weak spots), On sync,
  Remove. A feature must stay removable by following its Remove section.
- A feature that needs another feature's code lists it in `uses` (`registry.py`) and its doc's
  "Depends on" line; the used feature's Remove section says what happens to it. Magnus names a
  feature by its Brew Features name: to remove one, find it in `registry.py`, check `used_by()`,
  and follow its doc's Remove section.
- Timers and handlers catch their own errors and call `hr_features.report_error("<id>")`, so
  the error shows in Preferences › Add-ons › Brew Features.

## UI
- UI added to Blender's own menus, panels and headers copies the drawing of its neighbours: the
  same layout calls (`col.prop` of a real boolean for a checkbox, not an operator with a checkbox
  icon), the same spacing, separators and label style. Read the neighbouring rows in `bl_ui/` and
  match them before writing the row.
- UI is built in the cloud without seeing it on screen. Say so explicitly when you deliver it
  ("not seen on screen"), and ask Magnus to check how it looks.

## Debugging one feature
- Start from `docs/features/<id>.md` › Debug and `git log --grep "Feature: <id>"`.
- Magnus can copy a report (Brew Features › Copy Report) with version, commit, states and errors.
- To rule a feature out, ask him to switch it off in Brew Features; to start with all features
  off, he sets `BLENDER_HR_FEATURES_OFF=all`.

## Checks
- `python3 scripts/fork/check_features.py` (also the Stop hook): registry, docs, markers (valid
  ids, named in the right doc), and no upstream file changed by our commits without a marker.
- `python3 -m py_compile <changed .py files>`. Never build Blender here (FORK.md).

## Decisions
- `docs/decisions/`. Accepted decisions are binding; if a task conflicts with one, stop and say so.
