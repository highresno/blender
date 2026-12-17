# Context Bar (`hr_context_bar`)

- Since: 2026-12-12
- Switch: Preferences › Add-ons › Brew Features › Context Bar
- Package: `scripts/startup/hr_context_bar/`
- Depends on: nothing

## What
- A **floating bar** inside the editor under the mouse (3D Viewport, Outliner, node editors,
  Image Editor, Sequencer, Dope Sheet, Graph Editor, NLA, Movie Clip, Text Editor, Python Console,
  Spreadsheet). It shows only in the editor the mouse is in. Drag the grip at its left end to move
  it; each editor type remembers where it was.
- **Up to 8 buttons that follow the context**: editor + mode + type of the active thing + one or
  more selected (`EDITOR|MODE|TYPE|COUNT`, e.g. `VIEW_3D|EDIT_MESH|MESH|n`, a Math node in the
  Shader Editor, two objects selected in the Outliner).
- **Start buttons everywhere**: every context starts with a ready set (text + fitting icon), so the
  bar is never empty. A context without its own set uses the next broader one (type → mode →
  editor). Brew updates may improve start buttons; a button Magnus changed is never touched.
- **Buttons can be**: an operator, a menu, a **real field** (Blender's own button for a property
  of the selected thing: Focal Length, Clamp, Light Power…) or **his own script**.
- **Right-click a button** (below Blender's own entries): Choose Function… (Blender's F3 search;
  the item picked goes on the button instead of running), Rename…, Set Icon…, Hide Text / Show
  Text, Script › New Script… / Edit Script / any saved script, Add Button, Remove Button, Reset to
  Start Button. Changes apply to the exact context only.
- **"…"** at the right end opens Blender's own right-click menu for what is selected.
- **View menu › Context Bar** (Outliner: right-click › View) switches it off/on per editor type.
- **Icon picker** (Set Icon…): Suggested (matching the button text), Favorites (Ctrl+click an
  icon), Recent, Blender's icons by group, Tabler Icons (MIT, 5561 outline + 1373 filled, by
  category), My Icons (SVG files in the icon folder). Search over names and tags. A click puts
  the icon on the button at once and the picker stays open. Color: None (Blender white) or one
  of the 8 color tag colors. Paste SVG uses the SVG on the clipboard, cropped to what is drawn
  (bounding box) plus Padding; it is white (can be tinted) unless Keep Colors is on.
- Brew Features row: Icon Colors (off = all icons Blender white), the editors it shows in, Open
  Settings Folder.

