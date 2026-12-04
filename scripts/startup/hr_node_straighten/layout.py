# SPDX-License-Identifier: GPL-2.0-or-later
# fork: Straighten Links layout, without bpy so it can be tested on its own.
# See UPSTREAM.md › Local changes › Straighten links.
#
# Units are node-editor pixels (tree units * UI scale), y up, so a node spans [top - height, top].
# Every link wants  top(from) + out_offset == top(to) + in_offset.  Not every link can be straight
# (a node fed by two nodes that are also linked to each other, two fixed nodes, ...), so we pick a
# spanning forest of the most important links, keep one anchor node per tree still, and walk out
# from it. A node whose straight spot is taken by another node goes to the nearest free spot
# instead; the links behind it are still straightened relative to where it landed.

from dataclasses import dataclass, field

GAP_Y = 20.0  # Minimum vertical space between nodes (pixels at UI scale 1).
GAP_X = 10.0  # Nodes closer than this horizontally count as being in the same column.


@dataclass
class Box:
    x: float
    top: float  # Node origin (location_absolute.y), the value we move.
    width: float
    height: float
    box_top: float  # Top of the drawn box (differs from `top` for collapsed nodes).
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
    in_offset: float  # Link end y minus dst.top.
    rank: int  # Order of the input socket on dst (0 = top), most important first.
    misalignment: float = 0.0
    backwards: bool = False


@dataclass
class _Set:
    parent: dict = field(default_factory=dict)
    fixed: dict = field(default_factory=dict)

    def find(self, a):
        while self.parent[a] != a:
            self.parent[a] = self.parent[self.parent[a]]
            a = self.parent[a]
        return a


def solve(boxes, links, active=None, gap_y=GAP_Y, gap_x=GAP_X):
    """Return {node: new_top} for nodes that should move."""
    links = [l for l in links if l.src in boxes and l.dst in boxes and l.src != l.dst and
             (boxes[l.src].movable or boxes[l.dst].movable)]
    for l in links:
        l.misalignment = abs((boxes[l.src].top + l.out_offset) - (boxes[l.dst].top + l.in_offset))
        l.backwards = boxes[l.src].x > boxes[l.dst].x

    # Spanning forest, most important links first: normal direction, top input sockets, then the
    # links that are already closest to straight (so a clean-up moves as little as possible).
    sets = _Set()
    for key, box in boxes.items():
        sets.parent[key] = key
        sets.fixed[key] = not box.movable
    tree = {key: [] for key in boxes}
    for l in sorted(links, key=lambda l: (l.backwards, l.rank, l.misalignment)):
        a, b = sets.find(l.src), sets.find(l.dst)
        if a == b or (sets.fixed[a] and sets.fixed[b]):
            continue
        sets.parent[a] = b
        sets.fixed[b] = sets.fixed[a] or sets.fixed[b]
        tree[l.src].append(l)
        tree[l.dst].append(l)

    components = {}
    for key in boxes:
        if tree[key]:
            components.setdefault(sets.find(key), []).append(key)

    # Everything that does not take part stays where it is and is in the way.
    placed = {key: box.top for key, box in boxes.items() if not tree[key]}

    def anchor_of(nodes):
        fixed = [n for n in nodes if not boxes[n].movable]
        if fixed:
            return fixed[0]
        if active in nodes:
            return active
        # The most downstream node (output side) keeps its place.
        return max(nodes, key=lambda n: (boxes[n].x + boxes[n].width, boxes[n].top))

    def free_top(key, want):
        box = boxes[key]
        lo, hi = box.span(want)
        h = hi - lo
        above_hi = hi - want  # Distance from origin to drawn top.
        blockers = []
        for other, top in placed.items():
            ob = boxes[other]
            if ob.x > box.x + box.width + gap_x or box.x > ob.x + ob.width + gap_x:
                continue
            blockers.append(ob.span(top))
        if not blockers:
            return want
        candidates = [want]
        for b_lo, b_hi in blockers:
            candidates.append(b_hi + gap_y + h - above_hi)  # Just above it.
            candidates.append(b_lo - gap_y - above_hi)  # Just below it.
        # Nearest first; on a tie go down, like a stack.
        for cand in sorted(candidates, key=lambda c: (abs(c - want), c > want)):
            c_lo, c_hi = box.span(cand)
            if all(c_hi + gap_y <= b_lo or c_lo - gap_y >= b_hi for b_lo, b_hi in blockers):
                return cand
        return want

    order = sorted(components.values(),
                   key=lambda nodes: (all(boxes[n].movable for n in nodes), -len(nodes)))
    anchors = [anchor_of(nodes) for nodes in order]
    for anchor in anchors:
        placed[anchor] = boxes[anchor].top
    for anchor in anchors:
        frontier = [anchor]
        while frontier:
            step = []
            for key in frontier:
                for l in tree[key]:
                    other = l.dst if l.src == key else l.src
                    if other in placed:
                        continue
                    if l.src == key:
                        want = placed[key] + l.out_offset - l.in_offset
                    else:
                        want = placed[key] + l.in_offset - l.out_offset
                    step.append((want, other))
            # Top to bottom, so a node that has to make room moves down below its neighbour.
            step.sort(key=lambda s: -s[0])
            next_frontier = []
            for want, other in step:
                if other in placed:
                    continue
                placed[other] = round(free_top(other, want)) if boxes[other].movable else \
                    boxes[other].top
                next_frontier.append(other)
            frontier = next_frontier

    return {key: top for key, top in placed.items()
            if boxes[key].movable and abs(top - boxes[key].top) > 0.01}
