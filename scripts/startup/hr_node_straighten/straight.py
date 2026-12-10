# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_node_straighten. Straighten Links: move selected nodes up or down only, as little as
# possible, so links get straight. Without bpy. See docs/features/hr_node_straighten.md.
#
# Every link wants  top(from) + out_offset == top(to) + in_offset.  Not every link can be straight
# (a node fed by two nodes that are also linked to each other, ...), so we pick a spanning forest
# of the most important links (forward, top input sockets, then those closest to straight), keep
# the most downstream node of each tree still, and walk out from it. A node whose straight spot is
# taken goes to the nearest free spot instead. (First version of Shift+E, 2026-12-04.)

from dataclasses import dataclass, field

try:
    from .layout import GAP_X, GAP_Y
except ImportError:  # Run on its own for testing.
    from layout import GAP_X, GAP_Y


@dataclass
class _Set:
    parent: dict = field(default_factory=dict)
    fixed: dict = field(default_factory=dict)

    def find(self, a):
        while self.parent[a] != a:
            self.parent[a] = self.parent[self.parent[a]]
            a = self.parent[a]
        return a


def straighten(boxes, links, gap_y=GAP_Y, gap_x=GAP_X):
    """Return {node: (x, new_top)} for movable nodes that should move. Never moves sideways."""
    links = [l for l in links if l.src in boxes and l.dst in boxes and l.src != l.dst and
             (boxes[l.src].movable or boxes[l.dst].movable)]
    misalignment = {id(l): abs((boxes[l.src].top + l.out_offset) - (boxes[l.dst].top + l.in_offset))
                    for l in links}
    # Order of the link on its node's input side, 0 = top.
    rank = {}
    for dst in {l.dst for l in links}:
        for i, l in enumerate(sorted((l for l in links if l.dst == dst), key=lambda l: -l.in_offset)):
            rank[id(l)] = i

    # Spanning forest, most important links first: normal direction, top input sockets, then the
    # links that are already closest to straight (so a clean-up moves as little as possible).
    sets = _Set()
    for key, box in boxes.items():
        sets.parent[key] = key
        sets.fixed[key] = not box.movable
    tree = {key: [] for key in boxes}
    for l in sorted(links, key=lambda l: (boxes[l.src].x > boxes[l.dst].x, rank[id(l)], misalignment[id(l)])):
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

    return {key: (boxes[key].x, top) for key, top in placed.items()
            if boxes[key].movable and abs(top - boxes[key].top) > 0.01}
