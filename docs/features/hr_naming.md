# Duplicate Names (`hr_naming`)

- Since: 2026-12-04
- Switch and settings: Preferences › Add-ons › Brew Features › Duplicate Names (expand the
  row: Number Duplicates, Delimiter, Digits, ...).
- Package: `scripts/startup/hr_naming/`
- Depends on: nothing

## What
Copies are numbered `Name_01`, `Name_02` (the original too) instead of `Name`, `Name.001`. Auto
digits grow for the whole group (01 under 10, 001 from 10, 0001 from 100) or are fixed
(01/001/0001); the delimiter is a setting. Object data used by one object gets the object's name.
"Renumber" in the Outliner context menus closes gaps. Linked, override and asset data-blocks and
names typed by hand are never touched; old files are left as they are until something in them is
copied. A number already in a name without a leading zero (`Shelf_120`, `Render_2024`) is part of
the name, so copies get `Shelf_120_01`, `Shelf_120_02`. The renaming is its own undo step, and undo/redo step over the in-between `.001` state.

Scene Prefix (2026-12-11): a switch per scene in the Outliner header (scene icon, View Layer and
Scenes modes), saved in the .blend, off by default. On: objects, collections, their data (mesh,
light, camera ...) and the scene's World that belong to this scene only get its name in front:
`Bad_Cube_01`. New things get it automatically; names typed by hand do not, until the Update
button next to the switch (also typed names). Renaming the scene renames the prefixes. Things in
more than one scene get no prefix (it is taken off when an object is linked into a second scene).
Off takes the prefixes away again; a clash is numbered (`Cube_01`, `Cube_02`). Each data-block
remembers the prefix it was given (`ID.hr_prefix`, hidden), so no scene-name history is needed and
a name that merely starts with `Bad_` is never touched; typing the prefix away by hand drops it.
Materials, node groups and linked/override/asset data are never prefixed.

Full Copy (Scene › New › Full Copy, setting "Scene Prefix on Full Copy"): the new scene gets the
next free name in its group (`Bad` -> `Bad_02`), Scene Prefix is switched on in it, and a dialog
asks for its name. Everything copied gets one prefix, replacing the original's (`Bad_Cube_01` ->
`Gang_Cube_01`). The original scene is not touched. New, Copy Settings and Linked Copy are left
alone. (On 2026-12-10 a first version stacked prefixes and did not follow renames; Magnus merged
it into Scene Prefix on 2026-12-11.)

History: scene tags (`Name@Scene`, phase 2, `d4a258b9`) and their grey display in C++ (phase 3,
`8b8f3487`, `0881f1ab`, with `source/blender/editors/include/HR_scene_tag.hh`) were removed on 2026-12-10 at Magnus's request: too complex and it broke
things. Files saved with `@Scene` names keep them as plain names.

## Why
Magnus hates `.001` names and wants sortable, evenly padded numbers.
Plan: https://claude.ai/artifact/M3PqBcTk6mYVVosE71DZgs

## Files
- Python: `scripts/startup/hr_naming/` (`__init__.py` handlers, timer, Renumber operator,
  settings drawn in the Brew Features row; `scene_prefix.py` Scene Prefix
  switch, ownership and renaming; `scene_copy.py` Full Copy detection and its name dialog; Outliner
  header button appended to `OUTLINER_HT_header` from Python; `rules.py` naming rules without bpy).
- Upstream edits: none. Blender's own unique-name code (`main_namemap.cc`) is unchanged and still
  makes `.001`, which is renamed right after.
- Settings and data: Brew Features › Duplicate Names row (Number Duplicates, Delimiter, Digits,
  Data Follows Object, which kinds of data), stored in `<config>/hr_naming.json` in each channel's
  user folder (`%LOCALAPPDATA%\BlenderBrew\data\experimental\config`, Stable:
  `...\data\stable\config`). Saved in .blend files: the names, `Scene.hr_scene_prefix` and `ID.hr_prefix` (Python properties).

## Commits
`git log --grep "Feature: hr_naming"`; before trailers: `3fa46eed` (numbering), `9a2dfabc`
(removal notes), `d4a258b9`, `8b8f3487`, `0881f1ab` (scene tags, removed since; the C++
files they touched are back to upstream).

## Debug
- Runs: Shift+D on an object gives `Name_01`/`Name_02`; Brew Features shows "On".
- Not tested on screen yet: undo/redo, Shift+D drag, the Full Copy name dialog (opened from the
  timer with a window override; if it does not show, the suggested name `Bad_02` stays).
- Scene Prefix runs in the same timer: it re-checks when a scene is renamed or switched, or its
  object, collection or world count changes (`scene_prefix.signature()`), or data-blocks are added.
  Swapping objects between scenes without changing counts waits for the next change or Update.
  Taking a prefix off can rename another scene's item in the clash (Stol -> Stol_01, Stol_02).
