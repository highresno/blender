# Brew Features (`hr_features`)

- Since: 2026-12-09
- Switch: always on (it is the switch board; docs/decisions/0002-updates-always-on.md).
- Package: `scripts/startup/hr_features/`
- Depends on: nothing. Every switchable feature depends on it.

## What
Preferences › Add-ons › Brew Features lists every feature with its state (On, Off, Off for this
session, Failed to start, Always on). A checkbox turns a feature on or off at once and is
remembered. A feature that raises an error while starting is switched off for the session and
shows "Failed to start"; the copy button next to it, and "Copy Report" below, copy the Blender
version, commit, every feature's state, its doc path and the error, to paste to the AI.

Start with features off without opening Blender: set `BLENDER_HR_FEATURES_OFF` to `all` or to a
comma-separated list of ids (e.g. `hr_naming,hr_node_preview`). It is not saved.

## Why
Magnus wants to switch off and debug what we build quickly, almost like plugins, while each
feature can still change anything in Blender. The AI should be able to work on one feature at a
time. See docs/decisions/0001-features-are-registered.md.

## Files
- Python: `scripts/startup/hr_features/` (`__init__.py` gate, settings, panel, report;
  `registry.py` the list of features, without bpy).
- Check: `scripts/fork/check_features.py` (run by the Stop hook in `.claude/settings.json`).
- Touches other features: the last lines of each switchable feature's `__init__.py` (`register,
  unregister = hr_features.gate(...)`, marked `fork: hr_features`).
- Settings and data: `<config>/hr_features.json` (`{"off": [ids]}`) in each channel's user folder.

## Commits
`git log --grep "Feature: hr_features"`.

## Debug
- A feature shows "Off" but should be on: check `hr_features.json` and `BLENDER_HR_FEATURES_OFF`.
- A feature does not appear: its id is missing in `registry.py`; `gate()` raises KeyError for an
  unknown id.
- Errors inside timers and handlers only show if the feature calls
  `hr_features.report_error("<id>")` in its `except` block.
- `check_features.py` checks, besides registry and docs: every `fork:` marker in an upstream file
  names a registered id and that feature's doc names the file; and every file outside our own
  folders that one of our commits changed has a marker. "Our commits" are all but the root and
  the release syncs (subject contains "from the official release", UPSTREAM.md › How to sync), so
  keep that subject on sync commits. Known weak spot: an upstream file a removed feature put back
  by hand (not exactly as in a release commit) is still reported; a shallow clone cannot be
  checked (`git fetch --unshallow`).

## On sync
Check that Preferences still has the `addons` context and `WindowManager.clipboard`.

## Remove
Not meant to be removed. If ever: replace `hr_features.gate(...)` in each feature with plain
`register`/`unregister`, delete the package, this file and its rows.
