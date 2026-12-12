# Contextual Search (`hr_contextual_search`)

- Since: 2026-12-11 (v3 on the F3 search: 2026-12-12)
- Switch: Preferences › Add-ons › Brew Features › Contextual Search
- Package: `scripts/startup/hr_contextual_search/`
- Depends on: nothing (optional rows from Preview Active and Node Layout, see Files)

## What
Alt+Space anywhere opens Blender's F3 menu search (wide, the menu path in gray before each row,
Blender's own icons, shortcuts on the right) with a layer for what is under the mouse. F3 itself
is unchanged.

- **Context** = the editor under the mouse and what is selected there: mode, active type and
  0 / 1 / 2+ selected. Edit Mesh adds the select mode; node editors use tree type, active node
  type and selected nodes; the Outliner uses the type of its selected items. So "3 objects in
  the Outliner", "one cube in Object Mode" and "a Math node" are different contexts. The object
  part is only used in the 3D Viewport, Properties and Image Editor (`contexts.OBJECT_EDITORS`);
  in other editors (Graph Editor, Sequencer, Text Editor ...) the context is just the editor.
  Stars are kept without the selection count (`contexts.star_key`): a star on a Math node shows
  whether one or more Math nodes are selected.
- **Before typing** the list is short, in this order:
  1. ★ rows starred for this context;
  2. what Magnus used most here (score at least 1.5): Python sends up to 30 (`L` lines), the
     C++ shows the first 6 that have a usable row (`HR_MAX_LEARNED`), so rows that cannot be
     shown do not take the slots;
  3. the pro list for this context (`suggestions.STARTERS`, e.g. Batch Rename with 2+ objects
     selected in the Outliner, Merge at Center with 2+ vertices);
  4. the first 8 rows of the context's right-click menu (`HR_MAX_CONTEXT_ROWS`;
     `suggestions.context_menus()`, e.g. `VIEW3D_MT_object_context_menu`,
     `VIEW3D_MT_edit_mesh_context_menu`, `NODE_MT_context_menu`, `OUTLINER_MT_object`). A row
     that a normal menu also has shows under that menu's path;
  5. only when 1-4 give nothing (Properties, Spreadsheet, Text Editor ...): the 8 rows used most
     anywhere (`F` lines, `usage.used_anywhere`).
  Rows whose operator is greyed out (poll fails) are left out, except stars.
- **Typing**: the F3 search over the editor's menus and the top bar, plus the context menu rows
  no other menu has ("Context Menu ▸ ..."). Among the best matches, starred rows come first
  (`HR_STAR_WEIGHT`), then the ones Magnus uses most here; a clearly better match still comes
  before a star.
- **Ctrl+click / Ctrl+Enter** stars or unstars a row for this context (a star icon instead of
  the row's own icon, max 10 per context; the 11th removes the oldest and says which) and
  reopens the search (empty: what was typed is not kept). The name stays as F3 has it, so F3's
  recent searches still lift a starred row.
- A pro-list or starred row that no menu has (e.g. a Brew operator) gets its own row with the
  label and icon from `suggestions.py`, run by `wm.hr_contextual_search_run`. Rows of operators
  that are not registered (feature off) are left out.
- **Learning**: rows chosen in the search count for their exact context
  (`wm.hr_contextual_search_pick`), an operator with `REGISTER` only once it shows up in
  `window_manager.operators` within 2 minutes (it finished; a cancelled one is not a use),
  others at once; a timer (1 s) also counts new entries in
  `window_manager.operators` (keeping only one set enum option, the first of `type`, `action`,
  `mode`, `target`: `LEARN_ARGS`, so the key matches menu rows), but only where the editor they
  ran in is certain: the operator's module belongs to one editor type (`LEARN_EDITORS`: node,
  outliner, edit-mode modules, graph, dope sheet, NLA, sequencer, clip) and exactly one area of
  that type is open. The timer files it under that editor's context from the previous tick
  (before the operator ran), without the selection count (Delete would otherwise count for
  "0 selected"). Selecting, picking and hide/reveal operators (`_skip_learning`) are not
  learned. Everything else (e.g. `object.*`, used from the 3D View, Properties and Outliner) is
  learned only when picked in the search. A context also gets half the score of its parent
  (`contexts.levels`: Math node with 1 selected < Math node < shader tree), so use is shared.
  Scores halve every 14 days; a score below 0.01 (one use, about 3 months ago) is dropped when
  the file is saved. Broken keys from the timer bug of 2026-12-12 (`mesh.target`,
  `mesh.type(...)`) are dropped when the file is read (`usage._broken_key`).
