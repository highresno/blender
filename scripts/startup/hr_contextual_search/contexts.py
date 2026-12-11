# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_contextual_search. Which context Magnus is in (the key that pins and Most Used are
# stored under), the settings of the active thing, and the starter rows per context.
#
# Key, from the editor under the mouse:
#   3D View and others: <editor>/<mode>/<active object type>, plus in Edit Mesh
#                       /<VERT|EDGE|FACE>/<0|1|2+> (select mode and how many are selected)
#   Node Editor:        NODE_EDITOR/<tree type>/<active node bl_idname or NONE>

import bpy

# Settings of the active thing: at most three, (root, dotted property path).
# Roots are resolved by catalog.resolve_root().
OBJECT_SETTINGS = {
    'MESH': [("object", "display_type"), ("object", "show_wire"), ("object", "show_in_front")],
    'CURVE': [("object_data", "resolution_u"), ("object_data", "bevel_depth"),
              ("object_data", "extrude")],
    'FONT': [("object_data", "size"), ("object_data", "extrude"), ("object_data", "bevel_depth")],
    'LIGHT': [("object_data", "energy"), ("object_data", "color"),
              ("object_data", "shadow_soft_size")],
    'CAMERA': [("object_data", "lens"), ("object_data", "dof.use_dof"),
               ("object_data", "dof.aperture_fstop")],
    'EMPTY': [("object", "empty_display_type"), ("object", "empty_display_size")],
}
MODE_SETTINGS = {
    'EDIT_MESH': [("tool_settings", "use_mesh_automerge"), ("object_data", "use_mirror_x"),
                  ("tool_settings", "use_proportional_edit")],
    'EDIT_CURVE': [("tool_settings", "use_proportional_edit"), ("object_data", "resolution_u")],
}
MAX_SETTINGS = 3

# Starter rows: what a context shows before anything is learned. Longest matching key prefix
# wins. Row: "module.operator?prop=value&prop=value|Label". Learned rows push them out.
STARTERS = (
    ("VIEW_3D/EDIT_MESH/MESH/VERT/2+", (
        "mesh.merge?type=CENTER|Merge at Center",
        "mesh.remove_doubles|Merge by Distance",
        "mesh.vert_connect_path|Connect Vertex Path",
        "mesh.edge_face_add|Fill",
        "mesh.bevel?affect=VERTICES|Bevel Vertices",
    )),
    ("VIEW_3D/EDIT_MESH/MESH/VERT/1", (
        "mesh.extrude_vertices_move|Extrude Vertex",
        "transform.vert_slide|Slide Vertex",
        "view3d.snap_cursor_to_selected|Cursor to Selected",
        "mesh.dissolve_verts|Dissolve Vertex",
    )),
    ("VIEW_3D/EDIT_MESH/MESH/EDGE", (
        "mesh.bevel?affect=EDGES|Bevel Edges",
        "mesh.bridge_edge_loops|Bridge Edge Loops",
        "mesh.subdivide|Subdivide",
        "mesh.mark_seam|Mark Seam",
    )),
    ("VIEW_3D/EDIT_MESH/MESH/FACE", (
        "view3d.edit_mesh_extrude_move_normal|Extrude Faces",
        "mesh.inset|Inset Faces",
        "mesh.split|Split",
        "mesh.separate?type=SELECTED|Separate Selection",
    )),
    ("VIEW_3D/EDIT_MESH", (
        "mesh.loopcut_slide|Loop Cut and Slide",
        "mesh.subdivide|Subdivide",
    )),
    ("VIEW_3D/EDIT_CURVE", (
        "curve.cyclic_toggle|Toggle Cyclic",
        "curve.subdivide|Subdivide",
        "curve.switch_direction|Switch Direction",
    )),
    ("VIEW_3D/OBJECT/MESH", (
        "object.shade_auto_smooth|Shade Auto Smooth",
        "object.origin_set?type=ORIGIN_GEOMETRY|Origin to Geometry",
        "object.duplicate_move_linked|Duplicate Linked",
        "object.join|Join",
        "object.modifier_add?type=BEVEL|Add Bevel Modifier",
    )),
    ("VIEW_3D/OBJECT/CURVE", (
        "object.convert?target=MESH|Convert to Mesh",
        "object.origin_set?type=ORIGIN_GEOMETRY|Origin to Geometry",
        "object.modifier_add?type=NODES|Add Geometry Nodes",
        "object.duplicate_move|Duplicate",
    )),
    ("VIEW_3D/OBJECT", (
        "object.duplicate_move|Duplicate",
        "object.origin_set?type=ORIGIN_GEOMETRY|Origin to Geometry",
        "object.parent_set|Set Parent",
    )),
    ("NODE_EDITOR/GeometryNodeTree/GeometryNodeGroup", (
        "node.group_edit|Edit Group",
        "node.group_ungroup|Ungroup",
        "node.hr_preview_active|Preview Active",
        "node.duplicate_move|Duplicate",
    )),
    ("NODE_EDITOR/ShaderNodeTree/ShaderNodeGroup", (
        "node.group_edit|Edit Group",
        "node.group_ungroup|Ungroup",
        "node.duplicate_move|Duplicate",
    )),
    ("NODE_EDITOR", (
        "node.mute_toggle|Mute",
        "node.hr_preview_active|Preview Active",
        "node.duplicate_move|Duplicate",
        "node.group_make|Make Group",
    )),
)


