# Magnus's Blender

This is a personal version of Blender, used by one person (Magnus). It follows the official
Blender at its own pace, by release tag; see `UPSTREAM.md`.

## Rules for AI agents here

Blender's own documentation (`README.md`, `doc/`, the developer handbook) describes how the code
is organised. Its process rules (Gitea pull requests, reviews, CLA, buildbot) are for the Blender
project, not for this repository. Here:

- Magnus is the operator and decides. Iterate fast; small direct commits are fine. Talk to him in
  Norwegian, briefly; all UI text is English.
- AI work always goes to `experimental`. Never push to `main` unless Magnus asks; see "Merging to
  Stable" below.
- Commit messages are Magnus's release notes: the update popover shows each commit's first line.
  Write it as one short plain-English sentence about what he will notice in Blender ("Ctrl + right
  drag changes brush strength"), not about code ("hr_update: refactor poll"). One noticeable
  change per commit; put technical detail in the body.
- Keep history linear: rebase (`git pull --rebase`), never merge, so no merge commits appear.
- **Never build Blender in the cloud.** Magnus's Windows PC builds it (incrementally) when he
  presses the update button. At most run one quick check of what changed (for Python:
  `python3 -m py_compile <files>`; for C++: nothing heavier than a syntax check of the one file),
  then push to `experimental`.
- Never run tests in Magnus's real installation (`%LOCALAPPDATA%\BlenderBrew`); he tests himself.
- **Python first.** Put UI, menus, operators and tools in Python (`scripts/startup/hr_*`
  packages, or small marked edits in `scripts/startup/bl_ui/`). Change C/C++ only when Python
  cannot do it. Fewer C++ changes means easier upstream syncs.
- Mark every edit to an upstream file with a `# fork: <id>` (Python) or `/* fork: <id> */` (C/C++)
  comment naming the feature.
- Every change belongs to one feature with its own doc and switch: follow `AGENTS.md` › Features
  (feature doc in `docs/features/`, row in `UPSTREAM.md` › Local changes, `Feature: <id>` commit
  trailer), in the same commit.
- Do not open issues or pull requests on `blender/blender` or projects.blender.org.
- Binary files: the repository tracks `*.png`, `*.blend` and more with Git LFS (Blender's own
  `.gitattributes`). Upstream's LFS files come from projects.blender.org (see `.lfsconfig` and the
  `lfs-fallback` remote that `make update` adds). Do not add new LFS files: put a
  `.gitattributes` with `-filter -diff -merge` next to any binary we add (see
  `scripts/startup/hr_update/icons/`).

## Updates: the round button (Stable and Experimental)

The round button at the right end of the status bar (bottom right, after the version text) opens the Updates popover. Two channels:

- **Stable** follows `main`. **Experimental** follows `experimental`, where all AI work lands.
- Experimental checks every 15 seconds (`git ls-remote`, no API quota), Stable at start and every
  6 hours. A new change shows a dot on the button and a short note next to it.
- **Update and restart** builds on this PC: fetch the branch into the update checkout, refresh the
  precompiled libraries only if they changed (`make update`), build only what changed
  (`make ninja sccache`, incremental), start the new build once in the background as a quick test,
  copy it to `app\staged`, close Blender, and the helper (`hr.ps1 swap`) swaps it in and starts
  it.
- Crash on launch: the new build must write its health marker within 45 seconds; if not, the
  helper puts the previous build back, starts it, and flags the commit. A failed build or a crash
  is reported as a GitHub issue in `highresno/blender` (with the log, through `gh`), where the AI
  reads it. A failed build leaves the running version alone.
- Each channel has its own settings folder (through `BLENDER_USER_RESOURCES`):
  `%LOCALAPPDATA%\BlenderBrew\data\stable` and `...\data\experimental`. Stable starts as a copy of
  the official Blender's settings (`%APPDATA%\Blender Foundation\Blender\<version>`, read once),
  Experimental as a copy of Stable's. Magnus also runs the official Blender 5.3: never write to its
  settings, shortcuts or file associations. Experimental never writes to Stable's settings.
- "Update history" at the bottom of the popover lists every installed update.

Code: `scripts/startup/hr_update/` (engine, popover, status bar button; Python, active only when
started by the launcher, i.e. when `BLENDER_HR_HOME` is set), `scripts/fork/hr.ps1` (launcher and
swap helper), `scripts/fork/setup.ps1` (one-time setup).

### Layout on Magnus's PC

`%LOCALAPPDATA%\BlenderBrew` (or `C:\BlenderBrew` if that path has a space): `src\` (the checkout the
button builds; never edit it), `build\` (ninja build folder and cache), `app\current\`,
`app\previous\`, `app\staged\`, `hr.ps1` (the Start menu and desktop shortcut "Blender Brew <version>"
runs it), `state.json`, `health\`, `logs\`, `data\stable\`, `data\experimental\`.

One-time setup, or to refresh the launcher (PowerShell):

```powershell
irm https://raw.githubusercontent.com/highresno/blender/experimental/scripts/fork/setup.ps1 | iex
```

Test hooks: `BLENDER_HR_EXPERIMENTAL_BRANCH` / `BLENDER_HR_STABLE_BRANCH` point a channel at
another branch, for end-to-end tests on a scratch branch with a separate `BLENDER_HR_HOME`.

### Merging to Stable (only when Magnus asks)

Tag the old `main` as `stable-YYYYMMDD-HHMM`, fast-forward `main` to `experimental` (rebase first
if needed; no merge commits), push both, and tell Magnus the tag. The tag is for rolling back on
request.
