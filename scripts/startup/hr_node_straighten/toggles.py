# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_node_straighten. Node Options and Unconnected Sockets from the Node Layout pie: the same
# Blender toggles (node.options_toggle, node.hide_socket_toggle), but links that were straight
# stay straight. See docs/features/hr_node_straighten.md.
#
# Socket positions are only known after the editor has drawn the toggled nodes, so the fix runs
# from a short timer: walking from the output side to the left, each node that had a straight
# link to a node on its right moves up or down so that link is straight again. Nodes upstream
# follow along their own straight links.

import bpy
from bpy.types import Operator

STRAIGHT = 0.5  # Link ends closer than this (tree units) count as straight.
_DELAY = 0.05  # Seconds; the editor redraws in between.


def _straight_links(tree):
    out = []
    for link in tree.links:
        if link.is_hidden or link.from_node == link.to_node:
            continue
        fy = link.hr_from_location[1]
        ty = link.hr_to_location[1]
        if abs(fy - ty) < STRAIGHT:
            out.append((link.from_node.name, link.from_socket.identifier, link.to_node.name,
                        link.to_socket.identifier))
    return out


def _find(tree, key):
    src, out_id, dst, in_id = key
    for link in tree.links:
        if (link.from_node.name == src and link.to_node.name == dst and
                link.from_socket.identifier == out_id and link.to_socket.identifier == in_id):
            return link
    return None


def _restore(tree, keys):
    links = [l for l in (_find(tree, k) for k in keys) if l is not None]
    # Downstream nodes first: a node follows its straight link to the rightmost node it feeds.
    by_src = {}
    for link in links:
        by_src.setdefault(link.from_node.name, []).append(link)
    order = sorted(by_src, key=lambda n: -tree.nodes[n].location_absolute.x)
    dy = {}
    for name in order:
        link = max(by_src[name], key=lambda l: l.to_node.location_absolute.x)
        need = (link.hr_to_location[1] + dy.get(link.to_node.name, 0.0)) - link.hr_from_location[1]
        if abs(need) >= STRAIGHT:
            dy[name] = need
    for name, d in dy.items():
        node = tree.nodes[name]
        loc = node.location_absolute
        node.location_absolute = (loc.x, loc.y + d)


class _ToggleKeepingLinks:
    bl_options = {'REGISTER', 'UNDO'}
    toggle = ''

    @classmethod
    def poll(cls, context):
        space = context.space_data
        return space is not None and space.type == 'NODE_EDITOR' and space.edit_tree is not None

    def execute(self, context):
        tree = context.space_data.edit_tree
        keys = _straight_links(tree)
        result = getattr(bpy.ops.node, self.toggle)()
        if 'FINISHED' not in result:
            return {'CANCELLED'}
        area = context.area
        if area:
            area.tag_redraw()
        tree_ref = tree

        def fix():
            try:
                _restore(tree_ref, keys)
                if area:
                    area.tag_redraw()
            except ReferenceError:
                pass  # The tree is gone (file loaded, undo): nothing to fix.
            except Exception:
                import hr_features
                hr_features.report_error("hr_node_straighten")
            return None

        bpy.app.timers.register(fix, first_interval=_DELAY)
        return {'FINISHED'}


class NODE_OT_hr_options_toggle(_ToggleKeepingLinks, Operator):
    """Show or hide the option buttons of the selected nodes; straight links stay straight"""
    bl_idname = "node.hr_options_toggle"
    bl_label = "Node Options"
    toggle = "options_toggle"


class NODE_OT_hr_hide_socket_toggle(_ToggleKeepingLinks, Operator):
    """Show or hide the unconnected sockets of the selected nodes; straight links stay straight"""
    bl_idname = "node.hr_hide_socket_toggle"
    bl_label = "Unconnected Sockets"
    toggle = "hide_socket_toggle"


classes = (NODE_OT_hr_options_toggle, NODE_OT_hr_hide_socket_toggle)
