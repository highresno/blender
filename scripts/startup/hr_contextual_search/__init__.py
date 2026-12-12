# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_contextual_search. Contextual Search: Alt+Space opens the F3 menu search (wide, menu
# path in gray, Blender's own icons) with a layer for what is under the mouse (contexts.py):
#
#   Before typing: your stars for this context, then what you use most here, the pro list for it
#   and the rows of its right-click menu (suggestions.py).
#   Typing: the normal F3 search, with stars first and equally good matches in the order you
#   use them here.
#   Ctrl+click or Ctrl+Enter stars or unstars a row for this context.
#
# Python sends the instructions through WindowManager["hr_contextual_search"]; a small C++ part
# (editors/interface/templates/interface_template_search_menu_hr.hh, hooks marked
# fork: hr_contextual_search in interface_template_search_menu.cc) reads them and calls
# wm.hr_contextual_search_pick when a row is chosen. See docs/features/hr_contextual_search.md.

import ast
import atexit
import time

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy.types import Operator

import hr_features

from . import contexts, suggestions, usage

FEATURE = "hr_contextual_search"
SPEC_PROP = "hr_contextual_search"
MIN_LEARNED = 1.5   # score a row needs to be shown as most used (about two recent uses)
MAX_SENT = 30       # learned and fallback rows sent to C++, which shows the first usable ones

# Learning skips these: clicks, views and drags that say nothing about what Magnus wants next.
LEARN_SKIP_MODULES = {"transform", "screen", "ed", "view2d", "ui", "view3d", "anim"}
LEARN_SKIP_NAMES = {"link", "translate_attach", "add_node", "item_activate", "item_openclose",
                    "item_drag_drop", "hide", "reveal"}


def _skip_learning(name):
    """Selecting, picking and hiding say nothing about what Magnus wants to do next."""
    return name in LEARN_SKIP_NAMES or "select" in name or name.endswith("_pick")


# Options kept in keys learned by the timer: the ones menus use to tell rows of one operator apart.
LEARN_ARGS = ("type", "action", "mode", "target")

_state = {"key": "", "refs": {}}
_seen_ops = None    # (pointer, bl_idname) of window_manager.operators already counted
_before = {}        # operator module -> context key at the previous tick (before it ran)
# Picks that wait until their operator shows up in window_manager.operators (it finished):
# [bl_idname, context key, item key, time]. Counted then, dropped after PICK_WAIT seconds.
_pending = []
PICK_WAIT = 120.0
addon_keymaps = []


def _window_region(area):
    if area is None:
        return None
    for region in area.regions:
        if region.type == 'WINDOW':
            return region
    return None


def _clean(text):
    return str(text).replace("\t", " ").replace("\n", " ")


def _exists(item_key):
    """False for an operator that is not registered (a feature switched off, an add-on gone)."""
    if item_key.startswith("prop:"):
        return True
    module, _, name = item_key.partition("(")[0].partition(".")
    try:
        getattr(getattr(bpy.ops, module), name).get_rna_type()
        return True
    except (AttributeError, KeyError, RuntimeError):
        return False


def _spec(context, key):
    """The instructions for the C++ side (format: interface_template_search_menu_hr.hh)."""
    lines = []
    for menu in suggestions.context_menus(key, context):
        lines.append("M\t" + menu)
    starred = usage.stars(key)
    for item in starred:
        label, icon = suggestions.label_icon(item) if _exists(item) else ("", "")
        lines.append("S\t{}\t{}\t{}".format(_clean(item), label, icon))
    used = usage.used(key)
    learned = [i for i in sorted(used, key=used.get, reverse=True)
               if used[i] >= MIN_LEARNED and i not in starred][:MAX_SENT]
    for item in learned:
        label, icon = suggestions.label_icon(item) if _exists(item) else ("", "")
        lines.append("L\t{}\t{}\t{}".format(_clean(item), label, icon))
    for item, label, icon in suggestions.starters(key):
        if _exists(item):
            lines.append("G\t{}\t{}\t{}".format(item, label, icon))
    # Shown only when nothing above and no context menu row fits (Properties, Text Editor ...).
    for item in usage.used_anywhere(MAX_SENT):
        label, icon = suggestions.label_icon(item) if _exists(item) else ("", "")
        lines.append("F\t{}\t{}\t{}".format(_clean(item), label, icon))
    for item, score in used.items():
        lines.append("W\t{}\t{:.3f}".format(_clean(item), score))
    return "\n".join(lines)