- Brew Features row: counts, *Forget Learning* (stars stay) and every star with its context and
  an X (`wm.hr_contextual_search_unstar`), so a star whose row no longer shows can be removed.
  The context is shown in words (`contexts.describe`: "3D Viewport · Edit Mesh · Mesh · Vertex").

## Why
Magnus wanted a Photoshop-like contextual bar (Ctrl+Q) and a command palette, then merged them
(2026-12-11). v1 (own rows in Blender's narrow enum search) and v2 (empty field = stars only)
disappointed him: the box was narrow, icons were generic and the empty list was empty. Root-cause
grilling (2026-12-12): the goal is getting faster to what he does often; the list must be full of
good suggestions before typing (Raycast/Spotlight), from a pro list that learns from his use;
and F3 "looks 10 times better" (wide, menu paths, real icons). So v3 builds on F3. Decisions:
`/channel_private/contextual-bar-research.md` in project memory; prototype
https://claude.ai/artifact/XAK8rpjsGuMq3kN98YRczd (Smart artboard).

## Files
- Python: `scripts/startup/hr_contextual_search/__init__.py` (operators, instructions for the
  search, learning timer, key, Brew Features row), `contexts.py` (context key),
  `suggestions.py` (context menus and pro lists), `usage.py` (stars and scores; the JSON file).
- C++: `source/blender/editors/interface/templates/interface_template_search_menu_hr.hh` (new,
  ours: reads the instructions, keys every row, builds the empty list, ranks, calls Python when
  a row is chosen; the format is described at its top).
- Upstream edits (`fork: hr_contextual_search`), all in
  `source/blender/editors/interface/templates/interface_template_search_menu.cc`:
  - `MenuSearch_Data`: an `HrSearch *hr` member (null for a plain F3).
  - The `#include "interface_template_search_menu_hr.hh"` before `menu_items_from_ui_create()`
    (inside the file so it can use its types).
  - `menu_items_from_ui_create()`: `hr_search_begin()` after `data` is made,
    `hr_search_push_menus()` before the editor menus are pushed, `hr_search_prepare()` before
    the final sort.
  - `menu_search_exec_fn()`: `hr_search_exec()` first (its `arg1` is now named).
  - `menu_search_update_fn()`: `hr_search_update()` first.
- How they talk: Python puts the instructions in the string ID property
  `WindowManager["hr_contextual_search"]` and calls `wm.search_menu`; the C++ reads and removes
  it when the search is built, so a plain F3 never sees it. Keys are operator calls as
  `WM_operator_pystring_ex` writes them without `bpy.ops.`, or `prop:<Struct>.<prop>[=<item>]`.
- Settings and data: `<config>/hr_contextual_search.json` (`v` 4; `uses`: scores per context,
  `stars` per context without the count), one per channel. Files from v2 are dropped; v3 files
  are moved to v4 keys when read (`usage._upgrade_v3`). Learned use is written at most every
  30 s (`usage.save_soon`), stars at once, and everything at quit (`atexit`) and when the feature
  is switched off; compact JSON. If another Blender on the same channel wrote the file since,
  its changes are merged in first (`usage._merge_from_disk`: newest use per row wins; stars of a
  context win for the Blender that changed them). Nothing in .blend files.
- Touches other features: none. `suggestions.py` names `node.hr_preview_active`,
  `node.hr_clean_up` and `node.hr_straighten_links` as optional rows; they are left out when
  those features are off.

## Commits
`git log --grep "Feature: hr_contextual_search"`.

## Debug
- Runs when Contextual Search is on in Brew Features; Alt+Space opens the F3 search.
- Errors (instructions, pick, run, the learning timer) go to Brew Features › Copy Report.
- Alt+Space opens a plain F3 with an empty list: the build is older than the Python (C++ part
  missing); update and restart.
- A pro row is missing: its operator is not in any menu of this editor and has no label, or its
  arguments do not all appear on the menu row (compare with the tooltip's Python line).
- Ctrl+click runs the row instead of starring: Ctrl was released before the click was applied,
  or the search box handles Ctrl+Enter itself (not checked on screen yet).
- A broken or hand-edited `hr_contextual_search.json`: bad entries are dropped when it is read
  (stars and scores that are well-formed stay), so the search still opens.
- In the Text Editor, Python Console and text edit mode Alt+Space does nothing: F3's own
  space-bar rule lets the key through (`wm_search_menu_invoke`), and the operator then returns
  PASS_THROUGH so the key is not eaten. Using it there would need a C++ edit in
  `wm_operators.cc`; not done.
- Keys: every row gets its cheap Python name (`WM_operator_py_idname`); the full key
  (`WM_operator_pystring_ex`) only for rows whose operator Python named (S/L/G/F/W lines) or a
  context menu has, and for any other row when it is chosen (`hr_search_exec`).
- Weak spots: the timer sees only operators Blender registers, and learns nothing when two
  areas of the editor are open (two node editors, two 3D Views) or the module is shared
  (`object.*`); then only search picks teach it. Edit-mode modules used from Properties (e.g.
  `mesh.uv_texture_add`) are filed under the 3D View. It skips transform, view and select
  operators. Context menus over the top bar (all areas mode) are not added.
- Switch off: the key, operators and timer are gone. The C++ part stays compiled in but only acts
  when the ID property is set, which only this feature's Python does, so F3 is plain.

## On sync
- `interface_template_search_menu.cc`: if upstream changes `MenuSearch_Item`/`MenuSearch_Data`,
  `menu_items_from_ui_create()` (menu stack, context-menu tagging, the final sort),
  `menu_search_exec_fn()` or `menu_search_update_fn()`, redo the marked hooks and check the
  `.hh`. Check `WM_operator_pystring_ex`, `search_item_add`, `StringSearch`, the context menu
  ids in `suggestions.py`, `Mesh.total_vert_sel`, `context.selected_ids` (Outliner) and
  `window_manager.operators`.

## Remove
1. Delete `scripts/startup/hr_contextual_search/` (the whole folder, `__pycache__` too, or the
   check still finds the package), `docs/features/hr_contextual_search.md` and
   `source/blender/editors/interface/templates/interface_template_search_menu_hr.hh`.
2. Remove its row in `scripts/startup/hr_features/registry.py`, `UPSTREAM.md` › Local changes
   and its three rows in `GLOSSARY.md` (Contextual Search, Context key, Star).
3. In `interface_template_search_menu.cc` remove every `fork: hr_contextual_search` line or
   block (the forward declaration and `hr` member, the include with its namespace lines, the
   three calls in `menu_items_from_ui_create()`, the calls in `menu_search_exec_fn()` and
   `menu_search_update_fn()`, with the blank line after it), and put back `void * /*arg1*/` in
   `menu_search_exec_fn()`. The two namespace lines around the include are not marked: remove
   them with it. Simplest: take the file from the last upstream sync commit (`git log -1 --format=%h
   --grep "from the official release"`, today `c09c3180`) with `git checkout <hash> -- <file>`,
   if `git grep -n "fork:" <file>` shows no other feature's edits. `git diff <hash> -- <file>`
   must be empty afterwards. Nothing else in the build refers to the `.hh`.
4. In the `docs/features/_removed.md` row, name the deleted `.hh` (the check needs it).
5. `<config>/hr_contextual_search.json` can be deleted; nothing is stored in .blend files.

Checklist (`python3 scripts/fork/feature.py files hr_contextual_search` lists the same):
- [ ] Delete own files: `scripts/startup/hr_contextual_search/`,
  `source/blender/editors/interface/templates/interface_template_search_menu_hr.hh`,
  `docs/features/hr_contextual_search.md`.
- [ ] Undo every `fork: hr_contextual_search` edit in:
  `source/blender/editors/interface/templates/interface_template_search_menu.cc`.
- [ ] Remove its rows in `scripts/startup/hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`
  › Local changes.
- [ ] Add a row to `docs/features/_removed.md` (`hr_contextual_search` in backticks, date, why; name
  the deleted files
  `source/blender/editors/interface/templates/interface_template_search_menu_hr.hh`), commit, then
  run `python3 scripts/fork/check_features.py`.
