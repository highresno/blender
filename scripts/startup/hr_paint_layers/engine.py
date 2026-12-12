# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_paint_layers. The paint engine under the Layers editor is Ucupaint (GPL-3), not copied
# into Brew: the first time the feature runs it downloads the pinned release from GitHub into this
# channel's add-ons folder and enables it. See docs/features/hr_paint_layers.md.

import json
import os
import shutil
import sys
import tempfile
import threading
import urllib.request
import zipfile

import bpy

import hr_features

FEATURE_ID = "hr_paint_layers"

# The pinned Ucupaint release. Change on purpose only (and note it in the feature doc).
UCUPAINT_VERSION = "3.0.2"
UCUPAINT_URL = "https://github.com/ucupumar/ucupaint/archive/refs/tags/{}.zip".format(UCUPAINT_VERSION)
MODULE = "ucupaint"  # Folder name in <scripts>/addons/ when Brew installs it.
_MARKER = ".brew_pin.json"  # Written into the folder Brew installed.

# State shown in the editor: 'CHECKING', 'DOWNLOADING', 'READY', 'ERROR'.
_state = {"status": "CHECKING", "error": "", "module": None, "thread": None, "result": None}


def status():
    return _state["status"]


def error_text():
    return _state["error"]


def module_name():
    """The enabled Ucupaint module ('ucupaint', or 'bl_ext.<repo>.ucupaint' if Magnus installed
    the extension himself), or None."""
    return _state["module"] if _state["status"] == 'READY' else None


def common():
    """Ucupaint's helper module (get_active_ypaint_node and friends), or None."""
    name = module_name()
    return sys.modules.get(name + ".common") if name else None


def _addons_dir():
    return bpy.utils.user_resource('SCRIPTS', path="addons", create=True)


def _our_folder():
    return os.path.join(_addons_dir(), MODULE)


def _installed_version():
    try:
        with open(os.path.join(_our_folder(), _MARKER), encoding="utf-8") as f:
            return json.load(f).get("version")
    except (OSError, ValueError, AttributeError):
        return None


def installed_by_brew():
    """True if the 'ucupaint' add-on folder was put there by Brew (it has our pin marker)."""
    return _installed_version() is not None


def _enabled_ucupaint():
    """Name of an enabled Ucupaint add-on or extension, if any."""
    for name in bpy.context.preferences.addons.keys():
        if name == MODULE or name.endswith("." + MODULE):
            if name in sys.modules:
                return name
    return None


def _download(folder):
    """Runs in a thread: download and unpack the pinned release into `folder`."""
    try:
        with urllib.request.urlopen(UCUPAINT_URL, timeout=120) as response:
            data = response.read()
        tmp = tempfile.mkdtemp(prefix="brew_ucupaint_")
        try:
            zip_path = os.path.join(tmp, "ucupaint.zip")
            with open(zip_path, "wb") as f:
                f.write(data)
            with zipfile.ZipFile(zip_path) as z:
                z.extractall(tmp)
            roots = [d for d in os.listdir(tmp) if os.path.isdir(os.path.join(tmp, d))]
            if len(roots) != 1 or not os.path.isfile(os.path.join(tmp, roots[0], "__init__.py")):
                raise RuntimeError("Unexpected archive layout: {}".format(roots))
            if os.path.isdir(folder):
                shutil.rmtree(folder)
            shutil.move(os.path.join(tmp, roots[0]), folder)
            with open(os.path.join(folder, _MARKER), "w", encoding="utf-8") as f:
                json.dump({"version": UCUPAINT_VERSION, "url": UCUPAINT_URL}, f)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        _state["result"] = "ok"
    except Exception as ex:  # Shown in the editor and in Brew Features.
        _state["result"] = "Download of Ucupaint {} failed: {}".format(UCUPAINT_VERSION, ex)


def _enable_ours():
    import addon_utils
    bpy.utils.refresh_script_paths()
    addon_utils.modules_refresh()
    mod = addon_utils.enable(MODULE, default_set=True, persistent=True)
    if mod is None or MODULE not in sys.modules:
        raise RuntimeError("Ucupaint {} could not be enabled (see the console)".format(
            UCUPAINT_VERSION))
    _state["module"] = MODULE
    _state["status"] = 'READY'
    _state["error"] = ""
    hr_features.clear_error(FEATURE_ID)  # a download that failed before worked now
    _run_missed_load_handlers()


