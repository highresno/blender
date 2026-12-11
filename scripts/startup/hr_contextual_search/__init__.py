# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_contextual_search. Contextual Search: Alt+Space opens Blender's search box at the
# mouse. The context is the editor under the mouse and what is selected there (contexts.py).
# Empty, it shows only the rows Magnus starred for this context. Typing searches everything
# (operators that work here, settings, objects, materials, workspaces, recent files, Brew
# features): starred rows first, then equally good matches in the order he uses them here.
# Ctrl+click or Ctrl+Enter stars or unstars a row for this context.
#
# A small C++ change in editors/interface/interface.cc (marked fork: hr_contextual_search) reads
# the row identifiers ("@" starred, "@-" only when empty, "<weight>_" ranking) and passes Ctrl
# and Shift to the operator's hr_modifier property.
# See docs/features/hr_contextual_search.md.

import time

import bpy
from bpy.props import EnumProperty, IntProperty, StringProperty
from bpy.types import Operator

import hr_features

from . import catalog, contexts, usage

FEATURE = "hr_contextual_search"
STAR = "\u2605 "

# Learning skips these: clicks, views and drags that say nothing about what Magnus wants next.
LEARN_SKIP_MODULES = {"transform", "screen", "ed", "view2d", "ui", "view3d", "anim"}
LEARN_SKIP_NAMES = {"select", "select_all", "select_box", "select_circle", "select_lasso",
                    "select_mode", "link", "translate_attach", "add_node", "hr_contextual_search",
                    "item_activate", "item_openclose", "item_drag_drop"}

_items = [("@-none", "Nothing here", "", 'NONE', 0)]  # Kept alive: Blender reads the strings later.
_actions = {}       # enum identifier -> item id
_state = {"key": "", "refs": {}}
_seen_ops = None    # pointers of window_manager.operators already counted
_ran_by_us = []     # (bl_idname, time) of operators this search ran itself
addon_keymaps = []


def _window_region(area):
    if area is None:
        return None
    for region in area.regions:
        if region.type == 'WINDOW':
            return region
    return None


def _display(label, shortcut):
    label = label.replace("|", "/")
    return label + ("|" + shortcut if shortcut else "")


def _shortcut_for(item_id, keys):
    if item_id.startswith("op:"):
        return keys.get(item_id[3:].partition("?")[0], "")
    return ""


def _build(context):
    """Make the rows for this open (identifiers: see the header)."""
    global _items
    key, label = contexts.detect(context)
    area = context.area
    refs = {"window": context.window, "area": area, "region": _window_region(area)}
    _state["key"], _state["refs"] = key, refs
    editor = area.type if area else 'EMPTY'
    keys = catalog.shortcuts(context, editor)
    starred = [i for i in usage.stars(key) if catalog.exists(i, refs)]

    rows = []        # (identifier prefix, item id, label, icon, shortcut)
    names = set()

    def unique(text, hint):
        if text in names:
            text = "{} ({})".format(text, hint)
        n = 2
        base = text
        while text in names:
            text = "{} {}".format(base, n)
            n += 1
        names.add(text)
        return text

    def weight(item_id):
        return "{}_".format(min(999999, int(usage.score(key, item_id) * 1000)))

    for item_id in starred:
        rows.append(("@", item_id, unique(STAR + catalog.label_of(item_id, refs), "Starred"),
                     _icon_of(item_id), _shortcut_for(item_id, keys)))
    if not starred:
        rows.append(("@-", "", "{}: type to search, Ctrl+click stars a row here".format(label),
                     'INFO', ""))
    taken = set(starred)

    for spec in catalog.operator_specs(editor):
        item_id = "op:" + spec
        if item_id in taken or not catalog.op_ok(spec):
            continue
        module, name, _props = catalog.parse_op(spec)
        text = catalog.op_name(module, name)
        if text:
            rows.append((weight(item_id), item_id, unique(text, module.title()),
                         catalog.op_icon(spec), keys.get(spec, "")))
    for item_id, text, icon in catalog.setting_items(refs) + catalog.data_items(context):
        if item_id not in taken:
            rows.append((weight(item_id), item_id, unique(text, "Data"), icon, ""))

    items = []
    _actions.clear()
    for number, (prefix, item_id, text, icon, shortcut) in enumerate(rows):
        identifier = prefix + str(number)
        items.append((identifier, _display(text, shortcut), item_id, catalog.valid_icon(icon),
                      number))
        _actions[identifier] = item_id
    _items = items or [("@-none", "Nothing here", "", 'NONE', 0)]


def _icon_of(item_id):
    kind, _, rest = item_id.partition(":")
    if kind == "op":
        return catalog.op_icon(rest)
    if kind == "set":
        return catalog.ROOT_ICONS.get(rest.partition(":")[0], 'PROPERTIES')
    if kind == "obj":
        ob = bpy.data.objects.get(rest)
        return catalog.object_icon(ob) if ob else 'OBJECT_DATA'
    return {"mat": 'MATERIAL', "ws": 'WORKSPACE', "file": 'FILE_BLEND',
            "feat": 'EXPERIMENTAL'}.get(kind, 'NONE')


