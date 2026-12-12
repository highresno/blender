# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_node_preview. Preview Active (Alt+V in the Geometry Nodes and Shader editors, checkbox in Overlays).
# While on, the viewport shows the output of the active node, as if everything after it were
# muted, without any visible change in the node tree. Geometry Nodes: a hidden Viewer node linked
# to the active node. Shader: a hidden Material Output (plus a hidden Emission for colors, values
# and vectors) set as the active output. Helper nodes carry the custom property "hr_preview"; fork
# C++ in node.cc and node_draw.cc hides them and their links, node_shader_tree.cc keeps them out
# of final renders. For value nodes (Math, fields) the inputs and result are written in the
# viewport, read with NodeSocket.hr_inspect_value() (fork C++ in rna_node_socket.cc and
# node_socket_tooltip.cc). See docs/features/hr_node_preview.md.

import time

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty
from bpy.types import Operator

MARK = "hr_preview"  # Custom property on every helper node (read by the fork C++).
RESTORE = "hr_restore"  # On the helper output/viewer: what to give back when preview ends.
NAME_VIEWER = "HR Preview Viewer"
NAME_OUTPUT = "HR Preview Output"
NAME_EMISSION = "HR Preview Emission"

TICK = 0.1  # Seconds between checks of the active node, only while preview is on.
SHADER_DELAY = 0.2  # Wait after the last click before a shader recompiles.

GEOMETRY = 'GeometryNodeTree'
SHADER = 'ShaderNodeTree'

# Nodes that show nothing of their own.
SKIP_NODES = {
    "NodeFrame", "NodeGroupOutput", "GeometryNodeViewer", "ShaderNodeOutputMaterial",
    "ShaderNodeOutputWorld", "ShaderNodeOutputLight", "ShaderNodeOutputAOV",
    "ShaderNodeOutputLineStyle",
}
# Socket.type -> viewer item type.
VIEWER_TYPES = {
    'GEOMETRY': 'GEOMETRY', 'VALUE': 'FLOAT', 'INT': 'INT', 'BOOLEAN': 'BOOLEAN',
    'VECTOR': 'VECTOR', 'RGBA': 'RGBA', 'ROTATION': 'ROTATION', 'MATRIX': 'MATRIX',
    'STRING': 'STRING', 'MENU': 'MENU', 'BUNDLE': 'BUNDLE', 'CLOSURE': 'CLOSURE',
    'INT_VECTOR': 'INT_VECTOR',
}
SHADER_TYPES = {'SHADER', 'RGBA', 'VALUE', 'VECTOR', 'INT', 'BOOLEAN'}

_state = {
    "label": "",
    "managed": set(),  # session_uid of trees that hold helpers.
    "pending": {},  # tree session_uid -> (wanted, first seen) for the shader delay.
    "node_counts": {},  # tree session_uid -> node count at the last stray-helper scan.
    "refresh": False,  # A render ran: recompile previewed materials.
    "id_count": -1,  # Materials + node groups: a change means copies may carry helpers.
    "info": None,  # Values of the previewed Geometry Nodes node, drawn in the viewport.
    # Just saved: helpers stay out until the file has changes again, so it does not show as
    # unsaved right after Ctrl+S (putting the helpers back is an edit).
    "paused_after_save": False,
}
PAUSED_LABEL = "Preview Active: paused after saving (click a node to go on)"
# On/off per editor type: always off at start and after opening a file.
_on = {GEOMETRY: False, SHADER: False}
_socket_choice = {}  # (tree session_uid, node name) -> output identifier picked with Alt+Shift+V.
_draw_handle = None


def _report():
    import hr_features
    hr_features.report_error("hr_node_preview")


def is_helper(node):
    return node is not None and MARK in node


# -----------------------------------------------------------------------------
# Picking what to show


def _real_links(socket):
    return [link for link in socket.links if not is_helper(link.to_node) and not link.is_muted]


def _candidate_outputs(node, tree_type):
    if node is None or is_helper(node) or node.bl_idname in SKIP_NODES:
        return []
    allowed = VIEWER_TYPES if tree_type == GEOMETRY else SHADER_TYPES
    return [s for s in node.outputs
            if s.enabled and not s.hide and s.bl_idname != "NodeSocketVirtual" and s.type in allowed]


