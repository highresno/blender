# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_naming. Full Copy of a scene: everything the copy made (what would be Cube.001) gets the
# new scene's name as a prefix, Cube_01 -> Bad_Cube_01, and a dialog asks for the scene's name.
# The original scene is not touched. A copy of a copy adds a prefix: Gang_Bad_Cube_01.
# Doc: docs/features/hr_naming.md.

import bpy
from bpy.props import StringProperty
from bpy.types import Operator

from . import rules

PREFIX_DELIM = "_"


class Pending:
    """The last full copy, for the name dialog: scene uid, prefix given, renamed IDs."""
    scene_uid = None
    prefix = ""
    ids = []  # [(attr, session_uid)]


def find(known, attrs, eligible):
    """A full copy since the last snapshot: one new scene with a Blender suffix whose objects are
    new. Returns (scene, [(attr, id)]) with every new .001 ID it made, or None."""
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
    ids = []
    for attr in attrs:
        if attr == "scenes":
            continue
        k = known.get(attr, set())
        for i in getattr(bpy.data, attr, ()):
            if i.session_uid not in k and eligible(i) and rules.BLENDER_SUFFIX.match(i.name):
                ids.append((attr, i))
    return scene, ids


def suggest(parser, scene, digits):
    """Next free scene name in the source scene's group: Bad.001 -> Bad_02 (Bad stays Bad)."""
    root = parser.parse(scene.name)[0]
    width = 2 if digits == "AUTO" else int(digits)
    n = 2
    while parser.build(root, n, width) in bpy.data.scenes:
        n += 1
    return parser.build(root, n, width)


def _core(name):
    m = rules.BLENDER_SUFFIX.match(name)
    return m.group("base") if m else name


def apply(scene, ids, name):
    """Name the scene and prefix the IDs. Returns {(attr, uid): old_name}."""
    old = {("scenes", scene.session_uid): scene.name}
    scene.name = name
    prefix = scene.name
    for attr, i in ids:
        old[(attr, i.session_uid)] = i.name
        i.name = prefix + PREFIX_DELIM + _core(i.name)
    Pending.scene_uid = scene.session_uid
    Pending.prefix = prefix
    Pending.ids = [(attr, i.session_uid) for attr, i in ids]
    return old


def _lookup(attr, uid):
    for i in getattr(bpy.data, attr, ()):
        if i.session_uid == uid:
            return i
    return None


def rename(new_name):
    """Change the scene's name and the prefix it gave (only names still starting with it)."""
    scene = _lookup("scenes", Pending.scene_uid)
    if scene is None or not new_name or new_name == Pending.prefix:
        return False
    old_start = Pending.prefix + PREFIX_DELIM
    scene.name = new_name
    prefix = scene.name
    for attr, uid in Pending.ids:
        i = _lookup(attr, uid)
        if i is not None and i.name.startswith(old_start):
            i.name = prefix + PREFIX_DELIM + i.name[len(old_start):]
    Pending.prefix = prefix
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
        from . import snapshot  # the package, loaded by now
        snapshot()
        return {'FINISHED'}
