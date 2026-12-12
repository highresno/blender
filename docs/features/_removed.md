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
