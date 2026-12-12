# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_render_presets. Preset operators: choose, New, Rename, Update, Revert, Delete.
# The Render tab works on the active camera's preset when that camera uses one, else on the
# scene's own preset (sync.target).

import json

import bpy
from bpy.props import StringProperty
from bpy.types import Operator

from . import presets, sync


def _report_skipped(op, skipped):
    if skipped:
        op.report({'WARNING'}, "Skipped {} setting{} this Blender does not know (see console)"
                  .format(len(skipped), "" if len(skipped) == 1 else "s"))


def _redraw(context):
    sync.invalidate()
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'PROPERTIES':
                area.tag_redraw()


def _save_everywhere(name, data):
    for scene in bpy.data.scenes:
        if hasattr(scene, "hr_render_presets") and presets.file_item(scene, name) is not None:
            presets.file_save(scene, name, data)
    presets.library_save(name, data)


class RENDER_OT_hr_preset_pick(Operator):
    bl_idname = "render.hr_preset_pick"
    bl_label = "Use Render Preset"
    bl_description = "Use this render preset"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    name: StringProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        scene = context.scene
        data = presets.lookup(scene, self.name)
        if data is None:
            self.report({'ERROR'}, "Preset '{}' not found".format(self.name))
            return {'CANCELLED'}
        kind, obj = sync.target(scene)
        if kind == "CAMERA":
            presets.ensure_in_file(scene, self.name)
            obj.data.hr_render.preset = self.name  # Applies through its update callback.
            skipped = []
        else:
            skipped = sync.apply_scene_preset(scene, self.name, data)
        _report_skipped(self, skipped)
        _redraw(context)
        return {'FINISHED'}


class RENDER_OT_hr_camera_preset_pick(Operator):
    bl_idname = "render.hr_camera_preset_pick"
    bl_label = "Camera Render Preset"
    bl_description = "The render preset this camera uses"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    camera: StringProperty(options={'SKIP_SAVE'})
    name: StringProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        cam = bpy.data.cameras.get(self.camera)
        if cam is None:
            return {'CANCELLED'}
        if self.name:
            presets.ensure_in_file(context.scene, self.name)
        cam.hr_render.preset = self.name
        _redraw(context)
        return {'FINISHED'}


