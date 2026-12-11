# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_graph_easing. Reading and writing a keyframe's easing (no UI here).
#
# Easing is four numbers like CSS cubic-bezier(x1, y1, x2, y2), measured against one segment
# (from key P to key N) as if it went from (0, 0) to (1, 1):
#   Out (x1, y1): the right handle of the key where the segment starts.
#   In  (x2, y2): the left handle of the key where the segment ends.
# Per key (Magnus 2026-12-11, like After Effects): a selected key gets Out on its right handle
# (towards the next key) and In on its left handle (from the previous key). Two selected
# neighbours therefore get exactly the curve between them. Every segment is measured on its
# own, so keys on channels with very different values get the same shape.
# See docs/features/hr_graph_easing.md.

DEFAULT = (1.0 / 3.0, 0.0, 2.0 / 3.0, 1.0)
LINEAR = (1.0 / 3.0, 1.0 / 3.0, 2.0 / 3.0, 2.0 / 3.0)
EPS = 1e-9
OUT, IN = "OUT", "IN"
BOTH = frozenset((OUT, IN))


def selected_keys(context):
    """[(fcurve, [indices of selected keys])] for the editable, visible curves of this editor."""
    result = []
    for fc in getattr(context, "editable_fcurves", None) or ():
        points = fc.keyframe_points
        idx = [i for i, k in enumerate(points) if k.select_control_point]
        if idx:
            result.append((fc, idx))
    return result


def reference_key(context, selection=None):
    """The key the graph shows: the first selected key on the active curve, else the first one."""
    selection = selected_keys(context) if selection is None else selection
    if not selection:
        return None
    active = getattr(context, "active_editable_fcurve", None)
    for fc, idx in selection:
        if active is not None and fc == active:
            return fc, idx[0]
    fc, idx = selection[0]
    return fc, idx[0]


def read(fc, i):
    """(x1, y1, x2, y2) of key i: Out from its right handle, In from its left handle."""
    points = fc.keyframe_points
    n = len(points)
    x1, y1, x2, y2 = DEFAULT
    k = points[i]
    if i + 1 < n:
        nxt = points[i + 1]
        dx = nxt.co[0] - k.co[0]
        dy = nxt.co[1] - k.co[1]
        if k.interpolation != 'BEZIER':
            x1, y1 = LINEAR[0], LINEAR[1]
        elif dx > EPS:
            x1 = (k.handle_right[0] - k.co[0]) / dx
            y1 = (k.handle_right[1] - k.co[1]) / dy if abs(dy) > EPS else 0.0
    if i > 0:
        prv = points[i - 1]
        dx = k.co[0] - prv.co[0]
        dy = k.co[1] - prv.co[1]
        if prv.interpolation != 'BEZIER':
            x2, y2 = LINEAR[2], LINEAR[3]
        elif dx > EPS:
            x2 = (k.handle_left[0] - prv.co[0]) / dx
            y2 = (k.handle_left[1] - prv.co[1]) / dy if abs(dy) > EPS else 1.0
    return (_clamp01(x1), y1, _clamp01(x2), y2)


def read_reference(context):
    ref = reference_key(context)
    return None if ref is None else read(*ref)


def apply(context, values, sides=BOTH):
    """Write values to every selected key: Out on its right side, In on its left side.

    Handles of touched keys become Free and the segments Bezier. Returns the number of keys."""
    x1, y1, x2, y2 = values
    x1 = _clamp01(x1)
    x2 = _clamp01(x2)
    count = 0
    touched = set()
    for fc, idx in selected_keys(context):
        points = fc.keyframe_points
        n = len(points)
        # Read every position first: a key's own position never changes here.
        co = [tuple(p.co) for p in points]
        fc_count = 0
        for i in idx:
            k = points[i]
            changed = False
            if OUT in sides and i + 1 < n:
                dx = co[i + 1][0] - co[i][0]
                dy = co[i + 1][1] - co[i][1]
                if dx > EPS:
                    _free(k)
                    k.interpolation = 'BEZIER'
                    k.handle_right = (co[i][0] + x1 * dx, co[i][1] + y1 * dy)
                    changed = True
            if IN in sides and i > 0:
                dx = co[i][0] - co[i - 1][0]
                dy = co[i][1] - co[i - 1][1]
                if dx > EPS:
                    _free(k)
                    points[i - 1].interpolation = 'BEZIER'
                    k.handle_left = (co[i - 1][0] + x2 * dx, co[i - 1][1] + y2 * dy)
                    changed = True
            fc_count += changed
        if fc_count:
            count += fc_count
            fc.update()
            touched.add(fc.id_data)
    _refresh(context, touched)
    return count


def _free(k):
    if k.handle_left_type != 'FREE':
        k.handle_left_type = 'FREE'
    if k.handle_right_type != 'FREE':
        k.handle_right_type = 'FREE'


def _clamp01(v):
    return 0.0 if v < 0.0 else 1.0 if v > 1.0 else v


def _refresh(context, ids):
    for id_data in ids:
        if id_data is None:
            continue
        try:
            id_data.update_tag(refresh={'TIME'})
        except (TypeError, ValueError):
            id_data.update_tag()
    screen = getattr(context, "screen", None)
    for area in (screen.areas if screen else ()):
        if area.type in {'GRAPH_EDITOR', 'DOPESHEET_EDITOR', 'VIEW_3D', 'TIMELINE'}:
            area.tag_redraw()


def as_text(values):
    """"0.33, 0, 0.67, 1" like the header of the graph."""
    return ", ".join(
        "{:.2f}".format(round(v, 2) + 0.0).rstrip("0").rstrip(".") for v in values)