def _pick_socket(tree, node, tree_type):
    outputs = _candidate_outputs(node, tree_type)
    if not outputs:
        return None
    chosen = _socket_choice.get((tree.session_uid, node.name))
    for s in outputs:
        if s.identifier == chosen:
            return s
    for s in outputs:
        if s.select:
            return s
    for s in outputs:
        if _real_links(s):
            return s
    return outputs[0]


def _label(node, socket):
    name = node.label or node.name
    if len([s for s in node.outputs if s.enabled and not s.hide]) > 1:
        name += " › " + socket.name
    return name


# -----------------------------------------------------------------------------
# Helpers in a tree


def _helpers(tree):
    return [n for n in (tree.nodes.get(NAME_VIEWER), tree.nodes.get(NAME_OUTPUT),
                        tree.nodes.get(NAME_EMISSION)) if is_helper(n)]


def _new_helper(tree, idname, name, near):
    active = tree.nodes.active
    node = tree.nodes.new(idname)
    node[MARK] = 1
    node.name = name
    node.label = "Preview"
    node.select = False
    node.hide = False
    node.parent = None
    if near is not None:
        loc = near.location_absolute
        node.location = (loc.x + near.width + 80.0, loc.y)
    tree.nodes.active = active
    return node


def _stray_scan(tree):
    """Remove helpers that are not ours (pasted or appended copies). Only when nodes were added."""
    uid = tree.session_uid
    count = len(tree.nodes)
    if _state["node_counts"].get(uid) == count:
        return
    _state["node_counts"][uid] = count
    ours = {NAME_VIEWER, NAME_OUTPUT, NAME_EMISSION}
    strays = [n for n in tree.nodes if is_helper(n) and n.name not in ours]
    for n in strays:
        tree.nodes.remove(n)
    if strays:
        _state["node_counts"][uid] = len(tree.nodes)


def _remove_links_to(tree, node):
    for socket in node.inputs:
        for link in list(socket.links):
            tree.links.remove(link)


def _context_for(tree):
    """A (window, area, region) showing this tree, for operators that need a node editor."""
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type != 'NODE_EDITOR':
                continue
            space = area.spaces.active
            if space.edit_tree is not None and space.edit_tree.session_uid == tree.session_uid:
                region = next((r for r in area.regions if r.type == 'WINDOW'), None)
                if region is not None:
                    return window, area, region
    return None


def _activate_viewer(tree, viewer, ctx=None):
    ctx = ctx or _context_for(tree)
    if ctx is None:
        return
    window, area, region = ctx
    with bpy.context.temp_override(window=window, area=area, region=region, node=viewer):
        # undo=False: following the active node must not add undo steps.
        bpy.ops.node.activate_viewer('EXEC_DEFAULT', False)


def clear_tree(tree, ctx=None, restore_viewer=True):
    """Remove every helper and give back what was active before. Returns True if anything changed."""
    helpers = [n for n in tree.nodes if is_helper(n)]
    if not helpers:
        return False
    restore = None
    had_viewer = False
    for n in helpers:
        if n.bl_idname == "GeometryNodeViewer":
            had_viewer = True
            restore = n.get(RESTORE, 0)
        elif n.bl_idname.startswith("ShaderNodeOutput"):
            restore = n.get(RESTORE, "")
    for n in helpers:
        tree.nodes.remove(n)

    if tree.bl_idname == SHADER:
        target = tree.nodes.get(restore) if restore else None
        if target is None or not target.bl_idname.startswith("ShaderNodeOutput"):
            target = next((n for n in tree.nodes if n.bl_idname == "ShaderNodeOutputMaterial"), None)
        if target is not None:
            target.is_active_output = True
    elif had_viewer and restore and restore_viewer:
        # The user had a viewer of their own showing: show it again.
        theirs = [n for n in tree.nodes if n.bl_idname == "GeometryNodeViewer"]
        theirs.sort(key=lambda n: not any(s.is_linked for s in n.inputs))
        if theirs:
            try:
                _activate_viewer(tree, theirs[0], ctx)
            except Exception:
                _report()
    _state["node_counts"].pop(tree.session_uid, None)
    return True


