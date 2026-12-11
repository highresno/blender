# SPDX-License-Identifier: GPL-3.0-or-later
# fork: hr_view_sync. Sync engine (no bpy imports, testable on its own).
# From Magnus's add-on Workspace View Sync 1.0.0, changed so every viewport has its own set of
# groups (each workspace turns view, shading mode, shading settings and overlays on or off).
#
# One shared state per group. A visible viewport that changes a group it syncs becomes the
# source for that group; every other visible viewport that syncs the group follows. A viewport
# that appears, or turns a group back on, receives the shared state (it does not send its own).

GROUPS = ("view", "shading_type", "shading", "overlay")


class Engine:
    def __init__(self, io):
        self.io = io
        self.reset()

    def reset(self):
        self.shared = {}    # group -> (key, payload)
        self.version = {}   # group -> int, bumps when shared changes
        self.seen = {}      # area ptr -> {group: key}, only groups the viewport syncs
        self.applied = {}   # area ptr -> {group: version applied}

    def _set_shared(self, group, cap, ptr):
        cur = self.shared.get(group)
        if cur is None or cur[0] != cap[0]:
            self.shared[group] = cap
            self.version[group] = self.version.get(group, 0) + 1
        self.applied.setdefault(ptr, {})[group] = self.version[group]

    def tick(self, enabled=True):
        if not enabled:
            self.reset()
            return

        # targets: [(ptr, handle, groups)]; groups = what this viewport's workspace syncs.
        targets = [(p, h, tuple(g for g in GROUPS if g in gs)) for p, h, gs in self.io.targets()]
        cur = {}
        for ptr, handle, groups in targets:
            cur[ptr] = {g: self.io.capture(handle, g) for g in groups}

        # 1. who changed something since last tick (a group just turned on is not a change)
        changed = {}
        for ptr, caps in cur.items():
            prev = self.seen.get(ptr)
            if prev is None:
                continue
            for g, cap in caps.items():
                if cap is not None and g in prev and prev[g] != cap[0]:
                    changed[g] = ptr
        for g, ptr in changed.items():
            self._set_shared(g, cur[ptr][g], ptr)

        # 2. seed groups that have no shared value yet
        for g in GROUPS:
            if g in self.shared:
                continue
            for ptr, caps in cur.items():
                if caps.get(g) is not None:
                    self._set_shared(g, caps[g], ptr)
                    break

        # 3. push shared state to every viewport that has not received it
        for ptr, handle, groups in targets:
            done = self.applied.setdefault(ptr, {})
            for g in list(done):
                if g not in groups:
                    del done[g]  # turned off here: when it comes back, it receives again
            for g in groups:
                shared = self.shared.get(g)
                if shared is None or done.get(g) == self.version[g]:
                    continue
                done[g] = self.version[g]
                mine = cur[ptr][g]
                if mine is not None and mine[0] == shared[0]:
                    continue
                if self.io.apply(handle, g, shared[1]):
                    cur[ptr][g] = self.io.capture(handle, g)

        # 4. remember what we see, forget viewports that are gone
        self.seen = {
            ptr: {g: (c[0] if c is not None else None) for g, c in caps.items()}
            for ptr, caps in cur.items()
        }
        self.applied = {p: v for p, v in self.applied.items() if p in cur}
