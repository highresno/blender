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
- Python: new files of this feature.
- Upstream edits: every upstream file with a `fork: <id>` marker, and what the marker does there.
- Settings and data: what is stored where (config JSON, .blend, nothing). Settings show in the
  feature's Brew Features row (`gate(..., draw_settings=...)`), never in a Preferences panel.
- Touches other features: lines in another feature's files, marked `fork: <id>`.

## Commits
`git log --grep "Feature: <id>"` (older commits listed here by hash or first line).

## Debug
- How to see that it runs (Brew Features status, a menu entry, a key).
- Where errors show up (Brew Features › Copy Report, the console).
- Known weak spots and how to tell them apart.
- Switch off: what is still active (C++ that stays compiled in; it must do nothing on its own).

## On sync
What to check or redo when upstream changes the area (see UPSTREAM.md for the procedure).

## Remove
Exact steps to take the feature out cleanly, and what stays in saved files.
