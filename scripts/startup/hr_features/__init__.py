# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_features. Brew Features: every feature of Magnus's Blender can be turned on and off
# (top of Preferences › Add-ons) and shows whether it started. Each feature is a collapsed row:
# switch, name, state; expanded it shows what it does, its settings and Copy Report. A feature
# package hands its register/unregister (and its settings drawing) to gate(); a feature that fails
# to start is switched off and its error is shown and can be copied for the AI.
# Features never add their own Preferences panels: settings go through draw_settings.
# See docs/features/hr_features.md.
#
# Use in a feature package (last lines of its __init__.py):
#     import hr_features
#     register, unregister = hr_features.gate("hr_example", _register, _unregister,
#                                             draw_settings=_draw_settings)  # optional
# draw_settings(layout, context) is only called while the feature runs.
# In a timer or handler of the feature, record an error with hr_features.report_error("hr_example").

import json
import os
import traceback

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy.types import Operator, PropertyGroup

from .registry import BY_ID, ENV_OFF, FEATURES, doc_path, used_by

_GATES = {}  # id -> (register_fn, unregister_fn)
_DRAW = {}  # id -> draw_settings(layout, context)
_running = set()
_errors = {}  # id -> traceback text (last error)
_settings = None  # {"off": [ids], "enabled_only": bool}; loaded on first use
_session_off = None  # ids turned off for this session by ENV_OFF


# ---------------------------------------------------------------------------
# Settings (<config>/hr_features.json, so Stable and Experimental each have their own)

def _settings_path():
    return os.path.join(bpy.utils.user_resource('CONFIG'), "hr_features.json")


def _load():
    global _settings, _session_off
    if _settings is not None:
        return
    _settings = {"off": [], "enabled_only": False}
    try:
        with open(_settings_path(), encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data.get("off"), list):
            _settings["off"] = [i for i in data["off"] if isinstance(i, str)]
        _settings["enabled_only"] = data.get("enabled_only") is True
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

def gate(feature_id, register_fn, unregister_fn, draw_settings=None):
    """Wrap a feature's register/unregister so it can be switched and its errors are caught.

    draw_settings(layout, context) draws the feature's settings in its Brew Features row."""
    if feature_id not in BY_ID:
        raise KeyError("Unknown feature '{}': add it to hr_features/registry.py".format(feature_id))
    _GATES[feature_id] = (register_fn, unregister_fn)
    if draw_settings is not None:
        _DRAW[feature_id] = draw_settings

    def register():
        _start(feature_id)

    def unregister():
        _stop(feature_id)

    return register, unregister


def report_error(feature_id, text=None):
    """Record a runtime error of a feature (call it in an `except` block, or pass the text)."""
    text = text or traceback.format_exc()
    if _errors.get(feature_id) == text:
        return  # A timer that fails every tick prints the same error only once.
    _errors[feature_id] = text
    print("Brew feature {} error:\n{}".format(feature_id, text))


def clear_error(feature_id):
    """Forget a feature's error once it is fixed (e.g. after a successful retry)."""
    _errors.pop(feature_id, None)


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
    """(text, icon) for Copy Report; the list shows only the icon (or the error text)."""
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


def _shown(f):
    return f.package is not None


def _get_enabled_only(self):
    _load()
    return _settings["enabled_only"]


def _set_enabled_only(self, value):
    _load()
    _settings["enabled_only"] = bool(value)
    _save()


def _listed(props):
    """Features in the list: locked rows first, each group by name; then search and Enabled Only.

    Enabled Only keeps locked rows and every feature that is switched on, also one that failed to
    start, so errors are never hidden."""
    search = props.search.casefold()
    rows = sorted((f for f in FEATURES if _shown(f)), key=lambda f: (f.switch, f.name.casefold()))
    if props.enabled_only:
        rows = [f for f in rows if is_on(f.id)]
    if search:
        rows = [f for f in rows
                if search in f.name.casefold() or search in f.summary.casefold()]
    return rows


