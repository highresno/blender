# Contextual Search (`hr_contextual_search`)

- Since: 2026-12-11
- Switch: Preferences › Add-ons › Brew Features › Contextual Search
- Package: `scripts/startup/hr_contextual_search/`
- Depends on: nothing (lists Brew features through `hr_features`, which is always on)

## What
Alt+Space anywhere opens Blender's own search box at the mouse. F3 and Shift+Space are unchanged.

- **Context** = the editor under the mouse and what is selected there: mode, active type and
  0 / 1 / 2+ selected. Edit Mesh adds the select mode; node editors use tree type, active node
  type and selected nodes; the Outliner uses the type of its selected items. So "3 objects in
  the Outliner", "one cube in Object Mode" and "a Math node" are different contexts.
- **Empty field**: only the rows starred for this context, in the order they were starred. With
  no stars, one line says so ("<context>: type to search, Ctrl+click stars a row here").
- **Typing**: smart search over operators that work here (poll passes, editor's modules plus
  common ones such as `wm.batch_rename`), all editable settings (scene, render, Cycles, EEVEE,
  color management, tool settings, world, active object/data/material, overlay, shading,
  Preferences), objects (select + make active), materials (assign to the active slot of the
  selected objects, slot made if missing, Ctrl+Z undoes), workspaces, recent files and Brew
  features (pick = switch on/off). Starred rows come first; among equally good matches, what
  Magnus uses most in this context comes first (quiet ranking, nothing is listed from it).
  Shortcuts show on the right.
- **Ctrl+click / Ctrl+Enter** stars or unstars a row for this context (★ before its name, max 10
  per context) and reopens the search.
- **Icons** say what a row is: the operator's icon from Blender's menus (Merge, Bevel, Batch
  Rename...), else its area (Mesh, Node, Object...); settings by where they live; objects by type.
- **Learning**: rows run from the search count for their context; a timer (1 s) also counts new
  entries in `window_manager.operators` (with their set enum options) for the first 3D View,
  Node Editor or Outliner in the window. Scores halve every 14 days.
- Brew Features row: counts and *Forget Learning* (stars stay).

## Why
Magnus wanted a Photoshop-like contextual bar (Ctrl+Q) and a command palette, then merged them
(2026-12-11). After testing v1 (Repeat, Settings, Most Used and starter rows when empty) he
found it disappointing (2026-12-12): he wants a smart search that finds what fits best, and only
his own stars for exactly this selection when empty (e.g. Batch Rename with 3 objects selected in
the Outliner), with icons that say what each row is. Grill decisions:
`/channel_private/contextual-bar-research.md` and `command-palette-plan.md` in project memory;
prototype https://claude.ai/artifact/XAK8rpjsGuMq3kN98YRczd (Palette artboard).

## Files
- Python: `scripts/startup/hr_contextual_search/__init__.py` (operators, building the rows, Ctrl
  handling, learning timer, key, Brew Features row), `contexts.py` (context key), `catalog.py`
  (operators, settings, data and how each row runs), `icons.py` (icon per row), `usage.py`
  (stars and scores; the JSON file).
- Upstream edits (`fork: hr_contextual_search`):
  - `source/blender/editors/interface/interface.cc`, `operator_enum_search_update_fn()`: only for
    the operator `WM_OT_hr_contextual_search`, reads the enum identifiers Python gives: `@...`
    starred rows are the only ones an empty field shows (in Python's order) and get the top
    weight when typing; `@-...` rows show only when empty; `<number>_...` gives the weight that
    orders equally good matches (`StringSearch::add(..., weight)`).
    `operator_enum_search_exec_fn()`: if the operator has an int property `hr_modifier`, sets it
    to 1 for Ctrl and 2 for Shift from the window's live key state (`runtime->eventstate`).
- Settings and data: `<config>/hr_contextual_search.json` (`uses`: scores per context, `stars`),
  one per channel. Nothing in .blend files.
- Touches other features: none. `icons.OP_ICONS` names `node.hr_preview_active` (Preview Active)
  only for its icon.

## Commits
`git log --grep "Feature: hr_contextual_search"`.

## Debug
- Runs when Contextual Search is on in Brew Features; Alt+Space opens a search box at the mouse.
- Errors (building rows, running a row, the learning timer) go to Brew Features › Copy Report.
- The empty field lists everything instead of only stars: the build is older than the Python
  (C++ part missing); update and restart.
- Ctrl+click runs the row instead of starring: the build lacks the `hr_modifier` part, or Ctrl
  was released before the click was applied.
- A wrong icon name would break the whole list, so `icons.valid_icon()` turns unknown names into
  none. If ★ shows as a box, the UI font lacks the glyph (change `STAR` in `__init__.py`).
- Slow open: operator names are cached 3 s after start (`catalog.warm()`); each open still polls
  every operator of the editor's modules (expect tens of ms).
- Weak spots: the timer sees only operators Blender registers, and guesses the context from the
  first 3D View / Node Editor / Outliner in the window (operators run from the search count for
  the exact context). It skips transform, view and select operators. Row labels are made unique
  with a bracket (Blender's recent list keys on the text).
- Switch off: the key, operators and timer are gone. The C++ part stays compiled in and only acts
  for `WM_OT_hr_contextual_search` and operators with an `hr_modifier` property, which no longer
  exist, so it does nothing.

## On sync
- `operator_enum_search_update_fn()` / `operator_enum_search_exec_fn()` in `interface.cc`: if
  upstream changes the operator enum search (StringSearch, `search_item_add`), redo the two
  marked blocks. Check `Mesh.total_vert_sel`, `context.selected_ids` (Outliner),
  `window_manager.operators`, `invoke_search_popup` and the ids in `icons.OP_ICONS`.

## Remove
1. Delete `scripts/startup/hr_contextual_search/` and `docs/features/hr_contextual_search.md`.
2. Remove its row in `scripts/startup/hr_features/registry.py`, `UPSTREAM.md` › Local changes
   and its three rows in `GLOSSARY.md` (Contextual Search, Context key, Star).
3. In `source/blender/editors/interface/interface.cc` remove the two `fork: hr_contextual_search`
   blocks (restore `search.add(item->name, item);`, `search.query(str)` and the unnamed
   `bContext *` parameter of `operator_enum_search_exec_fn`).
4. `<config>/hr_contextual_search.json` can be deleted; nothing is stored in .blend files.
