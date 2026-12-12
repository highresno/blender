# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_keymap_tweaks. Ctrl+Space opens the F3 search; Alt+Space maximizes the area.
# See docs/features/hr_keymap_tweaks.md.

import bpy

import hr_features

# (keymap name, space type, operator, key modifiers), all on the space bar.
# Add-on keymap items come before Blender's own items in the same keymap, so the Ctrl+Space
# rows here hide "Toggle Maximize Area" on Ctrl+Space in "Screen" (F3 still searches).
# Text and Console get their own rows: there Alt+Space would otherwise type a space.
KEYS = (
    ("Screen", 'EMPTY', "wm.search_menu", {"ctrl": True}),
    ("Screen", 'EMPTY', "screen.screen_full_area", {"alt": True}),
    ("Text", 'TEXT_EDITOR', "wm.search_menu", {"ctrl": True}),
    ("Text", 'TEXT_EDITOR', "screen.screen_full_area", {"alt": True}),
    ("Console", 'CONSOLE', "wm.search_menu", {"ctrl": True}),
    ("Console", 'CONSOLE', "screen.screen_full_area", {"alt": True}),
)

_items = []


def _register():
    kc = bpy.context.window_manager.keyconfigs.addon
    if not kc:
        return  # Background mode: no key configuration.
    for km_name, space_type, idname, mods in KEYS:
        km = kc.keymaps.new(name=km_name, space_type=space_type)
        kmi = km.keymap_items.new(idname, 'SPACE', 'PRESS', **mods)
        _items.append((km, kmi))


def _unregister():
    for km, kmi in _items:
        try:
            km.keymap_items.remove(kmi)
        except Exception:
            hr_features.report_error("hr_keymap_tweaks")
    _items.clear()


register, unregister = hr_features.gate("hr_keymap_tweaks", _register, _unregister)
