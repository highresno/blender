# Keymap Tweaks (`hr_keymap_tweaks`)

- Since: 2026-12-12
- Switch: Preferences › Add-ons › Brew Features › Keymap Tweaks
- Package: `scripts/startup/hr_keymap_tweaks/`
- Depends on: nothing

## What
- **Ctrl+Space** opens the menu search (`wm.search_menu`, Blender's F3) in every editor, also in
  the Text Editor and Python Console. **F3 still works** too.
- **Alt+Space** toggles Maximize Area (`screen.screen_full_area`), which Blender has on
  Ctrl+Space. Ctrl+Alt+Space (fullscreen area without panels) is unchanged.
- Blender's 3D gizmo toggle on Ctrl+Space exists only in the legacy keymap ("Blender 2.7x"
  setting), not in the default one, so it is not moved.

## Why
Magnus (2026-12-12): "F3 flyttes til Ctrl+Space, det som er på Ctrl+Space nå flyttes til Alt+Space",
when Contextual Search (Alt+Space) was taken out of Brew. F3 is kept so nothing is lost.

## Files
- Python: `scripts/startup/hr_keymap_tweaks/__init__.py` (`KEYS`: add-on key map items in the
  "Screen", "Text" and "Console" key maps).
- Upstream edits (`fork: hr_keymap_tweaks`):
  `source/blender/windowmanager/intern/wm_operators.cc`, `wm_search_menu_invoke()`: the search
  normally passes a Space press through in the Text Editor, Python Console and 3D text edit mode
  (so Space types a space). The marked condition limits that to a Space without Ctrl, Alt or
  Cmd/Win, so Ctrl+Space opens the search there.
- Settings and data: nothing stored. The keys show in Preferences › Keymap under Screen, Text and
  Console, where Magnus can change them like any add-on key.
- Touches other features: none.

## Commits
`git log --grep "Feature: hr_keymap_tweaks"`.

## Debug
- Runs when Keymap Tweaks is on in Brew Features; Ctrl+Space opens the search.
- How it wins over Blender's Ctrl+Space: add-on key map items are put first in the same key map
  (`wm_keymap_addon_add`), so ours hide "Toggle Maximize Area" on Ctrl+Space in "Screen". An
  editor key map that binds Ctrl+Space itself comes before "Screen" and would win (none in the
  default keymap; the legacy keymap's 3D View gizmo toggle would).
- Text Editor / Console: own rows so Alt+Space does not type a space (`text.insert` and
  `console.insert` take Alt). Ctrl+Space doing nothing there means the build is older than the
  Python (the C++ line is missing); update and restart.
- Weak spots: in 3D text edit mode and sequencer text editing Alt+Space may type a space instead
  of maximizing (their insert operators come first). A user keymap change saved in the official
  Blender's settings for Ctrl+Space or Alt+Space can override these.
- Switch off: the key map items are removed, so Ctrl+Space maximizes again. The C++ line stays;
  on its own it only lets a search bound to a modified Space work in the Text Editor and Console.

## On sync
- `wm_operators.cc`: if upstream changes the space-bar exception in `wm_search_menu_invoke()`,
  redo the marked condition. Check that "Screen", "Text" and "Console" are still the key map names
  and that `screen.screen_full_area` / `wm.search_menu` still sit on Ctrl+Space / F3 in
  `scripts/presets/keyconfig/keymap_data/blender_default.py`.

## Remove
1. Delete `scripts/startup/hr_keymap_tweaks/` and `docs/features/hr_keymap_tweaks.md`.
2. In `source/blender/windowmanager/intern/wm_operators.cc` put back
   `if (event->type == EVT_SPACEKEY) {` (remove the marked condition line and the `{` line).
3. Remove its rows in `scripts/startup/hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`.
4. Nothing is stored; Blender's own Ctrl+Space comes back by itself.

Checklist (`python3 scripts/fork/feature.py files hr_keymap_tweaks` lists the same):
- [ ] Delete own files: `scripts/startup/hr_keymap_tweaks/`, `docs/features/hr_keymap_tweaks.md`.
- [ ] Undo every `fork: hr_keymap_tweaks` edit in:
  `source/blender/windowmanager/intern/wm_operators.cc`.
- [ ] Remove its rows in `scripts/startup/hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`
  › Local changes.
- [ ] Add a row to `docs/features/_removed.md` (`hr_keymap_tweaks` in backticks, date, why), commit,
  then run `python3 scripts/fork/check_features.py`.