def detect(context):
    """(key, label, info) for the editor under the mouse; info holds what the rows need."""
    area = context.area
    editor = area.type if area else 'EMPTY'
    info = {"editor": editor, "node": None, "object": context.active_object, "mode": context.mode}
    if editor == 'NODE_EDITOR':
        space = context.space_data
        tree = getattr(space, "edit_tree", None)
        node = tree.nodes.active if tree else None
        if node is not None and not node.select:
            node = None
        info["node"] = node
        tree_type = getattr(space, "tree_type", "NONE")
        node_id = node.bl_idname if node else "NONE"
        key = "/".join((editor, tree_type, node_id))
        label = node.name if node else tree_type
        return key, label, info

    ob = context.active_object
    mode = context.mode
    parts = [editor, mode, ob.type if ob else "NONE"]
    label = "{} · {}".format(mode.replace("_", " ").title(), ob.type.title() if ob else "Nothing")
    if mode == 'EDIT_MESH' and ob is not None and ob.type == 'MESH':
        select_mode = context.tool_settings.mesh_select_mode
        which = 'VERT' if select_mode[0] else ('EDGE' if select_mode[1] else 'FACE')
        me = ob.data
        count = {'VERT': me.total_vert_sel, 'EDGE': me.total_edge_sel,
                 'FACE': me.total_face_sel}[which]
        bucket = "0" if count == 0 else ("1" if count == 1 else "2+")
        parts += [which, bucket]
        label += " · {} {} selected".format(count, which.lower())
    return "/".join(parts), label, info


def settings_of(info):
    """[(root, path)] for the active thing, at most MAX_SETTINGS."""
    node = info["node"]
    if node is not None:
        rows = []
        base = set(bpy.types.Node.bl_rna.properties.keys())
        for prop in node.bl_rna.properties:
            if prop.identifier in base or prop.is_readonly or prop.type in {'POINTER', 'COLLECTION'}:
                continue
            rows.append(("node", prop.identifier))
        for index, socket in enumerate(node.inputs):
            if (socket.enabled and not socket.hide_value and not socket.is_linked
                    and hasattr(socket, "default_value")):
                rows.append(("node_input_{}".format(index), "default_value"))
        return rows[:MAX_SETTINGS]
    rows = list(MODE_SETTINGS.get(info["mode"], ()))
    ob = info["object"]
    if not rows and ob is not None and info["mode"] == 'OBJECT':
        rows = list(OBJECT_SETTINGS.get(ob.type, ()))
    return rows[:MAX_SETTINGS]


def starters(key):
    best = ()
    best_len = -1
    for prefix, rows in STARTERS:
        if key.startswith(prefix) and len(prefix) > best_len:
            best, best_len = rows, len(prefix)
    return best
