# Upstream sync log

This repository (`highresno/blender`) is Magnus's own version of Blender. It is **not** a GitHub
fork and does not carry Blender's history: it starts from one root commit holding the exact source
tree of a release tag, and the official repository is the git remote `upstream`.

| | |
|---|---|
| Original (upstream) | https://github.com/blender/blender (mirror of projects.blender.org/blender/blender) |
| Remote name | `upstream` |
| Base release | **v5.3.0** (`02f0899d78e374b63e7181d9061e1f7ab03419cc`) |
| Currently synced to | **v5.3.0** |

## Branches

- `main`: **Stable**, the version Magnus uses every day.
- `experimental`: **Experimental**, where all AI work lands first. Fast-forwarded into `main` only
  when Magnus asks (FORK.md › Merging to Stable).

## How to sync with the original (procedure for an AI)

Only when Magnus asks ("ta inn 5.4"). Always by **release tag** (`vX.Y.Z`, no `-rc`/beta), never
upstream `main` or single commits unless he names one.

1. In the AI's own clone (not the build checkout on his PC, which must never get an `upstream`
   remote, because Blender's `make update` would then pull upstream code into it):
   `git remote add upstream https://github.com/blender/blender` (if missing), then
   `git fetch --depth 1 upstream tag <old-tag> tag <new-tag>` (with `GIT_LFS_SKIP_SMUDGE=1`).
2. **Read "Local changes" below first.** For each entry, check what upstream changed between the
   tags in that entry's files and area: `git diff <old-tag> <new-tag> -- <paths>`.
3. Bring the release in as one linear commit (no merge, no history rewrite):
   ```sh
   OLD=$(git commit-tree <old-tag>^{tree} -m base)
   NEW=$(git commit-tree <new-tag>^{tree} -p $OLD -m "Blender X.Y.Z from the official release" \
         -m "Upstream tag <new-tag> (<sha>).")
   git switch experimental && git cherry-pick $NEW
   ```
   The cherry-pick applies exactly the upstream diff between the tags on top of our changes,
   including LFS pointers and the `lib/*` submodule pointers.
4. Resolve conflicts. Rules:
   - Every local change keeps doing what its **Why** says. Follow its **On sync** note.
   - **When upstream touched the same area as a local change** (conflict or not), do not guess.
     Finish what is clear, then tell Magnus in short Norwegian, one line per case: what upstream
     changed, what his version does, and a recommendation (keep mine / take theirs / combine).
     Leave those spots on his version until he answers.
   - Everything else: take upstream's version.
5. Quick check only (never build in the cloud): `python3 -m py_compile` on our Python files and
   any conflicted Python file. Magnus's PC builds it through the update button; a failing build
   comes back as a GitHub issue.
6. Append an entry to the log below and update "Currently synced to", in the same commit or the
   one right after. Push to `experimental`. Into `main` only when he says so.

## Local changes

Everything Magnus has that the original does not, so a sync can tell **his choices** from
**upstream's defaults**. Whoever adds or changes a local feature adds or updates its entry here in
the same commit. Format:

```
### <short name> (since <date>)
- What: what it does, in a sentence or two.
- Why: what Magnus wants from it (the intent to protect).
- Files: paths, and "# fork:" lines in upstream files.
- On sync: what to do when upstream changes this area.
```

### Fork tooling and rules (since 2026-12-04)
- What: `FORK.md` (rules for AI), this file, `CLAUDE.md` (points to `FORK.md`), and `.lfsconfig`
  (LFS files come from projects.blender.org; `tests/files` is not downloaded).
- Why: one place for how this copy works; the copy is hosted on GitHub without Blender's LFS
  objects, and Magnus does not run Blender's test suite.
- Files: `FORK.md`, `UPSTREAM.md`, `CLAUDE.md`, `.lfsconfig` (all new; upstream has none of them).
- On sync: nothing, unless upstream adds its own `.lfsconfig` or `CLAUDE.md`: then keep upstream's
  and add our lines to it.

