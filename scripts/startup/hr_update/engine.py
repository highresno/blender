# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_update. The update engine (no UI): the state file shared with the helper (hr.ps1), git checks,
# and the update job that fetches, builds, smoke-tests and stages a new build. See FORK.md.
# Nothing here touches bpy: it runs on worker threads.

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

REPO = "highresno/blender"

STABLE = "stable"
EXPERIMENTAL = "experimental"
LABEL = {STABLE: "Stable", EXPERIMENTAL: "Experimental"}

FETCH = "Fetching changes"
BUILD = "Building what changed"
TEST = "Running quick tests"
RESTART = "Restarting"
STEPS = 4

HISTORY_MAX = 50
CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def home():
    return os.environ.get("BLENDER_HR_HOME", "")


def branch(channel):
    # Test hook: point a channel at another branch (end-to-end tests on a scratch branch).
    var, default = (("BLENDER_HR_STABLE_BRANCH", "main") if channel == STABLE
                    else ("BLENDER_HR_EXPERIMENTAL_BRANCH", "experimental"))
    return (os.environ.get(var) or "").strip() or default


def short(commit):
    return (commit or "")[:7]


def ago(t, now=None):
    s = max(0, int((now or time.time()) - t))
    if s < 10:
        return "just now"
    if s < 60:
        return "{:d} s ago".format(s)
    if s < 3600:
        return "{:d} min ago".format(s // 60)
    if s < 86400:
        return "{:d} h ago".format(s // 3600)
    return "{:d} d ago".format(s // 86400)


# ---------------------------------------------------------------------------
# State file (`state.json` in the update home, also written by hr.ps1)

_state_lock = threading.Lock()


def _state_path():
    return os.path.join(home(), "state.json")


def load_state():
    try:
        with open(_state_path(), "r", encoding="utf-8-sig") as fh:
            state = json.load(fh)
    except (OSError, ValueError):
        state = {}
    state.setdefault("installed", {"channel": EXPERIMENTAL, "commit": ""})
    state.setdefault("previous", None)
    state.setdefault("selected", state["installed"].get("channel") or EXPERIMENTAL)
    state.setdefault("auto_update", False)
    state.setdefault("flagged", [])
    state.setdefault("event", None)
    state.setdefault("history", [])
    if state["flagged"] is None:
        state["flagged"] = []
    if state["history"] is None:
        state["history"] = []
    return state


def save_state(state):
    path = _state_path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=2)
    os.replace(tmp, path)


def update_state(fn):
    """Read, change and write the state file in one go (the helper may have written it)."""
    with _state_lock:
        state = load_state()
        fn(state)
        save_state(state)
        return state


# ---------------------------------------------------------------------------
# Running tools without console windows

def _cwd(cwd):
    # Never Blender's own folder (app\current): a tool still running there would keep the next
    # update from moving that folder aside.
    return cwd or home() or None


def _popen(args, cwd=None, env=None, **kw):
    return subprocess.Popen(
        args, cwd=_cwd(cwd), env=env, stdin=subprocess.DEVNULL,
        creationflags=CREATE_NO_WINDOW, **kw,
    )


def run(args, cwd=None, timeout=300, env=None):
    """Runs a command; returns stdout (stripped) or raises RuntimeError with stderr."""
    try:
        out = subprocess.run(
            args, cwd=_cwd(cwd), env=env, stdin=subprocess.DEVNULL, capture_output=True,
            timeout=timeout, creationflags=CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired) as ex:
        raise RuntimeError(str(ex))
    if out.returncode != 0:
        raise RuntimeError((out.stderr or out.stdout).decode("utf-8", "replace").strip()
                           or "{:s} failed".format(args[0]))
    return out.stdout.decode("utf-8", "replace").strip()


def src_dir():
    return os.path.join(home(), "src")


def git(*args, timeout=300):
    return run(["git", "-C", src_dir()] + list(args), timeout=timeout)


def looks_offline(error):
    e = error.lower()
    return any(w in e for w in (
        "could not resolve host", "unable to access", "failed to connect", "timed out",
        "network", "connection", "could not read from remote",
    ))


class Offline(Exception):
    pass


# ---------------------------------------------------------------------------
# Commit messages as Magnus reads them

_TAG_RE = re.compile(r"\s*\[[^\]]*\]\s*$")


def readable(subject):
    """Without CI tags (`[skip ci]`) and code-area prefixes (`hr_update: `), first letter capital."""
    s = subject.strip()
    while True:
        t = _TAG_RE.sub("", s)
        if t == s:
            break
        s = t
    if ": " in s:
        prefix, rest = s.split(": ", 1)
        code_like = (
            (" " not in prefix and prefix[:1].islower() and any(c in prefix for c in "_/.-:"))
            or (prefix and all(c.islower() or c.isdigit() for c in prefix))
        )
        if code_like and rest.strip():
            s = rest.strip()
    return s[:1].upper() + s[1:]


_FMT = "--format=%H%x1f%s%x1f%ct"


def parse_log(text):
    changes = []
    for line in text.splitlines():
        parts = line.split("\x1f")
        if len(parts) < 3 or not parts[0].strip():
            continue
        try:
            t = int(parts[2].strip())
        except ValueError:
            continue
        changes.append({"commit": parts[0].strip(), "message": readable(parts[1]), "time": t})
    return changes


def remote_head(channel):
    b = branch(channel)
    try:
        out = git("ls-remote", "origin", "refs/heads/" + b, timeout=30)
    except RuntimeError as ex:
        if looks_offline(str(ex)):
            raise Offline()
        raise
    if not out:
        raise RuntimeError("the branch {:s} was not found".format(b))
    return out.split()[0]


def check(channel, installed, known_head=None):
    """Asks the remote for the channel's head; when it differs from what is known, fetches it and
    works out what is new compared with `installed`. Returns a dict, or None when unchanged.
    Raises Offline or RuntimeError."""
    head = remote_head(channel)
    if head == known_head:
        return None
    b = branch(channel)
    try:
        git("fetch", "--quiet", "origin", "+refs/heads/{0}:refs/remotes/origin/{0}".format(b), timeout=600)
    except RuntimeError as ex:
        if looks_offline(str(ex)):
            raise Offline()
        raise
    rng = "{:s}..{:s}".format(installed, head) if installed else head
    try:
        count = int(git("rev-list", "--count", "--no-merges", rng) or "0")
        changes = parse_log(git("log", "--no-merges", "-n", "3", _FMT, rng))
    except (RuntimeError, ValueError):
        count, changes = 0, []
    try:
        head_change = (parse_log(git("log", "--no-merges", "-n", "1", _FMT, head)) or [None])[0]
    except RuntimeError:
        head_change = None
    older = count == 0 and head != installed
    return {
        "channel": channel, "head": head, "changes": changes, "count": count,
        "older": older, "head_change": head_change,
    }


def changes_between(frm, to):
    """The commits between `frm` and `to`, newest first (just `to` when `frm` is unknown)."""
    changes = []
    if frm:
        try:
            changes = parse_log(git("log", "--no-merges", "-n", str(HISTORY_MAX), _FMT,
                                    "{:s}..{:s}".format(frm, to)))
        except RuntimeError:
            changes = []
    if not changes:
        try:
            changes = parse_log(git("log", "--no-merges", "-n", "1", _FMT, to))
        except RuntimeError:
            changes = []
    return [{"commit": c["commit"], "message": c["message"]} for c in changes]


# ---------------------------------------------------------------------------
# The update job: fetch, build what changed, quick test, stage

class BuildFailed(Exception):
    def __init__(self, log, log_path):
        super().__init__(log)
        self.log = log
        self.log_path = log_path


class Cancelled(Exception):
    pass


def _kill_tree(proc):
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], cwd=_cwd(None),
                       capture_output=True, creationflags=CREATE_NO_WINDOW)
    else:
        proc.kill()


