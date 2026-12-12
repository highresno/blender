# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_context_bar. Start buttons for each context: what the bar shows before Magnus changes
# a button. Keys follow context.py: "EDITOR", "EDITOR|MODE", "EDITOR|MODE|TYPE",
# "EDITOR|MODE|TYPE|COUNT" (COUNT: "0", "1" or "n"). The bar uses the most specific key that
# has a set. Updates may improve these: buttons he changed are stored separately and win.

__all__ = ("START_SETS", "start_set")


def O(text, icon, op, **args):
    """Button that runs an operator (invoked, as from a menu)."""
    return {"t": text, "i": "B:" + icon, "op": op, "a": args}


def M(text, icon, menu):
    """Button that opens a menu."""
    return {"t": text, "i": "B:" + icon, "menu": menu}


def P(text, icon, owner, prop, path="", value=None):
    """A real field (Blender's own button) for a property of `owner` (see actions.OWNERS)."""
    spec = {"t": text, "i": "B:" + icon, "prop": owner, "p": prop}
    if path:
        spec["path"] = path
    if value is not None:
        spec["v"] = value
    return spec


_ADD_3D = M("Add", 'ADD', "VIEW3D_MT_add")
_EDIT_MODE = O("Edit Mode", 'EDITMODE_HLT', "object.editmode_toggle")
_DUPLICATE = O("Duplicate", 'DUPLICATE', "object.duplicate_move")
_DELETE = O("Delete", 'TRASH', "object.delete")
_LOCAL_VIEW = O("Local View", 'HIDE_OFF', "view3d.localview")
_ORIGIN_GEOMETRY = O("Origin to Geometry", 'OBJECT_ORIGIN', "object.origin_set", type='ORIGIN_GEOMETRY')
_APPLY_SCALE = O("Apply Scale", 'CON_SIZELIKE', "object.transform_apply",
                 location=False, rotation=False, scale=True)
_ADD_MODIFIER = M("Add Modifier", 'MODIFIER', "OBJECT_MT_modifier_add")
_MOVE_TO_COLLECTION = O("Move to Collection", 'OUTLINER_COLLECTION', "object.move_to_collection")
_CURSOR_TO_SELECTED = O("Cursor to Selected", 'PIVOT_CURSOR', "view3d.snap_cursor_to_selected")
_TRACK_TO = O("Track To", 'CON_TRACKTO', "object.constraint_add", type='TRACK_TO')
_OBJECT_MODE = O("Object Mode", 'OBJECT_DATAMODE', "object.mode_set", mode='OBJECT')

_NODE_MUTE = O("Mute", 'MUTE_IPO_ON', "node.mute_toggle")
_NODE_GROUP = O("Make Group", 'NODETREE', "node.group_make")
_NODE_FRAME = O("Frame", 'NODE_SEL', "node.join")
_NODE_DUPLICATE = O("Duplicate", 'DUPLICATE', "node.duplicate_move")
_NODE_DELETE = O("Delete", 'TRASH', "node.delete")
_NODE_VIEWER = O("Link to Viewer", 'HIDE_OFF', "node.link_viewer")

_MATH = [
    P("Operation", 'NODE', "node", "operation"),
    P("Clamp", 'CHECKBOX_HLT', "node", "use_clamp"),
    _NODE_VIEWER, _NODE_MUTE, _NODE_GROUP, _NODE_FRAME, _NODE_DUPLICATE, _NODE_DELETE,
]
_VECTOR_MATH = [P("Operation", 'NODE', "node", "operation")] + _MATH[2:]
_IMAGE_TEXTURE = [
    P("Image", 'IMAGE_DATA', "node", "image"),
    P("Interpolation", 'IMAGE_DATA', "node", "interpolation"),
    P("Projection", 'UV', "node", "projection"),
    P("Extension", 'TEXTURE', "node", "extension"),
    P("Color Space", 'COLOR', "node", "name", path="image.colorspace_settings"),
    _NODE_VIEWER, _NODE_GROUP, _NODE_FRAME,
]
_NODES = [
    M("Add", 'ADD', "NODE_MT_add"),
    O("Frame Selected", 'ZOOM_SELECTED', "node.view_selected"),
    _NODE_GROUP, _NODE_FRAME, _NODE_MUTE, _NODE_VIEWER, _NODE_DUPLICATE, _NODE_DELETE,
]

