# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_context_bar. Operators of the Context Bar: run a button, move the bar, the "..."
# menu, F3 pick mode, and the right-click actions (rename, icon, show text, scripts, add,
# remove, reset). See docs/features/hr_context_bar.md.

import os

import bpy
from bpy.props import IntProperty, StringProperty
from bpy.types import Operator

from . import actions, icons, scripts, store
from .context import context_key, main_region

__all__ = ("classes", "slot_from_context", "key_from_context", "PICKER_PANEL")

PICKER_PANEL = "HR_PT_context_bar_icons"

# Blender's own right-click menu for what is selected, per editor (and mode).
_CONTEXT_MENUS = {
    "VIEW_3D|OBJECT": "VIEW3D_MT_object_context_menu",
    "VIEW_3D|EDIT_MESH": "VIEW3D_MT_edit_mesh_context_menu",
    "VIEW_3D|EDIT_CURVE": "VIEW3D_MT_edit_curve_context_menu",
    "VIEW_3D|EDIT_LATTICE": "VIEW3D_MT_edit_lattice_context_menu",
    "VIEW_3D|POSE": "VIEW3D_MT_pose_context_menu",
    "VIEW_3D|PARTICLE": "VIEW3D_MT_particle_context_menu",
    "VIEW_3D": "VIEW3D_MT_object_context_menu",
    "OUTLINER|VIEW_LAYER|OBJECT": "OUTLINER_MT_object",
    "OUTLINER|VIEW_LAYER|COLLECTION": "OUTLINER_MT_collection",
    "OUTLINER": "OUTLINER_MT_context_menu",
    "NODE_EDITOR": "NODE_MT_context_menu",
    "IMAGE_EDITOR|UV": "IMAGE_MT_uvs_context_menu",
    "IMAGE_EDITOR|MASK": "IMAGE_MT_mask_context_menu",
    "SEQUENCE_EDITOR": "SEQUENCER_MT_context_menu",
    "DOPESHEET_EDITOR": "DOPESHEET_MT_context_menu",
    "GRAPH_EDITOR": "GRAPH_MT_context_menu",
    "NLA_EDITOR": "NLA_MT_context_menu",
    "CLIP_EDITOR": "CLIP_MT_tracking_context_menu",
    "TEXT_EDITOR": "TEXT_MT_context_menu",
    "CONSOLE": "CONSOLE_MT_context_menu",
}

# The context key and slot the F3 pick is for (set before F3 opens, read by store).
_pending = {"key": "", "slot": -1}


def context_menu_for(key):
    from .context import fallback_chain
    for sub in fallback_chain(key):
        menu = _CONTEXT_MENUS.get(sub)
        if menu and hasattr(bpy.types, menu):
            return menu
    return ""


def key_from_context(context):
    return getattr(context, "hr_cb_key", None) or context_key(context)


def slot_from_context(context, fallback=-1):
    value = getattr(context, "hr_cb_slot", None)
    try:
        return int(value)
    except (TypeError, ValueError):
        return fallback


def _redraw_all(context):
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            area.tag_redraw()


def _spec_copy(key, slot):
    spec = store.slot_spec(key, slot)
    return dict(spec) if spec else None


class _SlotOperator:
    slot: IntProperty(default=-1, options={'SKIP_SAVE', 'HIDDEN'})
    key: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})

    def resolve(self, context):
        key = self.key or key_from_context(context)
        slot = self.slot if self.slot >= 0 else slot_from_context(context)
        return key, slot


class HR_CONTEXT_BAR_OT_run(_SlotOperator, Operator):
    bl_idname = "hr_context_bar.run"
    bl_label = "Context Bar Button"
    bl_options = {'INTERNAL'}

    @classmethod
    def description(cls, context, properties):
        return actions.description(store.slot_spec(key_from_context(context), properties.slot))

    def invoke(self, context, _event):
        key, slot = self.resolve(context)
        spec = store.slot_spec(key, slot)
        if spec is None:
            return {'CANCELLED'}
        try:
            error = actions.run(context, spec)
        except Exception as ex:
            error = str(ex)
        if error:
            self.report({'WARNING'}, error)
            return {'CANCELLED'}
        return {'FINISHED'}

    def execute(self, context):
        return self.invoke(context, None)


