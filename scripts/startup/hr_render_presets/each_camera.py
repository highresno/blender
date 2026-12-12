# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_render_presets. Render Each Camera… (top of the Output tab): renders the chosen
# cameras one after another, each with its own settings (sync.py makes each one the active
# camera). Cameras with Render off use the scene's settings but still get their own folder
# (//render/<camera>/####). Esc in the render window stops the rest of the queue.
# Ctrl+click: Playblast Each Camera (viewport render of each camera, same format and path).

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty
from bpy.types import Operator

from . import presets, sync

_state = {"running": False, "done": False, "cancelled": False}


def cameras(scene):
    return sorted((o for o in scene.objects if o.type == 'CAMERA'), key=lambda o: o.name.lower())


def summary(scene, obj, playblast):
    cr = obj.data.hr_render
    if cr.use:
        values = sync.owned_values(scene, obj)
        x, y = values["render.resolution_x"], values["render.resolution_y"]
        start, end = values["frame_start"], values["frame_end"]
        path = values["render.filepath"]
        fmt = values.get("render.image_settings.file_format") or \
            sync.own_value(scene, "render.image_settings.file_format")
        preset = cr.preset or "Scene Settings"
    else:
        x = sync.own_value(scene, "render.resolution_x")
        y = sync.own_value(scene, "render.resolution_y")
        start, end = sync.own_value(scene, "frame_start"), sync.own_value(scene, "frame_end")
        path = sync.default_path(obj)
        fmt = sync.own_value(scene, "render.image_settings.file_format")
        preset = "Scene Settings"
    if playblast:
        preset = "Viewport"
    frames = str(start) if start == end else "{}–{}".format(start, end)
    return "{} · {}×{} · {} · {} · {}".format(
        preset, x, y, (fmt or "").replace("_", " ").title(), frames, path)


@persistent  # Kept when a file is opened (else the queue waits forever).
def _on_render_init(*_args):
    sync.busy["render"] = True


@persistent
def _on_render_end(*_args):
    sync.busy["render"] = False
    if _state["running"]:
        _state["done"] = True


@persistent
def _on_render_cancel(*_args):
    sync.busy["render"] = False
    if _state["running"]:
        _state["done"] = True
        _state["cancelled"] = True


HANDLERS = (
    ("render_init", _on_render_init),
    ("render_complete", _on_render_end),
    ("render_cancel", _on_render_cancel),
)


def _view3d(context):
    screen = context.window.screen if context.window else None
    for area in screen.areas if screen else ():
        if area.type == 'VIEW_3D':
            for region in area.regions:
                if region.type == 'WINDOW':
                    return area, region
    return None, None


