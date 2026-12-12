# <UI name> (`<id>`)

- Since: YYYY-MM-DD
- Switch: Preferences › Add-ons › Brew Features › <UI name> (or "always on" and why)
- Package: `scripts/startup/<id>/` (or "none")
- Depends on: other features whose code it needs (same ids as `uses` in `registry.py`), or
  "nothing"

## What
What Magnus notices, in a few sentences: keys, menus, buttons, settings.

## Why
What Magnus wants from it: the intent to protect when something changes.

## Files
Full paths from the repository root (or `source/blender/...` without that prefix), so
`check_features.py` can match them; a folder ends with `/`.
- Python: new files of this feature.
- Own C++ or other files outside the package (new files, marked `fork: <id>` at the top).
- Upstream edits: every upstream file with a `fork: <id>` marker, and what the marker does there.
- Settings and data: what is stored where (config JSON, .blend, nothing). Settings show in the
  feature's Brew Features row (`gate(..., draw_settings=...)`), never in a Preferences panel.
- Touches other features: lines in another feature's files, marked `fork: <id>`.

## Commits
`git log --grep "Feature: <id>"`. A commit without the trailer is listed here by its 8-character
hash, or the check fails.

## Debug
- How to see that it runs (Brew Features status, a menu entry, a key).
- Where errors show up (Brew Features › Copy Report, the console).
- Known weak spots and how to tell them apart.
- Switch off: what is still active (C++ that stays compiled in; it must do nothing on its own).

## On sync
What to check or redo when upstream changes the area (see UPSTREAM.md for the procedure).

## Remove
Exact steps to take the feature out cleanly: what to do about features that use it (`uses`), what
stays in saved files and config folders. End with the checklist that
`python3 scripts/fork/feature.py checklist <id>` prints (paste it again when files change; the
check fails if a file is missing here).