class HR_CONTEXT_BAR_OT_store(Operator):
    """Put the item picked in the search on the Context Bar button"""
    bl_idname = "hr_context_bar.store"
    bl_label = "Set Context Bar Button"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        wm = context.window_manager
        line = wm.get("hr_context_bar_picked")
        if "hr_context_bar_picked" in wm:
            del wm["hr_context_bar_picked"]
        if not isinstance(line, str):
            return {'CANCELLED'}
        slot, spec = actions.spec_from_pick(line)
        key = _pending["key"]
        if spec is None or not key or slot != _pending["slot"]:
            self.report({'WARNING'}, "This item can't go on the Context Bar")
            return {'CANCELLED'}
        old = store.slot_spec(key, slot) or {}
        for keep in ("c", "ht"):
            if keep in old:
                spec[keep] = old[keep]
        store.set_slot(key, slot, spec)
        _pending["key"], _pending["slot"] = "", -1
        _redraw_all(context)
        return {'FINISHED'}


class HR_CONTEXT_BAR_OT_pick(_SlotOperator, Operator):
    """Choose what this button does, with the menu search (F3)"""
    bl_idname = "hr_context_bar.pick"
    bl_label = "Choose Function"
    bl_options = {'INTERNAL'}

    def invoke(self, context, _event):
        key, slot = self.resolve(context)
        if slot < 0:
            return {'CANCELLED'}
        _pending["key"], _pending["slot"] = key, slot
        wm = context.window_manager
        wm["hr_context_bar_pick"] = slot
        try:
            with context.temp_override(region=main_region(context.area)):
                bpy.ops.wm.search_menu('INVOKE_DEFAULT')
        finally:
            # The search reads (and removes) the flag when it opens; never leave it behind,
            # or the next normal F3 would fill a button instead of running.
            if "hr_context_bar_pick" in wm:
                del wm["hr_context_bar_pick"]
        return {'FINISHED'}


class HR_CONTEXT_BAR_OT_add(_SlotOperator, Operator):
    """Add a button to the Context Bar for this context and choose what it does"""
    bl_idname = "hr_context_bar.add"
    bl_label = "Add Button"
    bl_options = {'INTERNAL'}

    def invoke(self, context, _event):
        key = self.key or key_from_context(context)
        for i, (spec, _touched) in enumerate(store.bar(key)):
            if spec is None:
                return bpy.ops.hr_context_bar.pick('INVOKE_DEFAULT', slot=i, key=key)
        self.report({'INFO'}, "The Context Bar is full (8 buttons)")
        return {'CANCELLED'}


class HR_CONTEXT_BAR_OT_rename(_SlotOperator, Operator):
    """Change the text of this button"""
    bl_idname = "hr_context_bar.rename"
    bl_label = "Rename Button"
    bl_options = {'INTERNAL'}

    text: StringProperty(name="Text")

    def invoke(self, context, _event):
        self.key, self.slot = self.resolve(context)
        spec = store.slot_spec(self.key, self.slot)
        if spec is None:
            return {'CANCELLED'}
        self.text = spec.get("t", "")
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        spec = _spec_copy(self.key, self.slot)
        if spec is None:
            return {'CANCELLED'}
        spec["t"] = self.text.strip() or spec.get("t", "")
        store.set_slot(self.key, self.slot, spec)
        _redraw_all(context)
        return {'FINISHED'}


class HR_CONTEXT_BAR_OT_toggle_text(_SlotOperator, Operator):
    """Show only the icon on this button, or the icon and the text"""
    bl_idname = "hr_context_bar.toggle_text"
    bl_label = "Show Text"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        key, slot = self.resolve(context)
        spec = _spec_copy(key, slot)
        if spec is None:
            return {'CANCELLED'}
        if spec.get("ht"):
            del spec["ht"]
        else:
            spec["ht"] = True
        store.set_slot(key, slot, spec)
        _redraw_all(context)
        return {'FINISHED'}


class HR_CONTEXT_BAR_OT_remove(_SlotOperator, Operator):
    """Remove this button from the Context Bar in this context"""
    bl_idname = "hr_context_bar.remove"
    bl_label = "Remove Button"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        key, slot = self.resolve(context)
        store.set_slot(key, slot, None)
        _redraw_all(context)
        return {'FINISHED'}


class HR_CONTEXT_BAR_OT_reset(_SlotOperator, Operator):
    """Put the start button back (it then gets improvements from updates again)"""
    bl_idname = "hr_context_bar.reset"
    bl_label = "Reset to Start Button"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        key, slot = self.resolve(context)
        store.reset_slot(key, slot)
        _redraw_all(context)
        return {'FINISHED'}


class HR_CONTEXT_BAR_OT_icons(_SlotOperator, Operator):
    """Choose the icon of this button"""
    bl_idname = "hr_context_bar.icons"
    bl_label = "Set Icon"
    bl_options = {'INTERNAL'}

    def invoke(self, context, _event):
        key, slot = self.resolve(context)
        if store.slot_spec(key, slot) is None:
            return {'CANCELLED'}
        ui = context.window_manager.hr_context_bar_ui
        ui.key = key
        ui.slot = slot
        ui.page = 0
        ui.search = ""
        ui.source = 'SUGGESTED'
        icons.search.cache_clear()
        bpy.ops.wm.call_panel(name=PICKER_PANEL, keep_open=True)
        return {'FINISHED'}