class RENDER_OT_hr_render_each_camera(Operator):
    bl_idname = "render.hr_render_each_camera"
    bl_label = "Render Each Camera"
    bl_description = ("Render each camera with its own settings.\n"
                      "Ctrl: playblast each camera (viewport render)")
    bl_options = {'REGISTER'}

    playblast: BoolProperty(name="Playblast", options={'SKIP_SAVE'})

    _timer = None
    _queue = ()
    _camera = None
    _filepath = ""
    _count = 0

    @classmethod
    def poll(cls, context):
        return context.scene is not None and not _state["running"]

    def invoke(self, context, event):
        if event.ctrl:
            self.playblast = True
        if not cameras(context.scene):
            self.report({'ERROR'}, "The scene has no cameras")
            return {'CANCELLED'}
        title = "Playblast Each Camera" if self.playblast else "Render Each Camera"
        return context.window_manager.invoke_props_dialog(
            self, width=520, title=title, confirm_text="Playblast" if self.playblast else "Render")

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        col = layout.column(align=True)
        for obj in cameras(scene):
            row = col.row()
            split = row.split(factor=0.3)
            split.prop(obj.data.hr_render, "include", text=obj.name)
            sub = split.row()
            sub.active = obj.data.hr_render.include
            sub.label(text=summary(scene, obj, self.playblast))

    def execute(self, context):
        scene = context.scene
        queue = [o.name for o in cameras(scene) if o.data.hr_render.include]
        if not queue:
            self.report({'WARNING'}, "No cameras chosen")
            return {'CANCELLED'}
        if self.playblast and _view3d(context)[0] is None:
            self.report({'ERROR'}, "Playblast needs a 3D Viewport in this window")
            return {'CANCELLED'}
        self._queue = queue
        self._camera = scene.camera.name if scene.camera else ""
        self._filepath = sync.own_value(scene, "render.filepath") or scene.render.filepath
        self._count = 0
        _state.update(running=True, done=True, cancelled=False)
        wm = context.window_manager
        self._timer = wm.event_timer_add(0.2, window=context.window)
        wm.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _prepare(self, context, name):
        """Make the camera active with its settings; False if it is gone."""
        scene = context.scene
        obj = scene.objects.get(name)
        if obj is None or obj.type != 'CAMERA':
            return False
        # The scene's own path first, so a camera's baseline never holds another camera's folder.
        if not scene.hr_render_presets.applied_cam:
            scene.render.filepath = self._filepath
        busy = dict(sync.busy)
        sync.busy.update(render=False, playblast=False)
        scene.camera = obj
        sync.sync(scene)
        sync.busy.update(busy)
        if not obj.data.hr_render.use:
            scene.render.filepath = sync.default_path(obj)
        return True

    def _playblast(self, context):
        area, region = _view3d(context)
        if area is None:
            return False
        rv3d = area.spaces.active.region_3d
        old = rv3d.view_perspective
        rv3d.view_perspective = 'CAMERA'
        sync.busy["playblast"] = True
        try:
            with context.temp_override(window=context.window, area=area, region=region):
                bpy.ops.render.opengl(animation=True)
        finally:
            sync.busy["playblast"] = False
            rv3d.view_perspective = old
        return True

    def modal(self, context, event):
        if event.type == 'ESC' and not bpy.app.is_job_running('RENDER'):
            # Esc in the render window cancels the render itself (render_cancel). Here: stop
            # between cameras, or after a render that ended without render_complete/cancel.
            sync.busy["render"] = False
            _state["cancelled"] = True
            _state["done"] = True
        if event.type != 'TIMER':
            return {'PASS_THROUGH'}
        if not _state["done"]:
            return {'PASS_THROUGH'}  # A render is running.
        if _state["cancelled"] or not self._queue:
            return self._finish(context)
        name = self._queue[0]
        self._queue = self._queue[1:]
        if not self._prepare(context, name):
            return {'PASS_THROUGH'}
        self._count += 1
        if self.playblast:
            if not self._playblast(context):
                _state["cancelled"] = True
            return {'PASS_THROUGH'}
        _state["done"] = False
        result = bpy.ops.render.render('INVOKE_DEFAULT', animation=True)
        if 'CANCELLED' in result:
            _state["done"] = True
            _state["cancelled"] = True
        return {'PASS_THROUGH'}

    def _finish(self, context):
        wm = context.window_manager
        if self._timer is not None:
            wm.event_timer_remove(self._timer)
            self._timer = None
        scene = context.scene
        if not scene.hr_render_presets.applied_cam:
            scene.render.filepath = self._filepath
        obj = scene.objects.get(self._camera) if self._camera else None
        if obj is not None:
            scene.camera = obj
        sync.sync(scene)
        if not scene.hr_render_presets.applied_cam:
            scene.render.filepath = self._filepath
        cancelled = _state["cancelled"]
        _state.update(running=False, done=False, cancelled=False)
        verb = "Playblast" if self.playblast else "Rendered"
        self.report({'WARNING'} if cancelled else {'INFO'},
                    "{} {} camera{}{}".format(verb, self._count, "" if self._count == 1 else "s",
                                              " (stopped)" if cancelled else ""))
        return {'FINISHED'}


CLASSES = (RENDER_OT_hr_render_each_camera,)


def register():
    for name, fn in HANDLERS:
        getattr(bpy.app.handlers, name).append(fn)


def unregister():
    for name, fn in HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if fn in handlers:
            handlers.remove(fn)
    _state.update(running=False, done=False, cancelled=False)
    sync.busy.update(render=False, playblast=False)
