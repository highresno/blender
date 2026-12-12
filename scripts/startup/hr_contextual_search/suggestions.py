# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_contextual_search. What the empty search shows before Magnus types, per context key
# (contexts.py): the right-click menu of what is selected (CONTEXT_MENUS) and a short pro list
# (STARTERS). What he uses in a context comes before the pro list, so it slowly takes over.
#
# A row is (key, label, icon). The key is an operator call as the F3 search knows it, without
# "bpy.ops." ("object.modifier_add(type='SUBSURF')"); the arguments given must all be on the menu
# row, so a bare name matches any row of that operator. Label and icon are only used when no menu
# has the operator: then the row is run by wm.hr_contextual_search_run. The longest matching key
# prefix wins; "*NODES2+" is any node editor with two or more nodes selected.

CONTEXT_MENUS_3D = {
    'OBJECT': "VIEW3D_MT_object_context_menu",
    'EDIT_MESH': "VIEW3D_MT_edit_mesh_context_menu",
    'EDIT_CURVE': "VIEW3D_MT_edit_curve_context_menu",
    'EDIT_CURVES': "VIEW3D_MT_edit_curves_context_menu",
    'EDIT_ARMATURE': "VIEW3D_MT_armature_context_menu",
    'POSE': "VIEW3D_MT_pose_context_menu",
    'EDIT_LATTICE': "VIEW3D_MT_edit_lattice_context_menu",
    'EDIT_METABALL': "VIEW3D_MT_edit_metaball_context_menu",
    'EDIT_TEXT': "VIEW3D_MT_edit_font_context_menu",
    'PARTICLE': "VIEW3D_MT_particle_context_menu",
    'EDIT_GREASE_PENCIL': "VIEW3D_MT_greasepencil_edit_context_menu",
}

CONTEXT_MENUS = {
    'NODE_EDITOR': "NODE_MT_context_menu",
    'GRAPH_EDITOR': "GRAPH_MT_context_menu",
    'DOPESHEET_EDITOR': "DOPESHEET_MT_context_menu",
    'NLA_EDITOR': "NLA_MT_context_menu",
    'SEQUENCE_EDITOR': "SEQUENCER_MT_context_menu",
    'TEXT_EDITOR': "TEXT_MT_context_menu",
    'CONSOLE': "CONSOLE_MT_context_menu",
    'FILE_BROWSER': "FILEBROWSER_MT_context_menu",
    'CLIP_EDITOR': "CLIP_MT_tracking_context_menu",
}

OUTLINER_MENUS = {
    'OBJECT': "OUTLINER_MT_object",
    'COLLECTION': "OUTLINER_MT_collection",
}


def context_menus(key, context):
    """Right-click menus whose rows fill the empty search for this context key."""
    editor, _, rest = key.partition("/")
    if editor == 'VIEW_3D':
        menu = CONTEXT_MENUS_3D.get(rest.partition("/")[0])
        return [menu] if menu else []
    if editor == 'OUTLINER':
        menu = OUTLINER_MENUS.get(rest.partition("/")[0])
        return [menu] if menu else []
    if editor == 'IMAGE_EDITOR':
        space = context.space_data
        return ["IMAGE_MT_uvs_context_menu"] if getattr(space, "show_uvedit", False) else []
    menu = CONTEXT_MENUS.get(editor)
    return [menu] if menu else []


# Add Node search (Shift+A › Search...; node.add_search is gone).
_ADD_NODE = "wm.search_single_menu(menu_idname='NODE_MT_add')"
_APPLY_SCALE = "object.transform_apply(location=False, rotation=False, scale=True)"

