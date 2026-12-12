# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_context_bar. Button icons: Blender's own, Tabler Icons (MIT, data/tabler.json) and
# SVG files in <config>/hr_context_bar/icons (Magnus's own and pasted ones). Anything that is
# not a plain Blender icon (Tabler, own SVG, a tinted Blender icon) is drawn to a PNG by the
# fork's C++ (WindowManager.hr_context_bar_icon_write, nanosvg) and shown through
# bpy.utils.previews. Icon references: "B:NAME", "T:name" (Tabler outline), "TF:name" (Tabler
# filled), "U:file.svg" (own folder). See docs/features/hr_context_bar.md.

import functools
import hashlib
import json
import os
import re

import bpy

from . import store

__all__ = (
    "icon_kwargs", "ref_icon_kwargs", "ref_from_icon_id", "suggest_ref", "suggest", "search",
    "groups", "group_refs", "user_svgs", "tint_colors", "load", "unload", "label",
)

_DATA_DIR = os.path.join(os.path.dirname(__file__), "data")

_previews = None
_blender = None  # NAME -> [group, tags]
_tabler = None  # {"o": {name: inner}, "f": {...}, "t": {name: [category, tags]}}
_builtin_ids = None  # NAME -> id
_builtin_names = None  # id -> NAME

TABLER_OUTLINE = ('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
                  'viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2" '
                  'stroke-linecap="round" stroke-linejoin="round">%s</svg>')
TABLER_FILLED = ('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
                 'viewBox="0 0 24 24" fill="#ffffff">%s</svg>')

ICON_SIZE = 64


def load():
    global _previews
    if _previews is None:
        import bpy.utils.previews
        _previews = bpy.utils.previews.new()


def unload():
    global _previews, _blender, _tabler
    if _previews is not None:
        import bpy.utils.previews
        bpy.utils.previews.remove(_previews)
        _previews = None
    _blender = None
    _tabler = None
    search.cache_clear()
    suggest.cache_clear()


def _json(name):
    with open(os.path.join(_DATA_DIR, name), encoding="utf-8") as f:
        return json.load(f)


def blender_icons():
    global _blender
    if _blender is None:
        try:
            _blender = _json("blender_icons.json")
        except (OSError, ValueError):
            _blender = {}
        valid = builtin_ids()
        _blender = {k: v for k, v in _blender.items() if k in valid}
    return _blender


def tabler():
    global _tabler
    if _tabler is None:
        try:
            _tabler = _json("tabler.json")
        except (OSError, ValueError):
            _tabler = {"o": {}, "f": {}, "t": {}}
    return _tabler


def builtin_ids():
    global _builtin_ids, _builtin_names
    if _builtin_ids is None:
        items = bpy.types.UILayout.bl_rna.functions["prop"].parameters["icon"].enum_items
        _builtin_ids = {item.identifier: item.value for item in items}
        _builtin_names = {v: k for k, v in _builtin_ids.items()}
    return _builtin_ids


def ref_from_icon_id(icon_id):
    builtin_ids()
    name = _builtin_names.get(icon_id)
    if not name or name == 'NONE':
        return ""
    return "B:" + name


def user_svgs():
    folder = store.config_dir("icons")
    try:
        return sorted(f for f in os.listdir(folder) if f.lower().endswith(".svg"))
    except OSError:
        return []


def tint_colors():
    """The 8 color tag colors of the current theme (index 1..8), as RGBA."""
    try:
        theme = bpy.context.preferences.themes[0]
        return [tuple(c.color) + (1.0,) for c in theme.collection_color]
    except (AttributeError, IndexError):
        return [(1.0, 1.0, 1.0, 1.0)] * 8


def label(ref):
    kind, _, name = ref.partition(":")
    if kind == "B":
        return name.replace("_", " ").title()
    if kind in {"T", "TF"}:
        return name.replace("-", " ").title() + (" (filled)" if kind == "TF" else "")
    return os.path.splitext(name)[0]


# ---------------------------------------------------------------------------
# Drawing

def _svg_for(ref):
    """(svg text, builtin icon id, fit, padding) for an icon reference, or None."""
    kind, _, name = ref.partition(":")
    if kind == "B":
        icon_id = builtin_ids().get(name)
        return ("", icon_id, False, 0.0) if icon_id else None
    if kind == "T":
        inner = tabler()["o"].get(name)
        return (TABLER_OUTLINE % inner, 0, True, 1.0) if inner else None
    if kind == "TF":
        inner = tabler()["f"].get(name)
        return (TABLER_FILLED % inner, 0, True, 1.0) if inner else None
    if kind == "U":
        path = os.path.join(store.config_dir("icons"), os.path.basename(name))
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                return (f.read(), 0, True, 1.0)
        except OSError:
            return None
    return None