def _all_trees():
    for tree in bpy.data.node_groups:
        yield tree
    for collection in (bpy.data.materials, bpy.data.worlds, bpy.data.lights):
        for data in collection:
            tree = getattr(data, "node_tree", None)
            if tree is not None:
                yield tree


def clear_everywhere(keep=(), restore_viewer=False):
    for tree in list(_all_trees()):
        if tree.session_uid in keep:
            continue
        if tree.library is None and any(is_helper(n) for n in tree.nodes):
            try:
                clear_tree(tree, restore_viewer=restore_viewer)
            except Exception:
                _report()
    _state["managed"] &= set(keep)
    _state["pending"].clear()


def _clear_managed(keep=()):
    gone = _state["managed"] - set(keep)
    if not gone:
        return
    for tree in _all_trees():
        if tree.session_uid in gone:
            clear_tree(tree)
    _state["managed"] -= gone


# -----------------------------------------------------------------------------
# Geometry Nodes


def _geometry_input_source(node):
    for socket in node.inputs:
        if socket.type == 'GEOMETRY' and socket.is_linked:
            link = socket.links[0]
            if not is_helper(link.from_node) and not link.is_muted:
                return link.from_socket
    return None


def _geometry_for_field(socket):
    """The geometry a field output is evaluated on: the geometry going into the first node
    downstream that takes one (e.g. Set Position), else the node's own geometry input."""
    seen = set()
    queue = [link.to_node for link in _real_links(socket)]
    while queue and len(seen) < 50:
        node = queue.pop(0)
        if node.name in seen:
            continue
        seen.add(node.name)
        found = _geometry_input_source(node)
        if found is not None:
            return found
        for out in node.outputs:
            queue.extend(link.to_node for link in _real_links(out))
    return _geometry_input_source(socket.node)


def _sync_geometry(tree, space, ctx):
    node = tree.nodes.active
    socket = _pick_socket(tree, node, GEOMETRY)
    viewer = tree.nodes.get(NAME_VIEWER)
    if viewer is not None and not is_helper(viewer):
        viewer = None
    if socket is None:
        clear_tree(tree, ctx)
        return None

    wanted = []
    if socket.type != 'GEOMETRY':
        geometry = _geometry_for_field(socket)
        if geometry is not None:
            wanted.append(geometry)
    wanted.append(socket)

    if viewer is not None:
        have = [(link.from_node.name, link.from_socket.identifier)
                for s in viewer.inputs for link in s.links]
        if have == [(s.node.name, s.identifier) for s in wanted]:
            return _finish_geometry(node, socket, wanted, ctx)

    if viewer is None:
        viewer = _new_helper(tree, "GeometryNodeViewer", NAME_VIEWER, node)
        # A linked viewer of the user's own was probably showing: show it again afterwards.
        viewer[RESTORE] = int(any(
            n.bl_idname == "GeometryNodeViewer" and not is_helper(n) and not n.mute and
            any(s.is_linked for s in n.inputs) for n in tree.nodes))
    else:
        loc = node.location_absolute
        viewer.location = (loc.x + node.width + 80.0, loc.y)

    _remove_links_to(tree, viewer)
    viewer.viewer_items.clear()
    for source in wanted:
        extend = next((s for s in viewer.inputs if s.bl_idname == "NodeSocketVirtual"), None)
        if extend is None:
            break
        tree.links.new(source, extend, verify_limits=True, handle_dynamic_sockets=True)
    viewer.mute = False
    _activate_viewer(tree, viewer, ctx)
    return _finish_geometry(node, socket, wanted, ctx)


def _value_text(socket):
    """The socket's value as Blender's socket tooltip shows it, in one short line."""
    try:
        text = socket.hr_inspect_value()  # fork C++ (rna_node_socket.cc); needs a node editor.
    except Exception:
        return "?"
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if any(line.startswith("Field depending on") for line in lines):
        inputs = [line.lstrip("\u2022 ").strip() for line in lines if line.startswith("\u2022")]
        return "Field of " + ", ".join(inputs) if inputs else "Field"
    values = [line for line in lines if not line.startswith("Type:")]
    values = [line[len("Value:"):].strip() if line.startswith("Value:") else line for line in values]
    if not values:
        return "?"
    if values[0].startswith("Unknown"):
        return "not evaluated"
    return "  ".join(values)