## Why
Magnus (2026-12-12): a Photoshop-like contextual bar, but with buttons he makes himself; it must
change all the time with context, start with useful buttons everywhere ("ikke tomme ubrukelige
knapper"), float in the editor he works in and remember where. Users must be able to put their
own scripts on buttons. Later: a Figma/Illustrator-like bar with real fields and "…"; icons from
Blender, Tabler and his own SVGs (paste, auto bounding box), optional icon colors. Decisions:
grill thread 2026-12-12 (Q1–Q13, I1–I5).

## Files
- Python (`scripts/startup/hr_context_bar/`):
  - `__init__.py`: register, `gate()`, load_post handler that recreates the WindowManager group.
  - `context.py`: context key, fallback chain, main region of an area.
  - `start_sets.py`: `START_SETS`, the start buttons per key (updates edit only this).
  - `store.py`: `<config>/hr_context_bar.json`, slots per key, positions, on/off, recent and
    favorite icons; mirrors positions/on-off into `WindowManager["hr_context_bar"]`.
  - `actions.py`: drawing a button, running it, owners of property buttons (`OWNERS`), turning a
    picked F3 item into a button (`spec_from_pick`).
  - `icons.py`: icon references, suggestions/search, drawing non-Blender or tinted icons through
    the C++ icon writer + `bpy.utils.previews`.
  - `scripts.py`: own scripts in <config>/hr_context_bar/scripts.
  - `check_start_sets.py`: standalone check of the start buttons (not loaded by Blender).
  - `ops.py`: operators (`hr_context_bar.*`). `ui.py`: Header per editor, right-click entries,
    View menu checkbox, icon picker panel, settings drawing.
  - `data/tabler.json` (Tabler Icons, inner SVG markup + category + tags),
    `data/LICENSE-tabler.txt` (MIT notice), `data/blender_icons.json` (Blender icon groups and
    tags, from the icon browser's `icons-for-ai.json`).
- Own C++:
  - `source/blender/editors/screen/hr_context_bar.cc`: the region type (registered for every
    editor), placement from the stored position, drawing (rounded backdrop), showing it only in
    the area under the mouse, and `ED_hr_context_bar_icon_write()` (SVG or built-in icon → PNG
    with nanosvg; bounding-box fit, padding, recolor).
  - `source/blender/editors/include/ED_hr_context_bar.hh`: its declarations.
  - `source/blender/editors/interface/templates/interface_template_search_menu_hr_cb.hh`: F3 pick
    mode (`hr_cb_pick_begin`, `hr_cb_pick_exec`), included inside the menu search file.
- Upstream edits (`fork: hr_context_bar`):
  - `source/blender/makesdna/DNA_screen_types.h`: `RGN_TYPE_HR_CONTEXT_BAR = 17` and
    `RGN_TYPE_NUM` from it.
  - `source/blender/makesrna/intern/rna_screen.cc`: enum item `HR_CONTEXT_BAR` (so Python Headers
    can use `bl_region_type = 'HR_CONTEXT_BAR'`).
  - `source/blender/makesrna/intern/rna_wm_api.cc`: include + `WindowManager.hr_context_bar_icon_write()`.
  - `source/blender/editors/screen/area.cc`: `ED_region_is_overlap()` treats the bar like the HUD.
  - `source/blender/editors/screen/screen_edit.cc`: include + one call in
    `ED_screen_set_active_region()` (show the bar in the area under the mouse, hide it elsewhere).
  - `source/blender/editors/screen/CMakeLists.txt`: `hr_context_bar.cc` and `bf::extern::nanosvg`.
  - `source/blender/editors/space_api/spacetypes.cc`: declaration + call of
    `ED_hr_context_bar_register_region_types()` after all editors are registered.
  - `source/blender/editors/interface/templates/interface_template_search_menu.cc`: two includes,
    member `hr_cb_slot` in `MenuSearch_Data`, the include of the `_hr_cb.hh` file, the pick check
    at the top of `menu_search_exec_fn()` (`arg1` is now named) and `hr_cb_pick_begin()` in
    `button_func_menu_search()`.
- Settings and data: `<config>/hr_context_bar.json` (changed buttons per context key and slot,
  `pos` and `off` per editor, `tint`, `recent_icons`, `fav_icons`); the folder
  <config>/hr_context_bar with subfolders scripts (*.py), icons (own and pasted SVGs) and
  icon_cache (generated PNGs, safe to delete). While on: `WindowManager["hr_context_bar"]` (`pos_<space id>`, `off_<space id>`), also
  written into saved .blend files (harmless ID properties). `WindowManager.hr_context_bar_ui`
  (picker state) is not saved.
- Touches other features: none.

## Commits
`git log --grep "Feature: hr_context_bar"`.

## Debug
- Runs when the bar shows in the editor under the mouse. Errors in drawing show "Context Bar
  error" on the bar and in Brew Features › Copy Report.
- No bar at all: `WindowManager["hr_context_bar"]` missing (feature off, or the load_post handler
  failed), the editor is switched off in its View menu, or the build is older than the Python
  (Header registration fails: "enum HR_CONTEXT_BAR not found").
- The C++ region is like the redo panel (`interface_region_hud.cc`): RGN_ALIGN_FLOAT + overlap,
  inserted before the main region so it gets events first. Position: `cb_apply_position()` turns
  the stored top-left (pixels at UI scale 1 from the main region's top left) into
  `runtime->offset_x/y` at layout time. Weak spot (not seen on screen yet): if moving lags or
  jumps, look there and at `HR_CONTEXT_BAR_OT_move`.
- `ED_hr_context_bar_follow_mouse()` gets `C == nullptr` from `ED_screens_init()` while a file
  loads (startup with the mouse over an editor). It must return early there; reading the context
  crashed Brew on every start (fixed 2026-12-17).
- Buttons run in the editor's main region (`temp_override(region=WINDOW)`), so editor operators
  poll as from the editor. A grey button = its operator's poll fails here.
- F3 pick: Python sets `WindowManager["hr_context_bar_pick"]` = slot and opens `wm.search_menu`;
  C++ reads and removes it when the search is built; on choose it writes a tab-separated line to
  `WindowManager["hr_context_bar_picked"]` and calls `HR_CONTEXT_BAR_OT_store`. If a normal F3
  ever fills a button instead of running, the pick flag was left behind (the pick operator
  removes it after opening).
- Property owners: picked properties are tied to "the active object / its data / the active node
  / the space…" (`actions._prop_owner`), so they follow the selection. Unknown owners are refused.
- Icons: a "?" icon means the PNG could not be made (bad SVG, or the C++ function is missing).
  Delete the folder <config>/hr_context_bar/icon_cache to redraw all icons.
- Limits: no hover preview in the icon picker (Python can't see hover): a click applies at once
  and the bar shows it. Scripts are chosen in the right-click Script menu, not in F3.
- Switch off: all Python is unregistered and `WindowManager["hr_context_bar"]` is removed, so the
  C++ hides every bar and adds none. What stays: the region type (no Header, never shown), the
  enum value 17 (official Blender drops such regions when it reads a file), the icon-writer RNA
  function and the F3 pick check (does nothing without the flag).

## On sync
- `DNA_screen_types.h`: if upstream adds a region type with value 17, move ours to the next free
  number (files saved by Brew then lose their saved bar regions, which is harmless).
- `interface_template_search_menu.cc`: check `MenuSearch_Data`, `MenuSearch_Item` (variant with
  OperatorData/PropertyData), `menu_search_exec_fn()` and `button_func_menu_search()` still look
  the same; the `_hr_cb.hh` file reads those structs.
- `interface_region_hud.cc` is the model for the region; compare `hud_region_*` and
  `ED_area_type_hud_ensure()` against `hr_context_bar.cc` (init, layout, draw, float placement).
- `ED_screen_set_active_region()` in `screen_edit.cc`: the call must stay after the active region
  is decided.
- Start sets: `python scripts/startup/hr_context_bar/check_start_sets.py` with the bpy module of
  the new version (`pip install bpy==<version>` in a venv; works in the cloud) must print `bad 0`.

## Remove
1. Delete `scripts/startup/hr_context_bar/`, `docs/features/hr_context_bar.md`,
   `source/blender/editors/screen/hr_context_bar.cc`,
   `source/blender/editors/include/ED_hr_context_bar.hh` and
   `source/blender/editors/interface/templates/interface_template_search_menu_hr_cb.hh`.
2. Undo every `fork: hr_context_bar` edit (back to upstream's text): DNA enum value and
   `RGN_TYPE_NUM`, RNA enum item, RNA function, `ED_region_is_overlap()`, the screen_edit.cc call,
   CMake lines, spacetypes.cc lines, and the menu search hooks (`arg1` back to `/*arg1*/`).
3. Remove its rows in `scripts/startup/hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`.
4. Left behind: <config>/hr_context_bar.json and the folder <config>/hr_context_bar (his scripts and
   icons: tell Magnus before deleting), and `hr_context_bar` ID properties on the window manager
   of saved files (harmless).

Checklist (`python3 scripts/fork/feature.py files hr_context_bar` lists the same):
- [ ] Delete own files: `scripts/startup/hr_context_bar/`, `docs/features/hr_context_bar.md`,
  `source/blender/editors/include/ED_hr_context_bar.hh`,
  `source/blender/editors/interface/templates/interface_template_search_menu_hr_cb.hh`,
  `source/blender/editors/screen/hr_context_bar.cc`.
- [ ] Undo every `fork: hr_context_bar` edit in:
  `source/blender/editors/interface/templates/interface_template_search_menu.cc`,
  `source/blender/editors/screen/CMakeLists.txt`, `source/blender/editors/screen/area.cc`,
  `source/blender/editors/screen/screen_edit.cc`, `source/blender/editors/space_api/spacetypes.cc`,
  `source/blender/makesdna/DNA_screen_types.h`, `source/blender/makesrna/intern/rna_screen.cc`,
  `source/blender/makesrna/intern/rna_wm_api.cc`.
- [ ] Remove its rows in `scripts/startup/hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`
  › Local changes.
- [ ] Add a row to `docs/features/_removed.md` (`hr_context_bar` in backticks, date, why), commit,
  then run `python3 scripts/fork/check_features.py`.
