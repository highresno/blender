# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_render_presets. Data saved in the .blend (bpy.props, stored as system properties; the
# official Blender keeps them but ignores them):
# - Scene.hr_render_presets: the file's preset copies, the scene's chosen preset, and the state
#   of the camera that rules the scene (its baseline = the scene's own values).
# - Camera.hr_render: the camera's Render panel.

import json

import bpy
import hr_features
from bpy.props import (BoolProperty, CollectionProperty, IntProperty, PointerProperty,
                       StringProperty)
from bpy.types import PropertyGroup

from . import presets, sync

FEATURE = "hr_render_presets"


def _reported(fn):
    # Errors in these callbacks show in Brew Features (Blender would only print them).
    def callback(self, context):
        try:
            fn(self, context)
        except Exception:
            hr_features.report_error(FEATURE)
    return callback


class HR_RenderPresetItem(PropertyGroup):
    # name: the preset's name (PropertyGroup.name)
    data: StringProperty(description="Preset settings (JSON)")


class HR_RenderPresetsScene(PropertyGroup):
    items: CollectionProperty(type=HR_RenderPresetItem)
    active: StringProperty(description="The scene's own render preset")
    scene_ref: StringProperty(description="Scene settings right after its preset was applied")
    applied_cam: StringProperty(description="Camera object whose Render settings rule the scene")
    baseline: StringProperty(description="The scene's own values while a camera rules")
    applied: StringProperty(description="What the ruling camera set (to see panel edits)")
    cam_ref: StringProperty(description="Settings right after the camera's preset was applied")


@_reported
def _on_use(self, context):
    if sync._guard[0]:
        return
    if self.use and not self.initialized:
        scene = context.scene
        self.initialized = True
        sync._guard[0] = True
        try:
            self.resolution_x = int(sync.own_value(scene, "render.resolution_x") or 1920)
            self.resolution_y = int(sync.own_value(scene, "render.resolution_y") or 1080)
            self.frame_start = int(sync.own_value(scene, "frame_start") or 1)
            self.frame_end = int(sync.own_value(scene, "frame_end") or 250)
        finally:
            sync._guard[0] = False
    for scene in bpy.data.scenes:
        if scene.camera is not None and scene.camera.data == self.id_data:
            sync.sync(scene)


@_reported
def _on_rule_change(self, context):
    # Preset, File Format on/off, markers: apply the camera again (drops temporary edits).
    if sync._guard[0]:
        return
    if self.use_format and not self.format:
        scene = context.scene
        self.format = json.dumps(presets.capture(scene, presets.FORMAT_STRUCTS))
    for scene, _obj in list(sync.scenes_ruled_by(self.id_data)):
        sync.sync(scene, force=True)


@_reported
def _on_value(self, context):
    if sync._guard[0]:
        return
    for scene, obj in list(sync.scenes_ruled_by(self.id_data)):
        sync.apply_owned(scene, obj)


class HR_CameraRender(PropertyGroup):
    use: BoolProperty(
        name="Render",
        description="This camera renders with its own preset, resolution, frame range and output",
        update=_on_use)
    initialized: BoolProperty(options={'HIDDEN'})
    preset: StringProperty(name="Preset", update=_on_rule_change)
    filepath: StringProperty(
        name="Output Path", subtype='FILE_PATH',
        description="Where this camera's renders go (empty: //render/<camera>/####)",
        update=_on_value)
    resolution_x: IntProperty(name="Resolution X", default=1920, min=4, max=65536,
                              subtype='PIXEL', update=_on_value)
    resolution_y: IntProperty(name="Resolution Y", default=1080, min=4, max=65536,
                              subtype='PIXEL', update=_on_value)
    frame_start: IntProperty(name="Frame Start", default=1, update=_on_value)
    frame_end: IntProperty(name="End", default=250, update=_on_value)
    use_markers: BoolProperty(
        name="Use Markers",
        description="Frame range from the timeline markers bound to this camera",
        update=_on_rule_change)
    use_format: BoolProperty(
        name="File Format",
        description="This camera saves in its own file format",
        update=_on_rule_change)
    format: StringProperty(description="File format settings (JSON)")
    include: BoolProperty(name="Include", default=True,
                          description="Render this camera in Render Each Camera")


CLASSES = (HR_RenderPresetItem, HR_RenderPresetsScene, HR_CameraRender)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.hr_render_presets = PointerProperty(type=HR_RenderPresetsScene)
    bpy.types.Camera.hr_render = PointerProperty(type=HR_CameraRender)


def unregister():
    if hasattr(bpy.types.Camera, "hr_render"):
        del bpy.types.Camera.hr_render
    if hasattr(bpy.types.Scene, "hr_render_presets"):
        del bpy.types.Scene.hr_render_presets
    for cls in reversed(CLASSES):
        if "bl_rna" in cls.__dict__:
            bpy.utils.unregister_class(cls)