def _finish_geometry(node, socket, wanted, ctx):
    """Values for the viewport: the inputs and the result of a node that gives a value."""
    if socket.type == 'GEOMETRY':
        _state["info"] = None
        return _label(node, socket)
    window, area, region = ctx
    with bpy.context.temp_override(window=window, area=area, region=region):
        inputs = [(s.name, _value_text(s)) for s in node.inputs
                  if s.enabled and not s.hide and s.bl_idname != "NodeSocketVirtual" and
                  s.type in VIEWER_TYPES and s.type != 'GEOMETRY']
        result = _value_text(socket)
    _state["info"] = {
        "title": node.label or node.name,
        "inputs": inputs,
        "result_name": socket.name,
        "result": result,
        # A field shown as colors on geometry: keep the values small and out of the way.
        "centered": len(wanted) == 1,
    }
    return _label(node, socket)


# -----------------------------------------------------------------------------
# Shader


def _engine_target(scene):
    engine = scene.render.engine
    if engine == 'CYCLES':
        return 'CYCLES'
    if engine.startswith('BLENDER_EEVEE'):
        return 'EEVEE'
    return 'ALL'


def _shader_state(tree):
    """What the helper output currently shows: (node name, socket identifier, target) or None."""
    out = tree.nodes.get(NAME_OUTPUT)
    if out is None or not is_helper(out) or not out.is_active_output:
        return None
    for socket in out.inputs:
        for link in socket.links:
            src = link.from_node
            if is_helper(src):
                for s in src.inputs:
                    for inner in s.links:
                        return (inner.from_node.name, inner.from_socket.identifier, out.target)
                return None
            return (src.name, link.from_socket.identifier, out.target)
    return None


def _sync_shader(tree, scene):
    node = tree.nodes.active
    socket = _pick_socket(tree, node, SHADER)
    if socket is None:
        clear_tree(tree)
        _state["pending"].pop(tree.session_uid, None)
        return None

    target = _engine_target(scene)
    wanted = (node.name, socket.identifier, target)
    if _shader_state(tree) == wanted:
        _state["pending"].pop(tree.session_uid, None)
        return _label(node, socket)

    # Wait until the clicking stops: every change recompiles the material.
    now = time.monotonic()
    pending = _state["pending"].get(tree.session_uid)
    if pending is None or pending[0] != wanted:
        _state["pending"][tree.session_uid] = (wanted, now)
        if _shader_state(tree) is not None:
            return _state["label"]
    elif now - pending[1] < SHADER_DELAY:
        return _state["label"]
    _state["pending"].pop(tree.session_uid, None)

    out = tree.nodes.get(NAME_OUTPUT)
    if out is None or not is_helper(out):
        current = next((n for n in tree.nodes
                        if n.bl_idname == "ShaderNodeOutputMaterial" and n.is_active_output), None)
        out = _new_helper(tree, "ShaderNodeOutputMaterial", NAME_OUTPUT, node)
        out[RESTORE] = current.name if current is not None else ""
    out.target = target
    _remove_links_to(tree, out)

    emission = tree.nodes.get(NAME_EMISSION)
    if socket.type == 'SHADER':
        if emission is not None and is_helper(emission):
            tree.nodes.remove(emission)
        to = out.inputs["Volume"] if socket.name == "Volume" else out.inputs["Surface"]
        tree.links.new(socket, to)
    else:
        if emission is None or not is_helper(emission):
            emission = _new_helper(tree, "ShaderNodeEmission", NAME_EMISSION, node)
        _remove_links_to(tree, emission)
        emission.inputs["Strength"].default_value = 1.0
        tree.links.new(socket, emission.inputs["Color"])
        tree.links.new(emission.outputs[0], out.inputs["Surface"])
    out.is_active_output = True
    return _label(node, socket)


# -----------------------------------------------------------------------------
# The loop


