#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_graph_easing. Round-trip test of the Easing tab's logic without Blender: fake
# keyframes, then the same steps as the panel (read the reference key, drag one handle = write
# that side to the selected keys, read the reference key again) must show the dragged values.
# Usage: python3 scripts/fork/test_hr_graph_easing.py

import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "..", "startup", "hr_graph_easing", "easing.py")
spec = importlib.util.spec_from_file_location("easing", PATH)
easing = importlib.util.module_from_spec(spec)
spec.loader.exec_module(easing)


class Key:
    def __init__(self, x, y, select=False):
        self.co = (x, y)
        self.handle_left = (x - 1.0, y)
        self.handle_right = (x + 1.0, y)
        self.handle_left_type = self.handle_right_type = 'AUTO_CLAMPED'
        self.interpolation = 'BEZIER'
        self.select_control_point = select


class Curve:
    def __init__(self, keys):
        self.keyframe_points = keys
        self.id_data = None

    def update(self):
        pass


class Context:
    def __init__(self, curves, active=None):
        self.editable_fcurves = curves
        self.active_editable_fcurve = active
        self.screen = None


def drag(ctx, side, values):
    """What the panel does when one handle is dragged to `values`."""
    ref = easing.reference_key(ctx)
    before = easing.read(*ref)
    new = list(before)
    if side == easing.OUT:
        new[0:2] = values
    else:
        new[2:4] = values
    easing.apply(ctx, tuple(new), {side})
    after = easing.read(*easing.reference_key(ctx))
    return tuple(new), after


def close(a, b):
    return all(abs(x - y) < 1e-6 for x, y in zip(a, b))


def main():
    failures = []

    def check(name, ctx, side, values):
        want, got = drag(ctx, side, values)
        if not close(want, got):
            failures.append("{}: dragged {} to {}, graph shows {}".format(name, side, want, got))

    def scenario(sel, n=3):
        keys = [Key(i * 10.0, (i % 2) * 5.0, i in sel) for i in range(n)]
        fc = Curve(keys)
        return Context([fc], fc), keys

    # Two neighbours selected (Magnus's bug: In dot did not move).
    for side, v in ((easing.IN, (0.4, 1.3)), (easing.OUT, (0.7, -0.5))):
        ctx, _ = scenario({0, 1}, 2)
        check("both keys", ctx, side, v)
    # One middle key: both sides around it.
    for side, v in ((easing.IN, (0.5, 0.8)), (easing.OUT, (0.2, 0.1))):
        ctx, _ = scenario({1})
        check("middle key", ctx, side, v)
    # All of three keys.
    for side, v in ((easing.IN, (0.9, 1.0)), (easing.OUT, (0.33, 0.0))):
        ctx, _ = scenario({0, 1, 2})
        check("three keys", ctx, side, v)
    # First key alone: Out works; In has nothing to shape and is reported in the panel.
    ctx, keys = scenario({0})
    check("first key out", ctx, easing.OUT, (0.6, 0.2))
    ref = easing.reference_key(ctx)
    if ref[2] != 0:
        failures.append("first key alone should have no In side, got in_key {}".format(ref[2]))
    # Segment values land on the right handles.
    ctx, keys = scenario({0, 1}, 2)
    easing.apply(ctx, (0.25, 0.0, 0.75, 1.0))
    if not (close(keys[0].handle_right, (2.5, 0.0)) and close(keys[1].handle_left, (7.5, 5.0))):
        failures.append("handles: {} {}".format(keys[0].handle_right, keys[1].handle_left))
    # Two curves with different value ranges get the same shape.
    a = Curve([Key(0, 0, True), Key(10, 1, True)])
    b = Curve([Key(0, 100, True), Key(20, -300, True)])
    ctx = Context([a, b], a)
    easing.apply(ctx, (0.3, 0.1, 0.6, 0.9))
    if not close(easing.read(b, 0, 1), (0.3, 0.1, 0.6, 0.9)):
        failures.append("second curve: {}".format(easing.read(b, 0, 1)))

    # Esc during a drag: every key gets its own handles back (Magnus 2026-12-12), not the
    # reference key's values.
    keys = [Key(i * 10.0, (i % 2) * 5.0, True) for i in range(3)]
    keys[1].handle_right = (13.0, 6.0)
    keys[1].handle_right_type = keys[1].handle_left_type = 'FREE'
    keys[0].interpolation = 'LINEAR'
    fc = Curve(keys)
    ctx = Context([fc], fc)
    before = [(k.handle_left, k.handle_right, k.handle_left_type, k.handle_right_type,
               k.interpolation) for k in keys]
    snap = easing.snapshot(ctx)
    easing.apply(ctx, (0.9, 1.5, 0.1, -0.5))
    easing.restore(ctx, snap)
    after = [(k.handle_left, k.handle_right, k.handle_left_type, k.handle_right_type,
              k.interpolation) for k in keys]
    if after != before:
        failures.append("restore after Esc: {} != {}".format(after, before))

    if failures:
        print("FAILED:\n- " + "\n- ".join(failures))
        return 1
    print("hr_graph_easing round trip OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
