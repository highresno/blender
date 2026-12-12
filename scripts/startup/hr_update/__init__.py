# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_update. Magnus's update system: the round button at the right end of the status bar (after the
# version text; in the top bar when the status bar is hidden) and its Updates
# popover (Stable / Experimental, local incremental build, rollback, Update history).
# Active only when Blender was started by the launcher (`hr.ps1`, which sets BLENDER_HR_HOME).
# See FORK.md and UPSTREAM.md › Local changes › Own update system.

import os
import threading
import time

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty
from bpy.types import Operator, Panel

from . import engine as E

ACTIVE = bool(os.environ.get("BLENDER_HR_HOME")) and not bpy.app.background

TICK = 0.25
POLL = {E.EXPERIMENTAL: 15.0, E.STABLE: 6 * 3600.0}
RING_FRAMES = 16


class _S:
    """Everything the popover shows. Only the main thread changes it (timer and operators)."""
    state = {}
    selected = E.EXPERIMENTAL
    pending = None          # engine.check() dict for `selected`
    known_head = {}         # channel -> remote head seen last
    checked_at = 0.0
    next_check = 0.0
    checking = False
    check_thread_result = None
    user_check = False      # the user pressed Check (show offline / errors)
    offline = False
    notice = None           # {"kind", "title", "message", "log", "actions"}
    show_log = False
    job = None
    job_quiet = False
    approved_save = False
    ready = None            # ("ready", commit, message) waiting for unsaved work
    restart_at = 0.0
    dot = False
    dismissed_head = ""
    toast = None            # {"text", "detail", "buttons": [(text, op)], "until"}
    auto_at = 0.0           # when the automatic update starts (0 = not counting down)
    redraw = False
    popover_region = None   # the open Updates popover (context.region_popup), until refreshed
    popover_screen = 0      # as_pointer() of the screen it opened in
    health_written = False
    helper = None           # the swap helper, until it reports it is running
    helper_until = 0.0
    restart_target = ("", "", "", False)


S = _S()


# ---------------------------------------------------------------------------
# Helpers

def installed():
    return S.state.get("installed") or {}


def installed_commit():
    return installed().get("commit", "") or ""


def installed_channel():
    return installed().get("channel") or E.EXPERIMENTAL


def flagged():
    return set(S.state.get("flagged") or [])


def reload_state():
    S.state = E.load_state()


def change_state(fn):
    try:
        S.state = E.update_state(fn)
    except OSError as ex:
        print("hr_update: could not write state:", ex)


def tag_redraw():
    S.redraw = True


def toast(text, detail="", buttons=(), seconds=6.0):
    S.toast = {"text": text, "detail": detail, "buttons": list(buttons),
               "until": (time.time() + seconds) if seconds else 0.0}
    tag_redraw()


def set_notice(kind, title, message="", log="", actions=("dismiss",)):
    S.notice = {"kind": kind, "title": title, "message": message, "log": log, "actions": actions}
    S.show_log = False
    tag_redraw()


def is_switch():
    return S.selected != installed_channel()


def has_update():
    p = S.pending
    if not p:
        return False
    if is_switch():
        return True
    return p["head"] != installed_commit()


def busy():
    return S.job is not None or S.restart_at > 0.0 or S.helper is not None


# ---------------------------------------------------------------------------
# Icons (pre-rendered Tabler "refresh" in light and dark, with dot and progress ring frames)

_previews = None


def _icon_dir():
    return os.path.join(os.path.dirname(__file__), "icons")


def _load_icons():
    global _previews
    import bpy.utils.previews
    _previews = bpy.utils.previews.new()
    d = _icon_dir()
    for name in os.listdir(d):
        if name.endswith(".png"):
            _previews.load(name[:-4], os.path.join(d, name), 'IMAGE')


def _tone():
    try:
        c = bpy.context.preferences.themes[0].statusbar.space.header
        lum = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    except (AttributeError, IndexError):
        lum = 0.0
    return "dark" if lum > 0.5 else "light"  # dark icon on a light bar


