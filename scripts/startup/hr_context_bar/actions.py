# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_context_bar. What a button does and how it is drawn: operator, menu, a real field
# (Blender's own button for a property of the selected thing) or one of Magnus's scripts.
# Also turns an item picked in F3 (pick mode, C++ in interface_template_search_menu_hr_cb.hh)
# into a button. See docs/features/hr_context_bar.md.

import ast
import re

import bpy

from . import icons, scripts
from .context import main_region

__all__ = ("OWNERS", "resolve_prop", "draw_slot", "run", "description", "spec_from_pick",
           "slot_polls")


def _active_material(context):
    ob = context.active_object
    return ob.active_material if ob else None


def _object_data(context):
    ob = context.active_object
    return ob.data if ob else None


# Owner names a property button can live on, read from the context the bar is drawn in.
OWNERS = {
    "object": lambda c: c.active_object,
    "object.data": _object_data,
    "space": lambda c: c.space_data,
    "scene": lambda c: c.scene,
    "tool": lambda c: c.scene.tool_settings if c.scene else None,
    "render": lambda c: c.scene.render if c.scene else None,
    "world": lambda c: c.scene.world if c.scene else None,
    "node": lambda c: getattr(c, "active_node", None),
    "node_tree": lambda c: getattr(c.space_data, "edit_tree", None),
    "material": _active_material,
    "wm": lambda c: c.window_manager,
    "workspace": lambda c: c.workspace,
}

# ID types (as the C++ pick hook names them) that mean "the active object's data".
_OBJECT_DATA_TYPES = {
    "Mesh", "Curve", "Lattice", "Camera", "Light", "Armature", "Metaball", "GreasePencil",
    "PointCloud", "Curves", "Volume", "Speaker", "LightProbe",
}
_ID_COLLECTIONS = {
    "Object": "objects", "Mesh": "meshes", "Curve": "curves", "Material": "materials",
    "Image": "images", "Texture": "textures", "World": "worlds", "Camera": "cameras",
    "Light": "lights", "Collection": "collections", "NodeTree": "node_groups",
    "Scene": "scenes", "Brush": "brushes",
}


def resolve_prop(context, spec):
    """(struct, property identifier) for a property button, or (None, None)."""
    owner = spec.get("prop", "")
    try:
        if owner.startswith("id:"):
            _, coll, name = owner.split(":", 2)
            struct = getattr(bpy.data, coll).get(name)
        else:
            getter = OWNERS.get(owner)
            struct = getter(context) if getter else None
        path = spec.get("path", "")
        if struct is not None and path:
            struct = struct.path_resolve(path)
    except Exception:
        return None, None
    prop = spec.get("p", "")
    if struct is None or not hasattr(struct, "bl_rna") or prop not in struct.bl_rna.properties:
        return None, None
    return struct, prop


def _op_func(spec):
    try:
        module, name = spec["op"].split(".", 1)
        return getattr(getattr(bpy.ops, module), name)
    except (KeyError, ValueError, AttributeError):
        return None


def slot_polls(context, slots):
    """Whether each operator button can run now (checked in the editor's main region)."""
    out = [True] * len(slots)
    region = main_region(context.area)
    try:
        with context.temp_override(region=region):
            for i, (spec, _touched) in enumerate(slots):
                if spec and "op" in spec:
                    func = _op_func(spec)
                    try:
                        out[i] = bool(func and func.poll())
                    except Exception:
                        out[i] = False
    except Exception:
        pass
    return out


def _field_width(struct, prop, show_text):
    rna = struct.bl_rna.properties[prop]
    if rna.type in {'FLOAT', 'INT'}:
        if getattr(rna, "array_length", 0) and rna.subtype in {'COLOR', 'COLOR_GAMMA'}:
            return 4 if not show_text else 6
        return 4.5 if not show_text else 7
    if rna.type == 'ENUM':
        return 4 if not show_text else 7
    if rna.type in {'POINTER', 'STRING'}:
        return 7 if not show_text else 9
    return 0


def draw_slot(layout, context, slot, spec, can_run):
    """Draw one button (the layout is a row of its own)."""
    show_text = not spec.get("ht")
    text = spec.get("t", "") if show_text else ""
    icon = icons.icon_kwargs(spec)
    if "prop" in spec:
        struct, prop = resolve_prop(context, spec)
        if struct is not None:
            rna = struct.bl_rna.properties[prop]
            width = _field_width(struct, prop, show_text)
            if width:
                layout.ui_units_x = width
            if "v" in spec and rna.type == 'ENUM':
                layout.prop_enum(struct, prop, spec["v"], text=text, **icon)
            elif rna.type == 'BOOLEAN':
                layout.prop(struct, prop, text=text, toggle=True, index=spec.get("n", -1), **icon)
            else:
                layout.prop(struct, prop, text=text, index=spec.get("n", -1), **icon)
            return
        can_run = False
    layout.enabled = can_run
    layout.operator("hr_context_bar.run", text=text, **icon).slot = slot