### Own update system (since 2026-12-04)
- What: a round button at the right end of the top bar opens the Updates popover: Stable (`main`)
  / Experimental (`experimental`), what is new, "Update and restart", "Update automatically", and
  a collapsed "Update history". Updating fetches the branch, builds only what changed on Magnus's
  PC (`make.bat ninja sccache`, incremental), starts the new build once in the background as a
  quick test, then restarts into it. A crash on launch rolls back to the previous build and flags
  the commit; failed builds and crashes become GitHub issues. Both channels have their own
  settings folder (`data\stable`, `data\experimental`): Stable is copied once from the official
  Blender's settings, Experimental from Stable. The app is called "Blender Brew <version>" (shortcut and
  window title follow the build's release, e.g. "Blender Brew 5.3"); .blend files stay
  with the official Blender. Only active when started from that shortcut (`BLENDER_HR_HOME` set),
  so plain builds behave like upstream.
  Since 2026-12-09 (after an update crashed for Magnus) the swap helper is hardened with what
  Imagine learned: one helper at a time (`swap.lock`), `stage.json` read only after Blender has
  closed, no rollback without a previous build, the launcher puts `previous`/`failed`/`staged`
  back when `app\current` is missing, and whatever fails, Blender is started again (event
  `swap_failed`, shown in the popover and reported). A new build counts as crashed only when it
  exits without its health marker (120 s), so a big file opening slowly is not rolled back.
  Blender and the tools it starts run from the update home, not from `app\current`, so nothing
  holds that folder open. Reports that cannot reach GitHub stay in `logs\reports\`.
  "Update and restart" starts the swap helper before saving and quitting, so the new build is
  installed even if Blender crashes while it closes; saving and quitting run with a full window
  context (they used to run from the timer with only a window).
- Why: Magnus never wants to download builds or open GitHub; he sees AI work minutes after it is
  pushed, and a broken build can never leave him without a working Blender. He also keeps the
  official Blender 5.3 as his main install: ours must never touch its settings, shortcuts or
  file associations.
- Files: `scripts/startup/hr_update/` (new Python package: `__init__.py` UI and timer,
  `engine.py` git/build/state, `icons/` with its own `.gitattributes`), `scripts/fork/hr.ps1`
  (launcher and swap helper), `scripts/fork/setup.ps1` (one-time setup). One upstream edit:
  `source/blender/windowmanager/intern/wm_window.cc` (`/* fork: */` lines in
  `wm_window_title_text`: the window title uses `BLENDER_HR_APP_NAME` from the launcher instead
  of "Blender <version>" when it is set).
- On sync: nothing to merge. Check that `TOPBAR_HT_upper_bar` still exists (the button is appended
  to it), that `make.bat` still accepts `ninja sccache <vs> builddir <dir>` and `update`, that the
  build still installs to `<build>\bin`, and that `BLENDER_USER_RESOURCES` still overrides the user
  folder. If upstream ships its own updater, keep it switched off. If upstream reworks
  `wm_window_title_text`, put the app-name swap back where "Blender" and the version are added.

### Duplicate names (since 2026-12-04)
- What: copies are numbered `Name_01`, `Name_02` (the original too) instead of `Name`,
  `Name.001`. Auto digits grow for the whole group (01 under 10, 001 from 10, 0001 from 100) or
  are fixed (01/001/0001); the delimiter is a setting. Object data used by one object gets the
  object's name. "Renumber" in the Outliner context menus closes gaps. Linked, override and asset
  data-blocks and names typed by hand are never touched; old files are left as they are until
  something in them is copied, moved or renamed. The renaming is its own undo step, and
  undo/redo step over the in-between `.001` state.
  Scene tags (phase 2): objects, collections, object data, materials and worlds that are in
  exactly one scene are named `Name_01@Scene` (data in several scenes gets no tag). Numbers are
  counted per scene, so a full scene copy needs none. Renaming a scene renames its tags; moving
  an object to another scene retags it; typing a name without the tag gets it back. New files get
  tags at once; old files with "Tag All Names in File". The Outliner hides the tag in the scene
  it belongs to and draws it grey elsewhere. Other places (Properties, viewport text, exporters)
  show the full name.
- Why: Magnus hates `.001` names and wants sortable, evenly padded numbers, and full scene copies
  without numbers everywhere. Plan: https://claude.ai/artifact/M3PqBcTk6mYVVosE71DZgs
- Files: `scripts/startup/hr_naming/` (new Python package: `__init__.py` handlers, timer,
  operators, preferences panel; `rules.py` naming rules without bpy).
  `source/blender/editors/space_outliner/outliner_draw.cc`: one `/* fork: */` block in
  `outliner_draw_tree_element()` ("Name." section) that splits the name at the last `@`.
  Blender's own unique-name code (`main_namemap.cc`) is unchanged and still makes `.001`, which
  is renamed right after.
- Settings: Preferences › Editing › Duplicate Names (Number Duplicates, Delimiter, Digits, Data
  Follows Object, Scene Tags, which kinds of data), stored in `<config>/hr_naming.json` in each
  channel's user folder (`%LOCALAPPDATA%\BlenderBrew\data\experimental\config`,
  Stable: `...\data\stable\config`). Nothing is written to .blend files except the names.
- Commits: `3fa46eed` (phase 1, numbering), `9a2dfabc` (removal notes), phase 2 (scene tags, the
  commit that adds this line), and later updates of this entry.
- On sync: check that `Window.modal_operators`, `ID.session_uid`, `Scene.objects`,
  `Collection.children_recursive`, the `undo_post`/`redo_post`/`depsgraph_update_post`/`load_post`
  handlers and the Outliner menus `OUTLINER_MT_object`, `OUTLINER_MT_collection`,
  `OUTLINER_MT_context_menu`, `OUTLINER_MT_id_data` still exist. If upstream changes the `.001`
  format (`id_name_final_build`), update `BLENDER_SUFFIX` in `rules.py`. If upstream reworks the
  name drawing in `outliner_draw.cc`, move the fork block to where `te->name` is drawn and measured.
- Remove: first run "Remove Scene Tags from File" (Preferences › Editing › Duplicate Names) in
  files that should lose their tags (a clash becomes Blender's `.001`). Then, in one commit,
  delete `scripts/startup/hr_naming/`, restore the `/* fork: */` block in `outliner_draw.cc` to
  upstream's version of the file (the block is the only fork change in it),
  and delete this entry. Optionally delete `hr_naming.json` from both config folders. Names
  already given (`Name_01`, `Name@Scene`) stay in saved files as plain names normal Blender reads.

### Straighten links (since 2026-12-04)
- What: "Straighten Links" in the node editor (Shift+E, Node menu, right-click menu) moves nodes
  up or down so each output lines up with the input it feeds and the link is a straight line. It
  keeps the most downstream node (or a selected node's unselected neighbours) still, straightens
  the most important links first (top input sockets, links that are almost straight), slides a
  node to the nearest free spot when its straight spot is taken, and glides the nodes there in
  0.18 s. Two or more nodes selected: only those move; otherwise the whole tree. One undo step.
  Never moves nodes sideways and never touches frames.
- Why: Magnus wants a smooth one-key clean-up that makes noodles straight. Python cannot see where
  Blender draws sockets (upstream PR #117809 to expose it was declined in 2024), so a small
  read-only C++ addition exposes the drawn link end points.
- Files:
  - `scripts/startup/hr_node_straighten/` (new Python package: `__init__.py` operator, glide,
    menus, keymap; `layout.py` the layout without bpy).
  - `source/blender/makesrna/intern/rna_nodetree.cc`: two `/* fork: */` blocks adding read-only
    `NodeLink.hr_from_location` and `NodeLink.hr_to_location` (getters next to
    `rna_NodeLink_swap_multi_input_sort_id`, properties before `multi_input_sort_id`).
  - No settings, nothing saved in .blend files or preferences.
- On sync: if `rna_nodetree.cc` conflicts, re-add the two fork blocks. Check that
  `bNodeSocket::runtime->location`, `runtime->total_inputs`, `NODE_MULTI_INPUT_LINK_GAP`
  (`0.25 * U.widget_unit`) and `socket_link_connection_location()` in `drawnode.cc` still work the
  same; the getter copies that function. If upstream ever exposes socket/link positions to Python,
  switch to theirs and drop ours. Check that `NODE_MT_node` and `NODE_MT_context_menu` still exist.
- Remove: delete `scripts/startup/hr_node_straighten/`, delete the two `/* fork: */` blocks in
  `rna_nodetree.cc` (or `git revert` the commit "Shift+E in the node editor straightens links"),
  and delete this entry. Nothing else depends on it.

### Preview Active (since 2026-12-04)
- What: Alt+V (or the eye button at the right of the node editor header) in the Geometry Nodes
  and Shader editors turns Preview Active on or off. While on, the viewport shows the output of
  the active node, as if the nodes after it were muted, and follows every click; nothing visible
  changes in the node tree. Alt+Shift+V shows the node's next output. The viewport shows
  "Preview: <node> › <output>" in the bottom left. Geometry Nodes, a node that gives a value
  (Math, Vector Math, fields): its inputs and its result are written in the viewport, the result
  in large type in the middle (small in the bottom left when a field is shown as colors on
  geometry); the values are the ones the socket tooltips show. Geometry Nodes: a hidden Viewer node ("HR
  Preview Viewer") is linked to the active node (a field output also gets the geometry it is
  used on); the user's own Viewer is left alone and shown again afterwards. Shader (materials,
  top level only): a hidden Material Output ("HR Preview Output", target = the current engine)
  becomes the active output, with a hidden Emission ("HR Preview Emission") for colors, values
  and vectors; it waits 0.2 s after the last click before the material recompiles. Off: helpers
  are deleted and the previous active output comes back. The on/off state lives only in memory
  (always off after a restart).
- Safety: helpers are removed before every save (`save_pre`) and on every file load
  (`load_post`, also for autosaves and appended data); copies of materials or node groups made
  while on are cleaned; undo/redo re-syncs; a final render (F12, animation) never uses the hidden
  output (`G.is_rendering` check in C++), and materials are recompiled after a render. Linked
  data and node groups inside materials are not previewed (phase 2: shader node groups, World,
  Light). Plan: https://claude.ai/artifact/AFEGGG7wv1ujC9A5LYcr16
- Why: Magnus wants to see exactly what one node produces without Node Wrangler's visible viewer
  (which never links back) and without muting (wrong branch at Join/Mix, black in shaders).
- Files:
  - `scripts/startup/hr_node_preview/__init__.py` (new Python package: operators, timer, header
    button, viewport label, handlers, keymap).
  - `source/blender/blenkernel/intern/node.cc`: `/* fork: hr_node_preview */` block before
    `node_link_is_hidden()` (static `hr_node_is_preview_helper`) and two lines inside it: links
    to or from helper nodes count as hidden (drawing, link picking, drop-on-link, copy).
  - `source/blender/editors/space_node/node_draw.cc`: static `hr_node_is_preview_helper` before
    `node_update_nodetree()`, a block at the end of its node loop giving helpers empty
    `draw_bounds` (culled, not clickable/selectable/framed, sockets not pickable), and a skip in
    `find_bounds_by_zone_recursive()` so zones ignore helpers.
  - `source/blender/nodes/shader/node_shader_tree.cc`: `#include "BKE_idprop.hh"` and a skip in
    `ntreeShaderOutputNode()` while `G.is_rendering`.
  - `source/blender/editors/space_node/node_socket_tooltip.cc`: `hr_capture_` member,
    `hr_capture_value()` and guards in the `add_text_field*`/`add_space`/color-field helpers of
    `SocketTooltipBuilder`, and the function `hr_socket_value_text()` at the end: the value part of
    a socket tooltip as plain text.
  - `source/blender/makesrna/intern/rna_node_socket.cc`: `rna_NodeSocket_hr_inspect_value()`
    (before "Standard Node Socket Base Types") and the function `NodeSocketStandard.hr_inspect_value()`
    (before its `draw`), so Python can read evaluated socket values.
  - `scripts/startup/hr_node_straighten/__init__.py`: `_is_layout_node()` skips helpers.
  - Marker: helper nodes carry the custom property `hr_preview` (the C++ only checks that key).
    No settings, nothing in preferences, nothing left in .blend files.