def _editable(tree, owner):
    for data in (tree, owner):
        if data is None:
            continue
        if data.library is not None or not getattr(data, "is_editable", True):
            return False
    return True


def _sync_all():
    if bpy.app.is_job_running('RENDER'):
        return
    if _state["paused_after_save"]:
        if not bpy.data.is_dirty:
            if _state["label"] != PAUSED_LABEL or _state["info"] is not None:
                _state["label"] = PAUSED_LABEL
                _state["info"] = None
                _redraw_views()
            return
        _state["paused_after_save"] = False
    seen = set()
    label = ""
    info = _state["info"]
    _state["info"] = None
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type != 'NODE_EDITOR':
                continue
            space = area.spaces.active
            tree = space.edit_tree
            if tree is None or not _on.get(space.tree_type, False):
                continue
            if not space.overlay.show_overlays:
                # Overlays off pauses the preview for this editor: the tree goes back to normal
                # (next lines skip it, so it is cleaned) and comes back when overlays are on.
                continue
            region = next((r for r in area.regions if r.type == 'WINDOW'), None)
            if region is None:
                continue
            if space.tree_type == GEOMETRY:
                if getattr(space, "node_tree_sub_type", 'MODIFIER') == 'TOOL':
                    continue
                if not _editable(tree, None):
                    label = label or "Preview Active: linked node tree"
                    continue
                tree_label = None
                if tree.session_uid not in seen:
                    _stray_scan(tree)
                    tree_label = _sync_geometry(tree, space, (window, area, region))
            else:
                material = space.id
                if space.shader_type != 'OBJECT' or not isinstance(material, bpy.types.Material):
                    continue
                if not _editable(space.node_tree, material):
                    label = label or "Preview Active: linked material"
                    continue
                if tree != space.node_tree:
                    label = label or "Preview Active: not inside node groups yet"
                    continue
                tree_label = None
                if tree.session_uid not in seen:
                    _stray_scan(tree)
                    tree_label = _sync_shader(tree, window.scene)
            seen.add(tree.session_uid)
            for n in _helpers(tree):
                if n.select:
                    n.select = False
            if tree_label and not label:
                label = "Preview: " + tree_label
    # Trees no longer shown, or left by going in or out of a group: back to normal.
    _clear_managed(keep=seen)
    # A copied material or node group carries the helpers along: clean the copy.
    id_count = len(bpy.data.materials) + len(bpy.data.node_groups)
    if id_count != _state["id_count"]:
        _state["id_count"] = id_count
        clear_everywhere(keep=seen)
    _state["managed"] |= {uid for uid in seen}
    if _state["refresh"]:
        _state["refresh"] = False
        for tree in _all_trees():
            if tree.session_uid in seen and tree.bl_idname == SHADER:
                tree.update_tag()
    if label != _state["label"] or info != _state["info"]:
        _state["label"] = label
        _redraw_views()


def _tick():
    if not any(_on.values()):
        return None
    try:
        _sync_all()
    except Exception:
        _report()
    return TICK


def _redraw_views():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type in {'VIEW_3D', 'NODE_EDITOR'}:
                area.tag_redraw()


def set_on(tree_type, on):
    """Turn preview on or off for one editor type (GEOMETRY or SHADER); None means both."""
    for t in ([tree_type] if tree_type else list(_on)):
        _on[t] = on
    if on:
        _state["paused_after_save"] = False
    if any(_on.values()):
        # Trees of a type that was just turned off are cleaned by the next tick.
        _state["id_count"] = -1
        if not bpy.app.timers.is_registered(_tick):
            bpy.app.timers.register(_tick, first_interval=0.0, persistent=True)
    else:
        _state["label"] = ""
        _state["info"] = None
        _state["paused_after_save"] = False
        _clear_managed()
        _state["pending"].clear()
    _redraw_views()


# -----------------------------------------------------------------------------
# Operators and UI


def _editor_poll(context):
    space = context.space_data
    return (space is not None and space.type == 'NODE_EDITOR' and
            space.tree_type in {GEOMETRY, SHADER} and space.edit_tree is not None)


