# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_contextual_search. Everything the search can find, and how each row runs.
#
# Item ids (what usage.py stores):
#   op:<module.operator>[?prop=value&prop=value]   operator (runs with INVOKE_DEFAULT)
#   set:<root>:<dotted.path>                       setting (bool toggles, others open a popup)
#   obj:<name>  mat:<name>  ws:<name>  file:<path>  feat:<feature id>  special:hidden

import os

import bpy

import hr_features
from hr_features import registry

# Operator modules searched per editor, plus COMMON everywhere.
COMMON = ("wm", "screen", "ed", "render", "scene", "object", "outliner", "material", "world",
          "image", "file", "workspace")
EDITOR_MODULES = {
    'VIEW_3D': ("view3d", "mesh", "curve", "curves", "transform", "sculpt", "paint", "armature",
                "pose", "grease_pencil", "uv", "particle", "sculpt_curves", "lattice", "font"),
    'NODE_EDITOR': ("node", "transform"),
    'IMAGE_EDITOR': ("image", "uv", "paint", "transform"),
    'GRAPH_EDITOR': ("graph", "anim", "transform"),
    'DOPESHEET_EDITOR': ("action", "anim", "transform"),
    'NLA_EDITOR': ("nla", "anim"),
    'SEQUENCE_EDITOR': ("sequencer", "transform"),
    'TEXT_EDITOR': ("text",),
    'CLIP_EDITOR': ("clip",),
    'PROPERTIES': ("buttons",),
    'OUTLINER': ("outliner",),
}
SKIP_OPS = {"wm.hr_contextual_search", "wm.hr_contextual_search_edit",
            "wm.hr_contextual_search_hidden", "wm.hr_contextual_search_unhide",
            "wm.hr_contextual_search_forget", "wm.call_menu", "wm.call_menu_pie", "wm.call_panel",
            "wm.context_toggle", "wm.context_set_enum", "wm.context_cycle_enum",
            "wm.context_menu_enum", "wm.context_pie_enum", "wm.context_scale_float",
            "wm.context_set_value", "wm.context_set_boolean", "wm.context_set_int",
            "wm.context_set_float", "wm.context_set_string", "wm.context_set_id",
            "wm.context_toggle_enum", "wm.context_modal_mouse", "wm.context_collection_boolean_set",
            "wm.search_menu", "wm.search_operator", "wm.search_single_menu"}

# Settings roots for typed search: (root, label shown in brackets).
ROOTS = (
    ("scene", "Scene"), ("render", "Render"), ("cycles", "Cycles"), ("eevee", "EEVEE"),
    ("view_settings", "Color Management"), ("tool_settings", "Tool"), ("world", "World"),
    ("object", "Object"), ("object_data", "Object Data"), ("material", "Material"),
    ("overlay", "Overlay"), ("shading", "Shading"),
    ("prefs_view", "Preferences Interface"), ("prefs_edit", "Preferences Editing"),
    ("prefs_inputs", "Preferences Input"), ("prefs_system", "Preferences System"),
)
ROOT_LABEL = dict(ROOTS)
MAX_DATA = 300

_op_names = {}  # "module.name" -> UI name (filled once, kept for the session)


# ---------------------------------------------------------------------------------------------
# Operators

def parse_op(spec):
    """"mesh.merge?type=CENTER" -> ("mesh", "merge", {"type": "CENTER"})."""
    path, _, query = spec.partition("?")
    module, _, name = path.partition(".")
    props = {}
    for pair in filter(None, query.split("&")):
        key, _, value = pair.partition("=")
        if value in {"True", "False"}:
            props[key] = value == "True"
        else:
            try:
                props[key] = int(value)
            except ValueError:
                try:
                    props[key] = float(value)
                except ValueError:
                    props[key] = value
    return module, name, props


def op_fn(module, name):
    try:
        mod = getattr(bpy.ops, module)
        fn = getattr(mod, name)
        fn.get_rna_type()  # Raises for operators that do not exist (feature off, missing add-on).
        return fn
    except (AttributeError, KeyError, RuntimeError):
        return None


def op_name(module, name):
    key = module + "." + name
    if key not in _op_names:
        fn = op_fn(module, name)
        _op_names[key] = fn.get_rna_type().name if fn else ""
    return _op_names[key]


def op_label(spec):
    module, name, props = parse_op(spec)
    label = op_name(module, name) or spec
    extra = []
    fn = op_fn(module, name)
    for key, value in props.items():
        if isinstance(value, str) and fn is not None:
            prop = fn.get_rna_type().properties.get(key)
            if prop is not None and prop.type == 'ENUM':
                item = prop.enum_items.get(value)
                extra.append(item.name if item else value)
    return "{} ({})".format(label, ", ".join(extra)) if extra else label


def op_ok(spec):
    """True if the operator exists and its poll() passes in the current context."""
    module, name, _props = parse_op(spec)
    fn = op_fn(module, name)
    if fn is None:
        return False
    try:
        return bool(fn.poll())
    except Exception:
        return False