def vs_args():
    """make.bat arguments for the installed Visual Studio (full or Build Tools, 2022 or 2026)."""
    vswhere = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                           "Microsoft Visual Studio", "Installer", "vswhere.exe")
    if not os.path.exists(vswhere):
        return []
    try:
        out = run([vswhere, "-latest", "-products", "*", "-requires",
                   "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-format", "json"], timeout=60)
        info = (json.loads(out) or [None])[0]
    except (RuntimeError, ValueError):
        return []
    if not info:
        return []
    major = str(info.get("installationVersion", "")).split(".")[0]
    year = {"16": "2019", "17": "2022", "18": "2026"}.get(major)
    if not year:
        return []
    build_tools = info.get("productId", "").endswith("BuildTools")
    return [year + ("b" if build_tools else "")]


def find_built_bin(build):
    for p in (os.path.join(build, "bin"), os.path.join(build, "bin", "Release")):
        if os.path.exists(os.path.join(p, "blender.exe")):
            return p
    return None


def prune_stale_scripts(src, built, log=None):
    """Delete our Python files in the build that are gone from the source.

    The build's install step copies scripts/ into bin/<version>/scripts but never deletes, so a
    removed feature (scripts/startup/hr_<name>/) or a deleted module would keep loading. Only
    files in scripts/startup/hr_* are touched; __pycache__ goes with its folder."""
    src_startup = os.path.join(src, "scripts", "startup")
    for name in os.listdir(built):
        startup = os.path.join(built, name, "scripts", "startup")
        if not re.fullmatch(r"\d+\.\d+", name) or not os.path.isdir(startup):
            continue
        for pkg in os.listdir(startup):
            path = os.path.join(startup, pkg)
            if not pkg.startswith("hr_") or not os.path.isdir(path):
                continue
            if not os.path.isdir(os.path.join(src_startup, pkg)):
                shutil.rmtree(path, ignore_errors=True)
                if log:
                    log("removed stale " + path)
                continue
            for dirpath, dirs, files in os.walk(path):
                rel = os.path.relpath(dirpath, startup)
                if "__pycache__" in rel.split(os.sep):
                    continue
                for f in files:
                    if not os.path.exists(os.path.join(src_startup, rel, f)):
                        try:
                            os.remove(os.path.join(dirpath, f))
                            if log:
                                log("removed stale " + os.path.join(dirpath, f))
                        except OSError:
                            pass


