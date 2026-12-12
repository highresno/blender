# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_context_bar. Drawing: the bar itself (a Header per editor for the C++ region type
# HR_CONTEXT_BAR), the entries in the right-click menu of its buttons, the "Context Bar"
# checkbox in each editor's View menu, the icon picker and the Brew Features settings.
# See docs/features/hr_context_bar.md.

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
from bpy.types import Header, Menu, Panel, PropertyGroup

from . import actions, icons, scripts, store
from .context import context_key, describe
from .ops import PICKER_PANEL, context_menu_for, key_from_context, slot_from_context

__all__ = ("register", "unregister", "draw_settings")


def _report(ex):
    import hr_features
    import traceback
    hr_features.report_error("hr_context_bar", traceback.format_exc())


# ---------------------------------------------------------------------------
# The bar

def _draw_bar(self, context):
    layout = self.layout
    try:
        key = context_key(context)
        slots = store.bar(key)
        polls = actions.slot_polls(context, slots)
        layout.operator("hr_context_bar.move", text="", icon='GRIP', emboss=False)
        shown = 0
        for i, (spec, _touched) in enumerate(slots):
            if spec is None:
                continue
            sub = layout.row(align=True)
            sub.context_string_set("hr_cb_slot", str(i))
            sub.context_string_set("hr_cb_key", key)
            actions.draw_slot(sub, context, i, spec, polls[i])
            shown += 1
        if shown == 0:
            sub = layout.row(align=True)
            sub.context_string_set("hr_cb_key", key)
            sub.operator("hr_context_bar.add", text="Add Button", icon='ADD')
        if context_menu_for(key):
            layout.operator("hr_context_bar.more", text="", icon='THREE_DOTS', emboss=False)
    except Exception as ex:
        layout.label(text="Context Bar error (see Brew Features)", icon='ERROR')
        _report(ex)


def _bar_poll(cls, context):
    return context.region is not None and context.region.type == 'HR_CONTEXT_BAR'


def _make_headers():
    out = []
    for editor in store.EDITORS:
        out.append(type(
            "HR_HT_context_bar_" + editor.lower(), (Header,), {
                "bl_space_type": editor,
                "bl_region_type": 'HR_CONTEXT_BAR',
                "bl_idname": "HR_HT_context_bar_" + editor.lower(),
                "poll": classmethod(_bar_poll),
                "draw": _draw_bar,
            }))
    return out


# ---------------------------------------------------------------------------
# Right-click on a button

class HR_MT_context_bar_scripts(Menu):
    bl_label = "Script"

    def draw(self, context):
        layout = self.layout
        slot = slot_from_context(context)
        key = key_from_context(context)
        spec = store.slot_spec(key, slot) or {}
        layout.operator("hr_context_bar.script_new", text="New Script...", icon='ADD')
        if "script" in spec:
            layout.operator("hr_context_bar.script_edit", text="Edit Script", icon='TEXT')
        files = scripts.list_scripts()
        if files:
            layout.separator()
            for file in files:
                props = layout.operator("hr_context_bar.script_assign",
                                        text=file[:-3], icon='FILE_SCRIPT')
                props.file = file
        layout.separator()
        layout.operator("hr_context_bar.open_folder", text="Open Scripts Folder",
                        icon='FILE_FOLDER').which = "scripts"


def _draw_button_menu(self, context):
    if getattr(context, "hr_cb_key", None) is None:
        return
    layout = self.layout
    try:
        key = key_from_context(context)
        slot = slot_from_context(context)
        layout.separator()
        layout.label(text="Context Bar: " + describe(key))
        if slot < 0:
            layout.operator("hr_context_bar.add", icon='ADD')
            return
        spec = store.slot_spec(key, slot) or {}
        layout.operator("hr_context_bar.pick", text="Choose Function...", icon='VIEWZOOM')
        layout.operator("hr_context_bar.rename", text="Rename...", icon='SORTALPHA')
        layout.operator("hr_context_bar.icons", text="Set Icon...", icon='IMAGE')
        layout.operator("hr_context_bar.toggle_text",
                        text="Show Text" if spec.get("ht") else "Hide Text",
                        icon='SYNTAX_OFF' if spec.get("ht") else 'SYNTAX_ON')
        layout.menu("HR_MT_context_bar_scripts", icon='FILE_SCRIPT')
        layout.separator()
        if any(s is None for s, _t in store.bar(key)):
            layout.operator("hr_context_bar.add", icon='ADD')
        layout.operator("hr_context_bar.remove", icon='REMOVE')
        if store.is_touched(key, slot):
            layout.operator("hr_context_bar.reset", icon='LOOP_BACK')
    except Exception as ex:
        _report(ex)