def run(context, spec):
    """Run a button in the editor's main region. Returns an error text or ''."""
    region = main_region(context.area)
    with context.temp_override(region=region):
        if "op" in spec:
            func = _op_func(spec)
            if func is None:
                return "Operator not found: " + spec.get("op", "")
            if not func.poll():
                return "Can't run \"%s\" here" % spec.get("t", spec["op"])
            func(spec.get("x", 'INVOKE_DEFAULT'), **spec.get("a", {}))
        elif "menu" in spec:
            if not hasattr(bpy.types, spec["menu"]):
                return "Menu not found: " + spec["menu"]
            bpy.ops.wm.call_menu(name=spec["menu"])
        elif "script" in spec:
            return scripts.run(context, spec["script"])
        elif "prop" in spec:
            # A property button whose owner is missing draws as this operator, disabled.
            return "Nothing to change here"
    return ""


def description(spec):
    if spec is None:
        return ""
    text = spec.get("t", "")
    if spec.get("d"):
        return "%s\n%s" % (text, spec["d"])
    if "op" in spec:
        func = _op_func(spec)
        try:
            return "%s\n%s" % (text, func.get_rna_type().description) if func else text
        except Exception:
            return text
    if "menu" in spec:
        menu = getattr(bpy.types, spec["menu"], None)
        label = getattr(menu, "bl_label", "") if menu else ""
        return "%s\nOpens the %s menu" % (text, label) if label else text
    if "script" in spec:
        return "%s\nRuns the script %s" % (text, spec["script"])
    return text


# ---------------------------------------------------------------------------
# F3 pick mode

def _parse_op(call):
    """'bpy.ops.mesh.merge(type=\'CENTER\')' -> ('mesh.merge', {'type': 'CENTER'})."""
    try:
        node = ast.parse(call.strip(), mode="eval").body
    except SyntaxError:
        return None, {}
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return None, {}
    names = []
    func = node.func
    while isinstance(func, ast.Attribute):
        names.append(func.attr)
        func = func.value
    if isinstance(func, ast.Name):
        names.append(func.id)
    names.reverse()
    if len(names) != 4 or names[:2] != ["bpy", "ops"]:
        return None, {}
    args = {}
    for kw in node.keywords:
        try:
            args[kw.arg] = ast.literal_eval(kw.value)
        except ValueError:
            pass
    return "%s.%s" % (names[2], names[3]), args


_SPACE_PATH = re.compile(r"^areas\[\d+\]\.spaces\[\d+\]\.?")
_NODE_PATH = re.compile(r"^nodes\[\"(?:[^\"\\]|\\.)*\"\]\.?")


def _prop_owner(id_type, id_name, struct_path):
    """Map the owner of a picked property to an owner name that follows the selection."""
    if id_type == "Screen":
        return "space", _SPACE_PATH.sub("", struct_path)
    if id_type == "Object":
        return "object", struct_path
    if id_type in _OBJECT_DATA_TYPES:
        return "object.data", struct_path
    if id_type == "Scene":
        return "scene", struct_path
    if id_type == "NodeTree":
        match = _NODE_PATH.match(struct_path)
        if match:
            return "node", struct_path[match.end():]
        return "node_tree", struct_path
    if id_type == "Material":
        return "material", struct_path
    if id_type == "World":
        return "world", struct_path
    if id_type == "WindowManager":
        return "wm", struct_path
    if id_type == "WorkSpace":
        return "workspace", struct_path
    coll = _ID_COLLECTIONS.get(id_type)
    if coll:
        return "id:%s:%s" % (coll, id_name), struct_path
    return None, struct_path


_VAGUE_FIRST = {"at", "by", "to", "from", "with", "all", "selected", "none", "only", "in", "on"}


def _button_text(name, menu_path):
    """F3 names are short inside their menu ("At Center" under Merge): add the menu name."""
    parts = [p.strip() for p in menu_path.split("\u25b8")]
    parent = re.sub(r"\s*\(.*?\)\s*$", "", parts[-2]) if len(parts) >= 2 else ""
    parent = parent.split(": ", 1)[-1]
    words = name.split()
    if parent and words and (words[0].lower() in _VAGUE_FIRST or len(name) <= 4):
        return "%s %s" % (parent, name)
    return name


def spec_from_pick(line):
    """(slot, spec) from the line the C++ pick hook writes, or (None, None)."""
    fields = line.split("\t")
    if len(fields) < 6:
        return None, None
    try:
        slot = int(fields[0])
        icon_id = int(fields[2])
    except ValueError:
        return None, None
    kind, name, menu_path = fields[1], fields[3].strip(), fields[4].strip()
    spec = {"t": _button_text(name, menu_path) or "Button", "d": menu_path}
    if kind == "op":
        op, args = _parse_op(fields[5])
        if op is None:
            return None, None
        spec["op"] = op
        spec["a"] = args
    elif kind == "prop" and len(fields) >= 12:
        id_type, id_name, path, _struct, prop, enum_id, index = fields[5:12]
        struct_path = path[:-len(prop)].rstrip(".") if path.endswith(prop) else ""
        owner, struct_path = _prop_owner(id_type, id_name, struct_path)
        if owner is None:
            return None, None
        spec["prop"] = owner
        spec["p"] = prop
        if struct_path:
            spec["path"] = struct_path
        if enum_id:
            spec["v"] = enum_id
        if index not in {"", "-1", "0"}:
            spec["n"] = int(index)
    else:
        return None, None
    spec["i"] = icons.ref_from_icon_id(icon_id) or icons.suggest_ref(spec["t"])
    return slot, spec
