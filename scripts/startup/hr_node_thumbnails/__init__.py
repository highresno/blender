# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_node_thumbnails. Node Previews (Alt+H in the Geometry Nodes and Shader editors, checkbox in Overlays,
# just above Blender's own Previews and Flat | 3D). Shows each node's result above it. Shader:
# Blender's own (experimental) shader node previews on every node. Geometry Nodes: one row in
# Blender's info frame above every node, with an eye icon, above Timings (a value, a field, or
# "Mesh: 482 verts, 960 faces"), read with NodeSocket.hr_inspect_value() (fork C++ of
# hr_node_preview) and passed to the fork C++ in node_draw.cc as the custom property
# "hr_thumb_text", which is removed before saving. Off at start, per editor type, never
# saved in files. See docs/features/hr_node_thumbnails.md.

import json
import os

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty
from bpy.types import Operator

FEATURE = "hr_node_thumbnails"
GEOMETRY = 'GeometryNodeTree'
SHADER = 'ShaderNodeTree'
MARK = "hr_thumb"  # Custom property on shader nodes whose preview flag we turned on.
TICK = 0.25  # Seconds between checks while on.
TEXT_PROP = "hr_thumb_text"  # Custom property on Geometry Nodes nodes: the text to show.

# Nodes without a result of their own.
SKIP_NODES = {
    "NodeFrame", "NodeReroute", "NodeGroupOutput", "GeometryNodeViewer",
    "ShaderNodeOutputMaterial", "ShaderNodeOutputWorld", "ShaderNodeOutputLight",
    "ShaderNodeOutputAOV", "ShaderNodeOutputLineStyle",
}

# On/off per editor type: always off at start and after opening a file.
_on = {GEOMETRY: False, SHADER: False}
_managed = set()  # session_uid of shader trees whose preview flags we turned on.
_text_trees = set()  # session_uid of Geometry Nodes trees whose nodes carry TEXT_PROP.
# Just saved: previews stay out until the file has changes again, so it does not show as unsaved
# right after Ctrl+S (putting the flags and texts back is an edit).
_paused = {"after_save": False}


def _report():
    import hr_features
    hr_features.report_error(FEATURE)


# -----------------------------------------------------------------------------
# Shader: Blender's own node previews


def _state_path():
    return os.path.join(bpy.utils.user_resource('CONFIG'), FEATURE + ".json")


def _set_pref_flag(we_turned_it_on):
    """Remember in the config folder that we switched the experimental preference on, so it can be
    switched back even after a crash or a quit while on."""
    path = _state_path()
    try:
        if we_turned_it_on:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"turned_on_shader_node_previews": True}, f)
        elif os.path.exists(path):
            os.remove(path)
    except OSError:
        _report()


def _pref_flag():
    try:
        with open(_state_path(), encoding="utf-8") as f:
            return bool(json.load(f).get("turned_on_shader_node_previews"))
    except (OSError, ValueError):
        return False


def _ensure_shader_pref(on):
    experimental = bpy.context.preferences.experimental
    if on:
        if not experimental.use_shader_node_previews:
            experimental.use_shader_node_previews = True
            _set_pref_flag(True)
    elif _pref_flag():
        experimental.use_shader_node_previews = False
        _set_pref_flag(False)


def _wants_preview(node):
    return (node.bl_idname not in SKIP_NODES and "hr_preview" not in node and
            any(s.enabled and not s.hide for s in node.outputs))


def _apply_shader(tree):
    for node in tree.nodes:
        if not node.show_preview and _wants_preview(node):
            node.show_preview = True
            node[MARK] = 1


def restore_tree(tree):
    for node in tree.nodes:
        if MARK in node:
            node.show_preview = False
            del node[MARK]


def _all_shader_trees():
    for collection in (bpy.data.materials, bpy.data.worlds, bpy.data.lights):
        for data in collection:
            tree = getattr(data, "node_tree", None)
            if tree is not None:
                yield tree
    for tree in bpy.data.node_groups:
        if tree.bl_idname == SHADER:
            yield tree


def restore_everywhere(keep=()):
    for tree in _all_shader_trees():
        if tree.session_uid in keep or tree.library is not None:
            continue
        if any(MARK in n for n in tree.nodes):
            restore_tree(tree)
    _managed.intersection_update(keep)


def _shader_spaces():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'NODE_EDITOR':
                space = area.spaces.active
                if space.tree_type == SHADER and space.edit_tree is not None:
                    yield space


def _sync_shader():
    seen = set()
    if _on[SHADER]:
        for space in _shader_spaces():
            tree = space.edit_tree
            if tree.library is not None or tree.session_uid in seen:
                continue
            if not space.overlay.show_previews:
                space.overlay.show_previews = True
            _apply_shader(tree)
            seen.add(tree.session_uid)
    gone = _managed - seen
    if gone:
        for tree in _all_shader_trees():
            if tree.session_uid in gone:
                restore_tree(tree)
    _managed.clear()
    _managed.update(seen)


