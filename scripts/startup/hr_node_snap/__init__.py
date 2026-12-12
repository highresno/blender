# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_node_snap. Ctrl while moving nodes (drag or G) snaps to the grid and to guides: edges
# and centers of other visible nodes, Node Layout's X/Y Spacing, and socket height so links are
# straight; Shift locks the move to X. The snapping and the guide lines are C++
# (editors/transform/hr_node_snap.cc); this package turns it on, keeps its settings and hands them
# to C++.
# See docs/features/hr_node_snap.md.
#
# Stored in <config>/hr_node_snap.json (each channel has its own): {"distance": 8}

import json
import os

import bpy
from bpy.props import IntProperty, PointerProperty
from bpy.types import Panel, PropertyGroup

import hr_features

FEATURE = "hr_node_snap"
FACTORY = {"distance": 8}
# Used when Node Layout (hr_node_straighten) is off; same as its factory spacing.
SPACING_FALLBACK = (40, 20)
_data = None
_last_sent = None


def _path():
    return os.path.join(bpy.utils.user_resource('CONFIG'), "hr_node_snap.json")


def _load():
    global _data
    if _data is None:
        _data = dict(FACTORY)
        try:
            with open(_path(), encoding="utf-8") as f:
                raw = json.load(f)
            value = raw.get("distance") if isinstance(raw, dict) else None
            if isinstance(value, int) and not isinstance(value, bool):
                _data["distance"] = max(0, min(100, value))
        except (OSError, ValueError):
            pass
    return _data


def _save():
    try:
        path = _path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(_data, f, indent=1)
    except OSError:
        pass


def _spacing():
    # Node Layout's X/Y Spacing (N panel › Tool › Node Layout), when that feature runs.
    props = getattr(bpy.context.window_manager, "hr_straighten", None)
    if props is None:
        return SPACING_FALLBACK
    return props.x_spacing, props.y_spacing


def _send(enabled):
    global _last_sent
    if enabled:
        x, y = _spacing()
        values = (True, float(_load()["distance"]), float(x), float(y))
    else:
        values = (False, 8.0, 40.0, 20.0)
    if values != _last_sent:
        bpy.types.SpaceNodeEditor.hr_snap_set(
            enabled=values[0], distance=values[1], spacing_x=values[2], spacing_y=values[3])
        _last_sent = values


def _tick():
    # Picks up changes to Node Layout's spacing (cheap: sends only when something changed).
    try:
        _send(True)
    except Exception:
        # Keep the timer: returning None would stop spacing updates until restart.
        hr_features.report_error(FEATURE)
    return 0.5


def _get_distance(self):
    return _load()["distance"]


def _set_distance(self, value):
    _load()["distance"] = value
    _save()
    _send(True)


class HR_NodeSnapProps(PropertyGroup):
    distance: IntProperty(
        name="Snap Distance",
        description="How close (in screen pixels) a guide must be before Ctrl snaps to it",
        subtype='PIXEL', min=0, max=100, soft_max=30,
        get=_get_distance, set=_set_distance)


class NODE_PT_hr_node_snap(Panel):
    # Next to Node Layout in the sidebar's Tool tab (Magnus 2026-12-11: settings where he works).
    bl_space_type = 'NODE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Tool"
    bl_label = "Node Snapping"
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return context.space_data.edit_tree is not None

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.prop(context.window_manager.hr_node_snap, "distance")
        col = layout.column(align=True)
        col.label(text="Ctrl: snap to grid and guides", icon='INFO')
        col.label(text="Shift: move along X only")
        col.label(text="Both stop at Node Layout spacing")
        if getattr(context.window_manager, "hr_straighten", None) is not None:
            col.label(text="Spacing: X/Y Spacing in Node Layout")


def _register():
    global _data, _last_sent
    _data = None
    _last_sent = None
    if not hasattr(bpy.types.SpaceNodeEditor, "hr_snap_set"):
        raise RuntimeError("This build has no node snapping yet: update and restart")
    bpy.utils.register_class(HR_NodeSnapProps)
    bpy.types.WindowManager.hr_node_snap = PointerProperty(type=HR_NodeSnapProps)
    bpy.utils.register_class(NODE_PT_hr_node_snap)
    # The spacing comes from Node Layout, which may register after this package.
    bpy.app.timers.register(_tick, first_interval=0.0, persistent=True)


def _unregister():
    global _last_sent
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    if hasattr(bpy.types.SpaceNodeEditor, "hr_snap_set"):
        bpy.types.SpaceNodeEditor.hr_snap_set(enabled=False)
    _last_sent = None
    if "bl_rna" in NODE_PT_hr_node_snap.__dict__:
        bpy.utils.unregister_class(NODE_PT_hr_node_snap)
    if hasattr(bpy.types.WindowManager, "hr_node_snap"):
        del bpy.types.WindowManager.hr_node_snap
    if "bl_rna" in HR_NodeSnapProps.__dict__:
        bpy.utils.unregister_class(HR_NodeSnapProps)


register, unregister = hr_features.gate("hr_node_snap", _register, _unregister)
