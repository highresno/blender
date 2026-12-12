# SPDX-License-Identifier: GPL-3.0-or-later
# fork: hr_view_sync. Blender side: finds the synced 3D viewports and reads/writes their view,
# shading and overlays. From Magnus's add-on Workspace View Sync 1.0.0.

import bpy
from math import pi

from . import settings
from mathutils import Euler

_SIMPLE = {"BOOLEAN", "INT", "FLOAT", "ENUM", "STRING"}
_props_cache = {}

# Canonical numpad view rotations: view name -> quaternion (w, x, y, z)
_AXIS_VIEWS = {
    "TOP": Euler((0, 0, 0)).to_quaternion(),
    "BOTTOM": Euler((pi, 0, 0)).to_quaternion(),
    "FRONT": Euler((pi / 2, 0, 0)).to_quaternion(),
    "BACK": Euler((pi / 2, 0, pi)).to_quaternion(),
    "RIGHT": Euler((pi / 2, 0, pi / 2)).to_quaternion(),
    "LEFT": Euler((pi / 2, 0, -pi / 2)).to_quaternion(),
}


class Target:
    __slots__ = ("window", "area", "space")

    def __init__(self, window, area, space):
        self.window = window
        self.area = area
        self.space = space


def biggest_view3d(screen):
    best, best_size = None, 0
    for area in screen.areas:
        if area.type != "VIEW_3D":
            continue
        size = area.width * area.height
        if size > best_size:
            best, best_size = area, size
    return best


def targets():
    """[(area pointer, Target, groups)] for the biggest 3D viewport of each window whose
    workspace syncs; groups = the groups that workspace syncs."""
    out = []
    for window in bpy.context.window_manager.windows:
        groups = settings.groups(window.workspace.name)
        if not groups:
            continue
        area = biggest_view3d(window.screen)
        if area is None:
            continue
        space = area.spaces.active
        if space is None or space.type != "VIEW_3D":
            continue
        out.append((area.as_pointer(), Target(window, area, space), groups))
    return out


# --- generic property copying -------------------------------------------

def _props(obj, skip=()):
    key = (obj.bl_rna.identifier, tuple(skip))
    cached = _props_cache.get(key)
    if cached is None:
        cached = [
            (p.identifier, p.type == "ENUM" and p.is_enum_flag)
            for p in obj.bl_rna.properties
            if not p.is_readonly and p.type in _SIMPLE
            and p.identifier != "rna_type" and p.identifier not in skip
        ]
        _props_cache[key] = cached
    return cached


def _freeze(v):
    if isinstance(v, (set, frozenset)):
        return tuple(sorted(v))
    if v is None or isinstance(v, (str, bytes, bool, int, float)):
        return v
    try:
        return tuple(_freeze(x) for x in v)
    except TypeError:
        return v


def _round(v):
    if isinstance(v, float):
        return round(v, 5)
    if isinstance(v, tuple):
        return tuple(_round(x) for x in v)
    return v


def _cap(payload):
    return _round(tuple(payload.values())), payload


def _capture_props(obj, skip=()):
    payload = {}
    for ident, _flag in _props(obj, skip):
        try:
            payload[ident] = _freeze(getattr(obj, ident))
        except Exception:
            pass
    return _cap(payload)


def _apply_props(obj, payload, skip=()):
    for ident, flag in _props(obj, skip):
        if ident not in payload:
            continue
        value = payload[ident]
        if flag:
            value = set(value)
        try:
            setattr(obj, ident, value)
        except Exception:
            pass


# --- view ---------------------------------------------------------------

def _capture_view(t):
    sp = t.space
    if len(sp.region_quadviews):
        return None
    rv = sp.region_3d
    if rv is None:
        return None
    payload = {
        "persp": rv.view_perspective,
        "location": _freeze(rv.view_location),
        "rotation": _freeze(rv.view_rotation),
        "distance": rv.view_distance,
        "side": bool(rv.is_orthographic_side_view),
        "cam_zoom": rv.view_camera_zoom,
        "cam_offset": _freeze(rv.view_camera_offset),
        "lens": sp.lens,
        "clip_start": sp.clip_start,
        "clip_end": sp.clip_end,
    }
    return _cap(payload)


def _axis_for(rotation):
    from mathutils import Quaternion
    q = Quaternion(rotation)
    for name, ref in _AXIS_VIEWS.items():
        if abs(q.dot(ref)) > 0.9999:
            return name
    return None


def _set_axis_view(t, axis):
    region = next((r for r in t.area.regions if r.type == "WINDOW"), None)
    if region is None:
        return False
    view = bpy.context.preferences.view
    smooth = view.smooth_view
    view.smooth_view = 0
    try:
        with bpy.context.temp_override(window=t.window, screen=t.window.screen,
                                       area=t.area, region=region):
            bpy.ops.view3d.view_axis(type=axis, align_active=False,
                                     relative=False)
        return True
    except Exception:
        return False
    finally:
        view.smooth_view = smooth


def _apply_view(t, p):
    sp = t.space
    if len(sp.region_quadviews):
        return False
    rv = sp.region_3d
    if rv is None:
        return False

    used_axis = False
    if p["persp"] == "ORTHO" and p["side"]:
        axis = _axis_for(p["rotation"])
        if axis:
            used_axis = _set_axis_view(t, axis)
    if not used_axis:
        rv.view_rotation = p["rotation"]
    rv.view_location = p["location"]
    rv.view_distance = p["distance"]
    try:
        rv.view_perspective = p["persp"]
    except Exception:
        pass
    rv.view_camera_zoom = p["cam_zoom"]
    rv.view_camera_offset = p["cam_offset"]
    sp.lens = p["lens"]
    sp.clip_start = p["clip_start"]
    sp.clip_end = p["clip_end"]
    return True


# --- groups -------------------------------------------------------------

def capture(t, group):
    try:
        if group == "view":
            return _capture_view(t)
        if group == "shading_type":
            return _cap({"type": t.space.shading.type})
        if group == "shading":
            _key, payload = _capture_props(t.space.shading, skip=("type",))
            payload["type"] = t.space.shading.type  # settings are shared per shading mode
            return _cap(payload)
        if group == "overlay":
            return _capture_props(t.space.overlay)
    except Exception:
        return None
    return None


def apply(t, group, payload):
    try:
        if group == "view":
            ok = _apply_view(t, payload)
        elif group == "shading_type":
            t.space.shading.type = payload["type"]
            ok = True
        elif group == "shading":
            # Only into a viewport in the same mode (it may have just been switched this tick;
            # it receives its new mode's settings on the next tick).
            ok = payload.get("type") == t.space.shading.type
            if ok:
                _apply_props(t.space.shading, payload, skip=("type",))
        elif group == "overlay":
            _apply_props(t.space.overlay, payload)
            ok = True
        else:
            ok = False
    except Exception:
        ok = False
    if ok:
        t.area.tag_redraw()
    return ok


def variant(t, group):
    """Shading Settings are shared per shading mode; other groups have one shared state."""
    if group == "shading":
        try:
            return t.space.shading.type
        except Exception:
            return None
    return None


class IO:
    targets = staticmethod(targets)
    variant = staticmethod(variant)
    capture = staticmethod(capture)
    apply = staticmethod(apply)
