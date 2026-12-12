# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_render_presets. A camera with Render on takes over the scene while it is the active
# camera: its preset (unless "Scene Settings"), resolution, frame range, output path and (with its
# File Format on) file format are set on the scene. The scene's own values are kept in
# Scene.hr_render_presets.baseline and put back when a camera with Render off becomes active.
#
# While a camera rules:
# - Resolution, frame range, output path and its file format edited in the scene's panels are
#   written to the camera (write_back).
# - Other render settings edited while a camera preset is in use are temporary: the preset shows
#   "Name*" and the next camera switch drops them (Update Preset to Current keeps them).
#
# Nothing runs while rendering, playblasting or playing the timeline (camera markers): Ctrl+F12
# with markers stays as in Blender. After playback the timer catches up.

import json

import bpy

from . import presets

FEATURE = "hr_render_presets"
OWNED_BASE = ("render.resolution_x", "render.resolution_y", "frame_start", "frame_end",
              "render.filepath")

busy = {"render": False, "playblast": False}
_guard = [False]  # True while this module writes to a camera (its update callbacks then wait)
_dirty_cache = {}  # scene name -> (name, dirty); cleared on every depsgraph update
_reported = set()  # preset names whose skipped settings were already printed this session


def _loads(text):
    try:
        data = json.loads(text) if text else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def is_busy():
    if busy["render"] or busy["playblast"]:
        return True
    try:
        if bpy.app.is_job_running('RENDER'):
            return True
        for window in bpy.context.window_manager.windows:
            if window.screen and window.screen.is_animation_playing:
                return True
    except Exception:
        pass
    return False


def default_path(obj):
    name = "".join("_" if c in '\\/:*?"<>|' else c for c in obj.name)
    return "//render/{}/####".format(name)


def camera_settings(obj):
    if obj is None or obj.type != 'CAMERA' or obj.data is None:
        return None
    return getattr(obj.data, "hr_render", None)


def ruling_camera(scene):
    """The active camera object if its Render is on, else None."""
    obj = scene.camera
    cr = camera_settings(obj)
    return obj if cr is not None and cr.use else None


def own_value(scene, path):
    """The scene's own value (not the active camera's)."""
    st = scene.hr_render_presets
    if st.applied_cam:
        base = _loads(st.baseline)
        if path in base:
            return base[path]
    return presets.capture_paths(scene, [path]).get(path)


def marker_range(scene, obj, own_end):
    """Frames of the camera's markers: first bound marker to the next marker of another camera."""
    bound = sorted(m.frame for m in scene.timeline_markers if m.camera == obj)
    if not bound:
        return None
    start = bound[0]
    later = sorted(m.frame for m in scene.timeline_markers
                   if m.camera is not None and m.camera != obj and m.frame > start)
    end = later[0] - 1 if later else max(own_end, start)
    return start, end


def owned_values(scene, obj, own_end=None, store=False):
    """What the camera sets on the scene, besides its preset (store: keep marker frames on the
    camera so its panel shows them; not allowed while drawing)."""
    cr = obj.data.hr_render
    if own_end is None:
        own_end = own_value(scene, "frame_end") or scene.frame_end
    start, end = cr.frame_start, cr.frame_end
    if cr.use_markers:
        found = marker_range(scene, obj, own_end)
        if found:
            start, end = found
            if store and (cr.frame_start, cr.frame_end) != found:
                _guard[0] = True
                try:
                    cr.frame_start, cr.frame_end = found
                finally:
                    _guard[0] = False
    values = {
        "render.resolution_x": cr.resolution_x,
        "render.resolution_y": cr.resolution_y,
        "frame_start": start,
        "frame_end": max(start, end),
        "render.filepath": cr.filepath or default_path(obj),
    }
    if cr.use_format:
        values.update(_loads(cr.format))
    return values


def owned_keys(obj):
    cr = obj.data.hr_render
    keys = set(OWNED_BASE)
    if cr.use_format:
        keys.update(_loads(cr.format).keys())
    return keys


def _strip(data, keys):
    return {k: v for k, v in data.items() if k not in keys}


def _note_skipped(name, skipped):
    if skipped and name not in _reported:
        _reported.add(name)
        print("Render Presets: '{}' has {} setting(s) this Blender does not know, skipped:\n  {}"
              .format(name, len(skipped), "\n  ".join(skipped)))


def restore(scene):
    """Give the scene its own values back (no camera rules)."""
    st = scene.hr_render_presets
    if not st.applied_cam:
        return
    presets.apply(scene, _loads(st.baseline))
    st.applied_cam = ""
    st.baseline = ""
    st.applied = ""
    st.cam_ref = ""
    _dirty_cache.clear()