def _picker_spec(context):
    ui = context.window_manager.hr_context_bar_ui
    return ui, _spec_copy(ui.key, ui.slot)


class HR_CONTEXT_BAR_OT_set_icon(Operator):
    """Use this icon on the button. Ctrl+click: add to or remove from Favorites"""
    bl_idname = "hr_context_bar.set_icon"
    bl_label = "Set Icon"
    bl_options = {'INTERNAL'}

    ref: StringProperty(options={'SKIP_SAVE'})

    @classmethod
    def description(cls, _context, properties):
        star = " ★" if properties.ref in store.data()["fav_icons"] else ""
        return "%s%s\nClick: use on the button. Ctrl+click: Favorites" % (
            icons.label(properties.ref), star)

    def invoke(self, context, event):
        if event.ctrl:
            store.toggle_favorite_icon(self.ref)
            return {'FINISHED'}
        return self.execute(context)

    def execute(self, context):
        ui, spec = _picker_spec(context)
        if spec is None:
            return {'CANCELLED'}
        spec["i"] = self.ref
        spec.pop("pd", None)
        if not self.ref.startswith("U:"):
            spec.pop("kc", None)
        store.set_slot(ui.key, ui.slot, spec)
        store.add_recent_icon(self.ref)
        _redraw_all(context)
        return {'FINISHED'}


class HR_CONTEXT_BAR_OT_set_color(Operator):
    """Color of the button's icon (Blender's color tags; None = Blender white)"""
    bl_idname = "hr_context_bar.set_color"
    bl_label = "Icon Color"
    bl_options = {'INTERNAL'}

    color: IntProperty(min=0, max=8, options={'SKIP_SAVE'})

    def execute(self, context):
        ui, spec = _picker_spec(context)
        if spec is None:
            return {'CANCELLED'}
        if self.color:
            spec["c"] = self.color
        else:
            spec.pop("c", None)
        store.set_slot(ui.key, ui.slot, spec)
        _redraw_all(context)
        return {'FINISHED'}


class HR_CONTEXT_BAR_OT_paste_svg(Operator):
    """Use the SVG on the clipboard as the icon (scaled to fit the button)"""
    bl_idname = "hr_context_bar.paste_svg"
    bl_label = "Paste SVG"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        import hashlib
        text = context.window_manager.clipboard or ""
        if "<svg" not in text[:4096].lower():
            self.report({'WARNING'}, "The clipboard has no SVG")
            return {'CANCELLED'}
        ui, spec = _picker_spec(context)
        if spec is None:
            return {'CANCELLED'}
        name = "pasted-%s.svg" % hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()[:10]
        with open(os.path.join(store.config_dir("icons"), name), "w", encoding="utf-8") as f:
            f.write(text)
        ref = "U:" + name
        spec["i"] = ref
        spec["pd"] = round(ui.padding, 2)
        if ui.keep_colors:
            spec["kc"] = True
        else:
            spec.pop("kc", None)
        store.set_slot(ui.key, ui.slot, spec)
        store.add_recent_icon(ref)
        _redraw_all(context)
        return {'FINISHED'}


class HR_CONTEXT_BAR_OT_page(Operator):
    bl_idname = "hr_context_bar.page"
    bl_label = "Page"
    bl_options = {'INTERNAL'}

    step: IntProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        ui = context.window_manager.hr_context_bar_ui
        ui.page = max(0, ui.page + self.step)
        return {'FINISHED'}


class HR_CONTEXT_BAR_OT_open_folder(Operator):
    """Open the folder in the file manager"""
    bl_idname = "hr_context_bar.open_folder"
    bl_label = "Open Folder"
    bl_options = {'INTERNAL'}

    which: StringProperty(default="icons", options={'SKIP_SAVE'})

    def execute(self, _context):
        folder = store.config_dir(self.which) if self.which else store.config_dir()
        bpy.ops.wm.path_open(filepath=folder)
        return {'FINISHED'}


class HR_CONTEXT_BAR_OT_script_new(_SlotOperator, Operator):
    """Make a new script for this button and open it in the Text Editor"""
    bl_idname = "hr_context_bar.script_new"
    bl_label = "New Script"
    bl_options = {'INTERNAL'}

    name: StringProperty(name="Name", default="My Script")

    def invoke(self, context, _event):
        self.key, self.slot = self.resolve(context)
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        file = scripts.new_script(self.name)
        name = os.path.splitext(file)[0]
        old = _spec_copy(self.key, self.slot) or {}
        spec = {"t": name, "i": old.get("i") or "B:FILE_SCRIPT", "script": file}
        for keep in ("c", "ht"):
            if keep in old:
                spec[keep] = old[keep]
        store.set_slot(self.key, self.slot, spec)
        scripts.open_in_text_editor(context, file)
        _redraw_all(context)
        return {'FINISHED'}


