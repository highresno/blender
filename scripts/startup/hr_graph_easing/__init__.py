# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_graph_easing. Graph Editor › sidebar › Easing tab: an easing graph with two draggable
# handles (C++ widget, `layout.template_hr_easing`), Out/In %, the four numbers, presets as
# tiles, and Copy/Paste Easing (also Ctrl+Alt+C / Ctrl+Alt+V in the Graph Editor).
# Live: the graph shows the reference key (first selected key on the active curve) and every
# change is written straight to all selected keys; dragging one handle changes only that side.
# See docs/features/hr_graph_easing.md.

import bpy
from bpy.props import (
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)
from bpy.types import Operator, Panel, PropertyGroup

import hr_features

from . import easing, presets

FEATURE = "hr_graph_easing"

# Values last shown or written, to tell which side a change touched (and to skip our own syncs).
_last = None
_syncing = False
_clipboard = None
_UNDO_DELAY = 0.4
_undo_pending = None
# While a graph handle is dragged: (graph values at the start, every touched key's own handles),
# so Esc puts each key back as it was, not the reference key's values.
_drag = None


def _set_curve_quietly(props, values):
    """Show values in the graph without writing them to the keys."""
    global _syncing, _last
    _syncing = True
    try:
        props.curve = values
    finally:
        _syncing = False
    _last = tuple(props.curve)


def _changed_sides(old, new):
    if old is None:
        return easing.BOTH
    sides = set()
    if tuple(old[0:2]) != tuple(new[0:2]):
        sides.add(easing.OUT)
    if tuple(old[2:4]) != tuple(new[2:4]):
        sides.add(easing.IN)
    return sides


def _write(context, values, sides):
    global _last
    _last = tuple(values)
    if sides:
        easing.apply(context, values, sides)


def _curve_update(self, context):
    # Runs on every move of a graph handle (the C++ widget applies interactively).
    if _syncing:
        return
    try:
        values = tuple(self.curve)
        _write(context, values, _changed_sides(_last, values))
    except Exception:
        hr_features.report_error(FEATURE)


def _undo_later(message):
    # Sliders on the window manager get no undo step from Blender; push one when they rest.
    global _undo_pending
    _undo_pending = message
    if not bpy.app.timers.is_registered(_undo_tick):
        bpy.app.timers.register(_undo_tick, first_interval=_UNDO_DELAY)


def _undo_tick():
    global _undo_pending
    message, _undo_pending = _undo_pending, None
    if message:
        try:
            if bpy.ops.ed.undo_push.poll():
                bpy.ops.ed.undo_push(message=message)
        except Exception:
            hr_features.report_error(FEATURE)
    return None


def _get_out(self):
    return self.curve[0] * 100.0


def _set_out(self, value):
    _set_side(self, 0, value / 100.0, easing.OUT, "Easing Out")


def _get_in(self):
    return (1.0 - self.curve[2]) * 100.0


def _set_in(self, value):
    _set_side(self, 2, 1.0 - value / 100.0, easing.IN, "Easing In")


def _set_side(props, index, x, side, undo_name):
    try:
        values = list(props.curve)
        values[index] = min(1.0, max(0.0, x))
        _set_curve_quietly(props, values)
        easing.apply(bpy.context, tuple(values), {side})
        _undo_later(undo_name)
    except Exception:
        hr_features.report_error(FEATURE)


class HR_GraphEasingProps(PropertyGroup):
    curve: FloatVectorProperty(
        name="Easing",
        description="Easing of the selected keys: Out handle (x1, y1) and In handle (x2, y2), "
        "like CSS cubic-bezier. Drag a handle; Ctrl snaps to steps of 0.05",
        size=4, min=-1.0, max=2.0, default=easing.DEFAULT, update=_curve_update)
    out_influence: FloatProperty(
        name="Out",
        description="How far the Out handle reaches towards the next key, in % of the time "
        "between them",
        subtype='PERCENTAGE', min=0.0, max=100.0, precision=0, get=_get_out, set=_set_out)
    in_influence: FloatProperty(
        name="In",
        description="How far the In handle reaches back towards the previous key, in % of the "
        "time between them",
        subtype='PERCENTAGE', min=0.0, max=100.0, precision=0, get=_get_in, set=_set_in)