# ---------------------------------------------------------------------------
# Settings (window manager, not saved in files: values live in hr_context_bar.json)

def _editor_prop(editor):
    def get(_self):
        return store.editor_on(editor)

    def set_(_self, value):
        store.set_editor_on(editor, value)
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                area.tag_redraw()

    return BoolProperty(
        name="Context Bar",
        description="Show the floating Context Bar in this kind of editor (where the mouse is)",
        get=get, set=set_)


def _get_tint(_self):
    return bool(store.data().get("tint", True))


def _set_tint(_self, value):
    store.data()["tint"] = bool(value)
    store.save()


_SOURCES = (
    ('SUGGESTED', "Suggested", "Icons that fit the button text", 'LIGHT', 0),
    ('FAVORITES', "Favorites", "Icons you starred (Ctrl+click an icon)", 'SOLO_ON', 1),
    ('RECENT', "Recent", "Icons you used last", 'TIME', 2),
    ('B', "Blender", "Blender's own icons", 'BLENDER', 3),
    ('T', "Tabler", "Tabler Icons (MIT license)", 'BRUSHES_ALL', 4),
    ('U', "My Icons", "SVG files in your icon folder, and pasted SVGs", 'FILE_FOLDER', 5),
)


def _reset_page(self, _context):
    self.page = 0


def _make_settings_class():
    annotations = {
        "key": StringProperty(),
        "slot": IntProperty(default=-1),
        "search": StringProperty(name="Search", description="Search all icons by name and tag",
                                 options={'TEXTEDIT_UPDATE'}, update=_reset_page),
        "source": EnumProperty(name="Icons", items=_SOURCES, update=_reset_page),
        "group_b": StringProperty(update=_reset_page),
        "group_t": StringProperty(update=_reset_page),
        "filled": BoolProperty(name="Filled", description="Tabler's filled style",
                               update=_reset_page),
        "page": IntProperty(min=0),
        "padding": FloatProperty(
            name="Padding", description="Space around a pasted SVG (out of 16 icon pixels)",
            default=1.0, min=0.0, max=6.0, step=25),
        "keep_colors": BoolProperty(
            name="Keep Colors",
            description="Keep the pasted SVG's own colors (otherwise it is white, and can be tinted)"),
        "tint": BoolProperty(
            name="Icon Colors",
            description="Allow colored icons on Context Bar buttons (off: all Blender white)",
            get=_get_tint, set=_set_tint),
    }
    for editor in store.EDITORS:
        annotations["show_" + editor.lower()] = _editor_prop(editor)
    return type("HR_PG_context_bar", (PropertyGroup,), {"__annotations__": annotations})


HR_PG_context_bar = _make_settings_class()


class HR_OT_context_bar_group(bpy.types.Operator):
    bl_idname = "hr_context_bar.group"
    bl_label = "Icon Group"
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'SKIP_SAVE'})
    group: StringProperty(options={'SKIP_SAVE'})

    def execute(self, context):
        ui = context.window_manager.hr_context_bar_ui
        ui.source = self.source
        ui.search = ""
        if self.source == 'B':
            ui.group_b = self.group
        elif self.source == 'T':
            ui.group_t = self.group
        ui.page = 0
        return {'FINISHED'}


