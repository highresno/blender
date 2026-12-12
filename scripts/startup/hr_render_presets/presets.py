# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_render_presets. What a render preset holds and where presets are kept.
#
# A preset is a flat dict {"<path>": value}, e.g. {"render.engine": "CYCLES",
# "cycles.samples": 1024, "render.image_settings.file_format": "PNG"}. The paths are read from
# RNA (every editable, non-pointer property of the structs in STRUCTS), so new settings in a new
# Blender are picked up without code changes, and settings a newer Blender no longer knows are
# skipped when applied (apply() returns them).
#
# Two places, the file copy wins (docs/features/hr_render_presets.md):
# - Library: one JSON file per preset in <BLENDER_HR_HOME>/presets/render (shared by Stable and
#   Experimental; without the launcher <config>/hr_render_presets).
# - File copy: Scene.hr_render_presets.items in the .blend, so the file renders the same on
#   another PC and keeps its preset when the library one changes.

import json
import os
import re
import time

import bpy

# Render tab + Output tab (resolution, frame rate, file format) + Color Management.
# Not View Layers / Passes, not the Compositor, not frame range or output path.
STRUCTS = (
    "render",
    "render.image_settings",
    "render.image_settings.display_settings",
    "render.image_settings.view_settings",
    "render.ffmpeg",
    "render.bake",
    "cycles",
    "cycles_curves",
    "eevee",
    "display",
    "display.shading",
    "display_settings",
    "view_settings",
)
# The file format part (the camera's File Format sub-panel).
FORMAT_STRUCTS = (
    "render.image_settings",
    "render.image_settings.view_settings",
    "render.image_settings.display_settings",
    "render.ffmpeg",
)
SKIP = {"render": {"filepath"}, "display.shading": {"wireframe_color_type"}}
# Set these first in their struct: other values depend on them. STRUCTS order counts too: the
# display before the view (a display change can reset the view transform), and the view transform
# before the look (Blender only offers the looks of the current view transform).
FIRST = ("engine", "media_type", "file_format", "format", "codec", "color_management",
         "color_mode", "color_depth", "display_device", "view_transform")
ENGINE_NAMES = {
    'CYCLES': "Cycles",
    'BLENDER_EEVEE': "EEVEE",
    'BLENDER_EEVEE_NEXT': "EEVEE",
    'BLENDER_WORKBENCH': "Workbench",
}


# ---------------------------------------------------------------------------
# Reading and writing settings

def resolve(scene, path):
    obj = scene
    for part in path.split(".") if path else ():
        obj = getattr(obj, part, None)
        if obj is None:
            return None
    return obj


def _plain(prop, value):
    if prop.type == 'ENUM' and prop.is_enum_flag:
        return sorted(value)
    if getattr(prop, "is_array", False) or (prop.type in {'FLOAT', 'INT', 'BOOLEAN'} and
                                            getattr(prop, "array_length", 0)):
        out = []
        for v in value:
            out.append(round(v, 6) if isinstance(v, float) else v)
        return out
    if isinstance(value, float):
        return round(value, 6)
    return value


def _struct_values(obj, prefix, out, skip=()):
    for prop in obj.bl_rna.properties:
        pid = prop.identifier
        if pid == "rna_type" or pid in skip or prop.is_readonly:
            continue
        if prop.type in {'POINTER', 'COLLECTION'}:
            continue
        try:
            value = _plain(prop, getattr(obj, pid))
            json.dumps(value)
        except Exception:
            continue
        out[prefix + "." + pid] = value


def capture(scene, structs=STRUCTS):
    """Every preset setting of the scene as a flat dict."""
    out = {}
    for path in structs:
        obj = resolve(scene, path)
        if obj is not None:
            _struct_values(obj, path, out, SKIP.get(path, ()))
    return out


def capture_paths(scene, paths):
    """The current values of the given paths (missing paths are left out)."""
    out = {}
    for path in paths:
        owner_path, _, pid = path.rpartition(".")
        owner = resolve(scene, owner_path)
        if owner is None:
            continue
        prop = owner.bl_rna.properties.get(pid)
        if prop is None:
            continue
        try:
            out[path] = _plain(prop, getattr(owner, pid))
        except Exception:
            pass
    return out


def same(a, b):
    if isinstance(a, float) or isinstance(b, float):
        try:
            return abs(float(a) - float(b)) < 1e-5
        except (TypeError, ValueError):
            return False
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def differs(now, ref, ignore=()):
    for key, value in ref.items():
        if key in ignore or key not in now:
            continue
        if not same(now[key], value):
            return True
    return False


def _order(data):
    rank = {path: i for i, path in enumerate(("",) + STRUCTS)}

    def key(item):
        owner_path, _, pid = item[0].rpartition(".")
        first = FIRST.index(pid) if pid in FIRST else len(FIRST)
        return (rank.get(owner_path, len(rank)), first, pid)
    return sorted(data.items(), key=key)