# ---------------------------------------------------------------------------
# Operators

def _in_graph_editor(context):
    # Graph Editor with animation curves; not in Drivers mode (Magnus 2026-12-12).
    space = context.space_data
    return space is not None and space.type == 'GRAPH_EDITOR' and space.mode != 'DRIVERS'


class _GraphPoll:
    @classmethod
    def poll(cls, context):
        return _in_graph_editor(context)


class GRAPH_OT_hr_easing_copy(_GraphPoll, Operator):
    """Copy the easing of the selected key (first selected key on the active curve)"""
    bl_idname = "graph.hr_easing_copy"
    bl_label = "Copy Easing"

    def execute(self, context):
        global _clipboard
        values = easing.read_reference(context)
        if values is None:
            self.report({'WARNING'}, "No keys selected")
            return {'CANCELLED'}
        _clipboard = values
        self.report({'INFO'}, "Copied easing " + easing.as_text(values))
        return {'FINISHED'}


class GRAPH_OT_hr_easing_paste(_GraphPoll, Operator):
    """Paste the copied easing onto the selected keys (Out and In)"""
    bl_idname = "graph.hr_easing_paste"
    bl_label = "Paste Easing"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _clipboard is not None and super().poll(context)

    def execute(self, context):
        if not easing.apply(context, _clipboard):
            self.report({'WARNING'}, "No selected keys with a neighbour")
            return {'CANCELLED'}
        _set_curve_quietly(context.window_manager.hr_graph_easing, _clipboard)
        return {'FINISHED'}


class UI_OT_hr_easing_drag(Operator):
    """Called by the easing graph (C++) when a drag starts or is cancelled (Esc, right click)"""
    bl_idname = "ui.hr_easing_drag"
    bl_label = "Easing Drag"
    bl_options = {'INTERNAL'}

    state: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        global _drag
        try:
            if self.state == 'BEGIN':
                _drag = (tuple(context.window_manager.hr_graph_easing.curve),
                         easing.snapshot(context))
            elif self.state == 'CANCEL' and _drag is not None:
                last, snap = _drag
                _drag = None
                easing.restore(context, snap)
                # The widget then applies its old values once more: nothing has changed then.
                _set_curve_quietly(context.window_manager.hr_graph_easing, last)
        except Exception:
            hr_features.report_error(FEATURE)
        return {'FINISHED'}


class GRAPH_OT_hr_easing_copy_text(Operator):
    """Copy the four numbers (x1, y1, x2, y2) as text"""
    bl_idname = "graph.hr_easing_copy_text"
    bl_label = "Copy Numbers"

    def execute(self, context):
        text = easing.as_text(context.window_manager.hr_graph_easing.curve)
        context.window_manager.clipboard = text
        self.report({'INFO'}, "Copied " + text)
        return {'FINISHED'}


class GRAPH_OT_hr_easing_preset_apply(_GraphPoll, Operator):
    """Put this easing on the selected keys"""
    bl_idname = "graph.hr_easing_preset_apply"
    bl_label = "Apply Easing Preset"
    bl_options = {'REGISTER', 'UNDO'}

    # The name marks this operator's buttons for the right-click menu (Rename, Delete).
    hr_easing_preset: IntProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, props):
        items = presets.get()
        i = props.hr_easing_preset
        if 0 <= i < len(items):
            return "{}: {}. Right-click to rename or delete".format(
                items[i]["name"], easing.as_text(items[i]["curve"]))
        return cls.__doc__

    def execute(self, context):
        items = presets.get()
        i = self.hr_easing_preset
        if not 0 <= i < len(items):
            return {'CANCELLED'}
        values = tuple(items[i]["curve"])
        _set_curve_quietly(context.window_manager.hr_graph_easing, values)
        if not easing.apply(context, values):
            self.report({'WARNING'}, "No selected keys with a neighbour")
        return {'FINISHED'}