class NODE_OT_hr_preview_active(Operator):
    """Show the active node's result in the viewport, as if the nodes after it were muted. \
Nothing in the node tree changes"""
    bl_idname = "node.hr_preview_active"
    bl_label = "Preview Active"
    # No UNDO: turning preview on or off is not an edit.

    @classmethod
    def poll(cls, context):
        return _editor_poll(context)

    def execute(self, context):
        tree_type = context.space_data.tree_type
        set_on(tree_type, not _on[tree_type])
        return {'FINISHED'}


class NODE_OT_hr_preview_next_output(Operator):
    """Preview the next output of the active node"""
    bl_idname = "node.hr_preview_next_output"
    bl_label = "Preview Next Output"

    @classmethod
    def poll(cls, context):
        return (_editor_poll(context) and _on[context.space_data.tree_type] and
                context.space_data.edit_tree.nodes.active)

    def execute(self, context):
        space = context.space_data
        tree = space.edit_tree
        node = tree.nodes.active
        outputs = _candidate_outputs(node, space.tree_type)
        if len(outputs) < 2:
            return {'CANCELLED'}
        current = _pick_socket(tree, node, space.tree_type)
        index = next((i for i, s in enumerate(outputs) if s == current), -1)
        _socket_choice[(tree.session_uid, node.name)] = outputs[(index + 1) % len(outputs)].identifier
        _sync_all()
        return {'FINISHED'}


def draw_overlay(_panel, context, col):
    """Checkbox in the node editor's Overlays popover (hook in bl_ui/space_node.py)."""
    if not _editor_poll(context):
        return
    # Drawn exactly like Blender's own rows in this popover (col.prop of a boolean).
    col.separator()
    col.prop(context.window_manager, "hr_preview_active", text="Preview Active")


def _prop_get(_self):
    space = bpy.context.space_data
    tree_type = getattr(space, "tree_type", None)
    return bool(_on.get(tree_type, False))


def _prop_set(_self, value):
    space = bpy.context.space_data
    tree_type = getattr(space, "tree_type", None)
    if tree_type in _on and _on[tree_type] != bool(value):
        set_on(tree_type, bool(value))


def _overlay_funcs():
    cls = bpy.types.NODE_PT_overlay
    if not hasattr(cls, "hr_draw_funcs"):
        cls.hr_draw_funcs = []
    return cls.hr_draw_funcs


def _text(font, text, x, y, size, color, align='LEFT'):
    import blf
    blf.size(font, size)
    blf.color(font, *color)
    width = blf.dimensions(font, text)[0]
    if align == 'CENTER':
        x -= width / 2
    elif align == 'RIGHT':
        x -= width
    blf.position(font, x, y, 0.0)
    blf.draw(font, text)
    return width


def _draw_values(info, region, scale):
    """Inputs and result of the previewed node, big in the middle of the view (or small in the
    bottom left when the result is a field shown on geometry)."""
    font = 0
    white = (1.0, 1.0, 1.0, 0.95)
    dim = (0.75, 0.75, 0.75, 0.85)
    accent = (1.0, 0.75, 0.3, 1.0)
    if info["centered"]:
        cx = region.width / 2
        y = region.height / 2 + (len(info["inputs"]) * 26 + 40) * scale / 2
        _text(font, info["title"], cx, y, 15 * scale, dim, 'CENTER')
        y -= 34 * scale
        for name, value in info["inputs"]:
            _text(font, name, cx - 12 * scale, y, 18 * scale, dim, 'RIGHT')
            _text(font, value, cx + 12 * scale, y, 18 * scale, white)
            y -= 26 * scale
        y -= 52 * scale
        _text(font, info["result"], cx, y, 48 * scale, accent, 'CENTER')
        y -= 24 * scale
        _text(font, info["result_name"], cx, y, 14 * scale, dim, 'CENTER')
    else:
        x = 16 * scale
        y = 40 * scale + len(info["inputs"]) * 20 * scale
        _text(font, info["result_name"] + ": " + info["result"], x, y, 16 * scale, accent)
        for name, value in info["inputs"]:
            y -= 20 * scale
            _text(font, name + ": " + value, x, y, 13 * scale, white)


def _draw_viewport_label():
    if not any(_on.values()):
        return
    try:
        _draw_viewport_text()
    except Exception:
        _report()


