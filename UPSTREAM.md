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
2. **Read "Local changes" below and each feature doc first.** For each feature, check what
   upstream changed between the tags in its files and area: `git diff <old-tag> <new-tag> -- <paths>`.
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
   - Every feature keeps doing what its doc's **Why** says. Follow its **On sync** section.
   - **When upstream touched the same area as a local change** (conflict or not), do not guess.
     Finish what is clear, then tell Magnus in short Norwegian, one line per case: what upstream
     changed, what his version does, and a recommendation (keep mine / take theirs / combine).
     Leave those spots on his version until he answers.
   - Everything else: take upstream's version.
5. Quick check only (never build in the cloud): `python3 -m py_compile` on our Python files and
   any conflicted Python file, and `python3 scripts/fork/check_features.py` (a sync commit must
   keep "from the official release" in its subject, or the check takes upstream's changes for ours). Magnus's PC builds it through the update button; a failing build
   comes back as a GitHub issue.
6. Append an entry to the log below and update "Currently synced to", in the same commit or the
   one right after. Push to `experimental`. Into `main` only when he says so.

## Local changes

Everything Magnus has that the original does not, so a sync can tell **his choices** from
**upstream's defaults**. Each feature is described in one place, its feature doc
(`docs/features/<id>.md`: what, why, files, commits, debug, **On sync**, remove); this table only
points to them. Whoever adds a feature adds its row here and its doc in the same commit
(AGENTS.md › Features; `python3 scripts/fork/check_features.py` checks it).

| Feature | Id | Upstream files with `fork:` markers |
| --- | --- | --- |
| Fork Tooling | `fork_tooling` | none (own files: `.lfsconfig`, `FORK.md`, `AGENTS.md`, ...) |
| Brew Features | `hr_features` | none |
| Updates | `hr_update` | `source/blender/windowmanager/intern/wm_window.cc`, `source/blender/makesrna/intern/rna_screen.cc` |
| Duplicate Names | `hr_naming` | none |
| Node Layout | `hr_node_straighten` | `source/blender/makesrna/intern/rna_nodetree.cc` |
| Preview Active | `hr_node_preview` | `scripts/startup/bl_ui/space_node.py`, `blenkernel/intern/node.cc`, `editors/space_node/node_draw.cc`, `editors/space_node/node_socket_tooltip.cc`, `makesrna/intern/rna_node_socket.cc`, `nodes/shader/node_shader_tree.cc` |
| Node Previews | `hr_node_thumbnails` | `editors/space_node/node_draw.cc` (also uses `NodeSocket.hr_inspect_value()` of `hr_node_preview`) |
| Node Snapping | `hr_node_snap` | `source/blender/editors/transform/transform.cc`, `editors/transform/transform_convert_node.cc`, `editors/transform/CMakeLists.txt`, `makesrna/intern/rna_space_api.cc` (logic in own files `editors/transform/hr_node_snap.cc/.hh`) |
| Graph Easing | `hr_graph_easing` | `source/blender/editors/include/UI_interface_c.hh`, `editors/interface/interface_handlers.cc`, `editors/interface/interface_widgets.cc`, `editors/interface/CMakeLists.txt`, `makesrna/intern/rna_ui_api.cc` (logic in own files `editors/interface/interface_hr_easing.hh`, `interface_hr_easing_handler.inc`, `templates/interface_template_hr_easing.cc`) |
| Workspace View Sync | `hr_view_sync` | none |
| Paint Layers | `hr_paint_layers` | `source/blender/makesdna/DNA_space_enums.h`, `makesrna/intern/rna_space.cc`, `editors/CMakeLists.txt`, `editors/space_api/CMakeLists.txt`, `editors/space_api/spacetypes.cc`, `editors/interface/resources.cc`, `blenkernel/intern/screen.cc` (editor shell in own folder `editors/space_hr_layers/`; downloads Ucupaint, see its doc) |
| Render Presets | `hr_render_presets` | `scripts/startup/bl_ui/properties_output.py` (empty hook panel `RENDER_PT_hr_output_top` at the top of the Output tab) |
| Keymap Tweaks | `hr_keymap_tweaks` | `source/blender/windowmanager/intern/wm_operators.cc` (F3 search: the space-bar exception in `wm_search_menu_invoke()` only for a plain Space) |
| Context Bar | `hr_context_bar` | `source/blender/makesdna/DNA_screen_types.h` (region type 17), `makesrna/intern/rna_screen.cc`, `makesrna/intern/rna_wm_api.cc` (icon writer), `editors/screen/area.cc`, `editors/screen/screen_edit.cc` (show in the area under the mouse), `editors/screen/CMakeLists.txt`, `editors/space_api/spacetypes.cc`, `editors/interface/templates/interface_template_search_menu.cc` (F3 pick mode) (own C++: `editors/screen/hr_context_bar.cc`, `editors/include/ED_hr_context_bar.hh`, `interface_template_search_menu_hr_cb.hh`) |

To list every upstream edit: `git grep -n -E "(/\* fork|# fork:)" -- source intern scripts/startup/bl_*`.

## Log

### 2026-12-04: base v5.3.0
- Started from upstream tag `v5.3.0` (`02f0899d`), as the root commit "Blender 5.3.0 from the
  official release" (tree identical to the tag).
