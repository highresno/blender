# Straighten Links (`hr_node_straighten`)

- Since: 2026-12-04
- Switch: Preferences › Add-ons › Brew Features › Straighten Links
- Package: `scripts/startup/hr_node_straighten/`
- Depends on: nothing

## What
"Straighten Links" in the node editor (Shift+E, Node menu, right-click menu) lines up the selected
nodes; nothing else ever moves. With one node selected, the nodes feeding it directly line up
(it stays still). Rule, agreed with Magnus 2026-12-10:
- The most downstream selected nodes (no link to another selected node) stay still.
- For each node, the node feeding its topmost linked input sits level with it, so that link is
  straight.
- The nodes feeding its other inputs (side inputs) get their own column right next to it, each
  level with its socket; when they would overlap they stack (Y Spacing) in socket order, top to
  bottom. They always stay below the top link, so it never runs over them. Magnus chose this
  (2026-12-10) so it is clear which node an input belongs to; the tree gets wider.
- The top input's node sits left of that side column (or right next to the node when there are
  no side inputs), X Spacing between columns. A multi-input top socket (Join Geometry) keeps all
  its links together in that column, stacked in their drawn order.
- This repeats through the whole selected tree. A node feeding two nodes belongs to the one
  nearest the output; its other link stays curved.
- Nothing overlaps: a node whose spot is taken (by a placed node or an unselected node) moves down
  past it. Links pointing backwards (right to left) and links to unselected nodes are ignored.
Nodes glide there (Glide Time, 0.18 s; 0 = instant). One undo step. Never touches frames.

Settings: node editor sidebar (N) › Tool › Straighten Links: X Spacing, Y Spacing, Glide Time, a
Straighten Links button, Reset to Default, Make Default, and a factory reset icon. Magnus asked for
them there (2026-12-10), as controls used while working (ADR 0003). Changes are remembered.

## Why
Magnus wants a smooth one-key clean-up that makes noodles straight. Python cannot see where
Blender draws sockets (upstream PR #117809 to expose it was declined in 2024), so a small
read-only C++ addition exposes the drawn link end points.

## Files
- Python: `scripts/startup/hr_node_straighten/` (`__init__.py` operator, glide, menus, keymap;
  `layout.py` the layout without bpy; `settings.py` sidebar panel, settings and defaults).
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
- Runs: Shift+E in a node editor with nodes selected; "Straighten Links" in the Node menu.
- Known weak spot: curved links from a stacked multi-input group (Join Geometry) can run over
  the side column below them.
- Wrong layout: the rule is all in `layout.solve()` (no bpy), so a case can be rebuilt with
  `Box`/`Link` values and run with plain `python3`.
- Wrong positions: compare `link.hr_from_location`/`hr_to_location` with what is drawn; the getter
  copies `socket_link_connection_location()` in `drawnode.cc`.
- Switch off: Shift+E does nothing new. Still active: the two read-only RNA properties (harmless).

## On sync
If `rna_nodetree.cc` conflicts, re-add the two fork blocks. Check that
`bNodeSocket::runtime->location`, `runtime->total_inputs`, `NODE_MULTI_INPUT_LINK_GAP`
(`0.25 * U.widget_unit`) and `socket_link_connection_location()` in `drawnode.cc` still work the
same. If upstream ever exposes socket/link positions to Python, switch to theirs and drop ours.
Check that `NODE_MT_node` and `NODE_MT_context_menu` still exist.

## Remove
Delete `scripts/startup/hr_node_straighten/`, delete the two fork blocks in `rna_nodetree.cc` (or
`git revert` the commit above), remove the row in `hr_features/registry.py`, `GLOSSARY.md` and
`UPSTREAM.md`, delete `<config>/hr_node_straighten.json`, and delete this file. The `hr_preview` check in `_is_layout_node()` goes with it.
