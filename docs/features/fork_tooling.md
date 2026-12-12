# Fork Tooling (`fork_tooling`)

- Since: 2026-12-04
- Switch: none (files only, nothing runs in Blender).
- Package: none
- Depends on: nothing

## What
The files that make this copy of Blender work for Magnus and the AI: how this copy works, the
rules for AI work, the feature docs and the checks that keep every feature findable and
removable.

## Why
One place for how this copy works; the copy is hosted on GitHub without Blender's LFS objects,
and Magnus does not run Blender's test suite. Every feature must stay easy to find, debug,
switch off and remove (Magnus 2026-12-04, 2026-12-09, 2026-12-12).

## Files
All new, upstream has none of them:
- Rules and docs: `FORK.md` (how this copy works, updates, merging), `AGENTS.md` (rules for AI
  work: New feature, Remove a feature), `CLAUDE.md` (imports both), `UPSTREAM.md` (upstream
  syncs and the Local changes table), `GLOSSARY.md`, `docs/features/` (one doc per feature,
  `_template.md`, `_removed.md` the log of removed features), `docs/decisions/` (ADRs).
- Checks and tools: `scripts/fork/check_features.py` (the check, also the Stop hook),
  `scripts/fork/feature.py` (`new` starts a feature, `files` and `checklist` list everything a
  feature touches), `.claude/settings.json` (Stop hook; added with `git add -f` because Blender's
  `.gitignore` ignores dotfiles).
- `.lfsconfig`: LFS files come from projects.blender.org; `tests/files` is not downloaded.
- Upstream edits: none.

## Commits
`git log --grep "Feature: fork_tooling"`. Before trailers: `90dd96f7` (start of this copy:
`.lfsconfig`, `CLAUDE.md`, `FORK.md`, `UPSTREAM.md`).

## Debug
`python3 scripts/fork/check_features.py` lists what is missing: registry rows, doc sections and
names, markers, files no doc names, commits without a feature, Remove steps that miss a file.
It needs the full history (`git fetch --unshallow`) for the file and commit checks.

## On sync
Nothing, unless upstream adds its own `.lfsconfig`, `AGENTS.md`, `CLAUDE.md`, `GLOSSARY.md` or
`docs/`: then keep upstream's and add our lines to it. Sync commits must keep "from the official
release" in their subject, or the check counts their files as ours.

## Remove
Not meant to be removed: the other features' docs and switches rely on it.
