# Node Layout (`hr_node_straighten`)

- Since: 2026-12-04
- Switch: Preferences › Add-ons › Brew Features › Node Layout
- Package: `scripts/startup/hr_node_straighten/`
- Depends on: nothing

## What
Shift+E in the node editor opens the Node Layout pie (2026-12-10, Magnus): Clean Up at the top,
Straighten Links on the right, Space Horizontally on the left, Space Vertically at the bottom,
Node Options top left, Unconnected Sockets top right. The
same four are in Node menu › Node Layout, the right-click menu, and the sidebar panel. All of them
move only selected nodes (one node selected: it and the nodes feeding it directly, it stays
still), glide there (Glide Time, 0 = instant), are one undo step, and never touch frames.

**Clean Up** (`layout.py`, rule agreed with Magnus 2026-12-10):
- The most downstream selected nodes (no link to another selected node) stay still.
- For each node, the node feeding its topmost linked input sits level with it, so that link is
  straight.
- The nodes feeding its other inputs (side inputs) get their own column right next to it, each
  level with its socket; when they would overlap they stack (Y Spacing) in socket order, top to
  bottom. They always stay below the top link, so it never runs over them. Magnus chose this so
  it is clear which node an input belongs to; the tree gets wider.
- The top input's node sits left of that side column (or right next to the node when there are
  no side inputs), X Spacing between columns. A multi-input top socket (Join Geometry) keeps all
  its links together in that column, stacked in their drawn order.
- This repeats through the whole selected tree. A node feeding two nodes belongs to the one
  nearest the output; its other link stays curved.
- Nothing overlaps: a node whose spot is taken (by a placed node or an unselected node) moves down
  past it. Links pointing backwards (right to left) and links to unselected nodes are ignored.

**Straighten Links** (`straight.py`, Magnus 2026-12-10): every selected link straight, always,
worked upstream from the right. The most downstream selected nodes stay still; each node upstream
moves up or down to be level with the input it feeds. When that spot collides with another node
it moves left (never up or down) until it is free, so the tree can get wide and links can run
long. A node feeding two nodes is level with the one nearest the output (first reached from the
right); its other link stays as it falls.

**Node Options / Unconnected Sockets** (`toggles.py`, top left and top right in the pie, Magnus
2026-12-10): Blender's own toggles (`node.options_toggle`, `node.hide_socket_toggle`), but links
that were straight stay straight. 0.05 s after the toggle (once the editor has redrawn the nodes
and the new socket positions are known), each node with a straight link to a node on its right
moves up or down so it is straight again, from the output side to the left; feeders follow. Only
in the pie; Blender's own menu entries and Ctrl+H are unchanged.

**Space Horizontally / Space Vertically** (`spacing.py`): selected nodes that overlap on X form a
column. Horizontally: X Spacing between neighbouring columns, the right column stays, each column
moves as a block. Vertically: in each column, Y Spacing between the nodes in their current order,
the top node stays. These do not avoid unselected nodes.

Settings: node editor sidebar (N) › Tool › Node Layout: the four buttons, X Spacing (40 px),
Y Spacing (20 px), Glide Time (0.18 s), Reset to Default, Make Default, and a factory reset icon.
Magnus asked for them there (2026-12-10), as controls used while working (ADR 0003). Changes are
remembered.