# View menus of each editor (Outliner: right-click › View).
_VIEW_MENUS = {
    'VIEW_3D': "VIEW3D_MT_view",
    'GRAPH_EDITOR': "GRAPH_MT_view",
    'OUTLINER': "OUTLINER_MT_context_menu_view",
    'IMAGE_EDITOR': "IMAGE_MT_view",
    'SEQUENCE_EDITOR': "SEQUENCER_MT_view",
    'TEXT_EDITOR': "TEXT_MT_view",
    'DOPESHEET_EDITOR': "DOPESHEET_MT_view",
    'NLA_EDITOR': "NLA_MT_view",
    'NODE_EDITOR': "NODE_MT_view",
    'CONSOLE': "CONSOLE_MT_view",
    'CLIP_EDITOR': "CLIP_MT_view",
    'SPREADSHEET': "SPREADSHEET_MT_view",
}


def _draw_view_menu(self, context):
    space = context.space_data
    if space is None or space.type not in store.SPACE_IDS:
        return
    layout = self.layout
    layout.separator()
    layout.prop(context.window_manager.hr_context_bar_ui, "show_" + space.type.lower())


# ---------------------------------------------------------------------------
# Icon picker

COLUMNS = 12
ROWS = 9
PER_PAGE = COLUMNS * ROWS


def _picker_refs(ui, spec):
    if ui.search.strip():
        return list(icons.search(ui.search.strip()))
    source = ui.source
    if source == 'SUGGESTED':
        return list(icons.suggest(spec.get("t", ""), limit=PER_PAGE))
    if source == 'FAVORITES':
        return list(store.data()["fav_icons"])
    if source == 'RECENT':
        return list(store.data()["recent_icons"])
    groups = icons.groups(source)
    if source == 'B':
        group = ui.group_b if ui.group_b in groups else (groups[0] if groups else "")
        return icons.group_refs('B', group)
    if source == 'T':
        group = ui.group_t if ui.group_t in groups else (groups[0] if groups else "")
        return icons.group_refs('T', group, ui.filled)
    return icons.group_refs('U', "")


