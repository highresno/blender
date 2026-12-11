# SPDX-License-Identifier: GPL-3.0-or-later
# fork: hr_view_sync. Workspace View Sync: keeps the 3D view (position, zoom, rotation, camera),
# shading mode, shading settings and overlays shared across workspaces and windows. A lock and
# a popover in the 3D View header; each workspace has a checkbox and its own four sync buttons,
# stored by workspace name in <config>/hr_view_sync.json.
# From Magnus's add-on Workspace View Sync 1.0.0, which was inspired by "Synchronize Workspaces"
# by Michael Soluyanov (GPL-3.0-or-later). See docs/features/hr_view_sync.md.

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty

import hr_features

from . import blender_io, settings
from .engine import Engine

FEATURE = "hr_view_sync"
INTERVAL = 0.05
OLD_ADDON = "workspace_view_sync"

engine = Engine(blender_io.IO)
_last_error = [None]

# (key, name, icon, description); the icons are the add-on's.
BUTTONS = (
    ("view", "Position, Zoom and Rotation", 'VIEW3D',
     "Sync where the view looks from: position, zoom, rotation and camera view"),
    ("shading_type", "Shading Mode", 'SHADING_TEXTURE',
     "Sync the shading mode (Wireframe, Solid, Material Preview, Rendered)"),
    ("shading", "Shading Settings", 'PREFERENCES',
     "Sync the shading settings (lighting, color, X-ray, options)"),
    ("overlay", "Overlays", 'OVERLAY',
     "Sync the overlay settings"),
)


def _redraw():
    wm = bpy.context.window_manager
    if wm is None:
        return
    for window in wm.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


def _tick():
    try:
        engine.tick(settings.enabled())
        _last_error[0] = None
    except Exception:
        import traceback
        msg = traceback.format_exc()
        if msg != _last_error[0]:  # report each new error once, not 20 times a second
            _last_error[0] = msg
            hr_features.report_error(FEATURE, msg)
    return INTERVAL


@persistent
def _on_load(*_):
    engine.reset()


# Properties with get/set: the values live in the JSON file by workspace name, not in the .blend.

def _ws_prop(key, name, description):
    def get(self):
        return settings.value(self.name, key)

    def set(self, on):
        settings.set_value(self.name, key, on)
        _redraw()

    return BoolProperty(name=name, description=description, get=get, set=set)


def _get_enabled(_self):
    return settings.enabled()


def _set_enabled(_self, on):
    settings.set_enabled(on)
    _redraw()


_WS_PROPS = (("hr_view_sync", _ws_prop(
    "on", "Sync This Workspace",
    "Sync this workspace's 3D view with the other workspaces (stored by workspace name)")),) + tuple(
    ("hr_view_sync_" + key, _ws_prop(key, name, description))
    for key, name, _icon, description in BUTTONS)


class VIEW3D_PT_hr_view_sync(bpy.types.Panel):
    bl_label = "Workspace View Sync"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_ui_units_x = 12

    def draw(self, context):
        layout = self.layout
        layout.label(text="Workspace View Sync")
        col = layout.column()
        for ws in bpy.data.workspaces:
            row = col.row()
            row.prop(ws, "hr_view_sync", text=ws.name)
            sub = row.row(align=True)
            sub.active = ws.hr_view_sync
            for key, _name, icon, _description in BUTTONS:
                sub.prop(ws, "hr_view_sync_" + key, text="", icon=icon, toggle=True)


def _draw_header(self, context):
    # Only in the viewport that is synced (the biggest one per window).
    try:
        if context.area != blender_io.biggest_view3d(context.screen):
            return
        wm = context.window_manager
        on = wm.hr_view_sync
        row = self.layout.row(align=True)
        row.prop(wm, "hr_view_sync", text="", toggle=True,
                 icon='LOCKVIEW_ON' if on else 'LOCKVIEW_OFF')
        sub = row.row(align=True)
        sub.active = on
        sub.popover(VIEW3D_PT_hr_view_sync.__name__, text="")  # Blender draws the arrow itself
    except Exception:
        hr_features.report_error(FEATURE)


def _old_addon_on(context):
    return any(name == OLD_ADDON or name.endswith("." + OLD_ADDON)
               for name in context.preferences.addons.keys())


def _draw_settings(layout, context):
    if _old_addon_on(context):
        layout.label(text="The Workspace View Sync add-on is also enabled: disable it",
                     icon='ERROR')
    layout.label(text="Lock and options: 3D View header (biggest viewport of each window)")


def _register():
    settings.forget()
    bpy.types.WindowManager.hr_view_sync = BoolProperty(
        name="Sync Views",
        description="Keep 3D viewports in sync across workspaces",
        get=_get_enabled, set=_set_enabled)
    for name, prop in _WS_PROPS:
        setattr(bpy.types.WorkSpace, name, prop)
    bpy.utils.register_class(VIEW3D_PT_hr_view_sync)
    bpy.types.VIEW3D_HT_header.append(_draw_header)
    bpy.app.handlers.load_post.append(_on_load)
    engine.reset()
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=0.5, persistent=True)


def _unregister():
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    try:
        bpy.types.VIEW3D_HT_header.remove(_draw_header)
    except ValueError:
        pass
    if "bl_rna" in VIEW3D_PT_hr_view_sync.__dict__:
        bpy.utils.unregister_class(VIEW3D_PT_hr_view_sync)
    for name, _prop in _WS_PROPS:
        if hasattr(bpy.types.WorkSpace, name):
            delattr(bpy.types.WorkSpace, name)
    if hasattr(bpy.types.WindowManager, "hr_view_sync"):
        del bpy.types.WindowManager.hr_view_sync
    engine.reset()


register, unregister = hr_features.gate("hr_view_sync", _register, _unregister,
                                        draw_settings=_draw_settings)
