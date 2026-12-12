# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_paint_layers. What the Layers editor shows: a Photoshop-like layer list for the active
# object's active material, on top of Ucupaint. The editor itself is C++
# (source/blender/editors/space_hr_layers/); everything inside it is drawn here.

import bpy
from bpy.props import EnumProperty
from bpy.types import Header, Operator, Panel, UIList

from . import engine

SPACE = 'BREW_LAYERS'

_FALLBACK_ICONS = {
    'GROUP': 'FILE_FOLDER',
    'VCOL': 'GROUP_VCOL',
    'BACKGROUND': 'IMAGE_BACKGROUND',
}


def _yp_node(context):
    """Ucupaint's layer node of the active material, or None."""
    common = engine.common()
    if common is None or context.object is None:
        return None
    try:
        return common.get_active_ypaint_node()
    except Exception:
        return None


def _active_layer(yp):
    if 0 <= yp.active_layer_index < len(yp.layers):
        return yp.layers[yp.active_layer_index]
    return None


def _color_channel(layer):
    """The layer's Color channel (blend mode lives there), or None.
    Ucupaint's own helper finds it only through an Alpha channel, which Start Layers leaves out
    (Color only), so fall back to the layer channel of the first RGB channel of the material."""
    common = engine.common()
    try:
        color_ch, _alpha_ch = common.get_layer_color_alpha_ch_pairs(layer)
        if color_ch is not None:
            return color_ch
        channels = layer.id_data.yp.channels
        for i, root_ch in enumerate(channels):
            if root_ch.type == 'RGB' and i < len(layer.channels):
                return layer.channels[i]
    except Exception:
        pass
    return None


def _layer_image(layer):
    if layer.type != 'IMAGE':
        return None
    try:
        source = engine.common().get_layer_source(layer)
        return source.image if source else None
    except Exception:
        return None


def _mask_image(mask):
    if mask.type != 'IMAGE':
        return None
    try:
        source = engine.common().get_mask_source(mask)
        return source.image if source else None
    except Exception:
        return None


def _with_popups_skipped(op_call):
    """Run a Ucupaint operator without its options dialog (Shift still shows it), so a button
    acts at once like in Photoshop."""
    prefs = None
    name = engine.module_name()
    try:
        prefs = bpy.context.preferences.addons[name].preferences
    except (KeyError, TypeError, AttributeError):
        pass
    old = getattr(prefs, "skip_property_popups", None)
    if prefs is not None and old is not None:
        prefs.skip_property_popups = True
    try:
        result = op_call()
    finally:
        if prefs is not None and old is not None:
            prefs.skip_property_popups = old
    # With Shift, Ucupaint opens its options dialog and returns RUNNING_MODAL. Our wrapper has no
    # modal handler, so it must end here (the dialog runs Ucupaint's operator on OK, with its
    # own undo step); returning RUNNING_MODAL would leave the wrapper operator dangling.
    if 'RUNNING_MODAL' in result:
        return {'CANCELLED'}
    return result


# ---------------------------------------------------------------------------
# Operators (thin wrappers around Ucupaint's)

class BREW_LAYERS_OT_start(Operator):
    bl_idname = "brew_layers.start"
    bl_label = "Start Layers"
    bl_description = "Set up paint layers on the active material (Color only)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return engine.module_name() is not None and context.object is not None

    def invoke(self, context, event):
        return _with_popups_skipped(lambda: bpy.ops.wm.y_quick_ypaint_node_setup(
            'INVOKE_DEFAULT', enable_color=True, enable_alpha=False, enable_ao=False,
            enable_metallic=False, enable_roughness=False, enable_emission=False,
            enable_height=False, enable_normal=False))