def _bl_idname(item_key):
    """"object.modifier_add(type='BEVEL')" -> "OBJECT_OT_modifier_add" ("" for settings)."""
    if item_key.startswith("prop:"):
        return ""
    module, _, name = item_key.partition("(")[0].partition(".")
    return "{}_OT_{}".format(module.upper(), name) if name else ""


def _bl_options(item_key):
    module, _, name = item_key.partition("(")[0].partition(".")
    try:
        return getattr(getattr(bpy.ops, module), name).bl_options
    except (AttributeError, KeyError, RuntimeError):
        return set()


def _reopen():
    refs = _state["refs"]
    try:
        override = {k: v for k, v in refs.items() if v is not None}
        with bpy.context.temp_override(**override):
            bpy.ops.wm.hr_contextual_search('INVOKE_DEFAULT')
    except Exception:
        hr_features.report_error(FEATURE)
    return None


class WM_OT_hr_contextual_search(Operator):
    """Search menus, with what fits the selection under the mouse first"""
    bl_idname = "wm.hr_contextual_search"
    bl_label = "Contextual Search"

    def invoke(self, context, _event):
        wm = context.window_manager
        try:
            key, _label = contexts.detect(context)
            area = context.area
            _state["key"] = key
            _state["refs"] = {"window": context.window, "area": area,
                              "region": _window_region(area)}
            wm[SPEC_PROP] = _spec(context, key)
        except Exception:
            hr_features.report_error(FEATURE)
            return {'CANCELLED'}
        try:
            result = bpy.ops.wm.search_menu('INVOKE_DEFAULT')
        finally:
            # Read and removed by the search itself; never leave it for a plain F3.
            if SPEC_PROP in wm:
                del wm[SPEC_PROP]
        # F3 lets the space bar through in the Text Editor, Python Console and text edit mode;
        # so does Alt+Space, instead of eating the key.
        return {'PASS_THROUGH'} if 'PASS_THROUGH' in result else {'FINISHED'}


class WM_OT_hr_contextual_search_pick(Operator):
    """Called by the search when a row is chosen: learn it, or toggle its star (Ctrl)"""
    bl_idname = "wm.hr_contextual_search_pick"
    bl_label = "Contextual Search Pick"
    bl_options = {'INTERNAL'}

    key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    star: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, _context):
        context_key = _state["key"]
        if not self.key or not context_key:
            return {'CANCELLED'}
        try:
            if self.star:
                starred, dropped = usage.toggle_star(context_key, self.key)
                if dropped:
                    label = suggestions.label_icon(dropped)[0] or dropped
                    self.report({'WARNING'}, "Starred here; {} stars is the most, so {} lost "
                                "its star".format(usage.MAX_STARS, label))
                else:
                    self.report({'INFO'}, "Starred here" if starred else "Star removed")
                bpy.app.timers.register(_reopen, first_interval=0.05)
                usage.save()
            else:
                idname = _bl_idname(self.key)
                if idname and 'REGISTER' in _bl_options(self.key):
                    # Counted when it has finished (a cancelled operator is not a use).
                    _pending.append((idname, context_key, self.key, time.time()))
                else:
                    usage.bump(context_key, self.key)
        except Exception:
            hr_features.report_error(FEATURE)
            return {'CANCELLED'}
        return {'FINISHED'}