- On sync: if one of the C++ files conflicts, re-add the `fork: hr_node_preview` lines
  (`git grep -n hr_node_preview`). Check that `node_update_nodetree()` still computes
  `draw_bounds` before drawing and that culling, selection and socket picking still use them;
  that `node_link_is_hidden()` is still the one check for hidden links; that
  `ntreeShaderOutputNode()` is still how EEVEE and Cycles pick the output; and that Python still
  has `bpy.ops.node.activate_viewer` (with a `node` context member), `viewer_items`,
  `links.new(..., handle_dynamic_sockets=True)`, `node_tree_sub_type` and `location_absolute`.
  If `SocketTooltipBuilder` changes, keep the capture guards on every function that adds tooltip
  fields (the tooltip data is a dummy while capturing). If upstream gets a real shader viewer or its own "preview active node", consider switching.
- Commits: "Alt+V shows the active node's result in the viewport" and "Preview Active writes the
  values of Math and other value nodes in the viewport" (find with `git log --grep "Preview Active"
  --grep "active node's result"`).
- Remove: delete `scripts/startup/hr_node_preview/`, delete every `fork: hr_node_preview` block
  (`git grep -n hr_node_preview`: node.cc, node_draw.cc, node_shader_tree.cc,
  node_socket_tooltip.cc, rna_node_socket.cc, the line in hr_node_straighten) or `git revert` the
  commits above, and delete this entry. Files saved with
  it never contain helpers, so nothing else needs cleaning.

## Log

### 2026-12-04: base v5.3.0
- Started from upstream tag `v5.3.0` (`02f0899d`), as the root commit "Blender 5.3.0 from the
  official release" (tree identical to the tag).