def shortcuts(context, editor):
    """{"module.name": "Ctrl A"} from the user keymap; the editor's own keymaps win."""
    found = {}
    kc = context.window_manager.keyconfigs.user
    if kc is None:
        return found
    space = editor if editor != 'EMPTY' else None
    for prefer in (True, False):
        for km in kc.keymaps:
            if (km.space_type == space) != prefer:
                continue
            for kmi in km.keymap_items:
                if not kmi.active or kmi.map_type not in {'KEYBOARD', 'MOUSE'} or "." not in kmi.idname:
                    continue
                found.setdefault(kmi.idname, kmi.to_string())
    return found


def operator_specs(editor):
    """Every "module.name" searched in this editor."""
    specs = []
    for module in COMMON + EDITOR_MODULES.get(editor, ()):
        mod = getattr(bpy.ops, module, None)
        if mod is None:
            continue
        for name in dir(mod):
            if name.startswith("_"):
                continue
            spec = module + "." + name
            if spec not in SKIP_OPS and spec not in specs:
                specs.append(spec)
    return specs


def warm(editor='VIEW_3D'):
    """Fill the operator name cache so the first open is fast."""
    for spec in operator_specs(editor) + operator_specs('NODE_EDITOR'):
        module, name, _ = parse_op(spec)
        op_name(module, name)


# ---------------------------------------------------------------------------------------------
# Settings

def resolve_root(root, refs):
    c = bpy.context
    scene = c.scene
    ob = c.view_layer.objects.active if c.view_layer else None
    area = refs.get("area")
    space = area.spaces.active if area is not None else None
    if root == "scene":
        return scene
    if root == "render":
        return scene.render
    if root == "cycles":
        return getattr(scene, "cycles", None)
    if root == "eevee":
        return scene.eevee
    if root == "view_settings":
        return scene.view_settings
    if root == "tool_settings":
        return scene.tool_settings
    if root == "world":
        return scene.world
    if root == "object":
        return ob
    if root == "object_data":
        return ob.data if ob is not None else None
    if root == "material":
        return ob.active_material if ob is not None else None
    if root in {"overlay", "shading"}:
        return getattr(space, root, None) if area is not None and area.type == 'VIEW_3D' else None
    if root.startswith("prefs_"):
        return getattr(c.preferences, root[6:], None)
    if root == "node" or root.startswith("node_input_"):
        tree = getattr(space, "edit_tree", None) if area is not None else None
        node = tree.nodes.active if tree else None
        if node is None or root == "node":
            return node
        index = int(root[len("node_input_"):])
        return node.inputs[index] if index < len(node.inputs) else None
    return None


def resolve(root, path, refs):
    """(owner, attribute) or (None, None)."""
    owner = resolve_root(root, refs)
    *parents, attr = path.split(".")
    for part in parents:
        if owner is None:
            break
        owner = getattr(owner, part, None)
    if owner is None or attr not in owner.bl_rna.properties:
        return None, None
    return owner, attr


def _value_text(owner, attr):
    prop = owner.bl_rna.properties[attr]
    value = getattr(owner, attr)
    if prop.type == 'BOOLEAN' and not getattr(prop, "is_array", False):
        return "On" if value else "Off"
    if prop.type == 'ENUM':
        if prop.is_enum_flag:
            return ", ".join(sorted(value)) or "None"
        item = prop.enum_items.get(value)
        return item.name if item else str(value)
    if prop.type == 'FLOAT':
        if getattr(prop, "is_array", False):
            return " ".join("{:.2f}".format(v) for v in value)
        return "{:.3g}".format(value)
    if prop.type == 'INT' and getattr(prop, "is_array", False):
        return " ".join(str(v) for v in value)
    return str(value)


def setting_label(root, path, refs, with_value):
    owner, attr = resolve(root, path, refs)
    if owner is None:
        return ""
    name = owner.bl_rna.properties[attr].name or attr
    if root.startswith("node_input_"):
        name = owner.name or name
    if with_value:
        return "{}: {}".format(name, _value_text(owner, attr))
    return "{} ({})".format(name, ROOT_LABEL.get(root, root))


def is_toggle(owner, attr):
    prop = owner.bl_rna.properties[attr]
    return prop.type == 'BOOLEAN' and not getattr(prop, "is_array", False)


def setting_items(refs):
    """[(item id, label)] for every editable setting under ROOTS."""
    rows = []
    for root, root_label in ROOTS:
        owner = resolve_root(root, refs)
        if owner is None:
            continue
        for prop in owner.bl_rna.properties:
            if (prop.identifier in {"rna_type", "name"} or prop.is_readonly or prop.is_hidden
                    or prop.type in {'POINTER', 'COLLECTION'}):
                continue
            rows.append(("set:{}:{}".format(root, prop.identifier),
                         "{} ({})".format(prop.name or prop.identifier, root_label)))
    return rows


# ---------------------------------------------------------------------------------------------
# Data, workspaces, recent files, Brew features