class GRAPH_OT_hr_easing_preset_save(Operator):
    """Save the easing in the graph as a preset (shared by all files)"""
    bl_idname = "graph.hr_easing_preset_save"
    bl_label = "Save Preset"

    name: StringProperty(name="Name", maxlen=64)

    def invoke(self, context, event):
        self.name = presets.next_name()
        return context.window_manager.invoke_props_dialog(self, confirm_text="Save")

    def execute(self, context):
        name = self.name.strip() or presets.next_name()
        presets.add(name, context.window_manager.hr_graph_easing.curve)
        return {'FINISHED'}


class GRAPH_OT_hr_easing_preset_rename(Operator):
    """Rename this easing preset"""
    bl_idname = "graph.hr_easing_preset_rename"
    bl_label = "Rename Preset"

    index: IntProperty(options={'HIDDEN'})
    name: StringProperty(name="Name", maxlen=64)

    def invoke(self, context, event):
        items = presets.get()
        if not 0 <= self.index < len(items):
            return {'CANCELLED'}
        self.name = items[self.index]["name"]
        return context.window_manager.invoke_props_dialog(self, confirm_text="Rename")

    def execute(self, context):
        presets.rename(self.index, self.name.strip())
        return {'FINISHED'}


class GRAPH_OT_hr_easing_preset_delete(Operator):
    """Delete this easing preset"""
    bl_idname = "graph.hr_easing_preset_delete"
    bl_label = "Delete Preset"

    index: IntProperty(options={'HIDDEN'})

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        presets.remove(self.index)
        return {'FINISHED'}


def _button_context_menu(self, context):
    # Right-click on a preset tile's name button.
    op = getattr(context, "button_operator", None)
    if op is None or "hr_easing_preset" not in op.bl_rna.properties:
        return
    layout = self.layout
    layout.separator()
    layout.operator(GRAPH_OT_hr_easing_preset_rename.bl_idname).index = op.hr_easing_preset
    layout.operator(GRAPH_OT_hr_easing_preset_delete.bl_idname).index = op.hr_easing_preset


# ---------------------------------------------------------------------------
# Panel

class GRAPH_PT_hr_easing(Panel):
    bl_space_type = 'GRAPH_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Easing"
    bl_label = "Easing"

    @classmethod
    def poll(cls, context):
        return _in_graph_editor(context)

    def draw(self, context):
        layout = self.layout
        props = context.window_manager.hr_graph_easing
        selection = easing.selected_keys(context)
        count = sum(len(idx) for _fc, idx in selection)
        no_in = no_out = False

        if count:
            ref = easing.reference_key(context, selection)
            values = easing.read(*ref)
            fc, i, in_key = ref
            no_in = in_key == 0
            no_out = i + 1 >= len(fc.keyframe_points)
            if _last is None or any(abs(a - b) > 1e-5 for a, b in zip(values, _last)):
                _set_curve_quietly(props, values)

        row = layout.row()
        row.label(text="{} key{} selected".format(count, "" if count == 1 else "s")
                  if count else "No keys selected")

        col = layout.column()
        col.enabled = count > 0
        col.template_hr_easing(props, "curve")

        if no_in or no_out:
            # The reference key is the first (or last) key: that side has no segment to shape.
            layout.label(text="First key: In does nothing" if no_in else
                         "Last key: Out does nothing", icon='INFO')

        row = layout.row(align=True)
        row.label(text=easing.as_text(props.curve))
        row.operator(GRAPH_OT_hr_easing_copy_text.bl_idname, text="", icon='COPYDOWN',
                     emboss=False)

        col = layout.column()
        col.enabled = count > 0
        col.prop(props, "out_influence", slider=True)
        col.prop(props, "in_influence", slider=True)

        row = layout.row(align=True)
        row.operator(GRAPH_OT_hr_easing_copy.bl_idname, text="Copy", icon='COPYDOWN')
        row.operator(GRAPH_OT_hr_easing_paste.bl_idname, text="Paste", icon='PASTEDOWN')