_props = {f.id: _switch_prop(f) for f in FEATURES if f.switch}
# Expanded rows (not saved).
_props.update({"show_" + f.id: BoolProperty(name="Show Details") for f in FEATURES if _shown(f)})
_props["show_list"] = BoolProperty(name="Brew Features", default=True)
# Like Blender's add-on search: the text is not saved, Enabled Only is (hr_features.json).
_props["search"] = StringProperty(
    name="Search", description="Show only features whose name or description contains this text",
    options={'TEXTEDIT_UPDATE'})
_props["enabled_only"] = BoolProperty(
    name="Enabled Only", description="Show only features that are switched on",
    get=_get_enabled_only, set=_set_enabled_only)
HR_FeaturesProps = type("HR_FeaturesProps", (PropertyGroup,), {"__annotations__": _props})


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


def _draw_row(layout, context, props, feature):
    box = layout.box()
    row = box.row(align=True)
    expanded = getattr(props, "show_" + feature.id)
    row.prop(props, "show_" + feature.id, text="", emboss=False,
             icon='DOWNARROW_HLT' if expanded else 'RIGHTARROW')
    # Like Blender's add-on rows: a feature that is off is greyed out (still clickable), and the
    # state is one icon on the right, a flask (white on, grey off). Errors keep icon and text.
    lit = feature.id in _running or not feature.switch
    main = row.row(align=True)
    main.active = lit
    if feature.switch:
        main.prop(props, feature.id)
    else:
        main.label(text=feature.name, icon='LOCKED')
    right = row.row()
    right.alignment = 'RIGHT'
    if _errors.get(feature.id):
        right.label(text=status(feature.id)[0], icon='ERROR')
    else:
        right.active = lit
        right.label(icon='EXPERIMENTAL')
    if not expanded:
        return
    col = box.column()
    col.active = lit
    col.label(text=feature.summary)
    if feature.uses:
        col.label(text="Uses: " + ", ".join(BY_ID[i].name for i in feature.uses), icon='LINKED')
    users = used_by(feature.id)
    if users:
        col.label(text="Used by: " + ", ".join(f.name for f in users), icon='LINKED')
    draw = _DRAW.get(feature.id)
    if draw is not None and feature.id in _running:
        settings = col.column()
        try:
            draw(settings, context)
        except Exception:
            report_error(feature.id)
    elif draw is not None:
        col.label(text="Settings show while the feature is on.", icon='INFO')
    col = box.column()
    if _errors.get(feature.id):
        col.label(text=_errors[feature.id].strip().splitlines()[-1], icon='ERROR')
    row = col.row()
    row.alignment = 'RIGHT'
    row.operator(HR_FEATURES_OT_copy_report.bl_idname, icon='COPYDOWN').feature = feature.id


def draw_list(self, context):
    """Drawn at the top of Preferences › Add-ons (prepended to USERPREF_PT_addons)."""
    props = getattr(context.window_manager, "hr_features", None)
    if props is None:
        return
    layout = self.layout
    col = layout.column()
    header = col.row()
    header.prop(props, "show_list", emboss=False,
                icon='DOWNARROW_HLT' if props.show_list else 'RIGHTARROW')
    if props.show_list:
        # Drawn like Blender's add-on search row (bl_pkg addons_panel_draw).
        split = col.split(factor=0.5)
        split.row().prop(props, "search", text="", icon='VIEWZOOM', placeholder="Search Features")
        split.row().prop(props, "enabled_only", text="Enabled Only")
        rows = _listed(props)
        for feature in rows:
            _draw_row(col, context, props, feature)
        if not rows:
            col.label(text="No features match.")
        row = col.row()
        row.alignment = 'RIGHT'
        row.operator(HR_FEATURES_OT_copy_report.bl_idname, text="Copy Report for All",
                     icon='COPYDOWN')
    layout.separator()


classes = (HR_FeaturesProps, HR_FEATURES_OT_copy_report)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.hr_features = bpy.props.PointerProperty(type=HR_FeaturesProps)
    bpy.types.USERPREF_PT_addons.prepend(draw_list)
    _running.add("hr_features")


def unregister():
    _running.discard("hr_features")
    bpy.types.USERPREF_PT_addons.remove(draw_list)
    del bpy.types.WindowManager.hr_features
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