_NINJA_RE = re.compile(r"^\[(\d+)/(\d+)\]")


class Job:
    """One update, on a worker thread. `progress` is read by the UI thread."""

    def __init__(self, channel):
        self.channel = channel
        self.cancel = threading.Event()
        self.progress = {"step": FETCH, "index": 1, "percent": 0.0, "detail": ""}
        self.result = None  # ("ready", commit, message) | ("cancelled",) | ("offline",)
        #                     | ("build_failed", log, log_path, commit) | ("failed", text)
        self.commit = ""
        self.message = ""
        self.proc = None
        self.thread = threading.Thread(target=self._run, name="hr_update_job", daemon=True)

    def start(self):
        self.thread.start()

    def stop(self):
        self.cancel.set()
        if self.proc is not None:
            _kill_tree(self.proc)

    def _send(self, step, index, percent, detail=""):
        self.progress = {"step": step, "index": index, "percent": percent, "detail": detail}

    def _check_cancel(self):
        if self.cancel.is_set():
            raise Cancelled()

    def _run(self):
        try:
            self.result = self._job()
        except Cancelled:
            self.result = ("cancelled",)
        except Offline:
            self.result = ("offline",)
        except BuildFailed as ex:
            self.result = ("build_failed", ex.log, ex.log_path, self.commit)
        except Exception as ex:  # noqa: BLE001 (report anything, never kill Blender)
            self.result = ("failed", str(ex))

    def _stream(self, args, cwd, log_fh, on_line=None, env=None):
        self.proc = _popen(args, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        tail = []
        for raw in self.proc.stdout:
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            log_fh.write(line + "\n")
            tail.append(line)
            if len(tail) > 400:
                del tail[0]
            if on_line:
                on_line(line)
            if self.cancel.is_set():
                _kill_tree(self.proc)
                break
        code = self.proc.wait()
        self.proc = None
        self._check_cancel()
        return code, tail

    def _job(self):
        h = home()
        src = src_dir()
        b = branch(self.channel)

        # 1. Fetching changes
        self._send(FETCH, 1, 2.0)
        old = ""
        try:
            old = git("rev-parse", "HEAD")
        except RuntimeError:
            pass
        try:
            git("fetch", "--quiet", "origin", "+refs/heads/{0}:refs/remotes/origin/{0}".format(b), timeout=900)
        except RuntimeError as ex:
            if looks_offline(str(ex)):
                raise Offline()
            raise
        self.commit = git("rev-parse", "origin/" + b)
        msg = git("log", "--no-merges", "-n", "1", "--format=%s", self.commit)
        self.message = readable(msg)
        git("checkout", "--quiet", "--force", self.commit)
        self._check_cancel()

        logs = os.path.join(h, "logs")
        os.makedirs(logs, exist_ok=True)
        log_path = os.path.join(logs, "build-{:s}.log".format(short(self.commit)))
        build = os.path.join(h, "build")
        make = os.path.join(src, "make.bat")

        with open(log_path, "w", encoding="utf-8") as log_fh:
            log_fh.write("Update to {:s} ({:s}) on {:s}\n".format(self.commit, b, time.ctime()))

            # New Blender files tracked in LFS (from projects.blender.org, see .lfsconfig).
            self._send(FETCH, 1, 4.0, "Getting new files")
            code, tail = self._stream(["git", "-C", src, "lfs", "pull"], src, log_fh)
            if code != 0:
                raise BuildFailed("\n".join(tail[-80:]), log_path)

            # Precompiled libraries: only when their pointers changed (after an upstream sync).
            lib_changed = not os.path.isdir(os.path.join(src, "lib", "windows_x64", "python"))
            if old and not lib_changed:
                try:
                    lib_changed = bool(git("diff", "--name-only", old, self.commit, "--", "lib", ".gitmodules"))
                except RuntimeError:
                    lib_changed = True
            if lib_changed:
                self._send(FETCH, 1, 6.0, "Updating libraries")
                code, tail = self._stream(["cmd", "/c", make, "update"] + vs_args(), src, log_fh)
                if code != 0:
                    raise BuildFailed("\n".join(tail[-120:]), log_path)

            # 2. Building what changed
            self._send(BUILD, 2, 8.0, "Checking what changed")
            state = {"seen": False}

            def on_line(line):
                m = _NINJA_RE.match(line)
                if not m:
                    return
                n, total = int(m.group(1)), int(m.group(2))
                state["seen"] = True
                pct = 8.0 + 74.0 * (n / max(total, 1))
                self._send(BUILD, 2, pct, "{:d} of {:d} changed {:s}".format(
                    n, total, "part" if total == 1 else "parts"))

            args = ["cmd", "/c", make, "ninja", "sccache"] + vs_args() + ["builddir", build]
            code, tail = self._stream(args, src, log_fh, on_line)
            if code != 0 or any(l.strip() == "Error during build" for l in tail):
                errors = [l for l in tail if re.search(r"\berror\b|FAILED:", l, re.I)]
                text = "\n".join(errors[-60:]) + "\n\n----\n" + "\n".join(tail[-150:])
                raise BuildFailed(text, log_path)

            built = find_built_bin(build)
            if not built:
                raise BuildFailed("The build finished but blender.exe was not found in " + build, log_path)

            prune_stale_scripts(src, built, lambda t: log_fh.write(t + "\n"))

            # 3. Running quick tests: start the new build once in the background, with its own
            # empty settings, so it never touches Magnus's data.
            self._send(TEST, 3, 84.0, "Starting the new build")
            test_home = os.path.join(h, "test-run")
            shutil.rmtree(test_home, ignore_errors=True)
            os.makedirs(test_home, exist_ok=True)
            env = {k: v for k, v in os.environ.items() if not k.startswith("BLENDER_")}
            env["BLENDER_USER_RESOURCES"] = test_home
            code, tail = self._stream(
                [os.path.join(built, "blender.exe"), "--background", "--factory-startup",
                 "--python-expr", "import bpy, sys; sys.exit(0 if bpy.app.version else 1)"],
                built, log_fh, env=env,
            )
            if code != 0:
                raise BuildFailed("The new build did not start (exit code {:d}).\n\n{:s}".format(
                    code, "\n".join(tail[-80:])), log_path)

            # Stage: mirror the build into app\staged (reuse the old previous build, so only
            # changed files are copied).
            self._send(TEST, 3, 90.0, "Copying the new build")
            apps = os.path.join(h, "app")
            staged = os.path.join(apps, "staged")
            previous = os.path.join(apps, "previous")
            if not os.path.isdir(staged) and os.path.isdir(previous):
                try:
                    os.replace(previous, staged)
                    update_state(lambda s: s.__setitem__("previous", None))
                except OSError:
                    pass
            code, tail = self._stream(
                ["robocopy", built, staged, "/MIR", "/NFL", "/NDL", "/NJH", "/NJS", "/NP", "/R:2", "/W:1"],
                h, log_fh,
            )
            if code >= 8:
                raise RuntimeError("Could not copy the new build: " + "\n".join(tail[-10:]))
            # Refresh the helper from the new checkout (it runs while Blender is closed).
            try:
                shutil.copyfile(os.path.join(src, "scripts", "fork", "hr.ps1"), os.path.join(h, "hr.ps1"))
            except OSError:
                pass
            with open(os.path.join(staged, "stage.json"), "w", encoding="utf-8") as fh:
                json.dump({"channel": self.channel, "commit": self.commit, "message": self.message}, fh)
            self._send(TEST, 3, 98.0)
        return ("ready", self.commit, self.message)


# ---------------------------------------------------------------------------
# Reporting to the AI (GitHub issues through `gh`)

def report(title, body):
    """Files a GitHub issue in REPO (the AI reads them); best effort, on its own thread."""
    def work():
        text = body if len(body) <= 60000 else body[-60000:]
        try:
            titles = run(["gh", "issue", "list", "--repo", REPO, "--state", "open", "--limit", "100",
                          "--json", "title", "--jq", ".[].title"], timeout=60)
            if any(t.strip() == title for t in titles.splitlines()):
                return
        except RuntimeError:
            pass
        folder = os.path.join(home(), "logs", "reports")
        path = os.path.join(folder, "{:s}-{:s}.md".format(
            time.strftime("%Y%m%d-%H%M%S"), re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-")[:60]))
        try:
            os.makedirs(folder, exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("# " + title + "\n\n" + text)
            run(["gh", "issue", "create", "--repo", REPO, "--title", title, "--body-file", path], timeout=120)
        except (OSError, RuntimeError) as ex:
            # The report stays in logs\reports, so it is not lost when gh is missing or logged out.
            print("hr_update: could not report to GitHub:", ex)
            return
        try:
            os.remove(path)
        except OSError:
            pass
    threading.Thread(target=work, name="hr_update_report", daemon=True).start()


def swap_ready_path():
    return os.path.join(home(), "swap.ready")


def swap_helper_log():
    return os.path.join(home(), "logs", "swap-helper.log")


def swap_ready(blender_pid):
    """True once the helper has started and is waiting for this Blender to close."""
    try:
        with open(swap_ready_path(), "r", encoding="utf-8-sig") as fh:
            return fh.read().strip() == str(blender_pid)
    except OSError:
        return False


def start_swap(blender_pid, open_file=""):
    """Starts the helper that swaps app\\staged in once Blender has closed. It writes swap.ready
    (with Blender's pid) when it is running; until then Blender must not quit."""
    h = home()
    try:
        os.remove(swap_ready_path())
    except OSError:
        pass
    args = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-File", os.path.join(h, "hr.ps1"), "swap", "-WaitPid", str(blender_pid)]
    if open_file:
        args += ["-Open", open_file]
    os.makedirs(os.path.dirname(swap_helper_log()), exist_ok=True)
    log = open(swap_helper_log(), "a", encoding="utf-8")
    log.write("\n==== {:s} {:s}\n".format(time.strftime("%Y-%m-%d %H:%M:%S"), " ".join(args)))
    log.flush()
    # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP | CREATE_BREAKAWAY_FROM_JOB: outlives Blender.
    # Not DETACHED_PROCESS: PowerShell without any console can die before running a line, which
    # left Blender closed with nothing to start it again.
    flags = 0x08000000 | 0x00000200 | 0x01000000
    try:
        for f in (flags, flags & ~0x01000000):  # a job object may refuse the breakaway
            try:
                return subprocess.Popen(args, cwd=h, stdin=subprocess.DEVNULL, stdout=log,
                                        stderr=subprocess.STDOUT, creationflags=f)
            except OSError:
                if f != flags:
                    raise
    finally:
        log.close()


def swap_helper_tail(lines=30):
    try:
        with open(swap_helper_log(), "r", encoding="utf-8", errors="replace") as fh:
            return "".join(fh.readlines()[-lines:])
    except OSError:
        return ""


def stop_helper(proc):
    """Stops a swap helper that is still waiting (the restart was called off)."""
    try:
        _kill_tree(proc)
    except OSError:
        pass