class HR_CONTEXT_BAR_OT_script_assign(_SlotOperator, Operator):
    """Run this script with the button"""
    bl_idname = "hr_context_bar.script_assign"
    bl_label = "Use Script"
    bl_options = {'INTERNAL'}

    file: StringProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        key, slot = self.resolve(context)
        old = _spec_copy(key, slot) or {}
        spec = {"t": os.path.splitext(self.file)[0], "i": "B:FILE_SCRIPT", "script": self.file}
        if old.get("i") and "script" in old:
            spec["i"] = old["i"]
        for keep in ("c", "ht"):
            if keep in old:
                spec[keep] = old[keep]
        store.set_slot(key, slot, spec)
        _redraw_all(context)
        return {'FINISHED'}


class HR_CONTEXT_BAR_OT_script_edit(_SlotOperator, Operator):
    """Open this button's script in the Text Editor"""
    bl_idname = "hr_context_bar.script_edit"
    bl_label = "Edit Script"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        key, slot = self.resolve(context)
        spec = store.slot_spec(key, slot) or {}
        if "script" not in spec or not scripts.open_in_text_editor(context, spec["script"]):
            self.report({'WARNING'}, "Script not found")
            return {'CANCELLED'}
        return {'FINISHED'}


class HR_CONTEXT_BAR_OT_more(Operator):
    """Blender's right-click menu for what is selected"""
    bl_idname = "hr_context_bar.more"
    bl_label = "More"
    bl_options = {'INTERNAL'}

    def invoke(self, context, _event):
        menu = context_menu_for(key_from_context(context))
        if not menu:
            return {'CANCELLED'}
        with context.temp_override(region=main_region(context.area)):
            bpy.ops.wm.call_menu(name=menu)
        return {'FINISHED'}


class HR_CONTEXT_BAR_OT_move(Operator):
    """Drag to move the Context Bar (each editor type remembers where it was)"""
    bl_idname = "hr_context_bar.move"
    bl_label = "Move Context Bar"
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        self.editor = context.space_data.type
        self.start_pos = store.position(self.editor)
        self.start_mouse = (event.mouse_x, event.mouse_y)
        region = main_region(context.area)
        self.limit = (region.width, region.height) if region else (4000, 4000)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    @staticmethod
    def _scale(context):
        prefs = context.preferences
        return prefs.system.ui_scale or prefs.view.ui_scale or 1.0

    def modal(self, context, event):
        if event.type == 'MOUSEMOVE':
            scale = self._scale(context)
            x = self.start_pos[0] + (event.mouse_x - self.start_mouse[0]) / scale
            y = self.start_pos[1] - (event.mouse_y - self.start_mouse[1]) / scale
            x = min(max(0, x), max(0, self.limit[0] / scale - 60))
            y = min(max(0, y), max(0, self.limit[1] / scale - 30))
            store.set_position(self.editor, (x, y), write=False)
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if event.type in {'LEFTMOUSE', 'RET', 'NUMPAD_ENTER'} and event.value == 'RELEASE':
            store.save()
            return {'FINISHED'}
        if event.type in {'ESC', 'RIGHTMOUSE'}:
            store.set_position(self.editor, self.start_pos)
            context.area.tag_redraw()
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}


classes = (
    HR_CONTEXT_BAR_OT_run,
    HR_CONTEXT_BAR_OT_store,
    HR_CONTEXT_BAR_OT_pick,
    HR_CONTEXT_BAR_OT_add,
    HR_CONTEXT_BAR_OT_rename,
    HR_CONTEXT_BAR_OT_toggle_text,
    HR_CONTEXT_BAR_OT_remove,
    HR_CONTEXT_BAR_OT_reset,
    HR_CONTEXT_BAR_OT_icons,
    HR_CONTEXT_BAR_OT_set_icon,
    HR_CONTEXT_BAR_OT_set_color,
    HR_CONTEXT_BAR_OT_paste_svg,
    HR_CONTEXT_BAR_OT_page,
    HR_CONTEXT_BAR_OT_open_folder,
    HR_CONTEXT_BAR_OT_script_new,
    HR_CONTEXT_BAR_OT_script_assign,
    HR_CONTEXT_BAR_OT_script_edit,
    HR_CONTEXT_BAR_OT_more,
    HR_CONTEXT_BAR_OT_move,
)
