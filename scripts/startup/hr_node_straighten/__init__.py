# SPDX-License-Identifier: GPL-2.0-or-later
# fork: Straighten Links (Shift+E in the node editor, Node menu, right-click menu). Lines up the
# selected nodes (rule in layout.py), with a short glide.
# Socket positions come from NodeLink.hr_from_location / hr_to_location (fork C++ in
# rna_nodetree.cc). See docs/features/hr_node_straighten.md.

import time

import bpy
from bpy.types import Operator

from . import layout, settings

TOLERANCE = 3.0  # Pixels a link end may sit outside its node box (socket circles, rounding).


def _scale(context):
    return context.preferences.system.ui_scale


def _is_layout_node(node):
    # fork: hr_node_preview. Hidden Preview Active helpers are not laid out.
    return node.bl_idname != "NodeFrame" and "hr_preview" not in node


def _box(node, scale, movable):
    loc = node.location_absolute
    top = round(loc.y * scale)
    width, height = node.dimensions
    if node.bl_idname == "NodeReroute":
        box_top = top + height / 2
    elif node.hide:
        # Collapsed nodes are drawn around their origin, half a row higher (node_update_hidden).
        box_top = top + height / 2 - 10.0 * scale
    else:
        box_top = top
    return layout.Box(x=round(loc.x * scale), top=top, width=width, height=height,
                      box_top=box_top, movable=movable)


def _inside(box, x, y):
    lo, hi = box.span(box.top)
    return (box.x - TOLERANCE - 30 <= x <= box.x + box.width + TOLERANCE + 30 and
            lo - TOLERANCE <= y <= hi + TOLERANCE)


def compute_targets(context):
    """Return ({node: (x, y)} new absolute locations, message or None)."""
    tree = context.space_data.edit_tree
    scale = _scale(context)
    nodes = [n for n in tree.nodes if _is_layout_node(n)]
    # Nodes that were never drawn have no size and no socket positions yet.
    nodes = [n for n in nodes if n.dimensions[0] > 0 and n.dimensions[1] > 0]
    # Only selected nodes move; the rest stay where they are and are kept clear of.
    movable = {n for n in nodes if n.select}
    if not movable:
        return {}, "Select nodes to straighten"
    if len(movable) == 1:
        # One node selected: line up the nodes feeding it directly; it stays still itself.
        (only,) = movable
        movable |= {l.from_node for l in tree.links
                    if l.to_node == only and not l.is_hidden and l.from_node in nodes}

    boxes = {n: _box(n, scale, n in movable) for n in nodes}

    links = []
    for link in tree.links:
        if link.is_hidden:
            continue
        src, dst = link.from_node, link.to_node
        if src not in movable or dst not in movable:
            continue
        fx, fy = (v * scale for v in link.hr_from_location)
        tx, ty = (v * scale for v in link.hr_to_location)
        # Positions are only valid after the editor drew these sockets.
        if not (_inside(boxes[src], fx, fy) and _inside(boxes[dst], tx, ty)):
            continue
        links.append(layout.Link(src=src, dst=dst, out_offset=fy - boxes[src].top,
                                 in_offset=ty - boxes[dst].top, socket=link.to_socket))
    if not links:
        return {}, "No links between the selected nodes"

    spots = layout.solve(boxes, links, gap_y=settings.get("y_spacing") * scale,
                         gap_x=layout.GAP_X * scale, gap_column=settings.get("x_spacing") * scale)
    targets = {n: (x / scale, top / scale) for n, (x, top) in spots.items()}
    if not targets:
        return {}, "Already in place"
    return targets, None


def _ease(t):
    return 1.0 - (1.0 - t) ** 3


class NODE_OT_hr_straighten_links(Operator):
    """Line up the selected nodes: the node feeding each top input sits level with it, the others stack below"""
    bl_idname = "node.hr_straighten_links"
    bl_label = "Straighten Links"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        space = context.space_data
        return space is not None and space.type == 'NODE_EDITOR' and space.edit_tree is not None

    def execute(self, context):
        targets, message = compute_targets(context)
        if message:
            self.report({'INFO'}, message)
            return {'CANCELLED'}
        for node, location in targets.items():
            node.location_absolute = location
        return {'FINISHED'}

    def invoke(self, context, event):
        targets, message = compute_targets(context)
        if message:
            self.report({'INFO'}, message)
            return {'CANCELLED'}
        self._moves = [(node, tuple(node.location_absolute), location)
                       for node, location in targets.items()]
        self._duration = settings.get("glide")
        if self._duration <= 0.0:
            for node, location in targets.items():
                node.location_absolute = location
            return {'FINISHED'}
        self._start = time.monotonic()
        wm = context.window_manager
        self._timer = wm.event_timer_add(1.0 / 60.0, window=context.window)
        wm.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type != 'TIMER':
            return {'RUNNING_MODAL'} if event.type not in {'ESC', 'RIGHTMOUSE'} else \
                self._finish(context)
        t = min(1.0, (time.monotonic() - self._start) / self._duration)
        k = _ease(t)
        for node, (x0, y0), (x1, y1) in self._moves:
            node.location_absolute = (x0 + (x1 - x0) * k, y0 + (y1 - y0) * k)
        context.area.tag_redraw()
        if t >= 1.0:
            return self._finish(context)
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        # Always land exactly on the target, even when the glide is cut short.
        for node, _start, location in self._moves:
            node.location_absolute = location
        context.window_manager.event_timer_remove(self._timer)
        context.area.tag_redraw()
        self.report({'INFO'}, "Moved {:d} node{:s}".format(
            len(self._moves), "" if len(self._moves) == 1 else "s"))
        return {'FINISHED'}


def draw_menu(self, context):
    self.layout.separator()
    self.layout.operator(NODE_OT_hr_straighten_links.bl_idname, icon='ALIGN_MIDDLE')


addon_keymaps = []


def _register():
    settings.register()
    bpy.utils.register_class(NODE_OT_hr_straighten_links)
    bpy.types.NODE_MT_node.append(draw_menu)
    bpy.types.NODE_MT_context_menu.append(draw_menu)
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name="Node Editor", space_type='NODE_EDITOR')
        kmi = km.keymap_items.new(NODE_OT_hr_straighten_links.bl_idname, 'E', 'PRESS', shift=True)
        addon_keymaps.append((km, kmi))


def _unregister():
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()
    bpy.types.NODE_MT_context_menu.remove(draw_menu)
    bpy.types.NODE_MT_node.remove(draw_menu)
    bpy.utils.unregister_class(NODE_OT_hr_straighten_links)
    settings.unregister()


# fork: hr_features. On/off switch and error capture (Preferences › Add-ons › Brew Features).
import hr_features  # noqa: E402

register, unregister = hr_features.gate("hr_node_straighten", _register, _unregister)