- The timer (`tick`, every 0.25 s) works from a snapshot of every data-block's `session_uid` and
  name; "new" means "not in the snapshot". Switching the feature off and on resets it, so nothing
  made while it was off is renumbered. Errors in the timer, handlers and undo chain show in the
  Brew Features row.
- Undo chain: after an undo/redo that lands on a state where a renamed batch has its old `.001`
  names again, one more undo/redo is done from a timer. A chained undo never chains again
  (`S.chaining`); before 2026-12-17 it could, and one Ctrl+Z could undo many steps at once.
- A trailing number counts as ours only with a leading zero (`_01`, `_007`) or when another name
  of the same kind and root has one (`Cube_10` next to `Cube_01`, Fixed 01). Otherwise it is part
  of the name: `Shelf_120` -> `Shelf_120_01`, `Shelf_120_02` (Magnus 2026-12-12). Edge: a Fixed-01
  group whose low numbers were all deleted (`Cube_10`, `Cube_11` only) is treated as names; without
  a delimiter `Stol101` gives `Stol10101`. A typed `Cube_00` still becomes `Cube_01`.
- With Number Duplicates off, a clash while taking a Scene Prefix off keeps Blender's `.001`.
- Full copy is recognised as: exactly one new scene with a `.001` name whose objects are new.
  Undo after the dialog undoes the rename first, then the prefix and copy.
- Switch off: no renaming at all, and nothing stays active (no C++). Names already given stay,
  prefixes included; `hr_scene_prefix`/`hr_prefix` stay in files as plain custom properties.

## On sync
Check that `Window.modal_operators`, `ID.session_uid`, `ID.is_embedded_data`,
`Collection.children_recursive`, the `undo_post`/`redo_post`/`depsgraph_update_post`/`load_post`
handlers, the Outliner header `OUTLINER_HT_header` (and `SpaceOutliner.display_mode` values
`VIEW_LAYER`/`SCENES`), the Outliner menus `OUTLINER_MT_object`, `OUTLINER_MT_collection`,
`OUTLINER_MT_context_menu`, `OUTLINER_MT_id_data`, and `invoke_props_dialog(title=,
confirm_text=)` still exist. The id types in `_ID_TYPE_ATTR` (`__init__.py`) must match
`ID.id_type` (e.g. `GREASEPENCIL_V3`); a new data-block kind upstream is not numbered until it is
added there and to `CATEGORIES`. If
upstream changes the `.001` format (`id_name_final_build`), update `BLENDER_SUFFIX` in `rules.py`.

## Remove
In one commit: delete `scripts/startup/hr_naming/`, remove the rows in `hr_features/registry.py`,
`GLOSSARY.md` (two rows: Duplicate Names and Scene Prefix; also drop the "Number Duplicates"
example in the Switch row) and `UPSTREAM.md`, and delete this file. No other feature uses it and
it has no upstream edits, so nothing else changes. Delete the whole package folder, also an
untracked `__pycache__` left in it (an `hr_*` folder without a registry row fails the check).

The row in `docs/features/_removed.md` must carry what only this doc names, or the check fails
once the doc is gone: the commits from before trailers (`3fa46eed`, `9a2dfabc`, `d4a258b9`) and the
deleted file `source/blender/editors/include/HR_scene_tag.hh`, e.g.
``| `hr_naming` | Duplicate Names | <date> | <why> | <last hash>; before trailers: `3fa46eed`,
`9a2dfabc`, `d4a258b9`; deleted file `source/blender/editors/include/HR_scene_tag.hh` |``.
Then regenerate the hr_features doc's checklist (`python3 scripts/fork/feature.py checklist
hr_features`), which names `scripts/startup/hr_naming/__init__.py` for the `gate()` call. The
example ids `hr_naming,hr_node_preview` in `hr_features/registry.py` and `hr_features.md` may stay
(they are text) or be changed to another id. Optionally delete `hr_naming.json` from both
config folders. Names already given (`Name_01`, `Bad_Cube_01`) stay in saved files as plain names; to take the
prefixes off first, switch Scene Prefix off in each scene before removing. `hr_scene_prefix` and
`hr_prefix` remain as custom properties (harmless; delete in Custom Properties if wanted).

Checklist (`python3 scripts/fork/feature.py files hr_naming` lists the same):
- [ ] Delete own files: `scripts/startup/hr_naming/`, `docs/features/hr_naming.md`.
- [ ] Remove its rows in `scripts/startup/hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`
  › Local changes.
- [ ] Add a row to `docs/features/_removed.md` (`hr_naming` in backticks, date, why; list the
  commits without trailer `0881f1ab`, `3fa46eed`, `8b8f3487`, `9a2dfabc`, `d4a258b9`), commit, then
  run `python3 scripts/fork/check_features.py`.
