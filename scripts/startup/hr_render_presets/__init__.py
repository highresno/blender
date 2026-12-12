# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_render_presets. Render Presets: save all render settings as a preset (Render tab,
# top), give each camera its own preset, resolution, frame range, output path and file format
# (Camera tab › Render), and render or playblast every camera in one go (Output tab, top).
# See docs/features/hr_render_presets.md.
#
# presets.py: what a preset holds, the shared library folder and the copy in the .blend.
# sync.py: the active camera's Render settings rule the scene; edits go back to the camera.
# props.py: the data saved in the .blend. ops.py: preset operators. ui.py: panels and menus.
# each_camera.py: Render Each Camera… / Ctrl: Playblast Each Camera.

import bpy
from bpy.app.handlers import persistent

import hr_features

from . import each_camera, ops, presets, props, sync, ui

FEATURE = "hr_render_presets"


def _sync_all():
    for scene in bpy.data.scenes:
        if scene.hr_render_presets.applied_cam or scene.camera is not None:
            sync.sync(scene)


@persistent
def _on_depsgraph(scene, _depsgraph):
    try:
        sync.invalidate()
        if not sync._guard[0]:
            sync.sync(scene)
    except Exception:
        hr_features.report_error(FEATURE)


@persistent
def _on_load(_dummy):
    try:
        sync.invalidate()
        _sync_all()
    except Exception:
        hr_features.report_error(FEATURE)


_stale = [0]  # Ticks the render flag has been set with no render job running.


def _clear_stale_render_flag():
    # A render that ends without render_complete/render_cancel would leave the flag set and stop
    # all syncing until restart. Three ticks (1.5 s) without a render job clear it.
    if sync.busy["render"] and not bpy.app.is_job_running('RENDER'):
        _stale[0] += 1
        if _stale[0] >= 3:
            sync.busy["render"] = False
            _stale[0] = 0
    else:
        _stale[0] = 0


def _tick():
    # Catches camera changes the depsgraph handler missed (playback stopped, markers, undo).
    try:
        _clear_stale_render_flag()
        for scene in {window.scene for window in bpy.context.window_manager.windows}:
            sync.sync(scene)
    except Exception:
        hr_features.report_error(FEATURE)
        return 2.0
    return 0.5


HANDLERS = (
    ("depsgraph_update_post", _on_depsgraph),
    ("load_post", _on_load),
)


def _restore_scenes():
    # Off (and so removal) gives every scene its own values back: a camera that rules the scene
    # has set its resolution, frames, path, format and preset on it (the scene's are in baseline).
    for scene in bpy.data.scenes:
        try:
            st = getattr(scene, "hr_render_presets", None)
            if st is not None and st.applied_cam:
                sync.restore(scene)
        except Exception:
            hr_features.report_error(FEATURE)


def _register():
    props.register()
    for cls in ops.CLASSES + ui.CLASSES + each_camera.CLASSES:
        bpy.utils.register_class(cls)
    ui.register()
    each_camera.register()
    for name, fn in HANDLERS:
        getattr(bpy.app.handlers, name).append(fn)
    bpy.app.timers.register(_tick, first_interval=0.5, persistent=True)


def _unregister():
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    for name, fn in HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if fn in handlers:
            handlers.remove(fn)
    each_camera.unregister()
    _restore_scenes()
    ui.unregister()
    for cls in reversed(ops.CLASSES + ui.CLASSES + each_camera.CLASSES):
        if "bl_rna" in cls.__dict__:
            bpy.utils.unregister_class(cls)
    props.unregister()
    sync.invalidate()


def _draw_settings(layout, _context):
    row = layout.row()
    row.label(text="Library: " + presets.library_dir())


register, unregister = hr_features.gate("hr_render_presets", _register, _unregister,
                                        draw_settings=_draw_settings)
