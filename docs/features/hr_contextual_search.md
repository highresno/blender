# Contextual Search (`hr_contextual_search`)

- Since: 2026-12-11
- Switch: Preferences › Add-ons › Brew Features › Contextual Search
- Package: `scripts/startup/hr_contextual_search/`
- Depends on: nothing (lists Brew features through `hr_features`, which is always on)

## What
Alt+Space anywhere opens Blender's own search box at the mouse. F3 and Shift+Space are unchanged.

- **Empty field**: only rows for what is selected, in this order: *Repeat: <last row>* (Enter
  repeats it), up to 3 *Settings* of the active thing (`Operation: Multiply`; a toggle flips at
  once, other values open a small popup with the field), *Pinned* rows, then *Most Used*. Pinned
  + Most Used are at most 6. Until something is learned, a context shows starter rows (e.g. 2+
  vertices: Merge at Center, Merge by Distance, Connect Vertex Path, Fill, Bevel Vertices).
  Icons: Repeat ↺, Settings, pin, clock.
- **Typing** searches everything: operators that work here (poll passes) for the editor under
  the mouse, all editable settings of scene, render, Cycles, EEVEE, color management, tool
  settings, world, active object/data/material, overlay, shading and Preferences; objects
  (select + make active), materials (assign to the active slot of the selected objects, slot
  made if missing, Ctrl+Z undoes), workspaces, recent files, Brew features (pick = switch on/off).
  Rows for the selection come first when they match equally well. Shortcuts show on the right.
- **Ctrl+click / Ctrl+Enter** pins or unpins a row for this context (max 3; the oldest goes) and
  reopens the search. **Ctrl+Shift+click** hides a row everywhere; the row *Hidden Items...*
  (typed search) and the Brew Features row list them with a button to show them again.
- **Context** (what pins and Most Used belong to): editor, mode and active object type; in Edit
  Mesh also select mode and 0 / 1 / 2+ selected; in node editors the tree type and the active
  node's type (all node groups share one). A cube and a curve, or a Math node and a node group,
  have their own rows.
- **Learning**: every row run from the search counts for its context. Once a second, a timer also
  reads Blender's last operators (`window_manager.operators`) and counts the new ones, with their
  set enum options (Merge › At Center), for the 3D View or Node Editor context. Scores halve
  every 14 days (frecency). Most Used is sorted when the search opens, never while it is open.
- Brew Features row: counts, *Hidden Items...*, *Forget Learning* (keeps pins and hidden rows).

## Why
Magnus wanted a Photoshop-like contextual bar (Ctrl+Q) and a command palette, then merged them
(2026-12-11): one search that opens with exactly what he wants to do with the selected thing now
(short and precise beats many choices) and filters everything when he types. Grill decisions:
`/channel_private/contextual-bar-research.md` and `command-palette-plan.md` in project memory;
prototype https://claude.ai/artifact/XAK8rpjsGuMq3kN98YRczd (Palette artboard).

## Files
- Python: `scripts/startup/hr_contextual_search/__init__.py` (operators, building the rows, Ctrl
  and Shift handling, learning timer, key, Brew Features row), `contexts.py` (context key,
  settings of the active thing, starter rows), `catalog.py` (operators, settings, data and how
  each row runs), `usage.py` (scores, pins, hidden, last; the JSON file).
- Upstream edits (`fork: hr_contextual_search`):
  - `source/blender/editors/interface/interface.cc`, `operator_enum_search_update_fn()`: only for
    the operator `WM_OT_hr_contextual_search`, an empty field shows just the items whose
    identifier starts with `@`, in Python's order (no fuzzy sort, no recent sort); typed text
    gives those items weight 1 so they rank first among equal matches.
    `operator_enum_search_exec_fn()`: if the operator has an int property `hr_modifier`, sets it
    to 1 for Ctrl and 2 for Shift from the window's live key state (`runtime->eventstate`).
- Settings and data: `<config>/hr_contextual_search.json` (scores, pins, hidden rows, last row),
  one per channel. Nothing in .blend files. No other settings.
- Touches other features: none. Starter rows name `node.hr_preview_active` (Preview Active); the
  row is skipped when that operator does not exist.

## Commits
`git log --grep "Feature: hr_contextual_search"`.

## Debug
- Runs when Contextual Search is on in Brew Features; Alt+Space opens a search box at the mouse.
- Errors (building rows, running a row, the learning timer) go to Brew Features › Copy Report.
- The empty field shows all of Blender's items instead of only the context rows: the build is
  older than the Python (the C++ part is missing); update and restart.
- Ctrl+click runs the row instead of pinning: the build lacks the C++ `hr_modifier` part, or the
  modifier state was not held when the row was applied (check `hr_modifier` in the Info editor).
- Slow first open: the operator names are cached 3 s after start (`catalog.warm()`); each open
  still polls every operator of the editor's modules (expect tens of ms).
- Weak spots: learning sees only operators Blender registers (not tool changes, not
  non-REGISTER operators); it guesses the context from the first 3D View / Node Editor in the
  window, not the area where the key was pressed; it skips transform, view and select operators.
  Operators run with the area under the mouse at open as context (`temp_override`). Row labels
  must be unique (Blender's recent list keys on the text), so duplicates get a bracket.
- Switch off: the key, operators and timer are gone. The C++ part stays compiled in and only acts
  for `WM_OT_hr_contextual_search` and operators with an `hr_modifier` property, which no longer
  exist, so it does nothing.

## On sync
- `operator_enum_search_update_fn()` / `operator_enum_search_exec_fn()` in `interface.cc`: if
  upstream changes the operator enum search (StringSearch, `search_item_add`), redo the two
  marked blocks. Check `Mesh.total_vert_sel`, `window_manager.operators`, `invoke_search_popup`
  and the operator ids in `contexts.STARTERS` still exist.

## Remove
1. Delete `scripts/startup/hr_contextual_search/` and `docs/features/hr_contextual_search.md`.
2. Remove its row in `scripts/startup/hr_features/registry.py`, `UPSTREAM.md` › Local changes
   and the three rows in `GLOSSARY.md`.
3. In `source/blender/editors/interface/interface.cc` remove the two `fork: hr_contextual_search`
   blocks (restore `search.add(item->name, item);`, `search.query(str)` and the unnamed
   `bContext *` parameter of `operator_enum_search_exec_fn`).
4. `<config>/hr_contextual_search.json` can be deleted; nothing is stored in .blend files.