def _preview_id(ref, color, keep_colors, padding=None):
    """icon_value for a drawn icon (made once, then cached on disk and in memory)."""
    if _previews is None:
        return 0
    key = "%s|%s|%d|%s" % (ref, ",".join("%.3f" % c for c in color), keep_colors, padding)
    item = _previews.get(key)
    if item is not None:
        return item.icon_id
    source = _svg_for(ref)
    if source is None:
        return 0
    svg, builtin, fit, pad = source
    if padding is not None:
        pad = padding
    if ref.startswith("U:"):
        key_src = hashlib.sha1((key + svg).encode("utf-8", "replace")).hexdigest()[:20]
    else:
        key_src = hashlib.sha1(key.encode("utf-8")).hexdigest()[:20]
    path = os.path.join(store.config_dir("icon_cache"), key_src + ".png")
    if not os.path.exists(path):
        try:
            ok = bpy.types.WindowManager.hr_context_bar_icon_write(
                svg=svg, builtin_icon=builtin, filepath=path, size=ICON_SIZE, fit=fit,
                padding=pad, color=color, keep_colors=keep_colors)
        except Exception:
            ok = False
        if not ok:
            return 0
    return _previews.load(key, path, 'IMAGE').icon_id


def ref_icon_kwargs(ref, color_index=0, keep_colors=False, padding=None):
    """Keyword arguments for layout.operator/prop/label that show this icon."""
    if not ref:
        return {"icon": 'NONE'}
    tint = color_index if store.data().get("tint", True) else 0
    if ref.startswith("B:") and not tint:
        name = ref[2:]
        return {"icon": name if name in builtin_ids() else 'QUESTION'}
    color = tint_colors()[tint - 1] if 1 <= tint <= 8 else (1.0, 1.0, 1.0, 1.0)
    icon_value = _preview_id(ref, color, keep_colors and ref.startswith("U:"), padding)
    if not icon_value:
        return {"icon": 'QUESTION'}
    return {"icon_value": icon_value}


def icon_kwargs(spec):
    return ref_icon_kwargs(spec.get("i", ""), spec.get("c", 0), spec.get("kc", False),
                           spec.get("pd"))


# ---------------------------------------------------------------------------
# Finding icons

_WORD = re.compile(r"[a-z0-9]+")
_STOP = {"at", "by", "to", "from", "with", "the", "a", "an", "of", "in", "on", "and", "or", "all",
         "selected", "selection", "active", "new", "set", "only"}


def _words(text):
    return _WORD.findall(text.lower())


def _score(words, name, tags, weights=None):
    """How well an icon fits the words (name hits count most)."""
    name_words = set(_words(name))
    tag_text = " " + tags.lower()
    score = 0
    for i, w in enumerate(words):
        hit = 0
        if w in name_words:
            hit += 4
        elif any(w in n for n in name_words):
            hit += 2
        if (" " + w) in tag_text:
            hit += 1
        score += hit * (weights[i] if weights else 1)
    return score


def _all():
    """(ref, name, group, tags) for every Blender and Tabler icon."""
    for name, (group, tags) in blender_icons().items():
        yield "B:" + name, name, group, tags
    data = tabler()
    for name, (group, tags) in data["t"].items():
        if name in data["o"]:
            yield "T:" + name, name, group, tags
        if name in data["f"]:
            yield "TF:" + name, name, group, tags + " filled"


@functools.lru_cache(maxsize=64)
def search(text, source=None, limit=200):
    """Icons matching the search text, best first. source: 'B', 'T', 'U' or None for all."""
    words = _words(text)
    if not words:
        return ()
    found = []
    for ref, name, group, tags in _all():
        kind = ref.split(":", 1)[0]
        if source and not (kind == source or (source == "T" and kind == "TF")):
            continue
        score = _score(words, name, tags + " " + group)
        if score >= len(words):
            found.append((-score, ref.startswith("T"), len(name), ref))
    if source in {None, 'U'}:
        for file in user_svgs():
            if all(w in file.lower() for w in words):
                found.append((-10, False, len(file), "U:" + file))
    found.sort()
    return tuple(f[3] for f in found[:limit])


@functools.lru_cache(maxsize=128)
def suggest(text, limit=24):
    """Icons that fit a button text (shown first in the picker)."""
    words = [w for w in _words(text) if len(w) > 1 and w not in _STOP]
    if not words:
        return ()
    # The first word is usually the verb ("Merge at Center"), so it counts most.
    weights = [3] + [1] * (len(words) - 1)
    found = []
    for ref, name, _group, tags in _all():
        score = _score(words, name, tags, weights)
        if score > 0:
            # Blender's own icons first (they match the rest of the UI), then Tabler.
            found.append((ref.startswith("T"), -score, len(name), ref))
    found.sort()
    return tuple(f[3] for f in found[:limit])


def suggest_ref(text):
    found = suggest(text, limit=1)
    return found[0] if found else "B:DOT"


def groups(source):
    """Group names for a source, in a stable order."""
    if source == 'B':
        seen = {}
        for group, _tags in blender_icons().values():
            seen.setdefault(group, None)
        return list(seen)
    if source == 'T':
        return sorted({v[0] for v in tabler()["t"].values()})
    return []


def group_refs(source, group, filled=False):
    if source == 'B':
        return ["B:" + n for n, (g, _t) in blender_icons().items() if g == group]
    if source == 'T':
        data = tabler()
        kind, pool = ("TF", data["f"]) if filled else ("T", data["o"])
        return ["%s:%s" % (kind, n) for n, (g, _t) in data["t"].items() if g == group and n in pool]
    if source == 'U':
        return ["U:" + f for f in user_svgs()]
    return []
