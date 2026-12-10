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
copied. The renaming is its own undo step, and undo/redo step over the in-between `.001` state.

Scene prefix (2026-12-10): after Scene › New › Full Copy, everything the copy made that would be
`Name.001` (objects, collections, object data, lights, cameras, world, line styles ...) gets the
new scene's name in front: `Cube_01` becomes `Bad_02_Cube_01`, keeping the original's number. The
scene gets the next free name in its group (`Bad` -> `Bad_02`), then a dialog asks for its name;
OK renames the scene and the prefix (only names still starting with the old prefix). The original
scene is not touched. A copy of a copy adds a prefix (`Gang_Bad_Cube_01`). Renaming the scene
later does not change the prefix. New, Copy Settings and Linked Copy get no prefix. Setting:
"Scene Prefix on Full Copy".

History: scene tags (`Name@Scene`, phase 2, `d4a258b9`) and their grey display in C++ (phase 3,
`8b8f3487`, `0881f1ab`, with `source/blender/editors/include/HR_scene_tag.hh`) were removed on 2026-12-10 at Magnus's request: too complex and it broke
things. Files saved with `@Scene` names keep them as plain names.

## Why
Magnus hates `.001` names and wants sortable, evenly padded numbers.
Plan: https://claude.ai/artifact/M3PqBcTk6mYVVosE71DZgs

## Files
- Python: `scripts/startup/hr_naming/` (`__init__.py` handlers, timer, Renumber operator,
  settings drawn in the Brew Features row; `scene_copy.py` full-copy prefix and its name dialog; `rules.py` naming rules without bpy).
- Upstream edits: none. Blender's own unique-name code (`main_namemap.cc`) is unchanged and still
  makes `.001`, which is renamed right after.
- Settings and data: Brew Features › Duplicate Names row (Number Duplicates, Delimiter, Digits,
  Data Follows Object, which kinds of data), stored in `<config>/hr_naming.json` in each channel's
  user folder (`%LOCALAPPDATA%\BlenderBrew\data\experimental\config`, Stable:
  `...\data\stable\config`). Nothing is written to .blend files except the names.

## Commits
`git log --grep "Feature: hr_naming"`; before trailers: `3fa46eed` (numbering), `9a2dfabc`
(removal notes), `d4a258b9`, `8b8f3487`, `0881f1ab` (scene tags, removed since; the C++
files they touched are back to upstream).

## Debug
- Runs: Shift+D on an object gives `Name_01`/`Name_02`; Brew Features shows "On".
- Not tested on screen yet: undo/redo, Shift+D drag, the Full Copy name dialog (opened from the
  timer with a window override; if it does not show, the suggested name `Bad_02` stays).
- Full copy is recognised as: exactly one new scene with a `.001` name whose objects are new.
  Undo after the dialog undoes the rename first, then the prefix and copy.
- Switch off: no renaming at all, and nothing stays active (no C++). Names already given stay.

## On sync
Check that `Window.modal_operators`, `ID.session_uid`, the `undo_post`/`redo_post`/
`depsgraph_update_post`/`load_post` handlers and the Outliner menus `OUTLINER_MT_object`,
`OUTLINER_MT_collection`, `OUTLINER_MT_context_menu`, `OUTLINER_MT_id_data` still exist. If
upstream changes the `.001` format (`id_name_final_build`), update `BLENDER_SUFFIX` in `rules.py`.

## Remove
In one commit: delete `scripts/startup/hr_naming/`, remove the rows in `hr_features/registry.py`,
`GLOSSARY.md` and `UPSTREAM.md`, and delete this file. Optionally delete `hr_naming.json` from both
config folders. Names already given (`Name_01`) stay in saved files as plain names.
