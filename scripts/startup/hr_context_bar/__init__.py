# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_context_bar. Context Bar: a floating bar with 8 buttons that follows what is
# selected (editor, mode, type, one or more selected). Start buttons for each context, which
# Magnus replaces with his own (F3 pick, own scripts, icons from Blender/Tabler/own SVG).
# The floating region is C++ (editors/screen/hr_context_bar.cc). See
# docs/features/hr_context_bar.md.

import bpy
from bpy.app.handlers import persistent

import hr_features

from . import icons, ops, store, ui


def _sync():
    try:
        store.sync_window_managers()
    except Exception:
        hr_features.report_error("hr_context_bar")
    return None


@persistent
def _load_post(_dummy):
    _sync()


def _register():
    icons.load()
    for cls in ops.classes:
        bpy.utils.register_class(cls)
    ui.register()
    bpy.app.handlers.load_post.append(_load_post)
    # bpy.data is not ready while startup scripts register.
    bpy.app.timers.register(_sync, first_interval=0.0)


def _unregister():
    if _load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_load_post)
    if bpy.app.timers.is_registered(_sync):
        bpy.app.timers.unregister(_sync)
    store.clear_window_managers()
    ui.unregister()
    for cls in reversed(ops.classes):
        bpy.utils.unregister_class(cls)
    icons.unload()
    store.forget()


register, unregister = hr_features.gate("hr_context_bar", _register, _unregister,
                                        draw_settings=ui.draw_settings)