def icon_id():
    if _previews is None:
        return 0
    tone = _tone()
    if S.job is not None or S.restart_at or S.helper is not None:
        frame = int(round(RING_FRAMES * S.job.progress["percent"] / 100.0)) if S.job else RING_FRAMES
        key = "ring_{:02d}_{:s}".format(max(0, min(RING_FRAMES, frame)), tone)
    elif S.dot:
        key = "dot_" + tone
    else:
        key = "idle_" + tone
    item = _previews.get(key)
    return item.icon_id if item else 0


# ---------------------------------------------------------------------------
# Checking

def start_check(user=False, force=False):
    if S.checking or busy():
        return
    S.checking = True
    S.user_check = S.user_check or user
    channel = S.selected
    commit = installed_commit()
    known = None if force else S.known_head.get(channel)

    def work():
        try:
            res = ("ok", channel, E.check(channel, commit, known))
        except E.Offline:
            res = ("offline", channel, None)
        except Exception as ex:  # noqa: BLE001
            res = ("failed", channel, str(ex))
        S.check_thread_result = res

    threading.Thread(target=work, name="hr_update_check", daemon=True).start()
    tag_redraw()


def finish_check(res):
    S.checking = False
    kind, channel, value = res
    user = S.user_check
    S.user_check = False
    S.next_check = time.time() + POLL[S.selected]
    if channel != S.selected:
        S.next_check = 0.0  # the channel changed while checking
        return
    if kind == "offline":
        if user:
            set_notice("offline", "You're offline", actions=("retry_check", "dismiss"))
        S.offline = True
        return
    if kind == "failed":
        if user:
            set_notice("failed", "Could not check for updates", value, actions=("dismiss",))
        return
    if S.offline:
        S.offline = False
        if S.notice and S.notice["kind"] == "offline":
            S.notice = None
        if user or S.dot:
            toast("Back online")
    S.checked_at = time.time()
    if value is None:  # unchanged
        return
    first = channel not in S.known_head
    S.known_head[channel] = value["head"]
    S.pending = value
    new = has_update() and not is_switch() and value["head"] != S.dismissed_head
    S.dot = new
    if new and not first and channel == E.EXPERIMENTAL:
        if (S.state.get("auto_update") and value["head"] not in flagged()):
            begin_auto()
        else:
            toast("New change on Experimental", value["changes"][0]["message"] if value["changes"] else "",
                  buttons=[("View", "hr_update.open"), ("Not now", "hr_update.not_now")], seconds=10.0)
    elif new and first and channel == E.EXPERIMENTAL and S.state.get("auto_update") \
            and value["head"] not in flagged():
        begin_auto()
    tag_redraw()


def begin_auto():
    if bpy.data.is_dirty:
        toast("A change is waiting", buttons=[("Save and update", "hr_update.save_and_update")], seconds=0)
        return
    S.auto_at = time.time() + 3.0
    toast("Updating in 3 seconds", buttons=[("Stop", "hr_update.stop_auto")], seconds=0)


# ---------------------------------------------------------------------------
# Updating

def start_job(quiet=False):
    if busy():
        return
    S.notice = None
    S.ready = None
    S.auto_at = 0.0
    S.job_quiet = quiet
    S.job = E.Job(S.selected)
    S.job.start()
    if not quiet:
        S.toast = None
    tag_redraw()


def _window_context():
    """A full window context (window, screen, largest area) for operators run from the timer,
    which otherwise has none: saving and quitting without one is not safe."""
    wm = bpy.context.window_manager
    win = bpy.context.window or (wm.windows[0] if wm.windows else None)
    if win is None:
        return None
    screen = win.screen
    areas = sorted(screen.areas, key=lambda a: a.width * a.height, reverse=True) if screen else []
    ctx = {"window": win, "screen": screen}
    if areas:
        ctx["area"] = areas[0]
        regions = [r for r in areas[0].regions if r.type == 'WINDOW']
        if regions:
            ctx["region"] = regions[0]
    return ctx


