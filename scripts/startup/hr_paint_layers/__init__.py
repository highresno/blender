# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_paint_layers. Paint Layers: the Layers editor (Editor Type menu) shows the active
# material's paint layers like Photoshop, on top of Ucupaint, which Brew downloads (pinned
# version) the first time. See docs/features/hr_paint_layers.md.

import bpy

import hr_features

from . import engine, ui


def _register():
    for cls in ui.classes:
        bpy.utils.register_class(cls)
    engine.start()


def _unregister():
    engine.stop()
    for cls in reversed(ui.classes):
        if "bl_rna" in cls.__dict__:
            bpy.utils.unregister_class(cls)


def _draw_settings(layout, context):
    row = layout.row()
    state = engine.status()
    if state == 'READY':
        ours = engine.module_name() == engine.MODULE and engine.installed_by_brew()
        row.label(text="Ucupaint: {} ({})".format(
            engine.module_name(), engine.UCUPAINT_VERSION if ours else "installed by you"),
            icon='CHECKMARK')
    elif state == 'ERROR':
        row.label(text="Ucupaint: " + engine.error_text(), icon='ERROR')
        row.operator("brew_layers.retry", text="", icon='FILE_REFRESH')
    else:
        row.label(text="Ucupaint: {}".format(state.title()), icon='SORTTIME')


register, unregister = hr_features.gate("hr_paint_layers", _register, _unregister,
                                        draw_settings=_draw_settings)
