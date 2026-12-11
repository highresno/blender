# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_naming. Full Copy of a scene: everything the copy made (what would be Cube.001) gets the
# new scene's name as a prefix (Cube_01 -> Bad_02_Cube_01): the new scene gets Scene Prefix switched
# on (scene_prefix.py), and a dialog asks for its name. The original scene is not touched. A copy
# of a copy replaces the prefix: Bad_Cube_01 -> Gang_Cube_01.
# Doc: docs/features/hr_naming.md.

import bpy
from bpy.props import StringProperty
from bpy.types import Operator

from . import rules

from .scene_prefix import DELIM as PREFIX_DELIM


class Pending:
    """The last full copy, for the name dialog."""
    scene_uid = None
    prefix = ""


def find(known, eligible):
    """A full copy since the last snapshot: one new scene with a Blender suffix whose objects are
    new. Returns the scene or None."""
    old_scenes = known.get("scenes")
    if old_scenes is None:
        return None
    new_scenes = [s for s in bpy.data.scenes if s.session_uid not in old_scenes]
    if len(new_scenes) != 1:
        return None
    scene = new_scenes[0]
    if not eligible(scene) or not rules.BLENDER_SUFFIX.match(scene.name):
        return None
    old_obs = known.get("objects", set())
    if not any(o.session_uid not in old_obs for o in scene.objects):
        return None  # New, Copy Settings or Linked Copy: nothing was copied.
    return scene


def suggest(parser, scene, digits):
    """Next free scene name in the source scene's group: Bad.001 -> Bad_02 (Bad stays Bad)."""
    root = parser.parse(scene.name)[0]
    width = 2 if digits == "AUTO" else int(digits)
    n = 2
    while parser.build(root, n, width) in bpy.data.scenes:
        n += 1
    return parser.build(root, n, width)


def apply(scene, name):
    """Name the new scene and switch its Scene Prefix on; scene_prefix.sync() then gives every copy
    the prefix (replacing the original scene's prefix, if it had one)."""
    scene.name = name
    scene.hr_scene_prefix = True
    Pending.scene_uid = scene.session_uid
    Pending.prefix = scene.name


def rename(new_name):
    """Rename the scene from the dialog; the prefixes follow through scene_prefix.sync()."""
    scene = next((s for s in bpy.data.scenes if s.session_uid == Pending.scene_uid), None)
    if scene is None or not new_name or new_name == scene.name:
        return False
    scene.name = new_name
    Pending.prefix = scene.name
    return True


class HR_NAMING_OT_name_scene_copy(Operator):
    """Name the scene copy; everything copied gets the name as a prefix"""
    bl_idname = "hr_naming.name_scene_copy"
    bl_label = "Name Scene Copy"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    name: StringProperty(name="Name", description="Name of the new scene, also the prefix of "
                         "everything copied with it")

    def invoke(self, context, event):
        if Pending.scene_uid is None:
            return {'CANCELLED'}
        self.name = Pending.prefix
        return context.window_manager.invoke_props_dialog(
            self, title="Name Scene Copy", confirm_text="OK")

    def draw(self, context):
        layout = self.layout
        layout.activate_init = True
        layout.prop(self, "name", text="")
        layout.label(text="Copied items get it as a prefix: {}{}Cube".format(
            self.name.strip() or Pending.prefix, PREFIX_DELIM))

    def execute(self, context):
        name = self.name.strip()
        other = bpy.data.scenes.get(name)
        if other is not None and other.session_uid != Pending.scene_uid:
            self.report({'ERROR'}, "A scene named \"{}\" already exists".format(name))
            return {'CANCELLED'}
        if not rename(name):
            return {'CANCELLED'}
        return {'FINISHED'}