def _work_path():
    """Where the open file is (an untitled one will be saved in the update home)."""
    path = bpy.data.filepath
    if not path:
        folder = os.path.join(E.home(), "unsaved")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, time.strftime("untitled-%Y%m%d-%H%M%S.blend"))
    return path


def _save_work(path):
    """Saves the open file to `path` (its own path, or a new one for an untitled file)."""
    ctx = _window_context() or {}
    with bpy.context.temp_override(**ctx):
        if path != bpy.data.filepath:
            bpy.ops.wm.save_as_mainfile(filepath=path)
        else:
            bpy.ops.wm.save_mainfile()


def finish_job(result):
    job = S.job
    S.job = None
    kind = result[0]
    current = E.short(installed_commit())
    if kind == "ready":
        if bpy.data.is_dirty and not S.approved_save:
            S.ready = result
            toast("A change is waiting", buttons=[("Save and update", "hr_update.save_and_update")], seconds=0)
            return
        restart(result)
        return
    S.approved_save = False
    if kind == "cancelled":
        toast("Update cancelled")
    elif kind == "offline":
        set_notice("offline", "You're offline", actions=("retry", "dismiss"))
    elif kind == "build_failed":
        _, log, log_path, commit = result
        set_notice("build_failed", "The build failed",
                   "You're still on {:s}. The error was sent back to the AI, which will fix it.".format(current),
                   log=log, actions=("retry", "log", "dismiss"))
        E.report(
            "Build failed: {:s}".format(E.short(commit)),
            "The update button could not build `{:s}` ({:s}) on Magnus's PC. Blender stays on `{:s}`.\n\n"
            "Log: `{:s}`\n\n```\n{:s}\n```\n".format(commit, job.channel if job else "", installed_commit(),
                                                    log_path, log),
        )
    else:
        set_notice("failed", "The update failed", result[1] if len(result) > 1 else "",
                   log=result[1] if len(result) > 1 else "", actions=("retry", "log", "dismiss"))
    tag_redraw()


def restart(result):
    _, commit, message = result
    # The helper starts first, before anything risky (saving, quitting): it waits for Blender to
    # close however that happens, even in a crash, then installs the new build and opens the file.
    # Blender quits only once the helper says it is running (see helper_started).
    save = bpy.data.is_dirty
    try:
        open_file = _work_path() if save else bpy.data.filepath
        S.helper = E.start_swap(os.getpid(), open_file)
    except OSError as ex:
        set_notice("failed", "Could not restart", str(ex), actions=("dismiss",))
        S.approved_save = False
        return
    S.helper_until = time.time() + 20.0
    S.restart_target = (commit, message, open_file, save)
    toast("Restarting", "Opening " + E.short(commit), seconds=0)


def helper_failed():
    """The helper exited or never reported in: stay open, say so, and tell the AI."""
    helper, S.helper = S.helper, None
    E.stop_helper(helper)
    S.approved_save = False
    S.toast = None
    log = E.swap_helper_tail()
    set_notice("failed", "Could not restart",
               "The helper that installs the update did not start. Blender stays open; nothing changed.",
               log=log, actions=("retry", "log", "dismiss"))
    E.report("Swap helper did not start",
             "Blender staged `{:s}` but the swap helper (hr.ps1 swap) never reported in, so Blender "
             "did not quit.\n\nswap-helper.log:\n```\n{:s}\n```\n".format(S.restart_target[0], log or "(empty)"))


def helper_started():
    """The helper is waiting for Blender to close: save the work, then quit."""
    helper, S.helper = S.helper, None
    commit, _message, open_file, save = S.restart_target
    try:
        if save:
            _save_work(open_file)
    except Exception as ex:  # noqa: BLE001
        E.stop_helper(helper)
        S.toast = None
        set_notice("failed", "Could not save your work", str(ex), actions=("dismiss",))
        S.approved_save = False
        return
    S.approved_save = False
    S.ready = None
    S.restart_at = time.time() + 0.3  # let the status bar show "Restarting" first


