# Removed features

Features that were in Brew and were taken out. Old commits keep their `Feature: <id>` trailer, so
`scripts/fork/check_features.py` accepts the ids listed here. To remove a feature, follow its
doc's Remove section (or `python3 scripts/fork/feature.py files <id>`), then add a row here in
the same commit. The row must have:
- the id in backticks (`hr_<name>`), or old `Feature: <id>` trailers fail the check;
- every own file outside `scripts/startup/hr_*` that was deleted (C/C++ files), by full path: the
  check accepts a deleted file only if a doc or this log names it;
- the 8-character hashes of its commits without a trailer (its doc › Commits listed them).
The feature doc's Remove checklist (`feature.py checklist <id>`) names all three.

| Id | Name | Removed | Why | Last commit with it |
| --- | --- | --- | --- | --- |
| `hr_contextual_search` | Contextual Search | 2026-12-12 | Magnus took it out of Brew; F3 search moves to Ctrl+Space instead (`hr_keymap_tweaks`). Deleted `source/blender/editors/interface/templates/interface_template_search_menu_hr.hh`; `interface_template_search_menu.cc` is back to upstream. `<config>/hr_contextual_search.json` is left on disk (unused). | 403b485d |
| `hr_context_bar` | Context Bar | 2026-12-17 | Magnus didn't like it. Deleted its Python package and own C++ (`source/blender/editors/screen/hr_context_bar.cc`, `source/blender/editors/include/ED_hr_context_bar.hh`, `source/blender/editors/interface/templates/interface_template_search_menu_hr_cb.hh`); every upstream file it touched is back to upstream (DNA region type, RNA, area.cc, screen_edit.cc, spacetypes.cc, CMake, F3 search). `<config>/hr_context_bar.json` and `<config>/hr_context_bar/` are left on disk (unused). | 595c3c3a |