def recent_files():
    path = os.path.join(bpy.utils.user_resource('CONFIG'), "recent-files.txt")
    try:
        with open(path, encoding="utf-8") as f:
            return [line.strip() for line in f if line.strip()][:30]
    except OSError:
        return []


def data_items(context):
    """[(item id, label, icon)]."""
    rows = []
    if context.view_layer:
        for ob in list(context.view_layer.objects)[:MAX_DATA]:
            rows.append(("obj:" + ob.name, "{} (Object)".format(ob.name), 'OBJECT_DATA'))
    for mat in list(bpy.data.materials)[:MAX_DATA]:
        if not mat.is_grease_pencil:
            rows.append(("mat:" + mat.name, "{} (Material)".format(mat.name), 'MATERIAL'))
    for ws in bpy.data.workspaces:
        rows.append(("ws:" + ws.name, "{} (Workspace)".format(ws.name), 'WORKSPACE'))
    for path in recent_files():
        rows.append(("file:" + path, "{} (Recent File)".format(os.path.basename(path)), 'FILE_BLEND'))
    for feature in registry.FEATURES:
        if feature.switch and feature.id != "hr_contextual_search":
            state = "On" if hr_features.is_on(feature.id) else "Off"
            rows.append(("feat:" + feature.id,
                         "{} (Brew Feature, {})".format(feature.name, state), 'EXPERIMENTAL'))
    return rows


def label_of(item_id, refs):
    """A readable name for any item id (Hidden Items list, Repeat row)."""
    kind, _, rest = item_id.partition(":")
    if kind == "op":
        return op_label(rest)
    if kind == "set":
        root, _, path = rest.partition(":")
        return setting_label(root, path, refs, False) or rest
    if kind == "file":
        return os.path.basename(rest)
    if kind == "feat":
        feature = registry.BY_ID.get(rest)
        return feature.name if feature else rest
    return rest


def exists(item_id, refs):
    """True if the item can run now (operators: poll passes)."""
    kind, _, rest = item_id.partition(":")
    if kind == "op":
        return op_ok(rest)
    if kind == "set":
        root, _, path = rest.partition(":")
        return resolve(root, path, refs)[0] is not None
    if kind == "obj":
        return bpy.context.view_layer is not None and rest in bpy.context.view_layer.objects
    if kind == "mat":
        return rest in bpy.data.materials
    if kind == "ws":
        return rest in bpy.data.workspaces
    if kind == "file":
        return os.path.isfile(rest)
    if kind == "feat":
        return rest in registry.BY_ID
    return False


# ---------------------------------------------------------------------------------------------
# Running a row

def _undo(message):
    try:
        bpy.ops.ed.undo_push(message=message)
    except RuntimeError:
        pass


def run(item_id, refs, report):
    """Do what the row says. Runs inside the search operator's execute."""
    kind, _, rest = item_id.partition(":")
    context = bpy.context
    if kind == "op":
        module, name, props = parse_op(rest)
        fn = op_fn(module, name)
        if fn is None:
            report({'WARNING'}, "{} is not available".format(rest))
            return
        override = {k: v for k, v in refs.items() if k in {"window", "area", "region"} and v}
        with context.temp_override(**override):
            fn('INVOKE_DEFAULT', **props)
    elif kind == "set":
        root, _, path = rest.partition(":")
        owner, attr = resolve(root, path, refs)
        if owner is None:
            report({'WARNING'}, "This setting is not available here")
        elif is_toggle(owner, attr):
            setattr(owner, attr, not getattr(owner, attr))
            _undo("Toggle " + owner.bl_rna.properties[attr].name)
        else:
            override = {k: v for k, v in refs.items() if k in {"window", "area", "region"} and v}
            with context.temp_override(**override):
                bpy.ops.wm.hr_contextual_search_edit('INVOKE_DEFAULT', root=root, path=path)
    elif kind == "obj":
        ob = context.view_layer.objects.get(rest)
        if ob is None:
            return
        if context.mode == 'OBJECT':
            for other in context.selected_objects:
                other.select_set(False)
            ob.select_set(True)
        context.view_layer.objects.active = ob
        _undo("Select " + ob.name)
    elif kind == "mat":
        mat = bpy.data.materials.get(rest)
        targets = [ob for ob in context.selected_objects
                   if ob.data is not None and hasattr(ob.data, "materials")]
        if mat is None or not targets:
            report({'WARNING'}, "Select an object to give it the material")
            return
        for ob in targets:
            if not ob.material_slots:
                ob.data.materials.append(mat)
            else:
                ob.material_slots[ob.active_material_index].material = mat
        _undo("Assign " + mat.name)
    elif kind == "ws":
        ws = bpy.data.workspaces.get(rest)
        if ws is not None and refs.get("window"):
            refs["window"].workspace = ws
    elif kind == "file":
        bpy.ops.wm.open_mainfile('INVOKE_DEFAULT', filepath=rest)
    elif kind == "feat":
        hr_features.set_on(rest, not hr_features.is_on(rest))
    elif kind == "special" and rest == "hidden":
        bpy.ops.wm.hr_contextual_search_hidden('INVOKE_DEFAULT')