def do_restart():
    ctx = _window_context()
    if ctx is None:
        return
    with bpy.context.temp_override(**ctx):
        bpy.ops.wm.quit_blender()


_crash_log = None


def _enable_crash_log():
    """Writes a Python stack of every thread to logs\\crash-python.log when Blender crashes, so a
    crash during an update leaves a trace even when Blender's own crash file does not."""
    global _crash_log
    import faulthandler
    try:
        folder = os.path.join(E.home(), "logs")
        os.makedirs(folder, exist_ok=True)
        _crash_log = open(os.path.join(folder, "crash-python.log"), "a", encoding="utf-8")
        _crash_log.write("\n==== {:s} pid {:d}\n".format(time.strftime("%Y-%m-%d %H:%M:%S"), os.getpid()))
        _crash_log.flush()
        faulthandler.enable(file=_crash_log, all_threads=True)
    except (OSError, RuntimeError) as ex:
        print("hr_update: no crash log:", ex)


# ---------------------------------------------------------------------------
# Start-up: health marker and what the helper did last

def on_startup():
    commit = os.environ.get("BLENDER_HR_COMMIT", "")
    folder = os.path.join(E.home(), "health")
    try:
        os.makedirs(folder, exist_ok=True)
        if commit:
            with open(os.path.join(folder, commit), "w", encoding="utf-8") as fh:
                fh.write(str(int(time.time())))
    except OSError as ex:
        print("hr_update: could not write the health marker:", ex)
    S.health_written = True

    reload_state()
    event = S.state.get("event")
    if not event:
        return
    if event.get("kind") == "updated":
        prev = (S.state.get("previous") or {}).get("commit", "")
        entry = {"time": int(time.time()), "channel": installed_channel(), "commit": event.get("commit", ""),
                 "changes": E.changes_between(prev, event.get("commit", ""))}

        def apply(s):
            s["event"] = None
            s["history"] = ([entry] + list(s.get("history") or []))[:E.HISTORY_MAX]
        change_state(apply)
        toast("Updated to " + E.short(event.get("commit", "")), event.get("message", ""))
    elif event.get("kind") == "crashed":
        bad, back = event.get("commit", ""), event.get("back_to", "")
        change_state(lambda s: s.__setitem__("event", None))
        set_notice("crashed", "The new version crashed on launch",
                   "The app went back to {:s} automatically. Change {:s} is flagged and the AI has been told."
                   .format(E.short(back), E.short(bad)))
        log = ""
        for path in (os.path.join(E.home(), "logs", "launch-{:s}.log".format(E.short(bad))),
                     os.path.join(os.environ.get("TEMP", ""), "blender.crash.txt")):
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as fh:
                    log += "\n---- {:s}\n{:s}".format(path, fh.read()[-20000:])
            except OSError:
                pass
        E.report("Crashed on launch: {:s}".format(E.short(bad)),
                 "Build `{:s}` crashed on launch (no health marker in time) on Magnus's PC. "
                 "Rolled back to `{:s}` and flagged.\n\n```\n{:s}\n```\n".format(bad, back, log or "(no log)"))
    elif event.get("kind") == "swap_failed":
        # The helper could not install the staged build and started this one again.
        text = event.get("message", "")
        change_state(lambda s: s.__setitem__("event", None))
        set_notice("failed", "The update could not be installed",
                   "You're still on {:s}. The AI has been told.".format(E.short(installed_commit())),
                   log=text, actions=("retry", "log", "dismiss"))
        log = ""
        try:
            with open(os.path.join(E.home(), "logs", "hr.log"), "r", encoding="utf-8-sig", errors="replace") as fh:
                log = "".join(fh.readlines()[-60:])
        except OSError:
            pass
        E.report("Update could not be installed",
                 "The swap helper failed on Magnus's PC and started `{:s}` again.\n\nError: {:s}\n\n"
                 "hr.log:\n```\n{:s}\n```\n".format(installed_commit(), text, log or "(no log)"))