def _tick():
    if not any(_on.values()):
        return None
    if _paused["after_save"]:
        if not bpy.data.is_dirty:
            return TICK
        _paused["after_save"] = False
    try:
        _sync_shader()
    except Exception:
        _report()
    try:
        _sync_geometry()
    except Exception:
        _report()
    return TICK


def set_on(tree_type, on):
    """Turn Node Previews on or off for one editor type; None means both."""
    for t in ([tree_type] if tree_type else list(_on)):
        _on[t] = on
    if on:
        _paused["after_save"] = False
    try:
        _ensure_shader_pref(_on[SHADER])
        if not _on[SHADER]:
            _sync_shader()
        if not _on[GEOMETRY]:
            _sync_geometry()
    except Exception:
        _report()
    if any(_on.values()) and not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=0.0, persistent=True)
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'NODE_EDITOR':
                area.tag_redraw()


# -----------------------------------------------------------------------------
# Geometry Nodes: one line of text above every node


def _main_output(node):
    outputs = [s for s in node.outputs
               if s.enabled and not s.hide and s.bl_idname != "NodeSocketVirtual"]
    if not outputs:
        return None
    for s in outputs:
        if any(not link.is_muted and "hr_preview" not in link.to_node for link in s.links):
            return s
    return outputs[0]


def short_text(text):
    """One short line from the value part of a socket tooltip, or None if not evaluated."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return None
    bullets = [line.lstrip("• ").strip() for line in lines if line.startswith("•")]
    if lines[0].startswith("Field depending on"):
        return "Field of " + ", ".join(bullets) if bullets else "Field"
    if lines[0].startswith("Geometry components"):
        parts = []
        for b in bullets:
            if b.startswith("Mesh:"):
                # "Mesh: 8 vertices, 12 edges, 6 faces" -> "Mesh: 8 verts, 6 faces"
                counts = [c.strip() for c in b[len("Mesh:"):].split(",")]
                verts = next((c.split()[0] for c in counts if c.endswith("vertices")), "?")
                faces = next((c.split()[0] for c in counts if c.endswith("faces")), "?")
                parts.append("Mesh: {} verts, {} faces".format(verts, faces))
            elif not b.startswith("Edit:"):
                parts.append(b)
        return " | ".join(parts) if parts else "Empty"
    values = [line for line in lines if not line.startswith("Type:")]
    values = [line[len("Value:"):].strip() if line.startswith("Value:") else line for line in values]
    if not values or values[0].startswith("Unknown"):
        return None
    if values[0] == "None" and any(line == "Type: Geometry Set" for line in lines):
        return "Empty"
    return "  ".join(values)


def _node_texts(tree):
    """{node name: short text} for every node with a result. Needs a node editor showing the tree
    in the context (hr_inspect_value reads the values that editor logged)."""
    texts = {}
    for node in tree.nodes:
        if node.bl_idname in SKIP_NODES or "hr_preview" in node:
            continue
        socket = _main_output(node)
        if socket is None:
            continue
        try:
            text = short_text(socket.hr_inspect_value())  # fork C++ of hr_node_preview.
        except Exception:
            text = None
        if text:
            texts[node.name] = text
    return texts


def _write_texts(tree, texts):
    """Put each text on its node as TEXT_PROP; Blender's info frame above the node shows it (fork
    C++ in node_draw.cc). Writes only what changed, so nothing redraws without need."""
    changed = False
    for node in tree.nodes:
        text = texts.get(node.name)
        if text is None:
            if TEXT_PROP in node:
                del node[TEXT_PROP]
                changed = True
        elif node.get(TEXT_PROP) != text:
            node[TEXT_PROP] = text
            changed = True
    return changed


def clear_texts(tree):
    for node in tree.nodes:
        if TEXT_PROP in node:
            del node[TEXT_PROP]


def clear_texts_everywhere(keep=()):
    for tree in bpy.data.node_groups:
        if tree.bl_idname != GEOMETRY or tree.session_uid in keep or tree.library is not None:
            continue
        if any(TEXT_PROP in n for n in tree.nodes):
            clear_texts(tree)
    _text_trees.intersection_update(keep)


def _sync_geometry():
    seen = set()
    if _on[GEOMETRY]:
        wm = bpy.context.window_manager
        for window in wm.windows:
            for area in window.screen.areas:
                if area.type != 'NODE_EDITOR':
                    continue
                space = area.spaces.active
                tree = space.edit_tree
                if space.tree_type != GEOMETRY or tree is None or tree.library is not None:
                    continue
                if tree.session_uid in seen:
                    continue
                region = next((r for r in area.regions if r.type == 'WINDOW'), None)
                if region is None:
                    continue
                with bpy.context.temp_override(window=window, area=area, region=region,
                                               space_data=space):
                    texts = _node_texts(tree)
                if _write_texts(tree, texts):
                    area.tag_redraw()
                seen.add(tree.session_uid)
    gone = _text_trees - seen
    if gone:
        for tree in bpy.data.node_groups:
            if tree.session_uid in gone:
                clear_texts(tree)
    _text_trees.clear()
    _text_trees.update(seen)


# -----------------------------------------------------------------------------
# Operators and UI


def _editor_poll(context):
    space = context.space_data
    return (space is not None and space.type == 'NODE_EDITOR' and
            space.tree_type in {GEOMETRY, SHADER} and space.edit_tree is not None)


class NODE_OT_hr_node_previews(Operator):
    """Show each node's result above it (Shader: a picture, Geometry Nodes: its value). \
Nothing in the node tree changes"""
    bl_idname = "node.hr_node_previews"
    bl_label = "Node Previews"
    # No UNDO: turning previews on or off is not an edit.

    @classmethod
    def poll(cls, context):
        return _editor_poll(context)

    def execute(self, context):
        tree_type = context.space_data.tree_type
        set_on(tree_type, not _on[tree_type])
        return {'FINISHED'}


