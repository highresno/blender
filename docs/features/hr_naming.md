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
another scene retags it; typing a name without the tag gets it back.

Scene names shown grey (phase 3, 2026-12-10): the stored name stays `Camera@Scene_02` (plain
Blender shows that), but this build draws it as "Camera" plus the scene name small and grey,
always (also in its own scene), wherever a name is drawn: Outliner (all modes), name fields in
Properties and the N-panel, UI lists, menus and search lists. The viewport text (top left) shows
the name without the scene. Editing a name shows only "Camera"; the tag is added back after.
Only a tag that matches an existing scene counts, so other text with "@" is drawn as it is.

Scene names are a switch per file: Properties › Scene › Scene Names (saved in the file as the
custom property `hr_scene_names` on every scene: 1 on, 0 off). New files have it on. Opening a
file that has not decided yet: a file that already has tags turns it on silently; otherwise
Preferences › Editing › Duplicate Names › Older Files decides: Ask (default: popup "Use Scene
Names" / "Keep Names"; closing the popup asks again next time), Always, Never. Turning it off
removes the tags (names that then clash get `_01`, `_02`); numbering stays on in every file.

Export: while an exporter's file browser is open (any `EXPORT_*` or `WM_OT_*_export` operator),
the active scene's data-blocks lose their tag, and get it back when it closes.

## Why
Magnus hates `.001` names and wants sortable, evenly padded numbers, and full scene copies
without numbers everywhere. Plan: https://claude.ai/artifact/M3PqBcTk6mYVVosE71DZgs

## Files
- Python: `scripts/startup/hr_naming/` (`__init__.py` handlers, timer, operators, popup,
  Properties and Preferences panels, export watch; `rules.py` naming rules without bpy).
- New C++ header: `source/blender/editors/include/HR_scene_tag.hh` (find, strip and draw a scene
  tag). Not in upstream; no CMake change (header only).
- Upstream edits (all marked `fork: hr_naming`):
  - `source/blender/editors/space_outliner/outliner_draw.cc`: name drawing in
    `outliner_draw_tree_element()` ("Name." section), and the include.
  - `source/blender/editors/interface/interface_widgets.cc`: `text_clip_middle()` (clip the name,
    keep the tag), `widget_draw_text()` (draw the tag after the name), `draw_menu_item()` (menus and
    search lists), and the include.
  - `source/blender/editors/interface/interface_handlers.cc`: `textedit_begin()` edits the name
    without its tag; and the include.
  - `source/blender/editors/space_view3d/view3d_draw.cc`: `draw_selected_name()` shows names
    without the tag; and the include.
  Blender's own unique-name code (`main_namemap.cc`) is unchanged and still makes `.001`, which is
  renamed right after.
- Settings and data: Preferences › Editing › Duplicate Names (Number Duplicates, Delimiter, Digits,
  Data Follows Object, Older Files, which kinds of data), stored in `<config>/hr_naming.json` in
  each channel's user folder (`%LOCALAPPDATA%\BlenderBrew\data\experimental\config`, Stable:
  `...\data\stable\config`). In .blend files: the names and the scene custom property
  `hr_scene_names`.

## Commits
`git log --grep "Feature: hr_naming"`; before trailers: `3fa46eed` (phase 1, numbering),
`9a2dfabc` (removal notes), `d4a258b9` (phase 2, scene tags); phase 3 (grey scene names, per-file
switch, export) has the trailer.

## Debug
- Runs: Shift+D on an object gives `Name_01`/`Name_02`; Brew Features shows "On".
- Not tested on screen yet: undo/redo, Shift+D drag, all C++ drawing (only syntax-checked).
- Grey scene name missing: the tag must equal a scene's name exactly (as `rules.scene_tag()`
  makes it). A name clipped so short that the tag is cut is drawn as plain text.
- Switch off (Brew Features): no renaming at all. Still active: the C++ drawing (an existing
  `@Scene` is still drawn grey; names are edited without it). Names already given stay.
- Export: only exporters opened through a file browser are covered; an export run without one
  (Python script, collection exporters) keeps the tags. If Blender crashes with an exporter open,
  the unsaved file has lost its tags in memory only.
- The popup comes from the timer after the file opens (`S.ask`); closing it without choosing
  asks again next time the file opens.

## On sync
Check that `Window.modal_operators`, `ID.session_uid`, `Scene.objects`,
`Collection.children_recursive`, the `undo_post`/`redo_post`/`depsgraph_update_post`/`load_post`
handlers, `WindowManager.invoke_props_dialog(confirm_text=...)` and the Outliner menus
`OUTLINER_MT_object`, `OUTLINER_MT_collection`, `OUTLINER_MT_context_menu`,
`OUTLINER_MT_id_data` still exist. If upstream changes the `.001` format (`id_name_final_build`),
update `BLENDER_SUFFIX` in `rules.py`. For the C++ blocks: if upstream reworks
`widget_draw_text()`, `text_clip_middle()`, `draw_menu_item()`, `textedit_begin()`,
`draw_selected_name()` or the Outliner name drawing, move each block to where the name is now
clipped, drawn or put in the edit field (`git grep -n "fork: hr_naming"`).

## Remove
First turn Properties › Scene › Scene Names off in files that should lose their tags (clashes get
`_01`, `_02`). Then, in one commit, delete `scripts/startup/hr_naming/` and
`source/blender/editors/include/HR_scene_tag.hh`, restore every `fork: hr_naming` block (and the
`HR_scene_tag.hh` includes) in the four upstream files listed under Files to upstream's version,
remove the rows in `hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`, and delete this
file. Optionally delete `hr_naming.json` from both config folders. Names already given
(`Name_01`, `Name@Scene`) and the `hr_scene_names` scene property stay in saved files; normal
Blender reads them as plain names and an unused custom property.
