# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_node_straighten. Space Horizontally / Space Vertically for the selected nodes. Without
# bpy. See docs/features/hr_node_straighten.md.
#
# Columns: selected nodes that overlap on X form one column (moved as a block).
# - Space Horizontally: X Spacing between neighbouring columns; the right column (output side)
#   stays, the others move left or right.
# - Space Vertically: in each column, Y Spacing between the nodes, in their current order; the top
#   node stays.


def columns(boxes):
    """Movable nodes grouped into columns, left to right."""
    keys = sorted((k for k, b in boxes.items() if b.movable), key=lambda k: boxes[k].x)
    cols = []
    right = None
    for k in keys:
        b = boxes[k]
        if cols and b.x < right:
            cols[-1].append(k)
            right = max(right, b.x + b.width)
        else:
            cols.append([k])
            right = b.x + b.width
    return cols


def space_horizontally(boxes, gap):
    """Return {node: (new_x, top)} for nodes that move."""
    cols = columns(boxes)
    out = {}
    if len(cols) < 2:
        return out
    left_edge = min(boxes[k].x for k in cols[-1])
    for col in reversed(cols[:-1]):
        right = max(boxes[k].x + boxes[k].width for k in col)
        dx = (left_edge - gap) - right
        for k in col:
            out[k] = (round(boxes[k].x + dx), boxes[k].top)
        left_edge = min(boxes[k].x for k in col) + dx
    return {k: v for k, v in out.items() if abs(v[0] - boxes[k].x) > 0.01}


def space_vertically(boxes, gap):
    """Return {node: (x, new_top)} for nodes that move."""
    out = {}
    for col in columns(boxes):
        col = sorted(col, key=lambda k: -boxes[k].span(boxes[k].top)[1])
        bottom = boxes[col[0]].span(boxes[col[0]].top)[0]
        for k in col[1:]:
            b = boxes[k]
            above = b.span(b.top)[1] - b.top  # Distance from origin to drawn top.
            top = round(bottom - gap - above)
            if abs(top - b.top) > 0.01:
                out[k] = (b.x, top)
            bottom = b.span(top)[0]
    return out
