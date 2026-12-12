# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_node_straighten. Node Layout panel in the node editor sidebar (Tool tab): the four layout buttons, spacing
# and glide time, remembered between sessions, with Make Default / Reset to Default.
# See docs/features/hr_node_straighten.md.
#
# Stored in <config>/hr_node_straighten.json (each channel has its own):
#   {"current": {...}, "default": {...}}  "default" is what Make Default saved (factory if absent).

import json
import os

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty, PointerProperty
from bpy.types import Operator, Panel, PropertyGroup

FACTORY = {"x_spacing": 40, "y_spacing": 20, "glide": 0.18}
_data = None


def _path():
    return os.path.join(bpy.utils.user_resource('CONFIG'), "hr_node_straighten.json")


def _clean(values):
    out = dict(FACTORY)
    if isinstance(values, dict):
        for k, v in FACTORY.items():
            if isinstance(values.get(k), (int, float)) and not isinstance(values.get(k), bool):
                out[k] = type(v)(values[k])
    return out


def _load():
    global _data
    if _data is not None:
        return _data
    raw = {}
    try:
        with open(_path(), encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        pass
    if not isinstance(raw, dict):
        raw = {}
    default = _clean(raw.get("default", FACTORY))
    _data = {"current": _clean(raw.get("current", default)), "default": default}
    return _data


def _save():
    try:
        path = _path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(_data, f, indent=1)
    except OSError:
        pass


def get(key):
    return _load()["current"][key]


def _prop(key):
    def getter(self):
        return get(key)

    def setter(self, value):
        _load()["current"][key] = value
        _save()
    return getter, setter


class HR_StraightenProps(PropertyGroup):
    x_spacing: IntProperty(
        name="X Spacing", description="Horizontal space between columns (Clean Up, Space Horizontally)",
        subtype='PIXEL', min=0, soft_max=200, max=1000,
        get=_prop("x_spacing")[0], set=_prop("x_spacing")[1])
    y_spacing: IntProperty(
        name="Y Spacing", description="Vertical space between stacked nodes (Clean Up, Space Vertically)",
        subtype='PIXEL', min=0, soft_max=100, max=1000,
        get=_prop("y_spacing")[0], set=_prop("y_spacing")[1])
    glide: FloatProperty(
        name="Glide Time", description="Seconds the nodes take to glide into place (0 = instant)",
        subtype='TIME_ABSOLUTE', min=0.0, max=2.0, step=1, precision=2,
        get=_prop("glide")[0], set=_prop("glide")[1])


class NODE_OT_hr_straighten_defaults(Operator):
    """Save these settings as the default, or go back to the default"""
    bl_idname = "node.hr_straighten_defaults"
    bl_label = "Node Layout Defaults"
    bl_options = {'INTERNAL'}

    make: BoolProperty(options={'SKIP_SAVE'})
    factory: BoolProperty(options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, props):
        if props.make:
            return "Use these settings as the default from now on"
        if props.factory:
            return "Go back to the built-in settings and forget the saved default"
        return "Go back to the saved default settings"

    def execute(self, context):
        data = _load()
        if self.make:
            data["default"] = dict(data["current"])
            self.report({'INFO'}, "Saved as default")
        elif self.factory:
            data["default"] = dict(FACTORY)
            data["current"] = dict(FACTORY)
        else:
            data["current"] = dict(data["default"])
        _save()
        for area in context.screen.areas if context.screen else ():
            if area.type == 'NODE_EDITOR':
                area.tag_redraw()
        return {'FINISHED'}


class NODE_PT_hr_straighten(Panel):
    bl_space_type = 'NODE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Tool"
    bl_label = "Node Layout"
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return context.space_data.edit_tree is not None

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        props = context.window_manager.hr_straighten
        from . import draw_operators
        draw_operators(layout.column(align=True))
        col = layout.column(align=True)
        col.prop(props, "x_spacing")
        col.prop(props, "y_spacing")
        layout.prop(props, "glide")
        row = layout.row(align=True)
        row.operator(NODE_OT_hr_straighten_defaults.bl_idname, text="Reset to Default")
        row.operator(NODE_OT_hr_straighten_defaults.bl_idname, text="Make Default").make = True
        row.operator(NODE_OT_hr_straighten_defaults.bl_idname, text="",
                     icon='LOOP_BACK').factory = True


classes = (HR_StraightenProps, NODE_OT_hr_straighten_defaults, NODE_PT_hr_straighten)


def register():
    global _data
    _data = None
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.hr_straighten = PointerProperty(type=HR_StraightenProps)


def unregister():
    del bpy.types.WindowManager.hr_straighten
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