# ---------------------------------------------------------------------------
# Timer

def tick():
    # A timer that raises is dropped by Blender for good, so the button would stop checking for
    # updates until the next start. Keep it alive and show the error in Brew Features.
    try:
        return _tick()
    except Exception:
        import hr_features
        hr_features.report_error("hr_update")
        return TICK


def _tick():
    if not S.health_written:
        on_startup()
        S.next_check = 0.0
    now = time.time()

    res = S.check_thread_result
    if res is not None:
        S.check_thread_result = None
        finish_check(res)

    if S.job is not None:
        if S.job.result is not None:
            finish_job(S.job.result)
        tag_redraw()  # ring and progress text

    if S.helper is not None:
        if E.swap_ready(os.getpid()):
            helper_started()
        elif S.helper.poll() is not None or now >= S.helper_until:
            helper_failed()

    if S.restart_at and now >= S.restart_at:
        S.restart_at = 0.0
        do_restart()
        return TICK

    if S.auto_at and now >= S.auto_at:
        S.auto_at = 0.0
        S.toast = None
        if bpy.data.is_dirty:
            toast("A change is waiting", buttons=[("Save and update", "hr_update.save_and_update")], seconds=0)
        else:
            start_job(quiet=True)

    if not S.checking and not busy() and now >= S.next_check:
        start_check()

    if S.toast and S.toast["until"] and now >= S.toast["until"]:
        S.toast = None
        tag_redraw()

    if S.redraw:
        S.redraw = False
        for win in bpy.context.window_manager.windows:
            for area in win.screen.areas:
                if area.type in {'STATUSBAR', 'TOPBAR'}:
                    area.tag_redraw()
        refresh_popover()
    return TICK


def refresh_popover():
    """Rebuild the open Updates popover, so the progress bar moves without hovering it.
    Blender only rebuilds a popover by itself when the mouse moves over it. The region may
    already be closed (freed), so it goes to C++ (fork: hr_update in rna_screen.cc), which only
    compares it with the open pop-ups. It is forgotten after one refresh and remembered again
    when the popover draws, so a closed popover is never tagged twice. Only a screen that is
    still open is asked (passing the region also reads its screen)."""
    region, S.popover_region = S.popover_region, None
    if region is None:
        return
    for win in bpy.context.window_manager.windows:
        screen = win.screen
        if screen.as_pointer() != S.popover_screen:
            continue
        tag = getattr(screen, "hr_tag_refresh_popup", None)  # missing in builds before it
        if tag is not None:
            tag(region)
        return


# ---------------------------------------------------------------------------
# Properties shown in the popover (no storage: they read and write the module state)

def _get_channel(_self):
    return 0 if S.selected == E.STABLE else 1


def _set_channel(_self, value):
    channel = E.STABLE if value == 0 else E.EXPERIMENTAL
    if channel == S.selected or busy():
        return
    S.selected = channel
    S.pending = None
    S.notice = None if (S.notice and S.notice["kind"] == "offline") else S.notice
    change_state(lambda s: s.__setitem__("selected", channel))
    S.next_check = 0.0
    start_check(force=True)


def _get_auto(_self):
    return bool(S.state.get("auto_update"))


def _set_auto(_self, value):
    change_state(lambda s: s.__setitem__("auto_update", bool(value)))
    if value and S.dot and S.pending and S.pending["head"] not in flagged() and not busy():
        begin_auto()


def _get_log(_self):
    return S.show_log


def _set_log(_self, value):
    S.show_log = bool(value)


