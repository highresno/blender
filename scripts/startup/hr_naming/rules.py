# SPDX-License-Identifier: GPL-2.0-or-later
# fork: naming rules for Magnus's duplicate names (Stol_01, Stol_02 instead of Stol, Stol.001).
# Pure Python, no bpy, so it can be tested on its own. See UPSTREAM.md › Duplicate names.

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


TAG_SEP = "@"


def split_tag(name):
    """"Stol_01@Bad" -> ("Stol_01", "Bad"). A leading "@" is not a tag."""
    at = name.rfind(TAG_SEP)
    if at <= 0 or at == len(name) - 1:
        return name, ""
    return name[:at], name[at + 1:]


def with_tag(core, tag):
    return core + TAG_SEP + tag if tag else core


def scene_tag(scene_name):
    """The tag for a scene: its name, made safe to split again ("A@B.001" -> "A-B_001")."""
    t = scene_name.replace(TAG_SEP, "-")
    m = BLENDER_SUFFIX.match(t)
    if m:
        t = m.group("base") + "_" + m.group("num")
    return t


class Parser:
    def __init__(self, delim):
        self.delim = delim
        self._ours = _ours_re(delim)

    def parse(self, name):
        """Return (root, kind, number, width, tag). number is None for BARE; tag is "" if none.

        "Stol_01@Bad.001" -> ("Stol", BLENDER, 1, 0, "Bad"): Blender's suffix wins over ours.
        """
        m = BLENDER_SUFFIX.match(name)
        rest = m.group("base") if m else name
        core, tag = split_tag(rest)
        o = self._ours.match(core)
        if m:
            return (o.group("root") if o else core), BLENDER, int(m.group("num")), 0, tag
        if o:
            num = o.group("num")
            return o.group("root"), OURS, int(num), len(num), tag
        return core, BARE, None, 0, tag

    def core(self, name):
        """The name without Blender's suffix and without the scene tag."""
        m = BLENDER_SUFFIX.match(name)
        return split_tag(m.group("base") if m else name)[0]

    def is_blender_numbered(self, name):
        return BLENDER_SUFFIX.match(name) is not None

    def build(self, root, number, width, tag=""):
        return "{}{}{}{}".format(root, self.delim, str(number).zfill(width), with_tag("", tag))


def _width(max_number, digits, keep_width=0):
    """digits: "AUTO" or "2"/"3"/"4"."""
    need = len(str(max_number))
    if digits == "AUTO":
        # 1-9 copies: 01, 10-99: 001, 100-999: 0001 (one leading zero is always kept).
        return max(need + 1, keep_width)
    return max(int(digits), need)


def plan_group(parser, root, members, digits, new_keys=(), renumber=False, tag="",
               tagging=False, force=False):
    """Decide the names of one group.

    members: list of (key, name), every ID of one type whose name has this root.
    new_keys: keys created just now (they get the highest numbers, in order).
    renumber: close gaps and recompute the width from scratch (the Renumber command).
    tag: the scene tag every member gets ("" for none).
    tagging: scene tags are on, so a group of one needs no number ("Stol.001" -> "Stol@Bad").
    force: number even a group of one (its plain name is taken by something outside the group).
    Returns {key: new_name} for the members whose name changes.
    """
    new_keys = list(new_keys)
    new_order = {k: i for i, k in enumerate(new_keys)}
    parsed = [(key, name) + parser.parse(name)[1:4] for key, name in members]
    if len(parsed) == 1 and not force:
        key, name, kind, num, w = parsed[0]
        if kind == BARE or tagging:
            # A group of one keeps its name (with our number, if it has one) and gets the tag.
            core = parser.build(root, num, w) if kind == OURS else root
            new = with_tag(core, tag)
            return {key: new} if new != name else {}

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
        new = parser.build(root, num, width, tag)
        if new != names[key]:
            out[key] = new
    return out
