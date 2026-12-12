# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_contextual_search. Stars and quiet ranking, per context. One JSON file per channel:
# <config>/hr_contextual_search.json
#
# {"v": 4,
#  "uses": {"<context key>": {"<item key>": [score, unix time]}},
#  "stars": {"<context key without the selection count>": ["<item key>", ...]}}
#
# Item keys are operator calls as the F3 search knows them ("object.modifier_add(type='BEVEL')")
# or "prop:<Struct>.<property>[=<enum item>]" (see interface_template_search_menu_hr.hh).
# Score: every use adds 1, and the score halves every HALF_LIFE seconds (like Firefox frecency).
# The most used come first in the empty search; the score also orders equally good typed matches.
# Scores below PRUNE_BELOW are dropped on save. Files from v2 (other keys) are dropped;
# v3 is moved to today's keys (contexts.normalize, contexts.star_key).
# A context also gets half the score of its parent context (contexts.levels), so use is shared
# between e.g. one and two selected Math nodes.

import json
import os
import time

import bpy

from . import contexts

HALF_LIFE = 14 * 24 * 3600
MAX_STARS = 10
PRUNE_BELOW = 0.01
_data = None
_dirty = False


def _path():
    return os.path.join(bpy.utils.user_resource('CONFIG'), "hr_contextual_search.json")


VERSION = 4


def _empty():
    return {"v": VERSION, "uses": {}, "stars": {}}


def data():
    global _data
    if _data is None:
        _data = _empty()
        try:
            with open(_path(), encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict) and loaded.get("v") in (3, VERSION):
                _data["uses"] = _valid_uses(loaded.get("uses"))
                _data["stars"] = _valid_stars(loaded.get("stars"))
                if loaded.get("v") == 3:
                    _upgrade_v3(_data)
        except (OSError, ValueError):
            pass
    return _data


def _valid_uses(uses):
    """Keep only well-formed entries, so a hand-edited or broken file cannot stop the search."""
    result = {}
    for key, items in (uses.items() if isinstance(uses, dict) else ()):
        if not isinstance(items, dict):
            continue
        good = {i: [float(e[0]), float(e[1])] for i, e in items.items()
                if isinstance(e, list) and len(e) == 2
                and all(isinstance(x, (int, float)) for x in e) and not _broken_key(i)}
        if good:
            result[key] = good
    return result


# Keys like "mesh.target" or "mesh.type(type='FACE')": written by the learning timer from
# 2026-12-12 06:04 until the fix the same day (the operator name was overwritten by an option
# name). No operator has these names.
_BROKEN_NAMES = {"type", "action", "mode", "target"}


def _broken_key(item_id):
    return item_id.partition("(")[0].partition(".")[2] in _BROKEN_NAMES


def _upgrade_v3(d):
    """Move v3 keys to today's: other editors lose the object part, stars the count."""
    now = time.time()
    uses = {}
    for key, items in d["uses"].items():
        target = uses.setdefault(contexts.normalize(key), {})
        for i, e in items.items():
            old = target.get(i)
            target[i] = [_decayed(e, now) + (_decayed(old, now) if old else 0.0), now]
    stars = {}
    for key, items in d["stars"].items():
        target = stars.setdefault(contexts.star_key(contexts.normalize(key)), [])
        target += [i for i in items if i not in target]
    d["uses"] = uses
    d["stars"] = {k: v[-MAX_STARS:] for k, v in stars.items()}
    _touch()


def _valid_stars(stars):
    result = {}
    for key, items in (stars.items() if isinstance(stars, dict) else ()):
        if isinstance(items, list):
            good = [i for i in items if isinstance(i, str)][-MAX_STARS:]
            if good:
                result[key] = good
    return result


def save(force=False):
    """Write the file if something changed (called by the learning timer and on unregister)."""
    global _dirty
    if not (_dirty or force) or _data is None:
        return
    _prune()
    path = _path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(_data, f, indent=1)
    os.replace(tmp, path)
    _dirty = False


def _prune():
    """Drop scores that have faded below PRUNE_BELOW (one use, untouched for about 3 months)."""
    now = time.time()
    uses = _data["uses"]
    for key in list(uses):
        items = uses[key]
        for item_id in [i for i, e in items.items() if _decayed(e, now) < PRUNE_BELOW]:
            del items[item_id]
        if not items:
            del uses[key]


def _touch():
    global _dirty
    _dirty = True


def _decayed(entry, now):
    score, when = entry
    return score * 0.5 ** (max(0.0, now - when) / HALF_LIFE)


def bump(key, item_id):
    """Count one use of an item in a context."""
    now = time.time()
    uses = data()["uses"].setdefault(key, {})
    entry = uses.get(item_id)
    uses[item_id] = [(_decayed(entry, now) if entry else 0.0) + 1.0, now]
    _touch()


def used(key):
    """{item key: score} for a context, with its parent contexts at a discount."""
    now = time.time()
    result = {}
    uses = data()["uses"]
    for depth, level in enumerate(contexts.levels(key)):
        factor = contexts.PARENT_WEIGHT ** depth
        for i, e in uses.get(level, {}).items():
            result[i] = result.get(i, 0.0) + factor * _decayed(e, now)
    return result


def used_anywhere(limit):
    """The item keys used most over all contexts, best first."""
    now = time.time()
    total = {}
    for items in data()["uses"].values():
        for i, e in items.items():
            total[i] = total.get(i, 0.0) + _decayed(e, now)
    return sorted(total, key=total.get, reverse=True)[:limit]


def stars(key):
    return list(data()["stars"].get(contexts.star_key(key), []))


def toggle_star(key, item_id):
    """Star or unstar; at most MAX_STARS per context (the oldest goes). Returns True if starred."""
    key = contexts.star_key(key)
    current = stars(key)
    if item_id in current:
        current.remove(item_id)
        starred = False
    else:
        current = (current + [item_id])[-MAX_STARS:]
        starred = True
    if current:
        data()["stars"][key] = current
    else:
        data()["stars"].pop(key, None)
    _touch()
    return starred


def all_stars():
    """[(context key, [item keys])], sorted by context."""
    return sorted((k, list(v)) for k, v in data()["stars"].items())


def unstar(key, item_id):
    if item_id in stars(key):
        toggle_star(key, item_id)


def forget_learning():
    """Clear the ranking; stars stay."""
    data()["uses"] = {}
    _touch()
    save()


def counts():
    d = data()
    return len(d["uses"]), sum(len(v) for v in d["stars"].values())
