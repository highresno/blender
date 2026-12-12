# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_context_bar. Check that every start button exists in this Blender version (operator
# and its arguments, menu, icon, property). Not loaded by Blender. Run with the bpy module of the
# version (pip install bpy==<version> in a venv): python check_start_sets.py

import os
import sys

import bpy
HERE = os.path.dirname(os.path.abspath(__file__))
import importlib.util  # noqa: E402
spec = importlib.util.spec_from_file_location("ss", os.path.join(HERE, "start_sets.py"))
ss = importlib.util.module_from_spec(spec); spec.loader.exec_module(ss)
icons = set(bpy.types.UILayout.bl_rna.functions['prop'].parameters['icon'].enum_items.keys())
SPACE = {'VIEW_3D':'SpaceView3D','OUTLINER':'SpaceOutliner','NODE_EDITOR':'SpaceNodeEditor','IMAGE_EDITOR':'SpaceImageEditor',
 'SEQUENCE_EDITOR':'SpaceSequenceEditor','DOPESHEET_EDITOR':'SpaceDopeSheetEditor','GRAPH_EDITOR':'SpaceGraphEditor','NLA_EDITOR':'SpaceNLA',
 'CLIP_EDITOR':'SpaceClipEditor','TEXT_EDITOR':'SpaceTextEditor','CONSOLE':'SpaceConsole','SPREADSHEET':'SpaceSpreadsheet'}
DATA = {'MESH':'Mesh','CURVE':'Curve','CAMERA':'Camera','LIGHT':'Light','LATTICE':'Lattice'}
def struct_for(key, owner):
    parts = key.split("|")
    if owner == "space": return getattr(bpy.types, SPACE[parts[0]]).bl_rna
    if owner == "tool": return bpy.types.ToolSettings.bl_rna
    if owner == "object.data":
        t = parts[2] if len(parts) > 2 else 'MESH'
        if 'LIGHT' == t: return bpy.types.PointLight.bl_rna
        return getattr(bpy.types, DATA.get(t, 'Mesh')).bl_rna
    if owner == "node": return getattr(bpy.types, parts[2]).bl_rna
    return None
def resolve(srna, path):
    for p in [x for x in path.split(".") if x]:
        prop = srna.properties.get(p)
        if prop is None: return None
        srna = prop.fixed_type
    return srna
bad = 0
for key, buttons in ss.START_SETS.items():
    for b in buttons:
        ic = b["i"][2:]
        if ic not in icons: print("ICON", key, b["t"], ic); bad += 1
        if "op" in b:
            mod, name = b["op"].split(".")
            fn = getattr(getattr(bpy.ops, mod), name)
            try:
                rna = fn.get_rna_type()
            except Exception as e:
                print("OP", key, b["op"], e); bad += 1; continue
            for a in b["a"]:
                if a not in rna.properties: print("ARG", key, b["op"], a); bad += 1
        if "menu" in b and not hasattr(bpy.types, b["menu"]):
            print("MENU", key, b["menu"]); bad += 1
        if "prop" in b:
            s = struct_for(key, b["prop"])
            s = resolve(s, b.get("path", "")) if s else None
            if s is None or b["p"] not in s.properties:
                print("PROP", key, b["prop"], b.get("path"), b["p"]); bad += 1
print("bad", bad)
sys.exit(1 if bad else 0)
