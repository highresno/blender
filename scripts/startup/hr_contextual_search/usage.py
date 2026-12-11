# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_contextual_search. What Magnus uses, per context: frecency scores, pins, hidden rows and
# the last run row. One JSON file per channel: <config>/hr_contextual_search.json
#
# {"v": 1,
#  "uses": {"<context key>": {"<item id>": [score, unix time]}},
#  "pins": {"<context key>": ["<item id>", ...]},
#  "hidden": ["<item id>", ...],
#  "last": "<item id>"}
#
# Score: every use adds 1, and the score halves every HALF_LIFE seconds (like Firefox frecency).

import json
import os
import time

import bpy

HALF_LIFE = 14 * 24 * 3600
MAX_PINS = 3
_data = None
_dirty = False


def _path():
    return os.path.join(bpy.utils.user_resource('CONFIG'), "hr_contextual_search.json")


def _empty():
    return {"v": 1, "uses": {}, "pins": {}, "hidden": [], "last": ""}


def data():
    global _data
    if _data is None:
        _data = _empty()
        try:
            with open(_path(), encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                for key, value in _empty().items():
                    if isinstance(loaded.get(key), type(value)):
                        _data[key] = loaded[key]
        except (OSError, ValueError):
            pass
    return _data


def save(force=False):
    """Write the file if something changed (called by the learning timer and on unregister)."""
    global _dirty
    if not (_dirty or force) or _data is None:
        return
    path = _path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(_data, f, indent=1)
    os.replace(tmp, path)
    _dirty = False


def _touch():
    global _dirty
    _dirty = True


def _decayed(entry, now):
    score, when = entry
    return score * 0.5 ** (max(0.0, now - when) / HALF_LIFE)


def bump(key, item_id):
    """Count one use of an item in a context and remember it as the last run row."""
    now = time.time()
    uses = data()["uses"].setdefault(key, {})
    entry = uses.get(item_id)
    uses[item_id] = [(_decayed(entry, now) if entry else 0.0) + 1.0, now]
    data()["last"] = item_id
    _touch()


def most_used(key, count, skip=()):
    now = time.time()
    uses = data()["uses"].get(key, {})
    ranked = sorted(uses.items(), key=lambda kv: _decayed(kv[1], now), reverse=True)
    return [item_id for item_id, _entry in ranked if item_id not in skip][:count]


def used(key, item_id):
    return item_id in data()["uses"].get(key, {})


def pins(key):
    return list(data()["pins"].get(key, []))


def toggle_pin(key, item_id):
    """Pin or unpin; at most MAX_PINS per context (the oldest pin goes). Returns True if pinned."""
    current = pins(key)
    if item_id in current:
        current.remove(item_id)
        pinned = False
    else:
        current = (current + [item_id])[-MAX_PINS:]
        pinned = True
    if current:
        data()["pins"][key] = current
    else:
        data()["pins"].pop(key, None)
    _touch()
    return pinned


def hidden():
    return set(data()["hidden"])


def set_hidden(item_id, hide):
    items = [i for i in data()["hidden"] if i != item_id]
    if hide:
        items.append(item_id)
    data()["hidden"] = items
    _touch()


def last():
    return data()["last"]


def forget_learning():
    """Clear scores and the last row; pins and hidden rows stay."""
    data()["uses"] = {}
    data()["last"] = ""
    _touch()
    save()


def learned_contexts():
    return len(data()["uses"])