def apply(scene, data):
    """Set the values on the scene. Returns the paths this Blender does not know (skipped)."""
    skipped = []
    for path, value in _order(data):
        owner_path, _, pid = path.rpartition(".")
        owner = resolve(scene, owner_path)
        prop = owner.bl_rna.properties.get(pid) if owner is not None else None
        if prop is None:
            skipped.append(path)
            continue
        if prop.is_readonly:
            continue
        try:
            if same(_plain(prop, getattr(owner, pid)), value):
                continue
            if prop.type == 'ENUM' and prop.is_enum_flag:
                value = set(value)
            setattr(owner, pid, value)
        except TypeError:
            # An enum item this Blender does not have (renamed or removed upstream).
            if prop.type == 'ENUM':
                skipped.append(path)
        except Exception:
            pass  # A value the current format does not allow; Blender keeps its own.
    return skipped


def engine_name(data):
    engine = (data or {}).get("render.engine", "")
    return ENGINE_NAMES.get(engine, engine.replace("BLENDER_", "").title())


# ---------------------------------------------------------------------------
# Library (shared folder)

_cache = {"time": 0.0, "dir": None, "items": {}}


def library_dir():
    home = os.environ.get("BLENDER_HR_HOME")
    if home:
        return os.path.join(home, "presets", "render")
    return os.path.join(bpy.utils.user_resource('CONFIG'), "hr_render_presets")


def _invalidate():
    _cache["time"] = 0.0


def library():
    """{name: (file path, data)}; read again at most every 2 seconds."""
    folder = library_dir()
    if _cache["dir"] == folder and time.monotonic() - _cache["time"] < 2.0:
        return _cache["items"]
    items = {}
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        names = []
    for file_name in names:
        if not file_name.lower().endswith(".json"):
            continue
        path = os.path.join(folder, file_name)
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
            name = raw.get("name")
            data = raw.get("data")
            if isinstance(name, str) and name and isinstance(data, dict):
                items.setdefault(name, (path, data))
        except (OSError, ValueError, AttributeError):
            continue
    _cache.update(time=time.monotonic(), dir=folder, items=items)
    return items


def _safe_file_name(name):
    base = re.sub(r'[^A-Za-z0-9 ._-]+', "_", name).strip(" .") or "preset"
    return base[:80]


def library_save(name, data):
    folder = library_dir()
    os.makedirs(folder, exist_ok=True)
    existing = library().get(name)
    if existing:
        path = existing[0]
    else:
        base = _safe_file_name(name)
        path = os.path.join(folder, base + ".json")
        n = 2
        while os.path.exists(path):
            path = os.path.join(folder, "{} {}.json".format(base, n))
            n += 1
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"name": name, "blender": bpy.app.version_string, "data": data}, f, indent=1,
                  sort_keys=True)
    os.replace(tmp, path)
    _invalidate()


def library_delete(name):
    existing = library().get(name)
    if existing:
        try:
            os.remove(existing[0])
        except OSError:
            pass
    _invalidate()


def library_rename(old, new):
    existing = library().get(old)
    if not existing:
        return
    library_save(new, existing[1])  # Save first: a failed save must not lose the preset.
    try:
        os.remove(existing[0])
    except OSError:
        pass
    _invalidate()


# ---------------------------------------------------------------------------
# File copies (Scene.hr_render_presets.items)

def file_item(scene, name):
    for item in scene.hr_render_presets.items:
        if item.name == name:
            return item
    return None


def file_data(scene, name):
    item = file_item(scene, name)
    if item is None:
        return None
    try:
        data = json.loads(item.data)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def file_save(scene, name, data):
    item = file_item(scene, name)
    if item is None:
        item = scene.hr_render_presets.items.add()
        item.name = name
    item.data = json.dumps(data, sort_keys=True)


def lookup(scene, name):
    """The preset's settings: the file copy if the file has one, else the library's."""
    if not name:
        return None
    data = file_data(scene, name)
    if data is not None:
        return data
    entry = library().get(name)
    return dict(entry[1]) if entry else None


def ensure_in_file(scene, name):
    """Copy a library preset into the file (when it is chosen). Returns its data or None."""
    data = file_data(scene, name)
    if data is None:
        data = lookup(scene, name)
        if data is not None:
            file_save(scene, name, data)
    return data


def names(scene):
    """[(name, engine name)] from the file and the library, sorted by name."""
    found = {}
    for name, (_path, data) in library().items():
        found[name] = engine_name(data)
    for item in scene.hr_render_presets.items:
        found[item.name] = engine_name(file_data(scene, item.name))
    return sorted(found.items(), key=lambda pair: pair[0].lower())


def exists(scene, name):
    return file_item(scene, name) is not None or name in library()
