# SPDX-License-Identifier: GPL-3.0-or-later
# fork: hr_view_sync. Sync engine (no bpy imports, testable on its own).
# From Magnus's add-on Workspace View Sync 1.0.0, changed so every viewport has its own set of
# groups (each workspace turns view, shading mode, shading settings and overlays on or off).
#
# One shared state per group. A visible viewport that changes a group it syncs becomes the
# source for that group; every other visible viewport that syncs the group follows. A viewport
# that appears, or turns a group back on, receives the shared state (it does not send its own).
#
# A group can have variants (io.variant): Shading Settings has one shared state per shading mode,
# so Solid's settings go only to viewports in Solid, Material Preview's only to Material Preview,
# and a viewport that switches mode receives that mode's shared settings. The engine works on
# channels = (group, variant); a group without variants has variant None.

GROUPS = ("view", "shading_type", "shading", "overlay")


class Engine:
    def __init__(self, io):
        self.io = io
        self.reset()

    def reset(self):
        self.shared = {}    # channel -> (key, payload)
        self.version = {}   # channel -> int, bumps when shared changes
        self.seen = {}      # area ptr -> {channel: key}, only channels the viewport syncs now
        self.applied = {}   # area ptr -> {channel: version applied}

    def _variant(self, handle, group):
        fn = getattr(self.io, "variant", None)
        return fn(handle, group) if fn is not None else None

    def _set_shared(self, chan, cap, ptr):
        cur = self.shared.get(chan)
        if cur is None or cur[0] != cap[0]:
            self.shared[chan] = cap
            self.version[chan] = self.version.get(chan, 0) + 1
        self.applied.setdefault(ptr, {})[chan] = self.version[chan]

    def tick(self, enabled=True):
        if not enabled:
            self.reset()
            return

        # targets: [(ptr, handle, channels)]; channels = what this viewport's workspace syncs,
        # each group with the variant the viewport is in now.
        targets = []
        for ptr, handle, gs in self.io.targets():
            chans = tuple((g, self._variant(handle, g)) for g in GROUPS if g in gs)
            targets.append((ptr, handle, chans))
        cur = {}
        for ptr, handle, chans in targets:
            cur[ptr] = {c: self.io.capture(handle, c[0]) for c in chans}

        # 1. who changed something since last tick (a channel just turned on, or a viewport that
        #    just switched to another variant, is not a change)
        changed = {}
        for ptr, caps in cur.items():
            prev = self.seen.get(ptr)
            if prev is None:
                continue
            for c, cap in caps.items():
                if cap is not None and c in prev and prev[c] != cap[0]:
                    changed[c] = ptr
        for c, ptr in changed.items():
            self._set_shared(c, cur[ptr][c], ptr)

        # 2. seed channels that have no shared value yet
        for ptr, caps in cur.items():
            for c, cap in caps.items():
                if c not in self.shared and cap is not None:
                    self._set_shared(c, cap, ptr)

        # 3. push shared state to every viewport that has not received it
        for ptr, handle, chans in targets:
            done = self.applied.setdefault(ptr, {})
            for c in list(done):
                if c not in chans:
                    del done[c]  # turned off here, or left that variant: it receives again
            for c in chans:
                shared = self.shared.get(c)
                if shared is None or done.get(c) == self.version[c]:
                    continue
                done[c] = self.version[c]
                mine = cur[ptr][c]
                if mine is not None and mine[0] == shared[0]:
                    continue
                if self.io.apply(handle, c[0], shared[1]):
                    cur[ptr][c] = self.io.capture(handle, c[0])

        # 4. remember what we see, forget viewports that are gone
        self.seen = {
            ptr: {c: (cap[0] if cap is not None else None) for c, cap in caps.items()}
            for ptr, caps in cur.items()
        }
        self.applied = {p: v for p, v in self.applied.items() if p in cur}