class WM_OT_hr_contextual_search_run(Operator):
    """Run a suggested operator that no menu has"""
    bl_idname = "wm.hr_contextual_search_run"
    bl_label = "Run Suggestion"
    bl_options = {'INTERNAL'}

    key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, _context):
        try:
            call = ast.parse(self.key, mode='eval').body
            if isinstance(call, ast.Call):
                func, kwargs = call.func, {kw.arg: ast.literal_eval(kw.value) for kw in call.keywords}
            else:
                func, kwargs = call, {}
            if not (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name)):
                return {'CANCELLED'}
            op = getattr(getattr(bpy.ops, func.value.id), func.attr)
            if not op.poll():
                self.report({'WARNING'}, "Not available here")
                return {'CANCELLED'}
            op('INVOKE_DEFAULT', **kwargs)
        except Exception:
            hr_features.report_error(FEATURE)
            self.report({'ERROR'}, "Contextual Search could not run this, see Brew Features")
            return {'CANCELLED'}
        return {'FINISHED'}


class WM_OT_hr_contextual_search_forget(Operator):
    """Forget what was learned (stars stay)"""
    bl_idname = "wm.hr_contextual_search_forget"
    bl_label = "Forget Learning"
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, _context):
        try:
            usage.forget_learning()
        except Exception:
            hr_features.report_error(FEATURE)
            self.report({'ERROR'}, "Could not save, see Brew Features")
            return {'CANCELLED'}
        return {'FINISHED'}


class WM_OT_hr_contextual_search_unstar(Operator):
    """Remove this star (also one whose row no longer shows in the search)"""
    bl_idname = "wm.hr_contextual_search_unstar"
    bl_label = "Remove Star"
    bl_options = {'INTERNAL'}

    context_key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, _context):
        try:
            usage.unstar(self.context_key, self.key)
            usage.save()
        except Exception:
            hr_features.report_error(FEATURE)
            self.report({'ERROR'}, "Could not save, see Brew Features")
            return {'CANCELLED'}
        return {'FINISHED'}


# ---------------------------------------------------------------------------------------------
# Learning from everything else: window_manager.operators (Blender keeps the last 32 registered),
# only where the editor it ran in is certain (_context_keys).

def _key_of(op):
    module, _, name = op.bl_idname.partition("_OT_")
    if not name or module.lower() in LEARN_SKIP_MODULES or _skip_learning(name.lower()):
        return None
    # Only the option that tells menu rows apart (Add Modifier > Bevel). Other options are often
    # set by the operator itself, and a key with an option no menu row has is never shown.
    args = []
    try:
        for arg in LEARN_ARGS:
            prop = op.properties.bl_rna.properties.get(arg)
            if (prop is not None and prop.type == 'ENUM' and not prop.is_enum_flag
                    and op.properties.is_property_set(arg)):
                args.append("{}={!r}".format(arg, getattr(op.properties, arg)))
                break
    except Exception:
        args = []
    call = module.lower() + "." + name
    return call + ("(" + ", ".join(args) + ")" if args else "")


# Operator module -> the only editor it runs in. Modules used from several editors (OBJECT from
# the 3D View, Properties and Outliner; UV, IMAGE, WM ...) are not here: those are learned only
# when picked in the search, where the context is known.
LEARN_EDITORS = {
    "NODE": 'NODE_EDITOR', "OUTLINER": 'OUTLINER',
    "MESH": 'VIEW_3D', "CURVE": 'VIEW_3D', "CURVES": 'VIEW_3D', "ARMATURE": 'VIEW_3D',
    "POSE": 'VIEW_3D', "LATTICE": 'VIEW_3D', "MBALL": 'VIEW_3D', "FONT": 'VIEW_3D',
    "PARTICLE": 'VIEW_3D', "SCULPT": 'VIEW_3D', "GREASE_PENCIL": 'VIEW_3D',
    "GRAPH": 'GRAPH_EDITOR', "ACTION": 'DOPESHEET_EDITOR', "NLA": 'NLA_EDITOR',
    "SEQUENCER": 'SEQUENCE_EDITOR', "CLIP": 'CLIP_EDITOR',
}


