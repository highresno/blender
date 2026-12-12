# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_context_bar. Magnus's own scripts for buttons: .py files in
# <config>/hr_context_bar/scripts. A script defines run(context) (or is run top to bottom).
# The same script can sit on many buttons. Edited in Blender's Text Editor; unsaved edits there
# are used too. See docs/features/hr_context_bar.md.

import os
import re

import bpy

from . import store

__all__ = ("folder", "list_scripts", "new_script", "open_in_text_editor", "run")

TEMPLATE = '''# Context Bar script "{name}".
# run(context) is called when you press the button. context is the editor the bar is in.
import bpy


def run(context):
    for ob in context.selected_objects:
        print(ob.name)
'''


def folder():
    return store.config_dir("scripts")


def list_scripts():
    try:
        return sorted(f for f in os.listdir(folder()) if f.endswith(".py"))
    except OSError:
        return []


def _safe_name(name):
    name = re.sub(r"[^A-Za-z0-9 _\-]+", "", name).strip() or "Script"
    return name


def new_script(name):
    """Create a new script file (unique name), return its file name."""
    base = _safe_name(name)
    file = base + ".py"
    n = 2
    while os.path.exists(os.path.join(folder(), file)):
        file = "%s %d.py" % (base, n)
        n += 1
    with open(os.path.join(folder(), file), "w", encoding="utf-8") as f:
        f.write(TEMPLATE.format(name=base))
    return file


def _text_for(file, load=False):
    path = os.path.normcase(os.path.abspath(os.path.join(folder(), file)))
    for text in bpy.data.texts:
        if text.filepath and os.path.normcase(os.path.abspath(bpy.path.abspath(text.filepath))) == path:
            return text
    if load and os.path.exists(path):
        return bpy.data.texts.load(path)
    return None


def open_in_text_editor(context, file):
    """Show the script in a Text Editor (an open one, or a new window)."""
    text = _text_for(file, load=True)
    if text is None:
        return False
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'TEXT_EDITOR':
                area.spaces.active.text = text
                area.tag_redraw()
                return True
    windows_before = set(context.window_manager.windows[:])
    bpy.ops.wm.window_new()
    new = [w for w in context.window_manager.windows if w not in windows_before]
    if not new:
        return False
    areas = sorted(new[0].screen.areas, key=lambda a: a.width * a.height)
    area = areas[-1]
    area.type = 'TEXT_EDITOR'
    area.spaces.active.text = text
    return True


def run(context, file):
    """Run a script. Returns an error text or ''."""
    text = _text_for(file)
    if text is not None:
        source = text.as_string()
    else:
        try:
            with open(os.path.join(folder(), os.path.basename(file)), encoding="utf-8") as f:
                source = f.read()
        except OSError:
            return "Script not found: " + file
    namespace = {"__name__": "hr_context_bar_script", "__file__": file, "bpy": bpy}
    try:
        exec(compile(source, file, "exec"), namespace)
        if callable(namespace.get("run")):
            namespace["run"](bpy.context)
        bpy.ops.ed.undo_push(message=os.path.splitext(file)[0])
    except Exception as ex:
        import traceback
        traceback.print_exc()
        return "%s: %s" % (file, ex)
    return ""
