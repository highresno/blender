# SPDX-License-Identifier: GPL-2.0-or-later
# fork: Straighten Links layout, without bpy so it can be tested on its own.
# See docs/features/hr_node_straighten.md.
#
# Units are node-editor pixels (tree units * UI scale), y up, so a node spans [top - height, top].
# The rule (agreed with Magnus 2026-12-10):
# - Only the given nodes take part; the most downstream ones (no link to another one) stay still.
# - For each node, the node feeding its topmost linked input (for a multi-input socket such as
#   Join Geometry: the topmost link) sits level with it, so that link is straight.
# - The nodes feeding its other inputs stack directly below that one, in the order of the links
#   on the socket side (top to bottom).
# - All nodes feeding a node have their right edge a fixed GAP_COLUMN left of it.
# - This repeats back through the whole tree. A node fed into two nodes belongs to the one nearest
#   the output; its other link stays curved.
# - Nothing overlaps: a node whose spot is taken (by a placed node or a node that stays) moves
#   down past it. Links pointing backwards (right to left) are ignored.

from dataclasses import dataclass

GAP_Y = 20.0  # Vertical space between stacked nodes (pixels at UI scale 1).
GAP_X = 10.0  # Nodes closer than this horizontally count as being in the same column.
GAP_COLUMN = 40.0  # Horizontal space between a node and the nodes feeding it.


@dataclass
class Box:
    x: float
    top: float  # Node origin (location_absolute.y), the value we move.
    width: float
    height: float
    box_top: float  # Top of the drawn box (differs from `top` for collapsed nodes and reroutes).
    movable: bool = True

    def span(self, top):
        """Drawn vertical span if the node origin were at `top`."""
        upper = self.box_top + (top - self.top)
        return upper - self.height, upper


@dataclass
class Link:
    src: object
    dst: object
    out_offset: float  # Link start y minus src.top.
    in_offset: float  # Link end y minus dst.top (the drawn end, so multi-input order is in it).


def solve(boxes, links, gap_y=GAP_Y, gap_x=GAP_X, gap_column=GAP_COLUMN):
    """Return {node: (new_x, new_top)} for movable nodes that should move."""
    links = [l for l in links if l.src in boxes and l.dst in boxes and l.src != l.dst and
             boxes[l.src].movable and boxes[l.dst].movable and boxes[l.src].x < boxes[l.dst].x]
    inputs = {key: [] for key in boxes}
    has_output = set()
    for l in links:
        inputs[l.dst].append(l)
        has_output.add(l.src)
    for ls in inputs.values():
        ls.sort(key=lambda l: -l.in_offset)  # Top socket (and top multi-input link) first.

    roots = [k for k, b in boxes.items() if b.movable and k not in has_output]
    roots.sort(key=lambda k: -boxes[k].top)

    # Ownership, layer by layer from the outputs: the first consumer to reach a node owns it.
    children = {key: [] for key in boxes}
    owned = set(roots)
    layer = roots
    while layer:
        following = []
        for key in layer:
            for l in inputs[key]:
                if l.src in owned:
                    continue
                owned.add(l.src)
                children[key].append(l)
                following.append(l.src)
        layer = following

    # Nodes that stay are in the way from the start.
    spots = {k: (b.x, b.top) for k, b in boxes.items() if not b.movable or k in roots}

    def overlaps(key, x, top, other):
        box, ob = boxes[key], boxes[other]
        ox, otop = spots[other]
        if ox > x + box.width + gap_x or x > ox + ob.width + gap_x:
            return None
        lo, hi = box.span(top)
        b_lo, b_hi = ob.span(otop)
        if hi + gap_y <= b_lo or lo - gap_y >= b_hi:
            return None
        return b_lo

    def free_top(key, x, want):
        """`want`, or the nearest spot below it where the node overlaps nothing."""
        box = boxes[key]
        above = box.span(want)[1] - want  # Distance from origin to drawn top.
        for _ in range(len(spots) + 1):
            hits = [b for other in spots if other != key
                    for b in [overlaps(key, x, want, other)] if b is not None]
            if not hits:
                break
            want = min(hits) - gap_y - above
        return want

    def place(key):
        x, top = spots[key]
        first = None
        prev = None
        for l in children[key]:
            child = l.src
            box = boxes[child]
            cx = x - gap_column - box.width
            if first is None:
                want = top + l.in_offset - l.out_offset
            else:
                p_lo = boxes[prev].span(spots[prev][1])[0]
                want = p_lo - gap_y - (box.span(box.top)[1] - box.top)
            spots[child] = (round(cx), round(free_top(child, cx, want)))
            first = first or child
            prev = child
            place(child)

    for root in roots:
        place(root)

    return {k: s for k, s in spots.items()
            if boxes[k].movable and (abs(s[0] - boxes[k].x) > 0.01 or abs(s[1] - boxes[k].top) > 0.01)}
