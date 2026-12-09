# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_features. Brew Features: every feature of Magnus's Blender can be turned on and off
# (Preferences › Add-ons › Brew Features) and shows whether it started. A feature package hands
# its register/unregister to gate(); a feature that fails to start is switched off and its error
# is shown and can be copied for the AI. See docs/features/hr_features.md.
#
# Use in a feature package (last lines of its __init__.py):
#     import hr_features
#     register, unregister = hr_features.gate("hr_example", _register, _unregister)
# In a timer or handler of the feature, record an error with hr_features.report_error("hr_example").

import json
import os
import traceback

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy.types import Operator, Panel, PropertyGroup

from .registry import BY_ID, ENV_OFF, FEATURES, doc_path

_GATES = {}  # id -> (register_fn, unregister_fn)
_running = set()
_errors = {}  # id -> traceback text (last error)
_settings = None  # {"off": [ids]}; loaded on first use
_session_off = None  # ids turned off for this session by ENV_OFF


# ---------------------------------------------------------------------------
# Settings (<config>/hr_features.json, so Stable and Experimental each have their own)

def _settings_path():
    return os.path.join(bpy.utils.user_resource('CONFIG'), "hr_features.json")


def _load():
    global _settings, _session_off
    if _settings is not None:
        return
    _settings = {"off": []}
    try:
        with open(_settings_path(), encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data.get("off"), list):
            _settings["off"] = [i for i in data["off"] if isinstance(i, str)]
    except (OSError, ValueError, AttributeError):
        pass
    env = os.environ.get(ENV_OFF, "").strip()
    if env.lower() == "all":
        _session_off = {f.id for f in FEATURES if f.switch}
    else:
        _session_off = {i.strip() for i in env.split(",") if i.strip() in BY_ID}


def _save():
    try:
        path = _settings_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(_settings, f, indent=1)
    except OSError:
        pass


def is_on(feature_id):
    """True if the feature should run (setting and this session's environment)."""
    feature = BY_ID.get(feature_id)
    if feature is None or not feature.switch:
        return True
    _load()
    return feature_id not in _settings["off"] and feature_id not in _session_off


def is_running(feature_id):
    return feature_id in _running


def error(feature_id):
    return _errors.get(feature_id)


# ---------------------------------------------------------------------------
# Gate: start and stop features

def gate(feature_id, register_fn, unregister_fn):
    """Wrap a feature's register/unregister so it can be switched and its errors are caught."""
    if feature_id not in BY_ID:
        raise KeyError("Unknown feature '{}': add it to hr_features/registry.py".format(feature_id))
    _GATES[feature_id] = (register_fn, unregister_fn)

    def register():
        _start(feature_id)

    def unregister():
        _stop(feature_id)

    return register, unregister


def report_error(feature_id, text=None):
    """Record a runtime error of a feature (call it in an `except` block, or pass the text)."""
    _errors[feature_id] = text or traceback.format_exc()
    print("Brew feature {} error:\n{}".format(feature_id, _errors[feature_id]))


def _start(feature_id):
    if feature_id in _running or not is_on(feature_id):
        return
    register_fn, unregister_fn = _GATES[feature_id]
    try:
        register_fn()
    except Exception:
        report_error(feature_id)
        try:  # Undo what was registered before the error.
            unregister_fn()
        except Exception:
            pass
        return
    _errors.pop(feature_id, None)
    _running.add(feature_id)


def _stop(feature_id):
    if feature_id not in _running:
        return
    _running.discard(feature_id)
    try:
        _GATES[feature_id][1]()
    except Exception:
        report_error(feature_id)


def set_on(feature_id, on):
    """Turn a feature on or off now and remember it."""
    _load()
    off = [i for i in _settings["off"] if i != feature_id]
    if not on:
        off.append(feature_id)
    _settings["off"] = off
    _session_off.discard(feature_id)
    _save()
    if feature_id in _GATES:
        if on:
            _start(feature_id)
        else:
            _stop(feature_id)


def status(feature_id):
    """(text, icon) for the Preferences list."""
    feature = BY_ID[feature_id]
    if _errors.get(feature_id) and feature_id not in _running:
        return "Failed to start", 'ERROR'
    if _errors.get(feature_id):
        return "Running, with an error", 'ERROR'
    if feature.package is None:
        return "Docs only", 'TEXT'
    if feature_id in _GATES:
        if feature_id in _running:
            return "On", 'CHECKMARK'
        if feature_id in (_session_off or ()):
            return "Off for this session", 'CANCEL'
        return "Off", 'CANCEL'
    return "Always on", 'LOCKED'


def report_text(feature_ids=None):
    """Plain text about features, to paste to the AI."""
    lines = ["Blender Brew {} ({}, {})".format(
        bpy.app.version_string, bpy.app.build_branch.decode(errors="replace"),
        bpy.app.build_hash.decode(errors="replace"))]
    for feature in FEATURES:
        if feature_ids and feature.id not in feature_ids:
            continue
        lines.append("{}: {} [{}]  doc: {}".format(
            feature.id, feature.name, status(feature.id)[0], doc_path(feature.id)))
        if _errors.get(feature.id):
            lines.append(_errors[feature.id].rstrip())
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Preferences UI

def _switch_prop(feature):
    def get(self):
        return is_on(feature.id)

    def set_(self, value):
        # Register later, not inside the property setter.
        bpy.app.timers.register(lambda: set_on(feature.id, value), first_interval=0.0)

    return BoolProperty(name=feature.name, description=feature.summary, get=get, set=set_)


HR_FeaturesProps = type("HR_FeaturesProps", (PropertyGroup,), {
    "__annotations__": {f.id: _switch_prop(f) for f in FEATURES if f.switch},
})


class HR_FEATURES_OT_copy_report(Operator):
    """Copy the state and errors of features, to paste to the AI"""
    bl_idname = "preferences.hr_features_copy_report"
    bl_label = "Copy Report"
    bl_options = {'INTERNAL'}

    feature: StringProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        context.window_manager.clipboard = report_text({self.feature} if self.feature else None)
        self.report({'INFO'}, "Feature report copied")
        return {'FINISHED'}


class USERPREF_PT_hr_features(Panel):
    bl_space_type = 'PREFERENCES'
    bl_region_type = 'WINDOW'
    bl_context = "addons"
    bl_label = "Brew Features"

    def draw(self, context):
        props = context.window_manager.hr_features
        layout = self.layout
        col = layout.column(align=True)
        for feature in FEATURES:
            if feature.package is None:
                continue
            row = col.row(align=True)
            if feature.switch:
                row.prop(props, feature.id)
            else:
                row.label(text=feature.name)
            text, icon = status(feature.id)
            sub = row.row()
            sub.alignment = 'RIGHT'
            sub.label(text=text, icon=icon)
            if _errors.get(feature.id):
                row.operator(HR_FEATURES_OT_copy_report.bl_idname, text="", icon='COPYDOWN').feature = feature.id
        layout.operator(HR_FEATURES_OT_copy_report.bl_idname, icon='COPYDOWN')


classes = (HR_FeaturesProps, HR_FEATURES_OT_copy_report, USERPREF_PT_hr_features)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.hr_features = bpy.props.PointerProperty(type=HR_FeaturesProps)
    _running.add("hr_features")


def unregister():
    _running.discard("hr_features")
    del bpy.types.WindowManager.hr_features
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