def _context_keys():
    """{operator module: context key} for every module whose editor is certain right now: the
    editor type has exactly one area open (all windows). The timer keeps the keys of the previous
    tick, so an operator is filed under the context from before it ran (Delete still counts for
    "faces selected", Join for "2+ objects")."""
    areas = {}
    for window in bpy.context.window_manager.windows:
        if window.screen:
            for area in window.screen.areas:
                areas.setdefault(area.type, []).append((window, area))
    keys = {}
    by_editor = {}
    for module, editor in LEARN_EDITORS.items():
        found = areas.get(editor, ())
        if len(found) != 1:
            continue
        if editor not in by_editor:
            window, area = found[0]
            with bpy.context.temp_override(window=window, area=area, region=_window_region(area)):
                by_editor[editor] = contexts.detect(bpy.context)[0]
        keys[module] = by_editor[editor]
    return keys


def _learn_tick():
    global _seen_ops, _before
    try:
        ops = list(bpy.context.window_manager.operators)
        current = {(op.as_pointer(), op.bl_idname): op for op in ops}
        before = _before
        _before = _context_keys()
        if _seen_ops is None:
            _seen_ops = set(current)
            return 1.0
        new = [op for ident, op in current.items() if ident not in _seen_ops]
        _seen_ops = set(current)
        now = time.time()
        _pending[:] = [p for p in _pending if now - p[3] < PICK_WAIT]
        for op in new:
            mine = next((p for p in _pending if p[0] == op.bl_idname), None)
            if mine is not None:
                # Picked in the search: the use counts for the context it was picked in.
                _pending.remove(mine)
                usage.bump(mine[1], mine[2])
                continue
            item = _key_of(op)
            if item is None:
                continue
            module = op.bl_idname.partition("_OT_")[0]
            context_key = before.get(module) or _before.get(module)
            if context_key:
                # Without the selection count: it may have changed between the previous tick and
                # the operator. Lookups add this level in (usage.used).
                usage.bump(contexts.without_count(context_key), item)
        usage.save_soon()
    except Exception:
        hr_features.report_error(FEATURE)
    return 1.0


def _draw_settings(layout, _context):
    contexts_learned, starred = usage.counts()
    col = layout.column()
    col.label(text="Alt+Space: F3 search with what fits the selection first.")
    col.label(text="Ctrl+click a row to star it there.")
    col.label(text="{} starred rows, use learned in {} contexts.".format(starred, contexts_learned))
    col.operator(WM_OT_hr_contextual_search_forget.bl_idname)
    # Every star, so one whose row no longer shows in the search (menu changed, add-on gone)
    # can still be removed.
    all_stars = usage.all_stars()
    if all_stars:
        col.separator()
        col.label(text="Stars:")
        for context_key, items in all_stars:
            for item in items:
                row = col.row(align=True)
                label = suggestions.label_icon(item)[0] or item
                row.label(text=label, icon='SOLO_ON')
                row.label(text=contexts.describe(context_key))
                op = row.operator(WM_OT_hr_contextual_search_unstar.bl_idname, text="",
                                  icon='X', emboss=False)
                op.context_key = context_key
                op.key = item


classes = (
    WM_OT_hr_contextual_search,
    WM_OT_hr_contextual_search_pick,
    WM_OT_hr_contextual_search_run,
    WM_OT_hr_contextual_search_forget,
    WM_OT_hr_contextual_search_unstar,
)


def _save_at_quit():
    try:
        usage.save()
    except Exception:
        pass


def _register():
    global _seen_ops
    for cls in classes:
        bpy.utils.register_class(cls)
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name="Window", space_type='EMPTY', region_type='WINDOW')
        kmi = km.keymap_items.new(WM_OT_hr_contextual_search.bl_idname, 'SPACE', 'PRESS', alt=True)
        addon_keymaps.append((km, kmi))
    _seen_ops = None
    _before.clear()
    bpy.app.timers.register(_learn_tick, first_interval=1.0, persistent=True)
    atexit.register(_save_at_quit)


def _unregister():
    atexit.unregister(_save_at_quit)
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()
    if bpy.app.timers.is_registered(_learn_tick):
        bpy.app.timers.unregister(_learn_tick)
    try:
        usage.save()
    except OSError:
        pass
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


register, unregister = hr_features.gate("hr_contextual_search", _register, _unregister,
                                        draw_settings=_draw_settings)