class BREW_LAYERS_OT_new(Operator):
    bl_idname = "brew_layers.new"
    bl_label = "New Layer"
    bl_description = "Add a layer above the active one (Shift: show options)"
    bl_options = {'REGISTER', 'UNDO'}

    type: EnumProperty(items=(
        ('IMAGE', "Paint Layer", "Empty layer to paint on", 'BRUSH_DATA', 0),
        ('COLOR', "Fill Layer", "Solid color; add a mask to paint where it shows", 'COLOR', 1),
        ('GROUP', "Group", "Folder for layers", 'FILE_FOLDER', 2),
    ))

    @classmethod
    def description(cls, context, properties):
        return {
            'IMAGE': "New paint layer (Shift: show options)",
            'COLOR': "New fill layer: one color; add a mask to paint where it shows "
                     "(Shift: show options)",
            'GROUP': "New group (Shift: show options)",
        }[properties.type]

    @classmethod
    def poll(cls, context):
        return _yp_node(context) is not None

    def invoke(self, context, event):
        return _with_popups_skipped(lambda: bpy.ops.wm.y_new_layer('INVOKE_DEFAULT', type=self.type))


class BREW_LAYERS_OT_add_mask(Operator):
    bl_idname = "brew_layers.add_mask"
    bl_label = "Add Mask"
    bl_description = "Add a white mask to the active layer; paint black to hide (Shift: show options)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        node = _yp_node(context)
        return node is not None and _active_layer(node.node_tree.yp) is not None

    def invoke(self, context, event):
        return _with_popups_skipped(lambda: bpy.ops.wm.y_new_layer_mask(
            'INVOKE_DEFAULT', type='IMAGE', color_option='WHITE'))


class BREW_LAYERS_OT_remove(Operator):
    bl_idname = "brew_layers.remove"
    bl_label = "Delete Layer"
    bl_description = "Delete the active layer (asks first if it has unsaved paint)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        node = _yp_node(context)
        return node is not None and _active_layer(node.node_tree.yp) is not None

    def invoke(self, context, event):
        return _with_popups_skipped(lambda: bpy.ops.wm.y_remove_layer('INVOKE_DEFAULT'))


# ---------------------------------------------------------------------------
# Layer list

class BREW_LAYERS_UL_layers(UIList):
    """One row per layer, like Photoshop: eye, thumbnail, mask thumbnails, name."""

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        layer = item
        common = engine.common()
        row = layout.row(align=True)

        row.prop(layer, "enable", text="", emboss=False,
                 icon='HIDE_OFF' if layer.enable else 'HIDE_ON')

        if layer.parent_idx != -1 and common is not None:
            try:
                depth = common.get_layer_depth(layer)
            except Exception:
                depth = 1
            for _i in range(depth):
                row.label(text="", icon='BLANK1')

        content = row.row(align=True)
        content.active = layer.enable

        masks = [m for m in layer.masks if m.enable]
        editing_mask = next((m for m in masks if m.active_edit), None)

        # Layer thumbnail. Clicking it while a mask is being painted goes back to the layer.
        thumb = content.row(align=True)
        thumb.active = editing_mask is None
        image = _layer_image(layer)
        if layer.type == 'COLOR':
            try:
                source = common.get_layer_source(layer)
                swatch = thumb.row(align=True)
                swatch.ui_units_x = 1.2
                swatch.prop(source.outputs[0], "default_value", text="")
            except Exception:
                thumb.label(text="", icon='COLOR')
        elif editing_mask is not None:
            if image is not None:
                thumb.prop(editing_mask, "active_edit", text="", emboss=False,
                           icon_value=layout.icon(image))
            else:
                thumb.prop(editing_mask, "active_edit", text="", emboss=False,
                           icon=_FALLBACK_ICONS.get(layer.type, 'TEXTURE'))
        elif image is not None:
            thumb.label(text="", icon_value=layout.icon(image))
        else:
            thumb.label(text="", icon=_FALLBACK_ICONS.get(layer.type, 'TEXTURE'))

        # Mask thumbnails: click one to paint on that mask.
        for mask in masks:
            mrow = content.row(align=True)
            mrow.active = mask.active_edit
            mask_image = _mask_image(mask)
            if mask_image is not None:
                mrow.prop(mask, "active_edit", text="", emboss=False,
                          icon_value=layout.icon(mask_image))
            else:
                mrow.prop(mask, "active_edit", text="", emboss=False, icon='MOD_MASK')

        content.prop(layer, "name", text="", emboss=False)


