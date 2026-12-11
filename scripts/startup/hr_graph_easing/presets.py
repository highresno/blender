# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_graph_easing. Easing presets: stored in <config>/hr_graph_easing.json (each channel,
# Stable and Experimental, has its own config folder), shared by all .blend files, shown as
# tiles with a small picture of the curve.
#
# File: {"presets": [{"name": "Easy Ease", "curve": [0.333, 0.0, 0.667, 1.0]}, ...]}
# The 5 starter presets are written the first time; they can be renamed and deleted like any
# other (Magnus 2026-12-11).

import json
import os

import bpy

STARTERS = (
    ("Linear", (1.0 / 3.0, 1.0 / 3.0, 2.0 / 3.0, 2.0 / 3.0)),
    ("Easy Ease", (0.333, 0.0, 0.667, 1.0)),
    ("Ease In", (0.42, 0.0, 1.0, 1.0)),
    ("Ease Out", (0.0, 0.0, 0.58, 1.0)),
    ("Strong Ease", (0.75, 0.0, 0.25, 1.0)),
)

THUMB = 64
_presets = None
_previews = None


def _path():
    return os.path.join(bpy.utils.user_resource('CONFIG'), "hr_graph_easing.json")


def _valid(item):
    if not isinstance(item, dict) or not isinstance(item.get("name"), str):
        return None
    curve = item.get("curve")
    if not isinstance(curve, list) or len(curve) != 4:
        return None
    try:
        curve = [float(v) for v in curve]
    except (TypeError, ValueError):
        return None
    return {"name": item["name"][:64], "curve": curve}


def get():
    """The list of presets ({"name", "curve"}), loaded once."""
    global _presets
    if _presets is None:
        loaded = None
        try:
            with open(_path(), encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict) and isinstance(raw.get("presets"), list):
                loaded = [p for p in map(_valid, raw["presets"]) if p]
        except (OSError, ValueError):
            pass
        if loaded is None:
            loaded = [{"name": n, "curve": list(c)} for n, c in STARTERS]
            _presets = loaded
            save()
        _presets = loaded
    return _presets


def save():
    clear_thumbnails()
    try:
        path = _path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"presets": _presets}, f, indent=1)
    except OSError:
        pass


def add(name, curve):
    items = get()
    items.append({"name": name[:64], "curve": [float(v) for v in curve]})
    save()


def rename(index, name):
    items = get()
    if 0 <= index < len(items) and name:
        items[index]["name"] = name[:64]
        save()


def remove(index):
    items = get()
    if 0 <= index < len(items):
        del items[index]
        save()


def next_name():
    names = {p["name"] for p in get()}
    n = 1
    while "Preset {}".format(n) in names:
        n += 1
    return "Preset {}".format(n)


# ---------------------------------------------------------------------------
# Thumbnails

def thumbnail(index):
    """icon_id of the picture of preset `index` (made on first use)."""
    global _previews
    items = get()
    if not 0 <= index < len(items):
        return 0
    if _previews is None:
        import bpy.utils.previews
        _previews = bpy.utils.previews.new()
    curve = items[index]["curve"]
    key = "{}:{}".format(index, ",".join("{:.4f}".format(v) for v in curve))
    preview = _previews.get(key)
    if preview is None:
        preview = _previews.new(key)
        preview.image_size = (THUMB, THUMB)
        preview.image_pixels_float = _draw(curve)
    return preview.icon_id


def clear_thumbnails():
    if _previews is not None:
        _previews.clear()


def free():
    global _previews, _presets
    if _previews is not None:
        import bpy.utils.previews
        bpy.utils.previews.remove(_previews)
    _previews = None
    _presets = None


def _draw(curve):
    """RGBA floats (bottom row first) of the curve on a transparent square."""
    size = THUMB
    px = [0.0] * (size * size * 4)
    pad = 8
    span = size - 2 * pad
    x1, y1, x2, y2 = curve
    # Zoom like the big graph, so both handles are always inside.
    lo = min(0.0, y1, y2)
    hi = max(1.0, y1, y2)
    y_span = span / (hi - lo)
    y0 = pad - lo * y_span

    def plot(x, y, color, radius):
        cx = pad + x * span
        cy = y0 + y * y_span
        r = int(radius) + 1
        for yy in range(int(cy) - r, int(cy) + r + 1):
            for xx in range(int(cx) - r, int(cx) + r + 1):
                if 0 <= xx < size and 0 <= yy < size:
                    d = ((xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2) ** 0.5
                    a = max(0.0, min(1.0, radius + 0.5 - d))
                    if a > 0.0:
                        i = (yy * size + xx) * 4
                        if a >= px[i + 3]:
                            px[i:i + 4] = (color[0], color[1], color[2], a)

    handle = (0.55, 0.5, 1.0)
    line = (0.9, 0.9, 0.9)
    steps = 120
    for s in range(steps + 1):
        t = s / steps
        # Handle lines (thin).
        plot(x1 * t, y1 * t, handle, 0.6)
        plot(1.0 + (x2 - 1.0) * t, 1.0 + (y2 - 1.0) * t, handle, 0.6)
    for s in range(steps + 1):
        t = s / steps
        u = 1.0 - t
        b1, b2, b3 = 3 * u * u * t, 3 * u * t * t, t * t * t
        plot(b1 * x1 + b2 * x2 + b3, b1 * y1 + b2 * y2 + b3, line, 1.1)
    plot(x1, y1, handle, 2.2)
    plot(x2, y2, handle, 2.2)
    return px
