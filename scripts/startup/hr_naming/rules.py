# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_naming. Naming rules for Magnus's duplicate names (Stol_01, Stol_02 instead of Stol, Stol.001).
# Pure Python, no bpy, so it can be tested on its own. Doc: docs/features/hr_naming.md.

import re

# Blender's own suffix: "Name.001" (always three or more digits).
BLENDER_SUFFIX = re.compile(r"^(?P<base>.+)\.(?P<num>\d{3,})$")

BARE = "bare"         # "Stol": no number
OURS = "ours"         # "Stol_01": numbered by us (or typed like that)
BLENDER = "blender"   # "Stol.001" or "Stol_01.001": numbered by Blender


def _ours_re(delim):
    if delim:
        return re.compile(r"^(?P<root>.+)" + re.escape(delim) + r"(?P<num>\d{2,})$")
    # Without a delimiter the root must not end in a digit, or "Stol101" would be ambiguous.
    return re.compile(r"^(?P<root>.*\D)(?P<num>\d{2,})$")


class Parser:
    """names: every name of one data-block kind. A trailing number counts as ours only when it has
    a leading zero (Stol_01, Stol_007) or another name of its group has one (Stol_10 next to
    Stol_01, fixed two digits). Otherwise it is part of the name: Shelf_120 and Render_2024 are
    bare, so a copy gives Shelf_120_01, Shelf_120_02."""

    def __init__(self, delim, names=()):
        self.delim = delim
        self._ours = _ours_re(delim)
        self._roots = set()
        for name in names:
            m = BLENDER_SUFFIX.match(name)
            o = self._ours.match(m.group("base") if m else name)
            if o and o.group("num").startswith("0"):
                self._roots.add(o.group("root"))

    def with_names(self, names):
        """The same delimiter, knowing the numbered groups among names."""
        return Parser(self.delim, names)

    def _match(self, name):
        o = self._ours.match(name)
        if o and (o.group("num").startswith("0") or o.group("root") in self._roots):
            return o
        return None

    def parse(self, name):
        """Return (root, kind, number, width). number is None for BARE."""
        m = BLENDER_SUFFIX.match(name)
        if m:
            base = m.group("base")
            o = self._match(base)
            root = o.group("root") if o else base
            return root, BLENDER, int(m.group("num")), 0
        o = self._match(name)
        if o:
            num = o.group("num")
            return o.group("root"), OURS, int(num), len(num)
        return name, BARE, None, 0

    def is_blender_numbered(self, name):
        return BLENDER_SUFFIX.match(name) is not None

    def build(self, root, number, width):
        return "{}{}{}".format(root, self.delim, str(number).zfill(width))


def _width(max_number, digits, keep_width=0):
    """digits: "AUTO" or "2"/"3"/"4"."""
    need = len(str(max_number))
    if digits == "AUTO":
        # 1-9 copies: 01, 10-99: 001, 100-999: 0001 (one leading zero is always kept).
        return max(need + 1, keep_width)
    return max(int(digits), need)


def plan_group(parser, root, members, digits, new_keys=(), renumber=False):
    """Decide the names of one group.

    members: list of (key, name), every ID of one type whose name has this root.
    new_keys: keys created just now (they get the highest numbers, in order).
    renumber: close gaps and recompute the width from scratch (the Renumber command).
    Returns {key: new_name} for the members whose name changes.
    """
    new_keys = list(new_keys)
    new_order = {k: i for i, k in enumerate(new_keys)}
    parsed = [(key, name) + parser.parse(name)[1:] for key, name in members]
    # A single bare name is not a group.
    if len(parsed) == 1 and parsed[0][2] == BARE:
        return {}

    assigned = {}
    if renumber:
        def order(p):
            key, name, kind, num, _w = p
            rank = {BARE: 0, OURS: 1, BLENDER: 2}[kind]
            return (rank, num or 0, new_order.get(key, -1), name)
        for i, p in enumerate(sorted(parsed, key=order), start=1):
            assigned[p[0]] = i
        width = _width(len(parsed), digits)
    else:
        used = set()
        keep_width = 0
        rest = []
        for key, name, kind, num, w in parsed:
            if kind == OURS and num not in used and num > 0:
                assigned[key] = num
                used.add(num)
                keep_width = max(keep_width, w)
            else:
                rest.append((key, name, kind, num, w))
        # The original (not made just now) comes first, so it gets 01.
        bare = sorted((p for p in rest if p[2] == BARE),
                      key=lambda p: (p[0] in new_order, new_order.get(p[0], 0)))
        others = [p for p in rest if p[2] != BARE]
        nxt = max(used, default=0)
        for p in bare:
            if 1 not in used:
                assigned[p[0]] = 1
                used.add(1)
            else:
                nxt = max(nxt, max(used)) + 1
                assigned[p[0]] = nxt
                used.add(nxt)
        # Old copies first (by Blender's number), then the ones made just now, in creation order.
        others.sort(key=lambda p: (p[0] in new_order, new_order.get(p[0], 0), p[3] or 0, p[1]))
        for p in others:
            nxt = max(used, default=0) + 1
            assigned[p[0]] = nxt
            used.add(nxt)
        width = _width(max(used), digits, keep_width if digits == "AUTO" else 0)

    names = dict(members)
    out = {}
    for key, num in assigned.items():
        new = parser.build(root, num, width)
        if new != names[key]:
            out[key] = new
    return out