def _draw_viewport_text():
    import blf
    context = bpy.context
    region = context.region
    scale = context.preferences.system.ui_scale
    font = 0
    blf.enable(font, blf.SHADOW)
    blf.shadow(font, 3, 0.0, 0.0, 0.0, 0.8)
    if _state["label"]:
        _text(font, _state["label"], 16.0 * scale, 14.0 * scale, 12.0 * scale, (1.0, 0.75, 0.3, 0.9))
    info = _state["info"]
    if info and region is not None:
        _draw_values(info, region, scale)
    blf.disable(font, blf.SHADOW)


# -----------------------------------------------------------------------------
# Never save, render or keep a preview by accident


@persistent
def _on_save_pre(*_args):
    # A saved file must never carry the preview: the helpers come back on the next tick.
    try:
        clear_everywhere()
    except Exception:
        _report()


@persistent
def _on_save_post(*_args):
    # Wait for the next change (a click on a node, an edit) before showing the preview again.
    if any(_on.values()):
        _state["paused_after_save"] = True


@persistent
def _on_load_post(*_args):
    # Files saved by a crash, autosave or another tool can hold helpers: always clean up.
    try:
        _socket_choice.clear()
        _state["node_counts"].clear()
        clear_everywhere()
        # Preview is always off in a file that was just opened.
        if any(_on.values()):
            set_on(None, False)
    except Exception:
        _report()


@persistent
def _on_undo_post(*_args):
    try:
        _state["node_counts"].clear()
        # Keep the helpers of trees that are being previewed; the tick re-syncs them.
        clear_everywhere(keep=set(_state["managed"]) if any(_on.values()) else ())
    except Exception:
        _report()


@persistent
def _on_render_end(*_args):
    # Runs in the render thread: only set a flag; the tick recompiles previewed materials.
    _state["refresh"] = True


_handlers = (
    ("save_pre", _on_save_pre),
    ("save_post", _on_save_post),
    ("load_post", _on_load_post),
    ("undo_post", _on_undo_post),
    ("redo_post", _on_undo_post),
    ("render_complete", _on_render_end),
    ("render_cancel", _on_render_end),
)

classes = (
    NODE_OT_hr_preview_active,
    NODE_OT_hr_preview_next_output,
)

addon_keymaps = []


def _register():
    global _draw_handle
    for cls in classes:
        bpy.utils.register_class(cls)
    # Checkbox state for the Overlays popover: reads and sets the state of the editor it is in.
    bpy.types.WindowManager.hr_preview_active = BoolProperty(
        name="Preview Active",
        description="Show the active node's result in the viewport, as if the nodes after it "
        "were muted. Nothing in the node tree changes (Alt+V)",
        get=_prop_get, set=_prop_set, options={'SKIP_SAVE'})
    _overlay_funcs().insert(0, draw_overlay)
    for name, fn in _handlers:
        getattr(bpy.app.handlers, name).append(fn)
    _draw_handle = bpy.types.SpaceView3D.draw_handler_add(_draw_viewport_label, (), 'WINDOW', 'POST_PIXEL')
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name="Node Editor", space_type='NODE_EDITOR')
        kmi = km.keymap_items.new(NODE_OT_hr_preview_active.bl_idname, 'V', 'PRESS', alt=True)
        addon_keymaps.append((km, kmi))
        kmi = km.keymap_items.new(NODE_OT_hr_preview_next_output.bl_idname, 'V', 'PRESS', alt=True, shift=True)
        addon_keymaps.append((km, kmi))


def _unregister():
    global _draw_handle
    set_on(None, False)
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()
    if _draw_handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_draw_handle, 'WINDOW')
        _draw_handle = None
    for name, fn in _handlers:
        handlers = getattr(bpy.app.handlers, name)
        if fn in handlers:
            handlers.remove(fn)
    if draw_overlay in _overlay_funcs():
        _overlay_funcs().remove(draw_overlay)
    del bpy.types.WindowManager.hr_preview_active
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


# On/off switch and error capture (Preferences › Add-ons › Brew Features).
import hr_features  # noqa: E402

register, unregister = hr_features.gate("hr_node_preview", _register, _unregister)