START_SETS = {
    # 3D Viewport.
    "VIEW_3D": [
        _ADD_3D,
        O("Frame Selected", 'ZOOM_SELECTED', "view3d.view_selected"),
        _LOCAL_VIEW,
        _CURSOR_TO_SELECTED,
        P("X-Ray", 'XRAY', "space", "show_xray", path="shading"),
        P("Wireframe", 'SHADING_WIRE', "space", "show_wireframes", path="overlay"),
        O("Camera View", 'VIEW_CAMERA', "view3d.view_camera"),
        P("Snap", 'SNAP_ON', "tool", "use_snap"),
    ],
    "VIEW_3D|OBJECT": [
        _ADD_3D, _DUPLICATE, _DELETE,
        M("Apply", 'CHECKMARK', "VIEW3D_MT_object_apply"),
        _ORIGIN_GEOMETRY,
        M("Parent", 'CON_CHILDOF', "VIEW3D_MT_object_parent"),
        _MOVE_TO_COLLECTION,
        O("Frame Selected", 'ZOOM_SELECTED', "view3d.view_selected"),
    ],
    "VIEW_3D|OBJECT|MESH|1": [
        _EDIT_MODE,
        O("Shade Auto Smooth", 'MOD_SMOOTH', "object.shade_auto_smooth"),
        O("Shade Flat", 'MESH_ICOSPHERE', "object.shade_flat"),
        _ORIGIN_GEOMETRY, _APPLY_SCALE, _ADD_MODIFIER, _DUPLICATE, _LOCAL_VIEW,
    ],
    "VIEW_3D|OBJECT|MESH|n": [
        O("Join", 'AUTOMERGE_OFF', "object.join"),
        O("Parent to Active", 'CON_CHILDOF', "object.parent_set", type='OBJECT'),
        O("Copy Modifiers", 'MODIFIER', "object.make_links_data", type='MODIFIERS'),
        O("Link Materials", 'MATERIAL', "object.make_links_data", type='MATERIAL'),
        O("Apply Transforms", 'CON_TRANSLIKE', "object.transform_apply",
          location=True, rotation=True, scale=True),
        _MOVE_TO_COLLECTION,
        O("Batch Rename", 'SORTALPHA', "wm.batch_rename"),
        _CURSOR_TO_SELECTED,
    ],
    "VIEW_3D|OBJECT|CURVE|1": [
        _EDIT_MODE,
        P("Depth", 'MOD_THICKNESS', "object.data", "bevel_depth"),
        P("Resolution", 'MOD_DECIM', "object.data", "resolution_u"),
        P("Fill Caps", 'SNAP_FACE', "object.data", "use_fill_caps"),
        O("Convert to Mesh", 'MESH_DATA', "object.convert", target='MESH'),
        _ORIGIN_GEOMETRY,
        O("Shade Smooth", 'SMOOTHCURVE', "object.shade_smooth"),
        _ADD_MODIFIER,
    ],
    "VIEW_3D|OBJECT|LATTICE|1": [
        _EDIT_MODE, _ORIGIN_GEOMETRY, _APPLY_SCALE, _DUPLICATE,
        M("Parent", 'CON_CHILDOF', "VIEW3D_MT_object_parent"),
        _MOVE_TO_COLLECTION, _LOCAL_VIEW, _DELETE,
    ],
    "VIEW_3D|OBJECT|CAMERA|1": [
        O("Set Active Camera", 'OUTLINER_OB_CAMERA', "view3d.object_as_camera"),
        P("Focal Length", 'CAMERA_DATA', "object.data", "lens"),
        P("Depth of Field", 'MOD_LENGTH', "object.data", "use_dof", path="dof"),
        P("Lock Camera to View", 'LOCKVIEW_ON', "space", "lock_camera"),
        O("Align to View", 'VIEW_CAMERA', "view3d.camera_to_view"),
        _TRACK_TO,
        P("Passepartout", 'IMAGE_BACKGROUND', "object.data", "passepartout_alpha"),
        O("Render Region", 'SELECT_SET', "view3d.render_border"),
    ],
    "VIEW_3D|OBJECT|LIGHT|1": [
        P("Type", 'LIGHT', "object.data", "type"),
        P("Power", 'LIGHT_POINT', "object.data", "energy"),
        P("Color", 'COLOR', "object.data", "color"),
        P("Radius", 'PROP_ON', "object.data", "shadow_soft_size"),
        P("Shadow", 'LIGHT_SUN', "object.data", "use_shadow"),
        _TRACK_TO, _DUPLICATE, _LOCAL_VIEW,
    ],
    "VIEW_3D|EDIT_MESH": [
        O("Extrude", 'EMPTY_SINGLE_ARROW', "view3d.edit_mesh_extrude_move_normal"),
        O("Inset Faces", 'FULLSCREEN_EXIT', "mesh.inset"),
        O("Bevel", 'MOD_BEVEL', "mesh.bevel"),
        O("Loop Cut", 'MOD_EDGESPLIT', "mesh.loopcut_slide"),
        O("Knife", 'SCULPTMODE_HLT', "mesh.knife_tool"),
        M("Merge", 'AUTOMERGE_ON', "VIEW3D_MT_edit_mesh_merge"),
        M("Delete", 'TRASH', "VIEW3D_MT_edit_mesh_delete"),
        _OBJECT_MODE,
    ],
    "VIEW_3D|EDIT_MESH|MESH|1": [
        O("Extrude", 'EMPTY_SINGLE_ARROW', "view3d.edit_mesh_extrude_move_normal"),
        O("Bevel Vertex", 'MOD_BEVEL', "mesh.bevel", affect='VERTICES'),
        O("Select Linked", 'SELECT_EXTEND', "mesh.select_linked"),
        M("Select Similar", 'RESTRICT_SELECT_OFF', "VIEW3D_MT_edit_mesh_select_similar"),
        O("Rip", 'UNLINKED', "mesh.rip_move"),
        O("Slide", 'ARROW_LEFTRIGHT', "transform.vert_slide"),
        O("Dissolve", 'X', "mesh.dissolve_mode"),
        _CURSOR_TO_SELECTED,
    ],
    "VIEW_3D|EDIT_MESH|MESH|n": [
        O("Merge at Center", 'AUTOMERGE_ON', "mesh.merge", type='CENTER'),
        O("Merge by Distance", 'AUTOMERGE_OFF', "mesh.remove_doubles"),
        O("Fill", 'SNAP_FACE', "mesh.edge_face_add"),
        O("Inset Faces", 'FULLSCREEN_EXIT', "mesh.inset"),
        O("Bevel", 'MOD_BEVEL', "mesh.bevel"),
        O("Bridge Edge Loops", 'MOD_EDGESPLIT', "mesh.bridge_edge_loops"),
        O("Subdivide", 'MOD_SUBSURF', "mesh.subdivide"),
        O("Separate Selection", 'MOD_EXPLODE', "mesh.separate", type='SELECTED'),
    ],
    "VIEW_3D|EDIT_CURVE": [
        O("Extrude", 'EMPTY_SINGLE_ARROW', "curve.extrude_move"),
        O("Subdivide", 'MOD_SUBSURF', "curve.subdivide"),
        O("Toggle Cyclic", 'FILE_REFRESH', "curve.cyclic_toggle"),
        O("Handle Type", 'HANDLE_AUTO', "curve.handle_type_set"),
        O("Switch Direction", 'ARROW_LEFTRIGHT', "curve.switch_direction"),
        O("Smooth", 'SMOOTHCURVE', "curve.smooth"),
        O("Delete", 'TRASH', "curve.delete"),
        _OBJECT_MODE,
    ],
    "VIEW_3D|SCULPT": [
        O("Voxel Remesh", 'MOD_REMESH', "object.voxel_remesh"),
        P("Voxel Size", 'MESH_GRID', "object.data", "remesh_voxel_size"),
        O("Dyntopo", 'VIEW_PERSPECTIVE', "sculpt.dynamic_topology_toggle"),
        P("Mirror X", 'MOD_MIRROR', "object.data", "use_mirror_x"),
        O("Invert Mask", 'SELECT_DIFFERENCE', "paint.mask_flood_fill", mode='INVERT'),
        O("Clear Mask", 'X', "paint.mask_flood_fill", mode='VALUE', value=0.0),
        O("Mask Extract", 'MOD_MASK', "sculpt.paint_mask_extract"),
        O("Face Sets from Visible", 'FACE_MAPS', "sculpt.face_sets_create", mode='VISIBLE'),
    ],
    "VIEW_3D|POSE": [
        O("Clear Transforms", 'LOOP_BACK', "pose.transforms_clear"),
        O("Copy Pose", 'COPYDOWN', "pose.copy"),
        O("Paste Pose", 'PASTEDOWN', "pose.paste"),
        O("Paste Flipped", 'PASTEFLIPDOWN', "pose.paste", flipped=True),
        O("Insert Keyframe", 'KEY_HLT', "anim.keyframe_insert"),
        O("Select Mirror", 'MOD_MIRROR', "pose.select_mirror"),
        M("Parent", 'CON_CHILDOF', "VIEW3D_MT_object_parent"),
        _OBJECT_MODE,
    ],
    "VIEW_3D|PAINT_WEIGHT": [
        O("Normalize All", 'NORMALIZE_FCURVES', "object.vertex_group_normalize_all"),
        O("Smooth", 'MOD_SMOOTH', "object.vertex_group_smooth"),
        O("Clean", 'BRUSH_DATA', "object.vertex_group_clean"),
        O("Mirror", 'MOD_MIRROR', "object.vertex_group_mirror"),
        O("Limit Total", 'MOD_DECIM', "object.vertex_group_limit_total"),
        O("Quantize", 'IPO_CONSTANT', "object.vertex_group_quantize"),
        O("Invert", 'SELECT_DIFFERENCE', "object.vertex_group_invert"),
        _OBJECT_MODE,
    ],
    # Outliner (type = the ID type of what is selected there).
    "OUTLINER": [
        O("New Collection", 'COLLECTION_NEW', "outliner.collection_new", nested=True),
        O("Show Active", 'ZOOM_SELECTED', "outliner.show_active"),
        O("Expand / Collapse", 'DISCLOSURE_TRI_DOWN', "outliner.expanded_toggle"),
        O("Show One Level", 'TRIA_DOWN', "outliner.show_one_level"),
        O("Batch Rename", 'SORTALPHA', "wm.batch_rename"),
        O("Purge Unused", 'ORPHAN_DATA', "outliner.orphans_purge"),
        O("Select All", 'RESTRICT_SELECT_OFF', "outliner.select_all"),
        O("Delete", 'TRASH', "outliner.delete"),
    ],
    "OUTLINER|VIEW_LAYER|OBJECT|1": [
        O("Rename", 'SORTALPHA', "outliner.item_rename"),
        O("Show Active", 'ZOOM_SELECTED', "outliner.show_active"),
        O("Select Children", 'CON_CHILDOF', "object.select_grouped", type='CHILDREN_RECURSIVE'),
        _MOVE_TO_COLLECTION,
        O("Hide", 'HIDE_ON', "object.hide_view_set"),
        O("Duplicate", 'DUPLICATE', "outliner.id_copy"),
        O("New Collection", 'COLLECTION_NEW', "outliner.collection_new", nested=True),
        O("Delete", 'TRASH', "outliner.delete"),
    ],
    "OUTLINER|VIEW_LAYER|OBJECT|n": [
        O("Batch Rename", 'SORTALPHA', "wm.batch_rename"),
        _MOVE_TO_COLLECTION,
        O("New Collection", 'COLLECTION_NEW', "outliner.collection_new", nested=True),
        O("Hide", 'HIDE_ON', "object.hide_view_set"),
        O("Parent to Active", 'CON_CHILDOF', "object.parent_set", type='OBJECT'),
        O("Select Children", 'CON_CHILDOF', "object.select_grouped", type='CHILDREN_RECURSIVE'),
        O("Join", 'AUTOMERGE_OFF', "object.join"),
        O("Delete", 'TRASH', "outliner.delete"),
    ],
    "OUTLINER|VIEW_LAYER|COLLECTION|1": [
        O("New Collection", 'COLLECTION_NEW', "outliner.collection_new", nested=True),
        O("Exclude", 'CHECKBOX_DEHLT', "outliner.collection_exclude_set"),
        O("Instance to Scene", 'OUTLINER_OB_GROUP_INSTANCE', "outliner.collection_instance"),
        O("Select Objects", 'RESTRICT_SELECT_OFF', "outliner.collection_objects_select"),
        O("Color Tag", 'COLOR', "outliner.collection_color_tag_set"),
        O("Duplicate Collection", 'DUPLICATE', "outliner.collection_duplicate"),
        O("Disable in Renders", 'RESTRICT_RENDER_ON', "outliner.collection_disable_render"),
        O("Delete Hierarchy", 'TRASH', "outliner.collection_hierarchy_delete"),
    ],
    # Node editors (mode = tree type, type = the active node's id name).
    "NODE_EDITOR": _NODES,
    "NODE_EDITOR|ShaderNodeTree|ShaderNodeMath|1": _MATH,
    "NODE_EDITOR|GeometryNodeTree|ShaderNodeMath|1": _MATH,
    "NODE_EDITOR|CompositorNodeTree|ShaderNodeMath|1": _MATH,
    "NODE_EDITOR|ShaderNodeTree|ShaderNodeVectorMath|1": _VECTOR_MATH,
    "NODE_EDITOR|GeometryNodeTree|ShaderNodeVectorMath|1": _VECTOR_MATH,
    "NODE_EDITOR|ShaderNodeTree|ShaderNodeTexImage|1": _IMAGE_TEXTURE,
    "NODE_EDITOR|ShaderNodeTree|ShaderNodeMix|1": [
        P("Data Type", 'NODE', "node", "data_type"),
        P("Blend", 'COLOR', "node", "blend_type"),
        P("Clamp Result", 'CHECKBOX_HLT', "node", "clamp_result"),
        _NODE_VIEWER, _NODE_MUTE, _NODE_GROUP, _NODE_FRAME, _NODE_DUPLICATE,
    ],
    # Image Editor (mode = view, UV, paint or mask).
    "IMAGE_EDITOR": [
        O("Open", 'FILE_FOLDER', "image.open"),
        O("New", 'ADD', "image.new"),
        O("Save", 'FILE_TICK', "image.save"),
        O("Reload", 'FILE_REFRESH', "image.reload"),
        O("Frame All", 'ZOOM_ALL', "image.view_all", fit_view=True),
        O("Zoom 1:1", 'ZOOM_IN', "image.view_zoom_ratio", ratio=1.0),
        O("Pack", 'PACKAGE', "image.pack"),
        O("Invert Colors", 'SELECT_DIFFERENCE', "image.invert", invert_r=True, invert_g=True,
          invert_b=True),
    ],
    "IMAGE_EDITOR|UV": [
        O("Unwrap", 'UV', "uv.unwrap"),
        O("Pack Islands", 'PACKAGE', "uv.pack_islands"),
        O("Average Scale", 'CON_SIZELIKE', "uv.average_islands_scale"),
        O("Stitch", 'AUTOMERGE_ON', "uv.stitch"),
        O("Select Linked", 'SELECT_EXTEND', "uv.select_linked"),
        O("Pin", 'PINNED', "uv.pin"),
        O("Cursor to Selected", 'PIVOT_CURSOR', "uv.snap_cursor", target='SELECTED'),
        P("Sync Selection", 'UV_SYNC_SELECT', "tool", "use_uv_select_sync"),
    ],
    # Video Sequencer.
    "SEQUENCE_EDITOR": [
        M("Add", 'ADD', "SEQUENCER_MT_add"),
        O("Split", 'SCULPTMODE_HLT', "sequencer.split", type='SOFT'),
        O("Snap to Playhead", 'SNAP_ON', "sequencer.snap"),
        O("Mute", 'HIDE_ON', "sequencer.mute"),
        O("Make Meta", 'SEQ_STRIP_META', "sequencer.meta_make"),
        O("Duplicate", 'DUPLICATE', "sequencer.duplicate_move"),
        O("Delete", 'TRASH', "sequencer.delete"),
        O("Frame All", 'ZOOM_ALL', "sequencer.view_all"),
    ],
    # Animation editors.
    "DOPESHEET_EDITOR": [
        O("Insert Keyframe", 'KEY_HLT', "action.keyframe_insert"),
        O("Interpolation", 'IPO_BEZIER', "action.interpolation_type"),
        O("Handle Type", 'HANDLE_AUTO', "action.handle_type"),
        O("Keyframe Type", 'KEYTYPE_KEYFRAME_VEC', "action.keyframe_type"),
        O("Jump to Keyframes", 'NEXT_KEYFRAME', "action.frame_jump"),
        O("Duplicate", 'DUPLICATE', "action.duplicate_move"),
        O("Delete", 'TRASH', "action.delete"),
        O("Frame All", 'ZOOM_ALL', "action.view_all"),
    ],
    "GRAPH_EDITOR": [
        O("Insert Keyframe", 'KEY_HLT', "graph.keyframe_insert"),
        O("Interpolation", 'IPO_BEZIER', "graph.interpolation_type"),
        O("Handle Type", 'HANDLE_AUTO', "graph.handle_type"),
        O("Easing", 'IPO_EASE_IN_OUT', "graph.easing_type"),
        O("Smooth Keys", 'SMOOTHCURVE', "graph.smooth"),
        O("Clean Channels", 'BRUSH_DATA', "graph.clean", channels=True),
        P("Normalize", 'NORMALIZE_FCURVES', "space", "use_normalization"),
        O("Frame All", 'ZOOM_ALL', "graph.view_all"),
    ],
    "NLA_EDITOR": [
        O("Add Action Strip", 'ACTION', "nla.actionclip_add"),
        O("Tweak Mode", 'EDITMODE_HLT', "nla.tweakmode_enter"),
        O("Split", 'SCULPTMODE_HLT', "nla.split"),
        O("Mute", 'HIDE_ON', "nla.mute_toggle"),
        O("Snap to Frame", 'SNAP_ON', "nla.snap", type='CFRA'),
        O("Duplicate", 'DUPLICATE', "nla.duplicate_move"),
        O("Delete", 'TRASH', "nla.delete"),
        O("Frame All", 'ZOOM_ALL', "nla.view_all"),
    ],
    # Movie Clip Editor.
    "CLIP_EDITOR": [
        O("Track Backward", 'TRACKING_BACKWARDS', "clip.track_markers", backwards=True, sequence=True),
        O("Track Forward", 'TRACKING_FORWARDS', "clip.track_markers", backwards=False, sequence=True),
        O("Add Marker", 'ADD', "clip.add_marker_slide"),
        O("Detect Features", 'VIEWZOOM', "clip.detect_features"),
        O("Clean Tracks", 'BRUSH_DATA', "clip.clean_tracks"),
        O("Solve Camera", 'CAMERA_DATA', "clip.solve_camera"),
        O("Set Scene Frames", 'TIME', "clip.set_scene_frames"),
        O("Prefetch", 'FILE_REFRESH', "clip.prefetch"),
    ],
    # Text Editor and Python Console.
    "TEXT_EDITOR": [
        O("Run Script", 'PLAY', "text.run_script"),
        O("New", 'FILE_NEW', "text.new"),
        O("Open", 'FILE_FOLDER', "text.open"),
        O("Save", 'FILE_TICK', "text.save"),
        O("Find", 'VIEWZOOM', "text.start_find"),
        O("Comment", 'TEXT', "text.comment_toggle"),
        O("Indent", 'FORWARD', "text.indent"),
        P("Line Numbers", 'LINENUMBERS_ON', "space", "show_line_numbers"),
    ],
    "CONSOLE": [
        O("Autocomplete", 'VIEWZOOM', "console.autocomplete"),
        O("Copy", 'COPYDOWN', "console.copy"),
        O("Paste", 'PASTEDOWN', "console.paste"),
        O("Copy as Script", 'TEXT', "console.copy_as_script"),
        O("Clear Line", 'X', "console.clear_line"),
        O("Indent", 'FORWARD', "console.indent"),
        O("Unindent", 'BACK', "console.unindent"),
        O("Clear", 'TRASH', "console.clear"),
    ],
    # Spreadsheet.
    "SPREADSHEET": [
        P("Selected Only", 'RESTRICT_SELECT_OFF', "space", "show_only_selected"),
        P("Use Filter", 'FILTER', "space", "use_filter"),
        P("Domain", 'MESH_DATA', "space", "attribute_domain"),
    ],
}


def start_set(chain):
    """The start set for a context: the first key of `chain` (most specific first) with a set."""
    for key in chain:
        buttons = START_SETS.get(key)
        if buttons:
            return key, buttons
    return "", []