class HR_UpdateProps(bpy.types.PropertyGroup):
    channel: EnumProperty(
        name="Channel",
        items=((E.STABLE, "Stable", "Follows main"), (E.EXPERIMENTAL, "Experimental", "Follows experimental")),
        get=_get_channel, set=_set_channel,
    )
    auto_update: BoolProperty(name="Update automatically", get=_get_auto, set=_set_auto)
    show_log: BoolProperty(name="Show log", get=_get_log, set=_set_log)


# ---------------------------------------------------------------------------
# Operators

class HR_UPDATE_OT_open(Operator):
    bl_idname = "hr_update.open"
    bl_label = "Updates"
    bl_options = {'INTERNAL'}

    @classmethod
    def description(cls, _context, _props):
        if busy():
            return "Updating"
        return "Update available" if S.dot else "Updates"

    def execute(self, _context):
        S.toast = None if (S.toast and S.toast["text"] == "New change on Experimental") else S.toast
        bpy.ops.wm.call_panel(name="TOPBAR_PT_hr_updates", keep_open=True)
        return {'FINISHED'}


class HR_UPDATE_OT_update(Operator):
    bl_idname = "hr_update.update"
    bl_label = "Update and restart"
    bl_description = "Build the new version on this PC and restart Blender"
    bl_options = {'INTERNAL'}

    def invoke(self, context, _event):
        if busy():
            return {'CANCELLED'}
        if bpy.data.is_dirty:
            return context.window_manager.invoke_props_dialog(
                self, title="You have unsaved work", confirm_text="Save and update", width=260)
        return self.execute(context)

    def draw(self, _context):
        pass

    def execute(self, _context):
        S.approved_save = bpy.data.is_dirty
        if S.ready:
            restart(S.ready)
        else:
            start_job()
        return {'FINISHED'}


class HR_UPDATE_OT_save_and_update(Operator):
    bl_idname = "hr_update.save_and_update"
    bl_label = "Save and update"
    bl_description = "Save your work, then update and restart"
    bl_options = {'INTERNAL'}

    def execute(self, _context):
        S.toast = None
        S.approved_save = True
        if S.ready:
            restart(S.ready)
        else:
            start_job()
        return {'FINISHED'}


class HR_UPDATE_OT_cancel(Operator):
    bl_idname = "hr_update.cancel"
    bl_label = "Cancel"
    bl_description = "Stop the update; nothing changes"
    bl_options = {'INTERNAL'}

    def execute(self, _context):
        if S.job is not None:
            S.job.stop()
        return {'FINISHED'}


class HR_UPDATE_OT_check(Operator):
    bl_idname = "hr_update.check"
    bl_label = "Check for updates"
    bl_options = {'INTERNAL'}

    def execute(self, _context):
        start_check(user=True, force=True)
        return {'FINISHED'}


class HR_UPDATE_OT_not_now(Operator):
    bl_idname = "hr_update.not_now"
    bl_label = "Not now"
    bl_options = {'INTERNAL'}

    def execute(self, _context):
        if S.pending:
            S.dismissed_head = S.pending["head"]
        S.dot = False
        S.toast = None
        tag_redraw()
        return {'FINISHED'}


class HR_UPDATE_OT_stop_auto(Operator):
    bl_idname = "hr_update.stop_auto"
    bl_label = "Stop"
    bl_options = {'INTERNAL'}

    def execute(self, _context):
        S.auto_at = 0.0
        S.toast = None
        tag_redraw()
        return {'FINISHED'}


class HR_UPDATE_OT_notice(Operator):
    bl_idname = "hr_update.notice"
    bl_label = "Notice"
    bl_options = {'INTERNAL'}

    action: StringProperty()

    def execute(self, _context):
        if self.action == "dismiss":
            S.notice = None
        elif self.action == "retry":
            S.notice = None
            start_job()
        elif self.action == "retry_check":
            S.notice = None
            start_check(user=True, force=True)
        tag_redraw()
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Popover

def _meta(layout, text):
    row = layout.row()
    row.enabled = False
    row.label(text=text)