class RENDER_OT_hr_preset_new(Operator):
    bl_idname = "render.hr_preset_new"
    bl_label = "New Preset"
    bl_description = "Save the current render settings as a new preset"
    bl_options = {'REGISTER', 'UNDO'}

    name: StringProperty(name="Name", options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        n = 1
        while presets.exists(context.scene, "Preset {}".format(n)):
            n += 1
        self.name = "Preset {}".format(n)
        return context.window_manager.invoke_props_dialog(self, title="New Preset",
                                                          confirm_text="OK")

    def draw(self, _context):
        self.layout.prop(self, "name", text="")

    def execute(self, context):
        scene = context.scene
        name = self.name.strip()
        if not name:
            return {'CANCELLED'}
        if presets.exists(scene, name):
            self.report({'ERROR'}, "A preset named '{}' already exists".format(name))
            return {'CANCELLED'}
        kind, obj = sync.target(scene)
        data = sync.preset_settings(scene, obj) if kind == "CAMERA" else sync.own_settings(scene)
        try:
            presets.library_save(name, data)
        except OSError as ex:
            self.report({'WARNING'}, "Saved in this file only: {}".format(ex))
        presets.file_save(scene, name, data)
        if kind == "CAMERA":
            obj.data.hr_render.preset = name
        else:
            sync.apply_scene_preset(scene, name, data)
        _redraw(context)
        return {'FINISHED'}


def _has_preset(context):
    return bool(context.scene and sync.current(context.scene)[0])


class RENDER_OT_hr_preset_rename(Operator):
    bl_idname = "render.hr_preset_rename"
    bl_label = "Rename Preset"
    bl_description = "Rename this preset (library, this file and its cameras)"
    bl_options = {'REGISTER', 'UNDO'}

    name: StringProperty(name="Name", options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _has_preset(context)

    def invoke(self, context, _event):
        self.name = sync.current(context.scene)[0]
        return context.window_manager.invoke_props_dialog(self, title="Rename Preset",
                                                          confirm_text="Rename")

    def draw(self, _context):
        self.layout.prop(self, "name", text="")

    def execute(self, context):
        scene = context.scene
        old = sync.current(scene)[0]
        new = self.name.strip()
        if not new or new == old:
            return {'CANCELLED'}
        if presets.exists(scene, new):
            self.report({'ERROR'}, "A preset named '{}' already exists".format(new))
            return {'CANCELLED'}
        try:
            presets.library_rename(old, new)
        except OSError as ex:
            self.report({'WARNING'}, "Renamed in this file only: {}".format(ex))
        sync._guard[0] = True  # Renaming must not re-apply cameras.
        try:
            for sc in bpy.data.scenes:
                st = getattr(sc, "hr_render_presets", None)
                if st is None:
                    continue
                item = presets.file_item(sc, old)
                if item is not None:
                    item.name = new
                if st.active == old:
                    st.active = new
            for cam in bpy.data.cameras:
                if cam.hr_render.preset == old:
                    cam.hr_render.preset = new
        finally:
            sync._guard[0] = False
        _redraw(context)
        return {'FINISHED'}


class RENDER_OT_hr_preset_update(Operator):
    bl_idname = "render.hr_preset_update"
    bl_label = "Update Preset to Current"
    bl_description = "Save the current render settings into this preset"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(context.scene and sync.current(context.scene)[1])

    def execute(self, context):
        scene = context.scene
        st = scene.hr_render_presets
        name = sync.current(scene)[0]
        kind, obj = sync.target(scene)
        if kind == "CAMERA":
            keys = sync.owned_keys(obj)
            data = dict(presets.lookup(scene, name) or {})
            now = {k: v for k, v in presets.capture(scene).items() if k not in keys}
            data.update(now)
            st.cam_ref = json.dumps(now)
        else:
            data = sync.own_settings(scene)
            st.scene_ref = json.dumps(data)
        try:
            _save_everywhere(name, data)
        except OSError as ex:
            self.report({'WARNING'}, "Saved in this file only: {}".format(ex))
        _redraw(context)
        return {'FINISHED'}


class RENDER_OT_hr_preset_revert(Operator):
    bl_idname = "render.hr_preset_revert"
    bl_label = "Revert Preset"
    bl_description = "Undo the changes made since this preset was applied"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(context.scene and sync.current(context.scene)[1])

    def execute(self, context):
        scene = context.scene
        kind, _obj = sync.target(scene)
        if kind == "CAMERA":
            skipped = sync.sync(scene, force=True)
        else:
            name = scene.hr_render_presets.active
            skipped = sync.apply_scene_preset(scene, name, presets.lookup(scene, name) or {})
        _report_skipped(self, skipped)
        _redraw(context)
        return {'FINISHED'}


class RENDER_OT_hr_preset_delete(Operator):
    bl_idname = "render.hr_preset_delete"
    bl_label = "Delete Preset"
    bl_description = "Delete this preset from the library and this file"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _has_preset(context)

    def invoke(self, context, event):
        name = sync.current(context.scene)[0]
        return context.window_manager.invoke_confirm(
            self, event, title="Delete Preset", message="Delete “{}”?".format(name),
            confirm_text="Delete", icon='WARNING')

    def execute(self, context):
        scene = context.scene
        name = sync.current(scene)[0]
        presets.library_delete(name)
        ruling = sync.ruling_camera(scene)
        reapply = ruling is not None and ruling.data.hr_render.preset == name
        sync._guard[0] = True
        try:
            for sc in bpy.data.scenes:
                st = getattr(sc, "hr_render_presets", None)
                if st is None:
                    continue
                for i, item in enumerate(st.items):
                    if item.name == name:
                        st.items.remove(i)
                        break
                if st.active == name:
                    st.active = ""
                    st.scene_ref = ""
            for cam in bpy.data.cameras:
                if cam.hr_render.preset == name:
                    cam.hr_render.preset = ""
        finally:
            sync._guard[0] = False
        if reapply:
            sync.sync(scene, force=True)
        _redraw(context)
        return {'FINISHED'}


class RENDER_OT_hr_camera_make_active(Operator):
    bl_idname = "render.hr_camera_make_active"
    bl_label = "Make Active Camera"
    bl_description = "Make this the scene's camera, to edit its file format"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    def execute(self, context):
        obj = context.object
        if obj is None or obj.type != 'CAMERA':
            return {'CANCELLED'}
        context.scene.camera = obj
        sync.sync(context.scene)
        _redraw(context)
        return {'FINISHED'}


CLASSES = (
    RENDER_OT_hr_preset_pick,
    RENDER_OT_hr_camera_preset_pick,
    RENDER_OT_hr_preset_new,
    RENDER_OT_hr_preset_rename,
    RENDER_OT_hr_preset_update,
    RENDER_OT_hr_preset_revert,
    RENDER_OT_hr_preset_delete,
    RENDER_OT_hr_camera_make_active,
)