## Why
Magnus wants one key for tidying nodes: clean-up, straight noodles and even spacing. Python cannot see where
Blender draws sockets (upstream PR #117809 to expose it was declined in 2024), so a small
read-only C++ addition exposes the drawn link end points.

## Files
- Python: `scripts/startup/hr_node_straighten/` (`__init__.py` the four operators, glide, pie,
  menus, keymap; without bpy: `layout.py` Clean Up, `straight.py` Straighten Links, `spacing.py`
  Space; `toggles.py` Node Options / Unconnected Sockets that keep links straight; `settings.py`
  sidebar panel, settings and defaults).
- Upstream edits: `source/blender/makesrna/intern/rna_nodetree.cc`, two `fork: hr_node_straighten`
  blocks adding
  read-only `NodeLink.hr_from_location` and `NodeLink.hr_to_location` (getters next to
  `rna_NodeLink_swap_multi_input_sort_id`, properties before `multi_input_sort_id`).
- Settings and data: `<config>/hr_node_straighten.json` (`current` and `default`; each channel
  has its own). Nothing saved in .blend files or preferences.
- Touched by: `hr_node_preview` (`_is_layout_node()` skips its hidden helper nodes).

## Commits
`git log --grep "Feature: hr_node_straighten"`; before trailers: `4bf51864` "Shift+E in the node
editor straightens links".

## Debug
- Runs: Shift+E pie in a node editor with nodes selected; Node menu › Node Layout; sidebar ›
  Tool › Node Layout. Operators: `node.hr_clean_up`, `node.hr_straighten_links`,
  `node.hr_space_horizontally`, `node.hr_space_vertically`; pie `NODE_MT_hr_node_layout_pie`.
- Known weak spot: the pie toggles read socket positions 0.05 s later from a timer; if the editor
  has not redrawn by then, links stay bent (run it again). Their position fix is not a separate
  undo step (Ctrl+Z undoes the toggle and the fix together).
- Known weak spot: curved links from a stacked multi-input group (Join Geometry) can run over
  the side column below them.
- Wrong layout: the rules are in `layout.solve()`, `straight.straighten()` and `spacing.py` (no
  bpy), so a case can be rebuilt with
  `Box`/`Link` values and run with plain `python3`.
- Wrong positions: compare `link.hr_from_location`/`hr_to_location` with what is drawn; the getter
  copies `socket_link_connection_location()` in `drawnode.cc`.
- Switch off: Shift+E does nothing new; the pie, menu entries and panel are gone. Still active: the two read-only RNA properties (harmless).

## On sync
If `rna_nodetree.cc` conflicts, re-add the two fork blocks. Check that
`bNodeSocket::runtime->location`, `runtime->total_inputs`, `NODE_MULTI_INPUT_LINK_GAP`
(`0.25 * U.widget_unit`) and `socket_link_connection_location()` in `drawnode.cc` still work the
same. If upstream ever exposes socket/link positions to Python, switch to theirs and drop ours.
Check that `NODE_MT_node` and `NODE_MT_context_menu` still exist.

## Remove
Delete `scripts/startup/hr_node_straighten/`, delete the two fork blocks in `rna_nodetree.cc` (or
`git revert` the commit above), remove the row in `hr_features/registry.py`, `GLOSSARY.md` and
`UPSTREAM.md`, delete `<config>/hr_node_straighten.json`, and delete this file. A marker sits on the first line of each edit (a block can run on for several lines): `git log -p --grep "Feature: hr_node_straighten" -- <file>` shows each edit in full. `git revert` is
not practical any more: later commits built on these.
The row in `docs/features/_removed.md` must name the commit from before trailers (`4bf51864`),
or the check fails on it.
The `fork: hr_node_preview` line in `_is_layout_node()` goes with the package: drop
`scripts/startup/hr_node_straighten/__init__.py` from `docs/features/hr_node_preview.md` (Files ›
Touches other features, Remove, checklist).
`hr_node_snap` (Node Snapping) reads X/Y Spacing from `WindowManager.hr_straighten`; without
Node Layout it falls back to 40 / 20 px, so it can stay. Remove `uses=("hr_node_straighten",)`
from its row in `registry.py` (the check fails otherwise), and set its doc's Depends on line to
nothing and its "Touches other features" line to none. `hr_contextual_search` lists
`node.hr_clean_up` / `node.hr_straighten_links` as optional rows and leaves them out on its own.
(Trial removal 2026-12-12: check passed after these steps.)

Checklist (`python3 scripts/fork/feature.py files hr_node_straighten` lists the same):
- [ ] Delete own files: `scripts/startup/hr_node_straighten/`,
  `docs/features/hr_node_straighten.md`.
- [ ] Undo every `fork: hr_node_straighten` edit in:
  `source/blender/makesrna/intern/rna_nodetree.cc`.
- [ ] Remove its rows in `scripts/startup/hr_features/registry.py`, `GLOSSARY.md` and `UPSTREAM.md`
  › Local changes.
- [ ] Features that use it (`hr_node_snap`): follow the notes above.
- [ ] Add a row to `docs/features/_removed.md` (`hr_node_straighten` in backticks, date, why; list
  the commits without trailer `4bf51864`), commit, then run `python3
  scripts/fork/check_features.py`.