def _change_list(layout, changes, more=0, older=False):
    bad = flagged()
    now = time.time()
    for c in changes[:3]:
        col = layout.column(align=True)
        col.label(text=c["message"])
        bits = [E.short(c["commit"]), E.ago(c["time"], now)]
        if older:
            bits.append("older than current")
        if c["commit"] in bad:
            bits.append("crashed last time")
        _meta(col, " · ".join(bits))
    if more > 0:
        _meta(layout, "and {:d} older".format(more))


class TOPBAR_PT_hr_updates(Panel):
    bl_space_type = 'TOPBAR'
    bl_region_type = 'HEADER'
    bl_label = "Updates"
    bl_ui_units_x = 16

    def draw(self, context):
        layout = self.layout
        props = context.window_manager.hr_update
        now = time.time()
        S.popover_region = context.region_popup  # for refresh_popover()
        S.popover_screen = context.screen.as_pointer()

        row = layout.row()
        row.label(text="Updates")
        sub = row.row()
        sub.alignment = 'RIGHT'
        sub.enabled = False
        if S.checking:
            sub.label(text="Checking")
        elif S.checked_at:
            sub.label(text="Checked " + E.ago(S.checked_at, now))

        row = layout.row()
        row.enabled = not busy()
        row.prop(props, "channel", expand=True)
        layout.separator()

        n = S.notice
        if n:
            box = layout.box()
            box.alert = n["kind"] != "offline"
            col = box.column(align=True)
            col.label(text=n["title"])
            if n["message"]:
                for line in _wrap(n["message"], 46):
                    col.label(text=line)
            if S.show_log and n.get("log"):
                logbox = box.column(align=True)
                logbox.scale_y = 0.8
                for line in n["log"].splitlines()[-14:]:
                    logbox.label(text=line[:90])
            actions = box.row(align=True)
            for a in n["actions"]:
                if a in {"retry", "retry_check"}:
                    actions.operator("hr_update.notice", text="Try again").action = a
                elif a == "log" and n.get("log"):
                    actions.prop(props, "show_log", text="Hide log" if S.show_log else "Show log", toggle=True)
                elif a == "dismiss":
                    actions.operator("hr_update.notice", text="Dismiss").action = "dismiss"
            layout.separator()

        if busy():
            self.draw_updating(layout)
        elif S.ready:
            col = layout.column()
            col.label(text="Updating to " + E.short(S.ready[1]))
            _meta(col, S.ready[2])
            col.operator("hr_update.save_and_update", text="Save and update", depress=True)
        elif has_update():
            p = S.pending
            col = layout.column()
            if is_switch():
                changes = p["changes"] or ([p["head_change"]] if p["head_change"] else [])
                _change_list(col, changes, max(0, p["count"] - 3), older=p["older"])
                col.separator()
                col.operator("hr_update.update", text="Switch and restart", depress=True)
            else:
                count = p["count"] or 1
                col.label(text="1 new change" if count == 1 else "{:d} new changes".format(count))
                changes = p["changes"] or ([p["head_change"]] if p["head_change"] else [])
                _change_list(col, changes, max(0, p["count"] - 3), older=p["older"])
                col.separator()
                col.operator("hr_update.update", text="Update and restart", depress=True)
            col.operator("hr_update.not_now", text="Not now", emboss=False)
        else:
            col = layout.column()
            col.label(text="You're up to date", icon='CHECKMARK')
            head = S.pending["head_change"] if S.pending else None
            if head:
                col.label(text=head["message"])
                _meta(col, "{:s} · {:s}".format(E.short(head["commit"]), E.ago(head["time"], now)))
            elif installed_commit():
                _meta(col, E.short(installed_commit()))
            col.separator()
            col.operator("hr_update.check", text="Checking" if S.checking else "Check for updates")

        if S.selected == E.EXPERIMENTAL:
            layout.separator()
            layout.prop(props, "auto_update")

        self.draw_history(layout, now)

    def draw_updating(self, layout):
        col = layout.column()
        job = S.job
        if job is not None:
            commit, message, pr = job.commit, job.message, job.progress
            step, index, pct, detail = pr["step"], pr["index"], pr["percent"], pr["detail"]
        else:
            commit, message = S.restart_target[:2]
            step, index, pct, detail = E.RESTART, E.STEPS, 100.0, "Opening " + E.short(commit)
        col.label(text="Updating to " + E.short(commit) if commit else "Updating")
        if message:
            _meta(col, message)
        col.separator()
        col.progress(factor=pct / 100.0, type='BAR', text="{:s} · {:d}%".format(step, int(pct)))
        if detail:
            _meta(col, detail)
        _meta(col, "Step {:d} of {:d}".format(index, E.STEPS))
        col.separator()
        row = col.row()
        row.enabled = job is not None
        row.operator("hr_update.cancel", text="Cancel")

    def draw_history(self, layout, now):
        history = S.state.get("history") or []
        if not history:
            return
        layout.separator()
        header, body = layout.panel("hr_update_history", default_closed=True)
        header.label(text="Update history")
        if body is None:
            return
        for entry in history[:20]:
            col = body.column(align=True)
            _meta(col, "{:s} · {:s} · {:s}".format(
                E.ago(entry.get("time", now), now), E.LABEL.get(entry.get("channel"), ""),
                E.short(entry.get("commit", ""))))
            for c in (entry.get("changes") or [])[:8]:
                col.label(text=c.get("message", ""))
            body.separator()


