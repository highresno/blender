# Updates (`hr_update`)

- Since: 2026-12-04
- Switch: always on. Without it Magnus could not get the fix for a broken feature, so it has no
  switch (docs/decisions/0002-updates-always-on.md). It is only active when Blender was started
  from the "Blender Brew" shortcut (`BLENDER_HR_HOME` set), so plain builds behave like upstream.
- Package: `scripts/startup/hr_update/`
- Depends on: nothing. How it works for Magnus is also described in `FORK.md` › Updates.

## What
A round button at the right end of the status bar (after the version text, which it pushes left;
in the top bar only when the status bar is hidden) opens the Updates popover: Stable (`main`) /
Experimental (`experimental`), what is new, "Update and restart", "Update automatically", and a
collapsed "Update history". Updating fetches the branch, builds only what changed on Magnus's PC
(`make.bat ninja sccache`, incremental), starts the new build once in the background as a quick
test, then restarts into it. A crash on launch rolls back to the previous build and flags the
commit; failed builds and crashes become GitHub issues. Both channels have their own settings
folder (`data\stable`, `data\experimental`): Stable is copied once from the official Blender's
settings, Experimental from Stable. The app is called "Blender Brew <version>" (shortcut and
window title follow the build's release, e.g. "Blender Brew 5.3"); .blend files stay with the
official Blender.

Since 2026-12-09 (after an update crashed for Magnus) the swap helper is hardened with what
Imagine learned: one helper at a time (`swap.lock`), `stage.json` read only after Blender has
closed, no rollback without a previous build, the launcher puts `previous`/`failed`/`staged` back
when `app\current` is missing, and whatever fails, Blender is started again (event `swap_failed`,
shown in the popover and reported). A new build counts as crashed only when it exits without its
health marker (120 s), so a big file opening slowly is not rolled back. Blender and the tools it
starts run from the update home, not from `app\current`, so nothing holds that folder open.
Reports that cannot reach GitHub stay in `logs\reports\`. "Update and restart" starts the swap
helper before saving and quitting, so the new build is installed even if Blender crashes while it
closes; saving and quitting run with a full window context.

Since 2026-12-10: updates kept "crashing" at ~98% because the swap helper was started with
`DETACHED_PROCESS`, and PowerShell without any console never ran a line, so Blender quit and
nothing started it again. Now it starts with `CREATE_NO_WINDOW`, its output goes to
`logs\swap-helper.log`, and Blender quits only after the helper writes `swap.ready` (Blender's
pid). If it does not within 20 s, Blender stays open with "Could not restart" and reports it.

Since 2026-12-11 the open popover refreshes itself (progress bar, "Checking", new changes):
Blender only rebuilds a popover when the mouse moves over it, and Python cannot safely tag a
pop-up that may already be closed. The popover remembers `context.region_popup` when it draws;
the timer passes it to `Screen.hr_tag_refresh_popup(region)` (C++), which refreshes it only if it
is still one of the screen's open pop-ups, then forgets it until the next draw.

Since 2026-12-11 (Magnus) the button and its status text sit in the status bar, bottom right,
after Blender's version text, so they no longer push Scene / View Layer in the top bar. Both are
appended in Python (`draw_statusbar`, `draw_topbar`); no upstream file changed.

Since 2026-12-26 the build has GPU rendering in Cycles on NVIDIA (CUDA and OptiX). A plain
`make.bat ninja` build has no GPU kernels and no OptiX, so Preferences › System said "No compatible
GPUs found". Building them needs the CUDA toolkit (several GB) and a long compile, so CMake
downloads the official ones instead: the kernels (35 MB) from the `bpy` package of the same release
on PyPI, and the OptiX headers from github.com/NVIDIA/optix-dev, once per release, into
`build\hr_gpu\`. AMD (HIP), Intel (oneAPI) and DLSS are not included.

## Why
Magnus never wants to download builds or open GitHub; he sees AI work minutes after it is pushed,
and a broken build can never leave him without a working Blender. He also keeps the official
Blender 5.3 as his main install: ours must never touch its settings, shortcuts or file
associations.

## Files
- Python: `scripts/startup/hr_update/` (`__init__.py` UI and timer, `engine.py` git/build/state,
  `icons/` with its own `.gitattributes`).
- PowerShell: `scripts/fork/hr.ps1` (launcher and swap helper), `scripts/fork/setup.ps1`
  (one-time setup).
- GPU kernels: `scripts/fork/gpu_kernels.cmake` (when, and what is installed) and
  `scripts/fork/gpu_kernels.py` (the download).
- Upstream edits: `intern/cycles/CMakeLists.txt` (`fork: hr_update`: one line that includes
  `gpu_kernels.cmake` before Cycles looks for OptiX); `source/blender/windowmanager/intern/wm_window.cc` (`fork: hr_update` lines in
  `wm_window_title_text`: the window title uses `BLENDER_HR_APP_NAME` from the launcher instead of
  "Blender <version>" when it is set); `source/blender/makesrna/intern/rna_screen.cc`
  (`fork: hr_update`: `Screen.hr_tag_refresh_popup(region)`, used by `refresh_popover()`).
- Settings and data: on Magnus's PC under `%LOCALAPPDATA%\BlenderBrew` (`state.json`, `health\`,
  `logs\`, `data\stable\`, `data\experimental\`); see FORK.md › Layout.

## Commits
`git log --grep "Feature: hr_update"`. Before trailers: `dbc83729` (first version), `64613f31`
(own settings folder and shortcut), `0b861aa4` and `04aab70a` (app name, window title),
`7bb45b54`, `a41d80e1` and `e9bc6e25` (setup without winget, finds Build Tools, prints what
failed), `e16218fc`, `4ae2573c` and `7077b8ce` (failed updates bring Blender back, crash log).

## Debug
- Logs on the PC: `%LOCALAPPDATA%\BlenderBrew\logs` (`hr.log`, `build-*.log`, `launch-*.log`,
  `reports\`, `swap-helper.log`, `crash-python.log`; launch logs are appended per start), and
  `%TEMP%\blender.crash.txt` (often the official Blender's: check its hash). The AI cannot reach the PC: give Magnus a
  PowerShell one-liner that copies the logs to the clipboard.
- Failed builds and crashes arrive as GitHub issues in `highresno/blender` (needs `gh` logged in
  on the PC; if no issue arrives, ask for the logs).
- Removed features and deleted modules: the build's install step copies `scripts/` but never
  deletes, so before the test start `prune_stale_scripts()` (engine.py) deletes files in
  `bin\<version>\scripts\startup\hr_*` that are gone from `src` (logged in the build log).
- An error in the update timer (`tick()`) shows in Brew Features › Updates (Copy Report) and in
  the console once; the timer keeps running (before 2026-12-12 an error stopped all checks until
  the next start).
- Popover not refreshing while open: `refresh_popover()` in `__init__.py` needs a build with
  `Screen.hr_tag_refresh_popup` (older builds skip it silently, so hovering is needed again).
  Switch off: nothing; without the Python caller the C++ function is never called.
- No GPU in Preferences › System: `<build>\bin\<version>\scripts\addons_core\cycles\lib` must hold
  `kernel_*.zst`; the OptiX tab only shows when the build found the headers (`build-*.log`: "OptiX
  not found" means it did not). With both in place it is the driver: NVIDIA 580 or newer. A failed
  download stops the build ("could not download the Cycles GPU kernels") and the next update tries
  again; delete `build\hr_gpu` to download afresh.
- Weak spot: the kernels only fit unchanged Cycles code. A change of ours in `intern/cycles/kernel`
  (or in the data the kernels share with `intern/cycles`) would not reach the GPU, or would break
  it; then the kernels must be built with the CUDA toolkit (`WITH_CYCLES_CUDA_BINARIES`).

## On sync
The GPU kernels follow the release by themselves (version from `BKE_blender_version.h`, OptiX
version from `build_files/buildbot/config/blender_version.cmake`). Check that PyPI has a `bpy`
package with a `win_amd64` file for the new release (`https://pypi.org/pypi/bpy/<version>/json`),
and run `python3 scripts/fork/gpu_kernels.py <version> <optix version> <empty folder>` once.

Otherwise nothing to merge. Check that `STATUSBAR_HT_header` and `TOPBAR_HT_upper_bar` still exist (the button
is appended to both; the top bar only draws it when the status bar is hidden),
that `make.bat` still accepts `ninja sccache <vs> builddir <dir>` and `update`, that the build
still installs to `<build>\bin`, and that `BLENDER_USER_RESOURCES` still overrides the user
folder. If upstream ships its own updater, keep it switched off. If upstream reworks
`wm_window_title_text`, put the app-name swap back where "Blender" and the version are added.
If `context.region_popup`, `ED_region_tag_refresh_ui` or pop-up regions in `bScreen.regionbase`
change, fix `rna_Screen_hr_tag_refresh_popup` in `rna_screen.cc`.

## Remove
Not meant to be removed. If ever: delete `scripts/startup/hr_update/`, `scripts/fork/hr.ps1`,
`scripts/fork/setup.ps1`, `scripts/fork/gpu_kernels.cmake`, `scripts/fork/gpu_kernels.py`, the
fork lines in `intern/cycles/CMakeLists.txt`, `wm_window.cc` and `rna_screen.cc`, the row in `hr_features/registry.py`,
`GLOSSARY.md` and `UPSTREAM.md`, FORK.md › Updates, and this file; then Magnus starts the build
directly instead of through the shortcut.

Checklist (`python3 scripts/fork/feature.py files hr_update` lists the same):
- [ ] Delete own files: `scripts/fork/gpu_kernels.cmake`, `scripts/fork/gpu_kernels.py`,
  `scripts/fork/hr.ps1`, `scripts/fork/setup.ps1`,
  `scripts/startup/hr_update/`, `docs/features/hr_update.md`.
- [ ] Undo every `fork: hr_update` edit in: `intern/cycles/CMakeLists.txt`, `source/blender/makesrna/intern/rna_screen.cc`,
  `source/blender/windowmanager/intern/wm_window.cc`.
- [ ] Remove its rows in `scripts/startup/hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`
  › Local changes.
- [ ] Add a row to `docs/features/_removed.md` (`hr_update` in backticks, date, why; name the
  deleted files `scripts/fork/gpu_kernels.cmake`, `scripts/fork/gpu_kernels.py`, `scripts/fork/hr.ps1`, `scripts/fork/setup.ps1`; list the commits without trailer
  `04aab70a`, `0b861aa4`, `4ae2573c`, `64613f31`, `7077b8ce`, `7bb45b54`, `a41d80e1`, `dbc83729`,
  `e16218fc`, `e9bc6e25`), commit, then run `python3 scripts/fork/check_features.py`.
