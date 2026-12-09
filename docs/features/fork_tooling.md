# Fork Tooling (`fork_tooling`)

- Since: 2026-12-04
- Switch: none (files only, nothing runs in Blender).
- Package: none
- Depends on: nothing

## What
The files that make this copy of Blender work for Magnus and the AI: `FORK.md` (how this copy
works), `AGENTS.md` (rules for AI work), `CLAUDE.md` (points to both), `UPSTREAM.md` (upstream
syncs), `GLOSSARY.md`, `docs/features/`, `docs/decisions/`, `.claude/settings.json` (Stop hook; added with `git add -f`
because Blender's `.gitignore` ignores dotfiles),
and `.lfsconfig` (LFS files come from projects.blender.org; `tests/files` is not downloaded).

## Why
One place for how this copy works; the copy is hosted on GitHub without Blender's LFS objects,
and Magnus does not run Blender's test suite.

## Files
All new, upstream has none of them: the files above.

## Commits
`git log --grep "Feature: fork_tooling"`.

## Debug
`python3 scripts/fork/check_features.py` lists what is missing in the feature docs.

## On sync
Nothing, unless upstream adds its own `.lfsconfig`, `AGENTS.md`, `CLAUDE.md`, `GLOSSARY.md` or
`docs/`: then keep upstream's and add our lines to it.

## Remove
Not meant to be removed.