def _wrap(text, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return lines


# ---------------------------------------------------------------------------
# Top bar: the round button, with a short note or the progress left of it

def draw_statusbar(self, context):
    # Appended to the status bar, so it comes after the version text and pushes it left.
    if context.screen.show_statusbar:
        draw_button(self.layout)


def draw_topbar(self, context):
    # Fallback for a window whose status bar is hidden.
    if context.region.alignment == 'RIGHT' and not context.screen.show_statusbar:
        draw_button(self.layout)


def draw_button(layout):
    t = S.toast
    if S.job is not None:
        pr = S.job.progress
        row = layout.row(align=True)
        row.label(text="{:s} · {:d}%".format(pr["step"], int(pr["percent"])))
    elif t:
        row = layout.row(align=True)
        row.label(text=t["text"] + ("  " + t["detail"] if t["detail"] else ""))
        for text, op in t["buttons"]:
            row.operator(op, text=text)
    layout.operator("hr_update.open", text="", icon_value=icon_id(), emboss=False)


# ---------------------------------------------------------------------------

classes = (
    HR_UpdateProps,
    HR_UPDATE_OT_open,
    HR_UPDATE_OT_update,
    HR_UPDATE_OT_save_and_update,
    HR_UPDATE_OT_cancel,
    HR_UPDATE_OT_check,
    HR_UPDATE_OT_not_now,
    HR_UPDATE_OT_stop_auto,
    HR_UPDATE_OT_notice,
    TOPBAR_PT_hr_updates,
)


def register():
    if not ACTIVE:
        return
    _enable_crash_log()
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.hr_update = bpy.props.PointerProperty(type=HR_UpdateProps)
    _load_icons()
    reload_state()
    S.selected = S.state.get("selected") or installed_channel()
    bpy.types.STATUSBAR_HT_header.append(draw_statusbar)
    bpy.types.TOPBAR_HT_upper_bar.append(draw_topbar)
    bpy.app.timers.register(tick, first_interval=1.0, persistent=True)


def unregister():
    if not ACTIVE:
        return
    global _previews
    if bpy.app.timers.is_registered(tick):
        bpy.app.timers.unregister(tick)
    bpy.types.STATUSBAR_HT_header.remove(draw_statusbar)
    bpy.types.TOPBAR_HT_upper_bar.remove(draw_topbar)
    del bpy.types.WindowManager.hr_update
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    if _previews is not None:
        bpy.utils.previews.remove(_previews)
        _previews = None