STARTERS = (
    # 3D View, Object Mode
    ("VIEW_3D/OBJECT/NONE", (
        ("mesh.primitive_cube_add", "Add Cube", 'MESH_CUBE'),
        ("object.light_add(type='AREA')", "Add Area Light", 'LIGHT_AREA'),
        ("object.camera_add", "Add Camera", 'OUTLINER_OB_CAMERA'),
        ("object.empty_add", "Add Empty", 'OUTLINER_OB_EMPTY'),
        ("wm.append", "Append", 'APPEND_BLEND'),
    )),
    ("VIEW_3D/OBJECT/MESH/1", (
        ("object.shade_auto_smooth", "Shade Auto Smooth", 'NONE'),
        ("object.modifier_add(type='SUBSURF')", "Add Subdivision Surface", 'MOD_SUBSURF'),
        ("object.modifier_add(type='BEVEL')", "Add Bevel", 'MOD_BEVEL'),
        (_APPLY_SCALE, "Apply Scale", 'NONE'),
        ("object.origin_set(type='ORIGIN_GEOMETRY')", "Origin to Geometry", 'NONE'),
        ("object.duplicate_move_linked", "Duplicate Linked", 'NONE'),
    )),
    ("VIEW_3D/OBJECT/CURVE/1", (
        ("object.convert(target='MESH')", "Convert to Mesh", 'NONE'),
        ("object.modifier_add(type='NODES')", "Add Geometry Nodes", 'GEOMETRY_NODES'),
        ("object.origin_set(type='ORIGIN_GEOMETRY')", "Origin to Geometry", 'NONE'),
        ("object.duplicate_move", "Duplicate", 'DUPLICATE'),
    )),
    ("VIEW_3D/OBJECT/LIGHT/1", (
        ("object.duplicate_move_linked", "Duplicate Linked", 'NONE'),
        ("view3d.snap_selected_to_cursor", "Selection to Cursor", 'NONE'),
        ("object.constraint_add(type='TRACK_TO')", "Add Track To", 'CON_TRACKTO'),
    )),
    ("VIEW_3D/OBJECT/CAMERA/1", (
        ("view3d.object_as_camera", "Set Active Camera", 'NONE'),
        ("object.constraint_add(type='TRACK_TO')", "Add Track To", 'CON_TRACKTO'),
        ("view3d.camera_to_view", "Align Camera to View", 'NONE'),
    )),
    ("VIEW_3D/OBJECT", (
        ("object.duplicate_move", "Duplicate", 'DUPLICATE'),
        (_APPLY_SCALE, "Apply Scale", 'NONE'),
        ("object.origin_set(type='ORIGIN_GEOMETRY')", "Origin to Geometry", 'NONE'),
        ("object.move_to_collection", "Move to Collection", 'NONE'),
    )),
    ("VIEW_3D/OBJECT/MESH/2+", (
        ("object.join", "Join", 'NONE'),
        ("wm.batch_rename", "Batch Rename", 'SORTALPHA'),
        ("object.make_links_data(type='MATERIAL')", "Link Materials", 'NONE'),
        ("object.move_to_collection", "Move to Collection", 'NONE'),
        (_APPLY_SCALE, "Apply Scale", 'NONE'),
    )),
    ("VIEW_3D/OBJECT/CURVE/2+", (
        ("object.join", "Join", 'NONE'),
        ("wm.batch_rename", "Batch Rename", 'SORTALPHA'),
        ("object.move_to_collection", "Move to Collection", 'NONE'),
    )),
    # 3D View, Edit Mesh
    ("VIEW_3D/EDIT_MESH/MESH/VERT/0", (
        ("mesh.select_all(action='SELECT')", "Select All", 'NONE'),
        ("mesh.loopcut_slide", "Loop Cut and Slide", 'NONE'),
        ("mesh.knife_tool", "Knife", 'NONE'),
    )),
    ("VIEW_3D/EDIT_MESH/MESH/VERT/1", (
        ("mesh.extrude_vertices_move", "Extrude Vertex", 'NONE'),
        ("transform.vert_slide", "Slide Vertex", 'NONE'),
        ("view3d.snap_cursor_to_selected", "Cursor to Selected", 'NONE'),
        ("mesh.dissolve_verts", "Dissolve Vertex", 'NONE'),
    )),
    ("VIEW_3D/EDIT_MESH/MESH/VERT/2+", (
        ("mesh.merge(type='CENTER')", "Merge at Center", 'AUTOMERGE_OFF'),
        ("mesh.remove_doubles", "Merge by Distance", 'AUTOMERGE_OFF'),
        ("mesh.vert_connect_path", "Connect Vertex Path", 'NONE'),
        ("mesh.edge_face_add", "Fill", 'NONE'),
        ("mesh.bevel(affect='VERTICES')", "Bevel Vertices", 'NONE'),
        ("mesh.dissolve_verts", "Dissolve Vertices", 'NONE'),
    )),
    ("VIEW_3D/EDIT_MESH/MESH/EDGE/0", (
        ("mesh.loopcut_slide", "Loop Cut and Slide", 'NONE'),
        ("mesh.knife_tool", "Knife", 'NONE'),
        ("mesh.select_all(action='SELECT')", "Select All", 'NONE'),
    )),
    ("VIEW_3D/EDIT_MESH/MESH/EDGE", (
        ("mesh.bevel(affect='EDGES')", "Bevel Edges", 'NONE'),
        ("mesh.bridge_edge_loops", "Bridge Edge Loops", 'NONE'),
        ("mesh.subdivide", "Subdivide", 'NONE'),
        ("mesh.mark_seam", "Mark Seam", 'NONE'),
        ("mesh.mark_sharp", "Mark Sharp", 'NONE'),
        ("mesh.dissolve_edges", "Dissolve Edges", 'NONE'),
    )),
    ("VIEW_3D/EDIT_MESH/MESH/FACE/0", (
        ("mesh.select_all(action='SELECT')", "Select All", 'NONE'),
        ("mesh.loopcut_slide", "Loop Cut and Slide", 'NONE'),
    )),
    ("VIEW_3D/EDIT_MESH/MESH/FACE", (
        ("view3d.edit_mesh_extrude_move_normal", "Extrude Faces", 'NONE'),
        ("mesh.inset", "Inset Faces", 'NONE'),
        ("mesh.subdivide", "Subdivide", 'NONE'),
        ("mesh.flip_normals", "Flip Normals", 'NONE'),
        ("mesh.separate(type='SELECTED')", "Separate Selection", 'NONE'),
        ("mesh.delete(type='FACE')", "Delete Faces", 'NONE'),
    )),
    ("VIEW_3D/EDIT_CURVE", (
        ("curve.cyclic_toggle", "Toggle Cyclic", 'NONE'),
        ("curve.subdivide", "Subdivide", 'NONE'),
        ("curve.switch_direction", "Switch Direction", 'NONE'),
        ("curve.handle_type_set(type='AUTOMATIC')", "Handles Automatic", 'NONE'),
    )),
    # Node editors
    ("NODE_EDITOR/", (
        (_ADD_NODE, "Add Node", 'VIEWZOOM'),
        ("node.view_all", "Frame All", 'NONE'),
    )),
    ("NODE_EDITOR/GeometryNodeTree/GeometryNodeGroup/1", (
        ("node.group_edit", "Edit Group", 'NODETREE'),
        ("node.group_ungroup", "Ungroup", 'NONE'),
        ("node.hr_preview_active", "Preview Active", 'HIDE_OFF'),
        ("node.duplicate_move", "Duplicate", 'DUPLICATE'),
        ("node.mute_toggle", "Mute", 'NONE'),
    )),
    ("NODE_EDITOR/ShaderNodeTree/ShaderNodeGroup/1", (
        ("node.group_edit", "Edit Group", 'NODETREE'),
        ("node.group_ungroup", "Ungroup", 'NONE'),
        ("node.hr_preview_active", "Preview Active", 'HIDE_OFF'),
        ("node.duplicate_move", "Duplicate", 'DUPLICATE'),
    )),
    ("NODE_EDITOR/GeometryNodeTree/", (
        ("node.hr_preview_active", "Preview Active", 'HIDE_OFF'),
        ("node.mute_toggle", "Mute", 'NONE'),
        ("node.duplicate_move", "Duplicate", 'DUPLICATE'),
        ("node.link_viewer", "Link to Viewer", 'NONE'),
        ("node.delete_reconnect", "Dissolve", 'NONE'),
    )),
    ("NODE_EDITOR/ShaderNodeTree/", (
        ("node.hr_preview_active", "Preview Active", 'HIDE_OFF'),
        ("node.mute_toggle", "Mute", 'NONE'),
        ("node.duplicate_move", "Duplicate", 'DUPLICATE'),
        ("node.link_viewer", "Link to Viewer", 'NONE'),
        ("node.delete_reconnect", "Dissolve", 'NONE'),
    )),
    ("NODE_EDITOR/GeometryNodeTree/NONE/0", (
        (_ADD_NODE, "Add Node", 'VIEWZOOM'),
        ("node.view_all", "Frame All", 'NONE'),
        ("node.hr_clean_up", "Clean Up", 'NONE'),
    )),
    ("NODE_EDITOR/ShaderNodeTree/NONE/0", (
        (_ADD_NODE, "Add Node", 'VIEWZOOM'),
        ("node.view_all", "Frame All", 'NONE'),
        ("node.hr_clean_up", "Clean Up", 'NONE'),
    )),
    ("*NODES2+", (
        ("node.group_make", "Make Group", 'NODETREE'),
        ("node.join", "Frame", 'NONE'),
        ("node.hr_straighten_links", "Straighten Links", 'NONE'),
        ("node.hr_clean_up", "Clean Up", 'NONE'),
        ("node.mute_toggle", "Mute", 'NONE'),
        ("node.duplicate_move", "Duplicate", 'DUPLICATE'),
    )),
    # Outliner
    ("OUTLINER/OBJECT/1", (
        ("outliner.item_rename", "Rename", 'NONE'),
        ("object.duplicate_move", "Duplicate", 'DUPLICATE'),
        ("object.move_to_collection", "Move to Collection", 'NONE'),
        ("object.hide_view_set", "Hide", 'HIDE_ON'),
        ("outliner.delete", "Delete", 'X'),
    )),
    ("OUTLINER/OBJECT/2+", (
        ("wm.batch_rename", "Batch Rename", 'SORTALPHA'),
        ("outliner.collection_new", "New Collection", 'COLLECTION_NEW'),
        ("object.move_to_collection", "Move to Collection", 'NONE'),
        ("object.join", "Join", 'NONE'),
        ("object.parent_set", "Set Parent", 'NONE'),
        ("outliner.delete", "Delete", 'X'),
    )),
    ("OUTLINER/COLLECTION", (
        ("outliner.item_rename", "Rename", 'NONE'),
        ("outliner.collection_new", "New Collection", 'COLLECTION_NEW'),
        ("outliner.collection_exclude_set", "Exclude from View Layer", 'NONE'),
        ("outliner.delete", "Delete", 'X'),
    )),
    ("OUTLINER/MATERIAL", (
        ("outliner.item_rename", "Rename", 'NONE'),
        ("wm.batch_rename", "Batch Rename", 'SORTALPHA'),
    )),
    ("OUTLINER", (
        ("outliner.collection_new", "New Collection", 'COLLECTION_NEW'),
        ("outliner.show_active", "Show Active", 'NONE'),
        ("outliner.expanded_toggle", "Expand/Collapse All", 'NONE'),
    )),
)

_by_key = {}


def starters(key):
    """The pro list for a context key."""
    if key.startswith("NODE_EDITOR/") and key.endswith("/2+"):
        return dict(STARTERS)["*NODES2+"]
    best = ()
    best_len = -1
    for prefix, rows in STARTERS:
        if key.startswith(prefix) and len(prefix) > best_len:
            best, best_len = rows, len(prefix)
    return best


def label_icon(item_key):
    """(label, icon) of a pro row with this key, or ("", "") (for starred rows no menu has)."""
    if not _by_key:
        for _prefix, rows in STARTERS:
            for key, label, icon in rows:
                _by_key.setdefault(key, (label, icon))
    return _by_key.get(item_key, ("", ""))
