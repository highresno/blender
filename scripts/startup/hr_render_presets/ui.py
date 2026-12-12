# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_render_presets. UI:
# - Render tab, first row (prepended to RENDER_PT_context, above Render Engine):
#   "Render Preset" dropdown (name + engine, "Name*" when changed), New, Edit menu.
# - Output tab, top: "Render Each Camera…" (in RENDER_PT_hr_output_top, a tiny hook panel in
#   bl_ui/properties_output.py; Ctrl+click = playblast).
# - Camera data tab: "Render" panel with an on/off box in its header, and its "File Format"
#   sub-panel (own on/off box, closed by default).

import bpy
from bpy.types import Menu, Panel

from . import presets, sync


def _label_split(layout, text):
    """A row like use_property_split: label on the left (40%), content on the right."""
    split = layout.split(factor=0.4)
    col = split.column()
    col.alignment = 'RIGHT'
    col.label(text=text)
    return split.row(align=True)


class RENDER_MT_hr_presets(Menu):
    bl_label = "Render Presets"

    def draw(self, context):
        layout = self.layout
        current = sync.current(context.scene)[0]
        items = presets.names(context.scene)
        if not items:
            layout.label(text="No presets yet")
            return
        for name, engine in items:
            split = layout.split(factor=0.7)
            split.operator("render.hr_preset_pick", text=name,
                           depress=(name == current)).name = name
            sub = split.row()
            sub.active = False
            sub.label(text=engine)


class RENDER_MT_hr_camera_presets(Menu):
    bl_label = "Camera Render Preset"

    def draw(self, context):
        layout = self.layout
        cam = getattr(context, "camera", None)
        if cam is None:
            return
        op = layout.operator("render.hr_camera_preset_pick", text="Scene Settings",
                             depress=not cam.hr_render.preset)
        op.camera, op.name = cam.name, ""
        items = presets.names(context.scene)
        if items:
            layout.separator()
        for name, engine in items:
            split = layout.split(factor=0.7)
            op = split.operator("render.hr_camera_preset_pick", text=name,
                                depress=(name == cam.hr_render.preset))
            op.camera, op.name = cam.name, name
            sub = split.row()
            sub.active = False
            sub.label(text=engine)


class RENDER_MT_hr_preset_edit(Menu):
    bl_label = "Edit Preset"

    def draw(self, _context):
        layout = self.layout
        layout.operator("render.hr_preset_rename", text="Rename Preset…", icon='GREASEPENCIL')
        layout.operator("render.hr_preset_update", icon='FILE_REFRESH')
        layout.operator("render.hr_preset_revert", icon='LOOP_BACK')
        layout.separator()
        layout.operator("render.hr_preset_delete", text="Delete Preset…", icon='TRASH')


def draw_render_preset(self, context):
    scene = context.scene
    if scene is None or not hasattr(scene, "hr_render_presets"):
        return
    name, dirty = sync.current(scene)
    row = _label_split(self.layout, "Render Preset")
    row.menu("RENDER_MT_hr_presets", text=(name + ("*" if dirty else "")) if name else "None")
    row.operator("render.hr_preset_new", text="New", icon='ADD')
    row.menu("RENDER_MT_hr_preset_edit", text="Edit")


def draw_output_top(self, context):
    self.layout.operator("render.hr_render_each_camera", text="Render Each Camera…",
                         icon='RENDER_ANIMATION')


class DATA_PT_hr_camera_render(Panel):
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = "data"
    bl_label = "Render"

    @classmethod
    def poll(cls, context):
        return context.camera is not None and hasattr(context.camera, "hr_render")

    def draw_header(self, context):
        self.layout.prop(context.camera.hr_render, "use", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        cam = context.camera
        cr = cam.hr_render
        obj = context.object
        layout.active = cr.use

        row = layout.row()
        row.use_property_split = False
        placeholder = sync.default_path(obj) if obj is not None and obj.type == 'CAMERA' else ""
        row.prop(cr, "filepath", text="", placeholder=placeholder)

        row = _label_split(layout, "Preset")
        row.context_pointer_set("camera", cam)
        row.menu("RENDER_MT_hr_camera_presets", text=cr.preset or "Scene Settings")

        col = layout.column(align=True)
        col.prop(cr, "resolution_x", text="Resolution X")
        col.prop(cr, "resolution_y", text="Y")

        col = layout.column(align=True)
        row = col.row(align=True)
        sub = row.row(align=True)
        sub.enabled = not cr.use_markers
        sub.prop(cr, "frame_start", text="Frame Start")
        row.prop(cr, "use_markers", text="", icon='MARKER')
        sub = col.row(align=True)
        sub.enabled = not cr.use_markers
        sub.prop(cr, "frame_end", text="End")


class DATA_PT_hr_camera_render_format(Panel):
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = "data"
    bl_label = "File Format"
    bl_parent_id = "DATA_PT_hr_camera_render"
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return context.camera is not None and hasattr(context.camera, "hr_render")

    def draw_header(self, context):
        cr = context.camera.hr_render
        self.layout.active = cr.use
        self.layout.prop(cr, "use_format", text="")

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        cr = context.camera.hr_render
        scene = context.scene
        obj = context.object
        layout.active = cr.use and cr.use_format
        if obj is not None and scene.camera == obj and \
                scene.hr_render_presets.applied_cam == obj.name:
            # This camera rules the scene: the scene's format is its format (edits go to it).
            rd = scene.render
            col = layout.column(heading="Saving")
            col.prop(rd, "use_file_extension")
            layout.template_image_settings(rd.image_settings, color_management=False)
        else:
            fmt = sync._loads(cr.format).get("render.image_settings.file_format", "")
            row = _label_split(layout, "File Format")
            row.label(text=fmt.replace("_", " ").title() if fmt else "Scene Settings")
            layout.operator("render.hr_camera_make_active", icon='OUTLINER_OB_CAMERA')


CLASSES = (
    RENDER_MT_hr_presets,
    RENDER_MT_hr_camera_presets,
    RENDER_MT_hr_preset_edit,
    DATA_PT_hr_camera_render,
    DATA_PT_hr_camera_render_format,
)


def register():
    bpy.types.RENDER_PT_context.prepend(draw_render_preset)
    hook = getattr(bpy.types, "RENDER_PT_hr_output_top", None)
    if hook is not None:
        hook.append(draw_output_top)


def unregister():
    try:
        bpy.types.RENDER_PT_context.remove(draw_render_preset)
    except Exception:
        pass
    hook = getattr(bpy.types, "RENDER_PT_hr_output_top", None)
    if hook is not None:
        try:
            hook.remove(draw_output_top)
        except Exception:
            pass
