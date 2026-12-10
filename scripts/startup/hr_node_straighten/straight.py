# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_node_straighten. Straighten Links: every selected link straight, worked upstream from the
# right. Without bpy. See docs/features/hr_node_straighten.md.
#
# Rule (Magnus 2026-12-10): the most downstream selected nodes stay still. Walking upstream from
# them, each node is moved up or down so its link to the node it feeds is straight, always. When
# that spot collides with another node, the node moves left (never up or down) until it is free.
# A node that feeds two nodes can only be level with one: the one nearest the output (the first
# reached from the right); its other link stays as it falls. Backwards links are ignored.

try:
    from .layout import GAP_X, GAP_Y
except ImportError:  # Run on its own for testing.
    from layout import GAP_X, GAP_Y


def straighten(boxes, links, gap_y=GAP_Y, gap_x=GAP_X):
    """Return {node: (new_x, new_top)} for movable nodes that should move."""
    links = [l for l in links if l.src in boxes and l.dst in boxes and l.src != l.dst and
             boxes[l.src].movable and boxes[l.dst].movable and boxes[l.src].x < boxes[l.dst].x]
    inputs = {key: [] for key in boxes}
    has_output = set()
    for l in links:
        inputs[l.dst].append(l)
        has_output.add(l.src)
    for ls in inputs.values():
        ls.sort(key=lambda l: -l.in_offset)  # Top socket first.

    roots = [k for k, b in boxes.items() if b.movable and k not in has_output]
    roots.sort(key=lambda k: -boxes[k].top)
    # Nodes that stay are in the way from the start.
    spots = {k: (b.x, b.top) for k, b in boxes.items() if not b.movable or k in roots}

    def hit(key, x, top):
        """Left edge of the leftmost node this one would overlap at (x, top), or None."""
        box = boxes[key]
        lo, hi = box.span(top)
        lefts = []
        for other, (ox, otop) in spots.items():
            if other == key:
                continue
            ob = boxes[other]
            if ox >= x + box.width + gap_x or x >= ox + ob.width + gap_x:
                continue
            b_lo, b_hi = ob.span(otop)
            if hi + gap_y <= b_lo or lo - gap_y >= b_hi:
                continue
            lefts.append(ox)
        return min(lefts) if lefts else None

    layer = roots
    while layer:
        following = []
        for key in layer:
            top = spots[key][1]
            for l in inputs[key]:
                child = l.src
                if child in spots:
                    continue
                want = round(top + l.in_offset - l.out_offset)
                x = boxes[child].x
                for _ in range(len(spots) + 1):
                    left = hit(child, x, want)
                    if left is None:
                        break
                    x = left - gap_x - boxes[child].width
                spots[child] = (round(x), want)
                following.append(child)
        layer = following

    return {k: s for k, s in spots.items()
            if boxes[k].movable and (abs(s[0] - boxes[k].x) > 0.01 or abs(s[1] - boxes[k].top) > 0.01)}