class HR_PT_context_bar_icons(Panel):
    bl_idname = PICKER_PANEL
    bl_label = "Button Icon"
    bl_space_type = 'TOPBAR'
    bl_region_type = 'HEADER'
    bl_ui_units_x = 34

    def draw(self, context):
        try:
            self._draw(context)
        except Exception as ex:
            self.layout.label(text="Icon picker error (see Brew Features)", icon='ERROR')
            _report(ex)

    def _draw(self, context):
        layout = self.layout
        ui = context.window_manager.hr_context_bar_ui
        spec = store.slot_spec(ui.key, ui.slot)
        if spec is None:
            layout.label(text="No button selected")
            return

        # The button as it looks now (clicks apply at once; the bar shows it too).
        top = layout.row()
        top.label(text=spec.get("t", "") or " ", **icons.icon_kwargs(spec))
        top.prop(ui, "search", text="", icon='VIEWZOOM')

        split = layout.split(factor=0.24)
        left = split.column(align=True)
        for ident, name, _desc, icon, _n in _SOURCES[:3]:
            left.prop_enum(ui, "source", ident, icon=icon)
        left.separator()
        row = left.row(align=True)
        for ident, name, _desc, icon, _n in _SOURCES[3:]:
            row.prop_enum(ui, "source", ident, text=name)
        if ui.source in {'B', 'T'}:
            groups = icons.groups(ui.source)
            current = ui.group_b if ui.source == 'B' else ui.group_t
            if current not in groups and groups:
                current = groups[0]
            if ui.source == 'T':
                left.prop(ui, "filled")
            flow = left.grid_flow(columns=2 if len(groups) > 22 else 1, align=True)
            for group in groups:
                props = flow.operator("hr_context_bar.group", text=group, depress=(group == current))
                props.source = ui.source
                props.group = group
        elif ui.source == 'U':
            left.operator("hr_context_bar.open_folder", text="Open Icon Folder", icon='FILE_FOLDER')

        right = split.column()
        refs = _picker_refs(ui, spec)
        pages = max(1, (len(refs) + PER_PAGE - 1) // PER_PAGE)
        page = min(ui.page, pages - 1)
        shown = refs[page * PER_PAGE:(page + 1) * PER_PAGE]
        if not shown:
            right.label(text="No icons here" if not ui.search else "Nothing found")
        grid = right.grid_flow(row_major=True, columns=COLUMNS, even_columns=True, align=True)
        current = spec.get("i", "")
        for ref in shown:
            props = grid.operator("hr_context_bar.set_icon", text="", depress=(ref == current),
                                  **icons.ref_icon_kwargs(ref))
            props.ref = ref
        nav = right.row(align=True)
        nav.alignment = 'CENTER'
        sub = nav.row(align=True)
        sub.enabled = page > 0
        sub.operator("hr_context_bar.page", text="", icon='TRIA_LEFT').step = -1
        nav.label(text="%d / %d  (%d icons)" % (page + 1, pages, len(refs)))
        sub = nav.row(align=True)
        sub.enabled = page < pages - 1
        sub.operator("hr_context_bar.page", text="", icon='TRIA_RIGHT').step = 1
        right.label(text="Ctrl+click an icon to add it to Favorites", icon='INFO')

        layout.separator()
        row = layout.row(align=True)
        row.label(text="Color")
        color = spec.get("c", 0)
        row.operator("hr_context_bar.set_color", text="None", depress=(color == 0)).color = 0
        for i in range(1, 9):
            row.operator("hr_context_bar.set_color", text="", depress=(color == i),
                         icon='COLLECTION_COLOR_%02d' % i).color = i
        if not ui.tint:
            row = layout.row()
            row.prop(ui, "tint")

        row = layout.row(align=True)
        row.operator("hr_context_bar.paste_svg", icon='PASTEDOWN')
        row.prop(ui, "padding")
        row.prop(ui, "keep_colors", toggle=True)


# ---------------------------------------------------------------------------
# Brew Features row

def draw_settings(layout, context):
    ui = context.window_manager.hr_context_bar_ui
    col = layout.column()
    col.prop(ui, "tint")
    col.label(text="Show in:")
    flow = col.grid_flow(columns=3, even_columns=True)
    for editor in store.EDITORS:
        flow.prop(ui, "show_" + editor.lower(), text=_EDITOR_NAMES.get(editor, editor))
    row = col.row()
    row.operator("hr_context_bar.open_folder", text="Open Settings Folder",
                 icon='FILE_FOLDER').which = ""


_EDITOR_NAMES = {
    'VIEW_3D': "3D Viewport", 'GRAPH_EDITOR': "Graph Editor", 'OUTLINER': "Outliner",
    'IMAGE_EDITOR': "Image Editor", 'SEQUENCE_EDITOR': "Video Sequencer",
    'TEXT_EDITOR': "Text Editor", 'DOPESHEET_EDITOR': "Dope Sheet", 'NLA_EDITOR': "NLA",
    'NODE_EDITOR': "Node Editors", 'CONSOLE': "Python Console", 'CLIP_EDITOR': "Movie Clip",
    'SPREADSHEET': "Spreadsheet",
}


# ---------------------------------------------------------------------------

_headers = []
_classes = (HR_PG_context_bar, HR_OT_context_bar_group, HR_MT_context_bar_scripts,
            HR_PT_context_bar_icons)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.hr_context_bar_ui = bpy.props.PointerProperty(type=HR_PG_context_bar)
    _headers[:] = _make_headers()
    for cls in _headers:
        bpy.utils.register_class(cls)
    bpy.types.UI_MT_button_context_menu.append(_draw_button_menu)
    for menu in _VIEW_MENUS.values():
        menu_cls = getattr(bpy.types, menu, None)
        if menu_cls is not None:
            menu_cls.append(_draw_view_menu)


def unregister():
    for menu in _VIEW_MENUS.values():
        menu_cls = getattr(bpy.types, menu, None)
        if menu_cls is not None:
            menu_cls.remove(_draw_view_menu)
    bpy.types.UI_MT_button_context_menu.remove(_draw_button_menu)
    for cls in reversed(_headers):
        bpy.utils.unregister_class(cls)
    _headers.clear()
    del bpy.types.WindowManager.hr_context_bar_ui
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
