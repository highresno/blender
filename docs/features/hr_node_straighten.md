# Straighten Links (`hr_node_straighten`)

- Since: 2026-12-04
- Switch: Preferences › Add-ons › Brew Features › Straighten Links
- Package: `scripts/startup/hr_node_straighten/`
- Depends on: nothing

## What
"Straighten Links" in the node editor (Shift+E, Node menu, right-click menu) moves nodes up or
down so each output lines up with the input it feeds and the link is a straight line. It keeps the
most downstream node (or a selected node's unselected neighbours) still, straightens the most
important links first (top input sockets, links that are almost straight), slides a node to the
nearest free spot when its straight spot is taken, and glides the nodes there in 0.18 s. Two or
more nodes selected: only those move; otherwise the whole tree. One undo step. Never moves nodes
sideways and never touches frames.

## Why
Magnus wants a smooth one-key clean-up that makes noodles straight. Python cannot see where
Blender draws sockets (upstream PR #117809 to expose it was declined in 2024), so a small
read-only C++ addition exposes the drawn link end points.

## Files
- Python: `scripts/startup/hr_node_straighten/` (`__init__.py` operator, glide, menus, keymap;
  `layout.py` the layout without bpy).
- Upstream edits: `source/blender/makesrna/intern/rna_nodetree.cc`, two `fork: hr_node_straighten`
  blocks adding
  read-only `NodeLink.hr_from_location` and `NodeLink.hr_to_location` (getters next to
  `rna_NodeLink_swap_multi_input_sort_id`, properties before `multi_input_sort_id`).
- Settings and data: none, nothing saved in .blend files or preferences.
- Touched by: `hr_node_preview` (`_is_layout_node()` skips its hidden helper nodes).

## Commits
`git log --grep "Feature: hr_node_straighten"`; before trailers: `4bf51864` "Shift+E in the node
editor straightens links".

## Debug
- Runs: Shift+E in a node editor; "Straighten Links" in the Node menu.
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
`UPSTREAM.md`, and delete this file. The `hr_preview` check in `_is_layout_node()` goes with it.
