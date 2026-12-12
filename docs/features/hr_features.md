# Brew Features (`hr_features`)

- Since: 2026-12-09
- Switch: always on (it is the switch board; docs/decisions/0002-updates-always-on.md).
- Package: `scripts/startup/hr_features/`
- Depends on: nothing. Every switchable feature depends on it.

## What
Brew Features sits at the top of Preferences › Add-ons, above Blender's add-on list. Under its
heading is a search row drawn like Blender's add-on search: "Search Features" (matches name and
description, not saved) and "Enabled Only" (saved; keeps locked rows and every feature switched
on, also one that failed to start). Rows are sorted by name, locked (Always on) rows first. Each
feature is a collapsed row: arrow, switch (or a lock for always-on features), name and, on the
right, Blender's flask icon (`EXPERIMENTAL`): white while the feature runs (always for locked rows),
grey when it is off. Like Blender's add-on rows, a row that is off is greyed out (name, icon and
expanded text) but can still be clicked. An error shows a warning icon with "Failed to start" or
"Running, with an error" instead of the flask. Copy Report keeps the state as text (On, Off, Off
for this session, Failed to start, Always on). Expanded, a row shows one line on what the
feature does, which features it uses or is used by ("Uses: Preview Active", "Used by:
Node Previews"), its settings (only while it is on) and Copy Report. The switch turns the whole
feature on or off at once and is remembered. A feature that raises an error while starting is
switched off for the session and shows "Failed to start" and the last error line. Copy Report
(per feature, or "Copy Report for All" below the list) copies the Blender version, commit, every
feature's state, its doc path and the error, to paste to the AI.

Settings that a feature would otherwise put in Preferences live in its row (`draw_settings`);
controls used while working (Overlays checkboxes, menus, keys, the update button) stay where they
are used (docs/decisions/0003-settings-in-brew-features.md).

Start with features off without opening Blender: set `BLENDER_HR_FEATURES_OFF` to `all` or to a
comma-separated list of ids (e.g. `hr_naming,hr_node_preview`). It is not saved.

## Why
Magnus wants to switch off and debug what we build quickly, almost like plugins, while each
feature can still change anything in Blender. The AI should be able to work on one feature at a
time. See docs/decisions/0001-features-are-registered.md.

## Files
- Python: `scripts/startup/hr_features/` (`__init__.py` gate, settings, the list drawn by
  prepending to `USERPREF_PT_addons`, report;
  `registry.py` the list of features, without bpy).
- Check: none of its own; `scripts/fork/check_features.py` belongs to Fork Tooling.
- Touches other features: every switchable feature ends its `__init__.py` with `register,
  unregister = hr_features.gate("<id>", ...)` (AGENTS.md › Features; not marked).
- Settings and data: `<config>/hr_features.json` (`{"off": [ids], "enabled_only": bool}`) in each channel's user folder.

## Commits
`git log --grep "Feature: hr_features"`.

## Debug
- A feature shows "Off" but should be on: check `hr_features.json` and `BLENDER_HR_FEATURES_OFF`.
- A feature does not appear: clear the search and untick Enabled Only; or its id is missing in `registry.py`; `gate()` raises KeyError for an
  unknown id.
- Errors inside timers and handlers only show if the feature calls
  `hr_features.report_error("<id>")` in its `except` block.
- `check_features.py` checks, besides registry and docs: the name in `registry.py` is the doc's
  title and the glossary's UI name (so "remove <name>" finds one feature); `uses` in `registry.py`
  matches the doc's "Depends on" line, and the used feature's Remove section names the user; every `fork:` marker in an upstream file
  names a registered id and that feature's doc names the file; and every file outside our own
  folders that one of our commits changed has a marker. "Our commits" are all but the root and
  the release syncs (subject contains "from the official release", UPSTREAM.md › How to sync), so
  keep that subject on sync commits. Known weak spot: an upstream file a removed feature put back
  by hand (not exactly as in a release commit) is still reported; a shallow clone cannot be
  checked (`git fetch --unshallow`).

## On sync
Check that the `EXPERIMENTAL` icon still exists, that Preferences still has the `addons` context and `WindowManager.clipboard`, and that `UILayout.prop` still takes `placeholder` (used by the search field).

## Remove
Not meant to be removed. If ever: replace `hr_features.gate(...)` in each feature with plain
`register`/`unregister`, delete the package, this file and its rows.

Checklist (`python3 scripts/fork/feature.py files hr_features` lists the same):
- [ ] Delete own files: `.claude/settings.json`, `scripts/fork/check_features.py`,
  `scripts/startup/hr_features/`, `docs/features/hr_features.md`.
- [ ] Undo every `fork: hr_features` edit in: `scripts/startup/hr_naming/__init__.py`,
  `scripts/startup/hr_node_preview/__init__.py`, `scripts/startup/hr_node_straighten/__init__.py`.
- [ ] Remove its rows in `scripts/startup/hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`
  › Local changes.
- [ ] Add a line to `docs/features/_removed.md` (id, date, why), then run `python3
  scripts/fork/check_features.py`.