def _override(scene, obj):
    st = scene.hr_render_presets
    cr = obj.data.hr_render
    own_end = scene.frame_end
    owned = owned_values(scene, obj, own_end, store=True)
    data = presets.ensure_in_file(scene, cr.preset) if cr.preset else None
    if data is not None:
        base = presets.capture(scene)
    else:
        base = {}
    base.update(presets.capture_paths(scene, owned.keys()))
    skipped = []
    if data is not None:
        skipped = presets.apply(scene, _strip(data, owned.keys()))
        _note_skipped(cr.preset, skipped)
    presets.apply(scene, owned)
    st.baseline = json.dumps(base)
    st.applied = json.dumps(presets.capture_paths(scene, owned.keys()))
    st.applied_cam = obj.name
    st.cam_ref = json.dumps(_strip(presets.capture(scene), owned.keys())) if data else ""
    _dirty_cache.clear()
    return skipped


def sync(scene, force=False):
    """Make the scene match its active camera. Returns skipped settings (if a preset was set)."""
    if scene is None or not hasattr(scene, "hr_render_presets") or is_busy():
        return []
    st = scene.hr_render_presets
    obj = ruling_camera(scene)
    name = obj.name if obj else ""
    if force or name != st.applied_cam:
        restore(scene)
        if obj is not None:
            return _override(scene, obj)
    elif obj is not None:
        write_back(scene, obj)
    return []


def write_back(scene, obj):
    """Scene panel edits of what the camera owns go to the camera."""
    st = scene.hr_render_presets
    applied = _loads(st.applied)
    now = presets.capture_paths(scene, applied.keys())
    changed = {k: v for k, v in now.items() if not presets.same(v, applied.get(k))}
    if not changed:
        return
    cr = obj.data.hr_render
    fmt = _loads(cr.format)
    fmt_changed = False
    _guard[0] = True
    try:
        for key, value in changed.items():
            if key == "render.resolution_x":
                cr.resolution_x = value
            elif key == "render.resolution_y":
                cr.resolution_y = value
            elif key == "frame_start" and not cr.use_markers:
                cr.frame_start = value
            elif key == "frame_end" and not cr.use_markers:
                cr.frame_end = value
            elif key == "render.filepath":
                cr.filepath = "" if value == default_path(obj) else value
            elif key in fmt:
                fmt[key] = value
                fmt_changed = True
        if fmt_changed:
            cr.format = json.dumps(fmt)
    finally:
        _guard[0] = False
    st.applied = json.dumps(now)
    _dirty_cache.clear()


def apply_owned(scene, obj):
    """The camera's own values changed in its panel: set them on the scene (keeps other edits)."""
    if is_busy():
        return
    st = scene.hr_render_presets
    owned = owned_values(scene, obj, store=True)
    presets.apply(scene, owned)
    st.applied = json.dumps(presets.capture_paths(scene, owned.keys()))
    _dirty_cache.clear()


def scenes_ruled_by(camera_data):
    for scene in bpy.data.scenes:
        obj = scene.camera
        if obj is not None and obj.data == camera_data and hasattr(scene, "hr_render_presets") \
                and scene.hr_render_presets.applied_cam == obj.name:
            yield scene, obj


# ---------------------------------------------------------------------------
# Which preset the Render tab shows

def target(scene):
    """("CAMERA", obj) when the active camera uses its own preset, else ("SCENE", None)."""
    st = scene.hr_render_presets
    obj = ruling_camera(scene)
    if obj is not None and st.applied_cam == obj.name and obj.data.hr_render.preset:
        return "CAMERA", obj
    return "SCENE", None


def own_settings(scene):
    """The scene's settings with the camera's values replaced by the scene's own."""
    data = presets.capture(scene)
    st = scene.hr_render_presets
    if st.applied_cam:
        for key, value in _loads(st.baseline).items():
            if key in data:
                data[key] = value
    return data


def preset_settings(scene, obj):
    """The settings a camera preset is in use with, for a new preset: what the camera itself
    owns (resolution, its file format) is replaced by the scene's own values."""
    data = presets.capture(scene)
    base = _loads(scene.hr_render_presets.baseline)
    for key in owned_keys(obj):
        if key in data and key in base:
            data[key] = base[key]
    return data


def current(scene):
    """(preset name or "", changed since applied)."""
    cached = _dirty_cache.get(scene.name)
    if cached is not None:
        return cached
    st = scene.hr_render_presets
    kind, obj = target(scene)
    if kind == "CAMERA":
        name = obj.data.hr_render.preset
        keys = owned_keys(obj)
        dirty = presets.differs(_strip(presets.capture(scene), keys), _strip(_loads(st.cam_ref),
                                                                              keys))
    else:
        name = st.active
        dirty = bool(name) and presets.differs(own_settings(scene), _loads(st.scene_ref))
    result = (name, dirty)
    _dirty_cache[scene.name] = result
    return result


def apply_scene_preset(scene, name, data):
    """Use a preset as the scene's own settings (then the active camera's on top again)."""
    st = scene.hr_render_presets
    restore(scene)
    if presets.file_item(scene, name) is None:
        presets.file_save(scene, name, data)
    skipped = presets.apply(scene, data)
    st.active = name
    st.scene_ref = json.dumps(presets.capture(scene))
    sync(scene, force=True)
    _dirty_cache.clear()
    return skipped


def invalidate():
    _dirty_cache.clear()