# Ucupaint's load_post handlers (versioning.py). They update a file's Ucupaint data when it is
# opened, so a file that was opened before we enabled Ucupaint gets them once here.
_UCUPAINT_LOAD_HANDLERS = ("update_node_tree_libs", "update_routine")


def _run_missed_load_handlers():
    if not bpy.data.filepath:
        return  # Startup scene: nothing of Ucupaint's in it; later file loads run its handlers.
    versioning = sys.modules.get(MODULE + ".versioning")
    for name in _UCUPAINT_LOAD_HANDLERS:
        handler = getattr(versioning, name, None)
        if handler is None:
            continue
        try:
            handler(None)
        except Exception:
            hr_features.report_error(FEATURE_ID)


def keep_ours_from_loading():
    """Paint Layers is off at start (Brew Features or BLENDER_HR_FEATURES_OFF). Startup scripts
    register before Blender enables the add-ons in the preferences, so taking Brew's Ucupaint out
    of that list here means it does not load at all this session. The next session with the
    feature on enables it again from the same folder (no download)."""
    try:
        prefs = bpy.context.preferences
        if MODULE not in prefs.addons or not installed_by_brew():
            return  # Not there, or an Ucupaint Magnus installed himself: leave it.
        if MODULE in sys.modules:  # Already running (Reload Scripts): turn it off properly.
            import addon_utils
            addon_utils.disable(MODULE, default_set=True)
        else:
            prefs.addons.remove(prefs.addons[MODULE])
    except Exception:
        hr_features.report_error(FEATURE_ID)


def _tick():
    """Timer: find, download or enable Ucupaint. Returns seconds until the next check, or None."""
    try:
        thread = _state["thread"]
        if thread is not None:
            if thread.is_alive():
                return 0.5
            _state["thread"] = None
            result = _state["result"]
            if result != "ok":
                _state["status"] = 'ERROR'
                _state["error"] = result or "Download failed"
                hr_features.report_error(FEATURE_ID, _state["error"])
                _redraw()
                return None
            _enable_ours()
            _redraw()
            return None

        name = _enabled_ucupaint()
        if name and (name != MODULE or _installed_version() in (UCUPAINT_VERSION, None)):
            # Already running (Brew's pinned copy, or Ucupaint Magnus installed himself).
            _state["module"] = name
            _state["status"] = 'READY'
            _state["error"] = ""
            _redraw()
            return None

        if _installed_version() == UCUPAINT_VERSION:
            _enable_ours()
            _redraw()
            return None

        if name == MODULE:  # Our copy, but another version: take it out before replacing it.
            import addon_utils
            addon_utils.disable(MODULE, default_set=True)
        _state["status"] = 'DOWNLOADING'
        _state["result"] = None
        _state["thread"] = threading.Thread(
            target=_download, args=(_our_folder(),), name="brew-ucupaint", daemon=True)
        _state["thread"].start()
        _redraw()
        return 0.5
    except Exception as ex:
        hr_features.report_error(FEATURE_ID)
        _state["status"] = 'ERROR'
        _state["error"] = str(ex)
        _redraw()
        return None


def _redraw():
    wm = bpy.context.window_manager
    if wm is None:
        return
    for window in wm.windows:
        if window.screen is None:
            continue
        for area in window.screen.areas:
            if area.type == 'BREW_LAYERS':
                area.tag_redraw()


def start():
    """Find or install Ucupaint (a moment after startup, after add-ons from the preferences)."""
    _state.update(status='CHECKING', error="", module=None)
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=1.0, persistent=True)


def retry():
    _state.update(status='CHECKING', error="", thread=None)
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=0.0, persistent=True)


def stop():
    """Feature switched off: stop checking, and turn off the Ucupaint that Brew installed (an
    Ucupaint Magnus installed himself, even in the same 'ucupaint' folder, stays on)."""
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    if (_state["module"] == MODULE and MODULE in bpy.context.preferences.addons
            and installed_by_brew()):
        import addon_utils
        addon_utils.disable(MODULE, default_set=True)
    _state.update(status='CHECKING', error="", module=None)
