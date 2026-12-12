# SPDX-License-Identifier: GPL-3.0-or-later
# fork: hr_view_sync. Settings by workspace name, in <config>/hr_view_sync.json (each channel
# its own), so a choice applies in every .blend file:
#   {"enabled": true, "workspaces": {"Shading": {"on": true, "view": true, "shading_type": true,
#                                                "shading": false, "overlay": true}}}
# A workspace that is not listed syncs everything.

import json
import os

import bpy

from .engine import GROUPS

KEYS = ("on",) + GROUPS
_data = None


def _path():
    return os.path.join(bpy.utils.user_resource('CONFIG'), "hr_view_sync.json")


def _load():
    global _data
    if _data is not None:
        return _data
    _data = {"enabled": True, "workspaces": {}}
    try:
        with open(_path(), encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            _data["enabled"] = bool(raw.get("enabled", True))
            for name, row in (raw.get("workspaces") or {}).items():
                if isinstance(row, dict):
                    _data["workspaces"][str(name)] = {k: bool(row.get(k, True)) for k in KEYS}
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        import hr_features
        hr_features.report_error("hr_view_sync")
    return _data


def _save():
    # A click must not raise in the UI if the file cannot be written: the choice still applies
    # for this session, and the error shows in Brew Features.
    try:
        path = _path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_data, f, indent=1, sort_keys=True)
        os.replace(tmp, path)
    except OSError:
        import hr_features
        hr_features.report_error("hr_view_sync")


def enabled():
    return _load()["enabled"]


def set_enabled(on):
    _load()["enabled"] = bool(on)
    _save()


def value(workspace_name, key):
    row = _load()["workspaces"].get(workspace_name)
    return True if row is None else row.get(key, True)


def set_value(workspace_name, key, on):
    rows = _load()["workspaces"]
    row = rows.setdefault(workspace_name, {k: True for k in KEYS})
    row[key] = bool(on)
    if all(row.values()):
        del rows[workspace_name]  # back to the default: keep the file short
    _save()


def groups(workspace_name):
    """The groups this workspace syncs (empty when its checkbox is off)."""
    if not value(workspace_name, "on"):
        return ()
    return tuple(g for g in GROUPS if value(workspace_name, g))


def forget():
    """Read the file again next time (after the feature is switched on again)."""
    global _data
    _data = None
