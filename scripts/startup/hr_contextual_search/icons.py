# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_contextual_search. Every row gets an icon that says what it is (Magnus 2026-12-12):
# the operator's own icon from Blender's menus where OP_ICONS knows it, else its area's icon
# (MODULE_ICONS); settings by where they live (ROOT_ICONS); objects by type.

import bpy

# Icons Blender's menus use for common operators ("module.name").
OP_ICONS = {
    "mesh.merge": 'AUTOMERGE_ON', "mesh.remove_doubles": 'AUTOMERGE_ON',
    "mesh.bevel": 'MOD_BEVEL', "mesh.subdivide": 'MOD_SUBSURF', "mesh.inset": 'FACESEL',
    "mesh.extrude_region_move": 'EDGESEL', "mesh.extrude_vertices_move": 'VERTEXSEL',
    "view3d.edit_mesh_extrude_move_normal": 'FACESEL', "mesh.loopcut_slide": 'EDGESEL',
    "mesh.knife_tool": 'SNAP_EDGE', "mesh.bisect": 'SNAP_EDGE', "mesh.spin": 'MOD_SCREW',
    "mesh.edge_face_add": 'FACESEL', "mesh.fill": 'FACESEL', "mesh.fill_grid": 'MESH_GRID',
    "mesh.bridge_edge_loops": 'EDGESEL', "mesh.vert_connect_path": 'VERTEXSEL',
    "mesh.dissolve_verts": 'VERTEXSEL', "mesh.dissolve_edges": 'EDGESEL',
    "mesh.dissolve_faces": 'FACESEL', "mesh.delete": 'TRASH', "mesh.split": 'UNLINKED',
    "mesh.separate": 'UNLINKED', "mesh.flip_normals": 'NORMALS_FACE',
    "mesh.normals_make_consistent": 'NORMALS_FACE', "mesh.mark_seam": 'UV_DATA',
    "mesh.mark_sharp": 'SHARPCURVE', "mesh.faces_shade_smooth": 'SMOOTHCURVE',
    "mesh.faces_shade_flat": 'SHARPCURVE', "mesh.symmetrize": 'MOD_MIRROR',
    "mesh.duplicate_move": 'DUPLICATE', "mesh.rip_move": 'UNLINKED', "mesh.select_all": 'RESTRICT_SELECT_OFF',
    "mesh.hide": 'HIDE_ON', "mesh.reveal": 'HIDE_OFF', "mesh.primitive_cube_add": 'MESH_CUBE',
    "mesh.primitive_plane_add": 'MESH_PLANE', "uv.unwrap": 'UV', "uv.smart_project": 'UV',
    "transform.vert_slide": 'VERTEXSEL', "transform.edge_slide": 'EDGESEL',
    "transform.translate": 'EMPTY_ARROWS', "transform.rotate": 'ORIENTATION_GLOBAL',
    "transform.resize": 'FULLSCREEN_ENTER', "transform.mirror": 'MOD_MIRROR',
    "object.shade_smooth": 'SMOOTHCURVE', "object.shade_auto_smooth": 'SMOOTHCURVE',
    "object.shade_flat": 'SHARPCURVE', "object.origin_set": 'OBJECT_ORIGIN',
    "object.transform_apply": 'CHECKMARK', "object.duplicate_move": 'DUPLICATE',
    "object.duplicate_move_linked": 'LINKED', "object.join": 'SELECT_EXTEND',
    "object.delete": 'TRASH', "object.modifier_add": 'MODIFIER',
    "object.constraint_add": 'CONSTRAINT', "object.parent_set": 'CON_CHILDOF',
    "object.parent_clear": 'UNLINKED', "object.convert": 'MESH_DATA',
    "object.hide_view_set": 'HIDE_ON', "object.hide_view_clear": 'HIDE_OFF',
    "object.select_all": 'RESTRICT_SELECT_OFF', "object.make_links_data": 'LINKED',
    "object.make_single_user": 'UNLINKED', "object.move_to_collection": 'OUTLINER_COLLECTION',
    "object.material_slot_add": 'MATERIAL', "object.camera_add": 'OUTLINER_OB_CAMERA',
    "object.light_add": 'OUTLINER_OB_LIGHT', "object.empty_add": 'OUTLINER_OB_EMPTY',
    "object.text_add": 'OUTLINER_OB_FONT', "object.voxel_remesh": 'MOD_REMESH',
    "view3d.snap_cursor_to_selected": 'CURSOR', "view3d.snap_selected_to_cursor": 'CURSOR',
    "view3d.view_selected": 'ZOOM_SELECTED', "view3d.localview": 'VIEW3D',
    "curve.cyclic_toggle": 'CURVE_BEZCURVE', "curve.subdivide": 'CURVE_BEZCURVE',
    "curve.switch_direction": 'ARROW_LEFTRIGHT', "curve.handle_type_set": 'CURVE_BEZCURVE',
    "node.mute_toggle": 'MUTE_IPO_ON', "node.duplicate_move": 'DUPLICATE',
    "node.group_make": 'NODETREE', "node.group_ungroup": 'NODETREE', "node.group_edit": 'NODETREE',
    "node.delete": 'TRASH', "node.delete_reconnect": 'TRASH', "node.link_viewer": 'HIDE_OFF',
    "node.hide_toggle": 'HIDE_ON', "node.join": 'GROUP', "node.view_selected": 'ZOOM_SELECTED',
    "node.hr_preview_active": 'HIDE_OFF', "node.add_search": 'VIEWZOOM',
    "wm.batch_rename": 'SORTALPHA', "outliner.item_rename": 'SORTALPHA',
    "outliner.collection_new": 'OUTLINER_COLLECTION', "outliner.delete": 'TRASH',
    "wm.save_mainfile": 'FILE_TICK', "wm.save_as_mainfile": 'FILE_TICK',
    "wm.open_mainfile": 'FILE_FOLDER', "wm.read_homefile": 'FILE_NEW',
    "wm.append": 'APPEND_BLEND', "wm.link": 'LINK_BLEND', "render.render": 'RENDER_STILL',
    "render.opengl": 'RENDER_STILL', "render.view_show": 'RENDER_RESULT',
    "screen.screen_full_area": 'FULLSCREEN_ENTER', "ed.undo": 'LOOP_BACK', "ed.redo": 'LOOP_FORWARDS',
    "image.save": 'FILE_TICK', "image.open": 'FILE_FOLDER', "image.new": 'IMAGE_DATA',
    "material.new": 'MATERIAL', "world.new": 'WORLD', "scene.new": 'SCENE_DATA',
}
# The area's icon when an operator is not in OP_ICONS.
MODULE_ICONS = {
    "mesh": 'MESH_DATA', "curve": 'CURVE_DATA', "curves": 'OUTLINER_OB_CURVES',
    "object": 'OBJECT_DATA', "view3d": 'VIEW3D', "transform": 'EMPTY_ARROWS',
    "sculpt": 'SCULPTMODE_HLT', "paint": 'BRUSH_DATA', "armature": 'ARMATURE_DATA',
    "pose": 'POSE_HLT', "grease_pencil": 'OUTLINER_OB_GREASEPENCIL', "uv": 'UV',
    "particle": 'PARTICLES', "lattice": 'LATTICE_DATA', "font": 'FONT_DATA', "node": 'NODE',
    "image": 'IMAGE_DATA', "graph": 'GRAPH', "anim": 'ANIM', "action": 'ACTION',
    "nla": 'NLA', "sequencer": 'SEQUENCE', "text": 'TEXT', "clip": 'TRACKER',
    "outliner": 'OUTLINER', "material": 'MATERIAL', "world": 'WORLD', "scene": 'SCENE_DATA',
    "render": 'RENDER_STILL', "file": 'FILEBROWSER', "workspace": 'WORKSPACE',
    "screen": 'WORKSPACE', "wm": 'BLENDER', "ed": 'BLENDER', "buttons": 'PROPERTIES',
}
ROOT_ICONS = {
    "scene": 'SCENE_DATA', "render": 'RENDER_STILL', "cycles": 'SHADING_RENDERED',
    "eevee": 'SHADING_RENDERED', "view_settings": 'COLOR', "tool_settings": 'TOOL_SETTINGS',
    "world": 'WORLD', "object": 'OBJECT_DATA', "object_data": 'MESH_DATA',
    "material": 'MATERIAL', "overlay": 'OVERLAY', "shading": 'SHADING_SOLID',
    "prefs_view": 'PREFERENCES', "prefs_edit": 'PREFERENCES', "prefs_inputs": 'PREFERENCES',
    "prefs_system": 'PREFERENCES',
}


def op_icon(spec):
    path = spec.partition("?")[0]
    return OP_ICONS.get(path) or MODULE_ICONS.get(path.partition(".")[0], 'BLENDER')


_icon_names = set()


def valid_icon(name):
    """The name if Blender has that icon, else 'NONE' (a wrong name would break the whole list)."""
    if not _icon_names:
        prop = bpy.types.UILayout.bl_rna.functions["prop"].parameters["icon"]
        _icon_names.update(prop.enum_items.keys())
    return name if name in _icon_names else 'NONE'


def object_icon(ob):
    name = valid_icon("OUTLINER_OB_" + ob.type)
    return name if name != 'NONE' else 'OBJECT_DATA'