class GRAPH_PT_hr_easing_presets(Panel):
    bl_space_type = 'GRAPH_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Easing"
    bl_label = "Presets"
    bl_parent_id = "GRAPH_PT_hr_easing"

    @classmethod
    def poll(cls, context):
        return _in_graph_editor(context)

    def draw(self, context):
        layout = self.layout
        items = presets.get()
        current = tuple(context.window_manager.hr_graph_easing.curve)
        # Compact buttons: small curve icon and name; the one matching the graph is pressed.
        grid = layout.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
        for i, item in enumerate(items):
            same = all(abs(a - b) < 1e-3 for a, b in zip(item["curve"], current))
            op = grid.operator(GRAPH_OT_hr_easing_preset_apply.bl_idname, text=item["name"],
                               icon_value=presets.thumbnail(i), depress=same)
            op.hr_easing_preset = i
        layout.operator(GRAPH_OT_hr_easing_preset_save.bl_idname, icon='ADD')


# ---------------------------------------------------------------------------
# Register

classes = (
    HR_GraphEasingProps,
    GRAPH_OT_hr_easing_copy,
    GRAPH_OT_hr_easing_paste,
    UI_OT_hr_easing_drag,
    GRAPH_OT_hr_easing_copy_text,
    GRAPH_OT_hr_easing_preset_apply,
    GRAPH_OT_hr_easing_preset_save,
    GRAPH_OT_hr_easing_preset_rename,
    GRAPH_OT_hr_easing_preset_delete,
    GRAPH_PT_hr_easing,
    GRAPH_PT_hr_easing_presets,
)

addon_keymaps = []


def _register():
    global _last, _clipboard, _drag
    _last = None
    _clipboard = None
    _drag = None
    # UILayout's functions are only reachable on an instance, so ask RNA (hasattr on the class
    # is always False, which first made the feature fail on a build that had it).
    if "template_hr_easing" not in bpy.types.UILayout.bl_rna.functions:
        raise RuntimeError("This build has no easing graph yet: update and restart")
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.hr_graph_easing = PointerProperty(type=HR_GraphEasingProps)
    bpy.types.UI_MT_button_context_menu.append(_button_context_menu)
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name="Graph Editor", space_type='GRAPH_EDITOR')
        kmi = km.keymap_items.new(GRAPH_OT_hr_easing_copy.bl_idname, 'C', 'PRESS',
                                  ctrl=True, alt=True)
        addon_keymaps.append((km, kmi))
        kmi = km.keymap_items.new(GRAPH_OT_hr_easing_paste.bl_idname, 'V', 'PRESS',
                                  ctrl=True, alt=True)
        addon_keymaps.append((km, kmi))


def _unregister():
    for km, kmi in addon_keymaps:
        try:
            km.keymap_items.remove(kmi)
        except (ReferenceError, RuntimeError):
            pass
    addon_keymaps.clear()
    if bpy.app.timers.is_registered(_undo_tick):
        bpy.app.timers.unregister(_undo_tick)
    try:
        bpy.types.UI_MT_button_context_menu.remove(_button_context_menu)
    except (AttributeError, ValueError):
        pass
    if hasattr(bpy.types.WindowManager, "hr_graph_easing"):
        del bpy.types.WindowManager.hr_graph_easing
    for cls in reversed(classes):
        if "bl_rna" in cls.__dict__:
            bpy.utils.unregister_class(cls)
    presets.free()


register, unregister = hr_features.gate("hr_graph_easing", _register, _unregister)