def draw_overlay(_panel, context, col):
    """Checkbox in the node editor's Overlays popover (hook of hr_node_preview in
    bl_ui/space_node.py). In Shader it sits just above Blender's own Previews and Flat | 3D."""
    if not _editor_poll(context):
        return
    # Drawn exactly like Blender's own rows in this popover (col.prop of a boolean).
    col.prop(context.window_manager, "hr_node_previews", text="Node Previews")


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


# -----------------------------------------------------------------------------
# Never save previews in a file


@persistent
def _on_save_pre(*_args):
    try:
        restore_everywhere()  # The next tick turns them on again.
        clear_texts_everywhere()
    except Exception:
        _report()


@persistent
def _on_save_post(*_args):
    # Wait for the next change (a click on a node, an edit) before showing the previews again.
    if any(_on.values()):
        _paused["after_save"] = True


@persistent
def _on_load_post(*_args):
    try:
        _managed.clear()
        _text_trees.clear()
        restore_everywhere()
        clear_texts_everywhere()
        if any(_on.values()):
            set_on(None, False)  # Always off in a file that was just opened.
    except Exception:
        _report()


@persistent
def _on_undo_post(*_args):
    # Undo can bring back preview flags or texts from a step taken while Node Previews was on.
    # Clean them where it is off now; trees still shown are re-synced by the tick.
    try:
        restore_everywhere(keep=set(_managed) if _on[SHADER] else ())
        clear_texts_everywhere(keep=set(_text_trees) if _on[GEOMETRY] else ())
    except Exception:
        _report()


_handlers = (
    ("save_pre", _on_save_pre),
    ("save_post", _on_save_post),
    ("load_post", _on_load_post),
    ("undo_post", _on_undo_post),
    ("redo_post", _on_undo_post),
)

classes = (
    NODE_OT_hr_node_previews,
)

addon_keymaps = []


def _register():
    for cls in classes:
        bpy.utils.register_class(cls)
    # Checkbox state for the Overlays popover: reads and sets the state of the editor it is in.
    bpy.types.WindowManager.hr_node_previews = BoolProperty(
        name="Node Previews",
        description="Show each node's result above it: a picture in Shader, the value in "
        "Geometry Nodes (Alt+H)",
        get=_prop_get, set=_prop_set, options={'SKIP_SAVE'})
    _overlay_funcs().append(draw_overlay)
    for name, fn in _handlers:
        getattr(bpy.app.handlers, name).append(fn)
    # Off at start: give back the experimental preference if a previous session left it on.
    _ensure_shader_pref(False)
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name="Node Editor", space_type='NODE_EDITOR')
        kmi = km.keymap_items.new(NODE_OT_hr_node_previews.bl_idname, 'H', 'PRESS', alt=True)
        addon_keymaps.append((km, kmi))


def _unregister():
    set_on(None, False)
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()
    for name, fn in _handlers:
        handlers = getattr(bpy.app.handlers, name)
        if fn in handlers:
            handlers.remove(fn)
    if draw_overlay in _overlay_funcs():
        _overlay_funcs().remove(draw_overlay)
    del bpy.types.WindowManager.hr_node_previews
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


import hr_features  # noqa: E402

register, unregister = hr_features.gate("hr_node_thumbnails", _register, _unregister)