# ---------------------------------------------------------------------------
# Editor contents

class BREW_LAYERS_HT_header(Header):
    bl_space_type = SPACE

    def draw(self, context):
        layout = self.layout
        layout.template_header()
        obj = context.object
        mat = obj.active_material if obj is not None else None
        if obj is not None:
            layout.label(text=obj.name, icon='OBJECT_DATA')
        if mat is not None:
            layout.label(text=mat.name, icon='MATERIAL')
        layout.separator_spacer()


class BREW_LAYERS_PT_layers(Panel):
    bl_space_type = SPACE
    bl_region_type = 'WINDOW'
    bl_label = "Layers"
    bl_options = {'HIDE_HEADER'}

    def draw(self, context):
        layout = self.layout
        state = engine.status()

        if state == 'CHECKING':
            layout.label(text="Starting Ucupaint...", icon='SORTTIME')
            return
        if state == 'DOWNLOADING':
            layout.label(text="Downloading Ucupaint {}...".format(engine.UCUPAINT_VERSION),
                         icon='IMPORT')
            return
        if state == 'ERROR':
            col = layout.column()
            col.label(text="Ucupaint is not available.", icon='ERROR')
            col.label(text=engine.error_text())
            col.operator("brew_layers.retry", icon='FILE_REFRESH')
            return

        obj = context.object
        if obj is None:
            layout.label(text="Select an object to see its layers.", icon='INFO')
            return

        node = _yp_node(context)
        if node is None:
            col = layout.column()
            col.label(text="No paint layers on this material yet.", icon='INFO')
            col.operator("brew_layers.start", icon='ADD')
            return

        yp = node.node_tree.yp
        layer = _active_layer(yp)

        # Active layer: blend mode and opacity (Photoshop puts them above the list).
        row = layout.row(align=True)
        if layer is not None:
            color_ch = _color_channel(layer)
            if color_ch is not None:
                sub = row.row(align=True)
                sub.prop(color_ch, "blend_type", text="")
            row.prop(layer, "intensity_value", text="Opacity", slider=True)
        else:
            row.label(text="")

        layout.template_list("BREW_LAYERS_UL_layers", "", yp, "layers", yp, "active_layer_index",
                             rows=8)

        row = layout.row(align=True)
        row.operator("brew_layers.new", text="", icon='ADD').type = 'IMAGE'
        row.operator("brew_layers.new", text="", icon='COLOR').type = 'COLOR'
        row.operator("brew_layers.new", text="", icon='FILE_FOLDER').type = 'GROUP'
        row.operator("brew_layers.add_mask", text="", icon='MOD_MASK')
        row.separator()
        row.operator("wm.y_move_layer", text="", icon='TRIA_UP').direction = 'UP'
        row.operator("wm.y_move_layer", text="", icon='TRIA_DOWN').direction = 'DOWN'
        row.separator_spacer()
        row.operator("brew_layers.remove", text="", icon='TRASH')


class BREW_LAYERS_OT_retry(Operator):
    bl_idname = "brew_layers.retry"
    bl_label = "Try Again"
    bl_description = "Download and enable Ucupaint again"

    def execute(self, context):
        engine.retry()
        return {'FINISHED'}


classes = (
    BREW_LAYERS_OT_start,
    BREW_LAYERS_OT_new,
    BREW_LAYERS_OT_add_mask,
    BREW_LAYERS_OT_remove,
    BREW_LAYERS_OT_retry,
    BREW_LAYERS_UL_layers,
    BREW_LAYERS_HT_header,
    BREW_LAYERS_PT_layers,
)
