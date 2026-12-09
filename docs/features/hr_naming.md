# Duplicate Names (`hr_naming`)

- Since: 2026-12-04
- Switch: Preferences › Add-ons › Brew Features › Duplicate Names. Its own settings (including
  "Number Duplicates") are in Preferences › Editing › Duplicate Names.
- Package: `scripts/startup/hr_naming/`
- Depends on: nothing

## What
Copies are numbered `Name_01`, `Name_02` (the original too) instead of `Name`, `Name.001`. Auto
digits grow for the whole group (01 under 10, 001 from 10, 0001 from 100) or are fixed
(01/001/0001); the delimiter is a setting. Object data used by one object gets the object's name.
"Renumber" in the Outliner context menus closes gaps. Linked, override and asset data-blocks and
names typed by hand are never touched; old files are left as they are until something in them is
copied, moved or renamed. The renaming is its own undo step, and undo/redo step over the
in-between `.001` state.

Scene tags (phase 2): objects, collections, object data, materials and worlds that are in exactly
one scene are named `Name_01@Scene` (data in several scenes gets no tag). Numbers are counted per
scene, so a full scene copy needs none. Renaming a scene renames its tags; moving an object to
another scene retags it; typing a name without the tag gets it back. New files get tags at once;
old files with "Tag All Names in File". The Outliner hides the tag in the scene it belongs to and
draws it grey elsewhere. Other places (Properties, viewport text, exporters) show the full name.

## Why
Magnus hates `.001` names and wants sortable, evenly padded numbers, and full scene copies
without numbers everywhere. Plan: https://claude.ai/artifact/M3PqBcTk6mYVVosE71DZgs

## Files
- Python: `scripts/startup/hr_naming/` (`__init__.py` handlers, timer, operators, preferences
  panel; `rules.py` naming rules without bpy).
- Upstream edits: `source/blender/editors/space_outliner/outliner_draw.cc`, one fork block in
  `outliner_draw_tree_element()` ("Name." section) that splits the name at the last `@`. Blender's
  own unique-name code (`main_namemap.cc`) is unchanged and still makes `.001`, which is renamed
  right after.
- Settings and data: Preferences › Editing › Duplicate Names (Number Duplicates, Delimiter, Digits,
  Data Follows Object, Scene Tags, which kinds of data), stored in `<config>/hr_naming.json` in each
  channel's user folder (`%LOCALAPPDATA%\BlenderBrew\data\experimental\config`, Stable:
  `...\data\stable\config`). Nothing is written to .blend files except the names.

## Commits
`git log --grep "Feature: hr_naming"`; before trailers: `3fa46eed` (phase 1, numbering),
`9a2dfabc` (removal notes), `d4a258b9` (phase 2, scene tags).

## Debug
- Runs: Shift+D on an object gives `Name_01`/`Name_02`; Brew Features shows "On".
- Not tested on screen yet: undo/redo, Shift+D drag, the Outliner drawing.
- Switch off: no renaming at all. Still active: the Outliner draws an existing `@Scene` tag grey
  (C++). Names already given stay.
- Not done: removing tags on export (exporters are modal file pickers; needs its own solution).

## On sync
Check that `Window.modal_operators`, `ID.session_uid`, `Scene.objects`,
`Collection.children_recursive`, the `undo_post`/`redo_post`/`depsgraph_update_post`/`load_post`
handlers and the Outliner menus `OUTLINER_MT_object`, `OUTLINER_MT_collection`,
`OUTLINER_MT_context_menu`, `OUTLINER_MT_id_data` still exist. If upstream changes the `.001`
format (`id_name_final_build`), update `BLENDER_SUFFIX` in `rules.py`. If upstream reworks the
name drawing in `outliner_draw.cc`, move the fork block to where `te->name` is drawn and measured.

## Remove
First run "Remove Scene Tags from File" (Preferences › Editing › Duplicate Names) in files that
should lose their tags (a clash becomes Blender's `.001`). Then, in one commit, delete
`scripts/startup/hr_naming/`, restore the fork block in `outliner_draw.cc` to upstream's version
of the file (the block is the only fork change in it), remove the row in
`hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`, and delete this file. Optionally
delete `hr_naming.json` from both config folders. Names already given (`Name_01`, `Name@Scene`)
stay in saved files as plain names normal Blender reads.
