# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_context_bar. Saved state in <config>/hr_context_bar.json (Stable and Experimental each
# have their own): buttons Magnus changed (per exact context key and slot), bar position and
# on/off per editor, icon colors switch, recent and favorite icons. Positions and on/off are
# mirrored into WindowManager["hr_context_bar"], which the C++ region reads.
# See docs/features/hr_context_bar.md.

import json
import os

import bpy

from .context import fallback_chain
from .start_sets import start_set

__all__ = (
    "SLOTS", "EDITORS", "SPACE_IDS", "data", "save", "config_dir", "bar", "slot_spec",
    "set_slot", "reset_slot", "is_touched", "position", "set_position", "editor_on",
    "set_editor_on", "sync_window_managers", "clear_window_managers", "add_recent_icon",
    "toggle_favorite_icon",
)

SLOTS = 8
WM_KEY = "hr_context_bar"

# Editors that get a bar, with the DNA space type number the C++ region uses as key
# (DNA_space_enums.h, eSpace_Type).
SPACE_IDS = {
    'VIEW_3D': 1,
    'GRAPH_EDITOR': 2,
    'OUTLINER': 3,
    'IMAGE_EDITOR': 6,
    'SEQUENCE_EDITOR': 8,
    'TEXT_EDITOR': 9,
    'DOPESHEET_EDITOR': 12,
    'NLA_EDITOR': 13,
    'NODE_EDITOR': 16,
    'CONSOLE': 18,
    'CLIP_EDITOR': 20,
    'SPREADSHEET': 23,
}
EDITORS = tuple(SPACE_IDS)

DEFAULT_POS = [40, 12]

_data = None


def config_dir(*parts):
    path = os.path.join(bpy.utils.user_resource('CONFIG'), "hr_context_bar", *parts)
    os.makedirs(path, exist_ok=True)
    return path


def _path():
    return os.path.join(bpy.utils.user_resource('CONFIG'), "hr_context_bar.json")


def data():
    global _data
    if _data is None:
        _data = {}
        try:
            with open(_path(), encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                _data = loaded
        except (OSError, ValueError):
            pass
        _data.setdefault("version", 1)
        for name, default in (("buttons", {}), ("pos", {}), ("off", []),
                              ("recent_icons", []), ("fav_icons", [])):
            if not isinstance(_data.get(name), type(default)):
                _data[name] = default
        _data.setdefault("tint", True)
    return _data


def save():
    try:
        path = _path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data(), f, indent=1)
        os.replace(tmp, path)
    except OSError:
        import hr_features
        hr_features.report_error("hr_context_bar")


def forget():
    """Drop the loaded state (feature switched off)."""
    global _data
    _data = None


# ---------------------------------------------------------------------------
# Buttons

def bar(key):
    """The 8 slots for a context key: list of (spec or None, touched)."""
    base_key, base = start_set(fallback_chain(key))
    own = data()["buttons"].get(key, {})
    slots = []
    for i in range(SLOTS):
        spec = own.get(str(i))
        if spec is not None:
            slots.append((None if spec.get("hidden") else spec, True))
        else:
            slots.append((base[i] if i < len(base) else None, False))
    return slots


def slot_spec(key, slot):
    if 0 <= slot < SLOTS:
        return bar(key)[slot][0]
    return None


def is_touched(key, slot):
    return str(slot) in data()["buttons"].get(key, {})


def set_slot(key, slot, spec):
    """Store a changed button for exactly this context (None hides the slot)."""
    if not key or not (0 <= slot < SLOTS):
        return
    data()["buttons"].setdefault(key, {})[str(slot)] = dict(spec) if spec else {"hidden": True}
    save()


def reset_slot(key, slot):
    """Back to the start button (follows future updates again)."""
    own = data()["buttons"].get(key)
    if own and own.pop(str(slot), None) is not None:
        if not own:
            del data()["buttons"][key]
        save()


# ---------------------------------------------------------------------------
# Position and on/off per editor

def position(editor):
    pos = data()["pos"].get(editor)
    if isinstance(pos, list) and len(pos) == 2:
        return [int(pos[0]), int(pos[1])]
    return list(DEFAULT_POS)


def set_position(editor, pos, write=True):
    data()["pos"][editor] = [max(0, int(pos[0])), max(0, int(pos[1]))]
    _sync_one(editor)
    if write:
        save()


def editor_on(editor):
    return editor not in data()["off"]


def set_editor_on(editor, on):
    off = data()["off"]
    if on and editor in off:
        off.remove(editor)
    elif not on and editor not in off:
        off.append(editor)
    _sync_one(editor)
    save()


def _groups():
    try:
        wms = bpy.data.window_managers
    except AttributeError:
        return []
    out = []
    for wm in wms:
        group = wm.get(WM_KEY)
        if group is None:
            wm[WM_KEY] = {}
            group = wm[WM_KEY]
        out.append(group)
    return out


def _sync_one(editor, groups=None):
    space_id = SPACE_IDS.get(editor)
    if space_id is None:
        return
    for group in (groups if groups is not None else _groups()):
        group["pos_%d" % space_id] = position(editor)
        group["off_%d" % space_id] = 0 if editor_on(editor) else 1


def sync_window_managers():
    """Create WindowManager["hr_context_bar"] (the C++ region shows only while it exists)."""
    groups = _groups()
    for editor in EDITORS:
        _sync_one(editor, groups)


def clear_window_managers():
    try:
        wms = bpy.data.window_managers
    except AttributeError:
        return
    for wm in wms:
        for name in (WM_KEY, "hr_context_bar_pick", "hr_context_bar_picked"):
            if name in wm:
                del wm[name]


# ---------------------------------------------------------------------------
# Icons the picker remembers

def add_recent_icon(ref):
    recent = data()["recent_icons"]
    if ref in recent:
        recent.remove(ref)
    recent.insert(0, ref)
    del recent[48:]
    save()


def toggle_favorite_icon(ref):
    fav = data()["fav_icons"]
    if ref in fav:
        fav.remove(ref)
    else:
        fav.insert(0, ref)
    save()