def _enum_items(_self, _context):
    return _items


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
    """Search what fits the selection first, then everything"""
    bl_idname = "wm.hr_contextual_search"
    bl_label = "Contextual Search"
    bl_property = "item"

    item: EnumProperty(items=_enum_items, options={'SKIP_SAVE'})
    # Set by the C++ search box: 1 = Ctrl held, 2 = Shift held.
    hr_modifier: IntProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, _event):
        try:
            _build(context)
        except Exception:
            hr_features.report_error(FEATURE)
            return {'CANCELLED'}
        context.window_manager.invoke_search_popup(self)
        return {'RUNNING_MODAL'}

    def execute(self, _context):
        item_id = _actions.get(self.item)
        if not item_id:
            return {'CANCELLED'}
        key = _state["key"]
        try:
            if self.hr_modifier & 1:
                starred = usage.toggle_star(key, item_id)
                self.report({'INFO'}, "Starred here" if starred else "Star removed")
                bpy.app.timers.register(_reopen, first_interval=0.05)
            else:
                usage.bump(key, item_id)
                if item_id.startswith("op:"):
                    module, name, _props = catalog.parse_op(item_id[3:])
                    _ran_by_us.append(("{}_OT_{}".format(module.upper(), name), time.time()))
                catalog.run(item_id, _state["refs"], self.report)
            usage.save()
        except Exception:
            hr_features.report_error(FEATURE)
            self.report({'ERROR'}, "Contextual Search failed, see Brew Features")
            return {'CANCELLED'}
        return {'FINISHED'}


class WM_OT_hr_contextual_search_edit(Operator):
    """Change one setting"""
    bl_idname = "wm.hr_contextual_search_edit"
    bl_label = "Edit Setting"
    bl_options = {'INTERNAL'}

    root: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    path: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, _event):
        return context.window_manager.invoke_popup(self, width=320)

    def draw(self, _context):
        owner, attr = catalog.resolve(self.root, self.path, _state["refs"])
        if owner is None:
            self.layout.label(text="Not available here")
        else:
            self.layout.prop(owner, attr)

    def execute(self, _context):
        return {'FINISHED'}


class WM_OT_hr_contextual_search_forget(Operator):
    """Forget how often rows were used (stars stay)"""
    bl_idname = "wm.hr_contextual_search_forget"
    bl_label = "Forget Learning"
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, _context):
        usage.forget_learning()
        return {'FINISHED'}


# ---------------------------------------------------------------------------------------------
# Learning: read window_manager.operators (Blender keeps the last 32 registered ones).

def _spec_of(op):
    module, _, name = op.bl_idname.partition("_OT_")
    if not name:
        return None
    spec = module.lower() + "." + name
    if module.lower() in LEARN_SKIP_MODULES or name in LEARN_SKIP_NAMES:
        return None
    if not catalog.op_fn(module.lower(), name):
        return None
    props = []
    try:
        for prop in op.properties.bl_rna.properties:
            if (prop.type == 'ENUM' and not prop.is_enum_flag
                    and op.properties.is_property_set(prop.identifier)):
                props.append("{}={}".format(prop.identifier, getattr(op.properties, prop.identifier)))
            if len(props) >= 2:
                break
    except Exception:
        props = []
    return spec + ("?" + "&".join(props) if props else "")


def _key_for(module):
    context = bpy.context
    window = context.window or (context.window_manager.windows[0]
                                if context.window_manager.windows else None)
    if window is None:
        return None
    editor = {"NODE": 'NODE_EDITOR', "OUTLINER": 'OUTLINER'}.get(module, 'VIEW_3D')
    for area in window.screen.areas:
        if area.type == editor:
            with context.temp_override(window=window, area=area, region=_window_region(area)):
                return contexts.detect(bpy.context)[0]
    return None


def _learn_tick():
    global _seen_ops
    try:
        ops = list(bpy.context.window_manager.operators)
        current = {op.as_pointer(): op for op in ops}
        if _seen_ops is None:
            _seen_ops = set(current)
            return 1.0
        new = [op for pointer, op in current.items() if pointer not in _seen_ops]
        _seen_ops = set(current)
        now = time.time()
        _ran_by_us[:] = [(i, t) for i, t in _ran_by_us if now - t < 5.0]
        for op in new:
            mine = next((r for r in _ran_by_us if r[0] == op.bl_idname), None)
            if mine is not None:
                _ran_by_us.remove(mine)
                continue
            spec = _spec_of(op)
            if spec is None:
                continue
            key = _key_for(op.bl_idname.partition("_OT_")[0])
            if key:
                usage.bump(key, "op:" + spec)
        usage.save()
    except Exception:
        hr_features.report_error(FEATURE)
    return 1.0


def _warm():
    try:
        catalog.warm()
    except Exception:
        hr_features.report_error(FEATURE)
    return None


def _draw_settings(layout, _context):
    contexts_learned, starred = usage.counts()
    col = layout.column()
    col.label(text="Alt+Space: search for what is under the mouse. Ctrl+click stars a row there.")
    col.label(text="{} starred rows, ranking learned in {} contexts.".format(starred, contexts_learned))
    col.operator(WM_OT_hr_contextual_search_forget.bl_idname)


classes = (
    WM_OT_hr_contextual_search,
    WM_OT_hr_contextual_search_edit,
    WM_OT_hr_contextual_search_forget,
)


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
    bpy.app.timers.register(_learn_tick, first_interval=1.0, persistent=True)
    bpy.app.timers.register(_warm, first_interval=3.0)


def _unregister():
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()
    for fn in (_learn_tick, _warm):
        if bpy.app.timers.is_registered(fn):
            bpy.app.timers.unregister(fn)
    try:
        usage.save()
    except OSError:
        pass
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


register, unregister = hr_features.gate("hr_contextual_search", _register, _unregister,
                                        draw_settings=_draw_settings)
