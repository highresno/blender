# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_contextual_search. Which context Magnus is in: the key that stars and the quiet
# ranking are stored under. Always the editor under the mouse, then what is selected there:
#
#   Node Editor: NODE_EDITOR/<tree type>/<active node bl_idname or NONE>/<0|1|2+ selected nodes>
#   Outliner:    OUTLINER/<id type of the selection, e.g. OBJECT>/<0|1|2+ selected>
#   Edit Mesh:   <editor>/EDIT_MESH/MESH/<VERT|EDGE|FACE>/<0|1|2+ selected>
#   Other modes: <editor>/<mode>/<active object type or NONE>/<0|1|2+ selected objects>
#                (only in OBJECT_EDITORS, where the object is what the editor works on)
#   Elsewhere:   <editor> (Graph Editor, Sequencer, Text Editor ...)
#
# Stars are kept without the selection count (star_key): a star on a Math node or a cube is
# there whether one or more are selected.


COUNTS = ("0", "1", "2+")
OBJECT_EDITORS = {'VIEW_3D', 'PROPERTIES', 'IMAGE_EDITOR'}
EDITOR_NAMES = {
    'VIEW_3D': "3D Viewport", 'IMAGE_EDITOR': "Image Editor", 'NODE_EDITOR': "Node Editor",
    'SEQUENCE_EDITOR': "Sequencer", 'CLIP_EDITOR': "Movie Clip Editor",
    'DOPESHEET_EDITOR': "Dope Sheet", 'GRAPH_EDITOR': "Graph Editor", 'NLA_EDITOR': "NLA",
    'TEXT_EDITOR': "Text Editor", 'CONSOLE': "Python Console", 'INFO': "Info",
    'TOPBAR': "Top Bar", 'STATUSBAR': "Status Bar", 'OUTLINER': "Outliner",
    'PROPERTIES': "Properties", 'FILE_BROWSER': "File Browser", 'SPREADSHEET': "Spreadsheet",
    'PREFERENCES': "Preferences", 'EMPTY': "Window",
}
PARENT_WEIGHT = 0.5     # use learned one level up counts half (usage.used)


def without_count(key):
    """The key without its last part when that is a selection count ("VIEW_3D/OBJECT/MESH/1" ->
    "VIEW_3D/OBJECT/MESH")."""
    head, _, last = key.rpartition("/")
    return head if head and last in COUNTS else key


def star_key(key):
    """Where stars for a context are kept."""
    return without_count(key)


def normalize(key):
    """A key from an older file in today's form (other editors used to carry the object part)."""
    editor = key.partition("/")[0]
    if editor in OBJECT_EDITORS or editor in {'NODE_EDITOR', 'OUTLINER'}:
        return key
    return editor


def _title(word):
    return word.replace("_", " ").title()


def describe(key):
    """A readable name for a key: "3D Viewport · Edit Mesh · Mesh · Vertex"."""
    parts = key.split("/")
    words = [EDITOR_NAMES.get(parts[0], _title(parts[0]))]
    if parts[0] == 'NODE_EDITOR':
        if len(parts) > 1:
            words.append(parts[1].replace("NodeTree", "").replace("Tree", "") or parts[1])
        if len(parts) > 2:
            if parts[2] == "NONE":
                words.append("no active node")
            else:
                import bpy
                node_type = getattr(bpy.types, parts[2], None)
                words.append(node_type.bl_rna.name if node_type else parts[2])
        rest = parts[3:]
    else:
        names = {"VERT": "Vertex", "EDGE": "Edge", "FACE": "Face", "NONE": "Nothing active"}
        words += [names.get(p, _title(p)) for p in parts[1:] if p not in COUNTS]
        rest = [p for p in parts[1:] if p in COUNTS]
    if rest:
        words.append(rest[-1] + " selected")
    return " · ".join(words)


def levels(key):
    """The key and its parents down to two parts, most precise first:
    NODE_EDITOR/ShaderNodeTree/ShaderNodeMath/1, .../ShaderNodeMath, NODE_EDITOR/ShaderNodeTree."""
    parts = key.split("/")
    return ["/".join(parts[:n]) for n in range(len(parts), min(2, len(parts)) - 1, -1)]


def _bucket(count):
    return "0" if count == 0 else ("1" if count == 1 else "2+")


def _plural(word, count):
    return "{} {}{}".format(count, word, "" if count == 1 else "s")


def detect(context):
    """(key, label) for the editor under the mouse."""
    area = context.area
    editor = area.type if area else 'EMPTY'

    if editor == 'NODE_EDITOR':
        space = context.space_data
        tree = getattr(space, "edit_tree", None)
        selected = [n for n in tree.nodes if n.select] if tree else []
        node = tree.nodes.active if tree else None
        if node is not None and not node.select:
            node = None
        key = "/".join((editor, getattr(space, "tree_type", "NONE"),
                        node.bl_idname if node else "NONE", _bucket(len(selected))))
        label = "{} · {}".format(node.bl_label if node else "Node Editor",
                                 _plural("node", len(selected)))
        return key, label

    if editor == 'OUTLINER':
        ids = list(getattr(context, "selected_ids", None) or [])
        id_type = ids[0].id_type if ids else "NONE"
        key = "/".join((editor, id_type, _bucket(len(ids))))
        label = "Outliner · {}".format(_plural(id_type.title() if ids else "item", len(ids)))
        return key, label

    if editor not in OBJECT_EDITORS:
        return editor, EDITOR_NAMES.get(editor, _title(editor))

    ob = context.active_object
    mode = context.mode
    parts = [editor, mode, ob.type if ob else "NONE"]
    if mode == 'EDIT_MESH' and ob is not None and ob.type == 'MESH':
        select_mode = context.tool_settings.mesh_select_mode
        which = 'VERT' if select_mode[0] else ('EDGE' if select_mode[1] else 'FACE')
        me = ob.data
        count = {'VERT': me.total_vert_sel, 'EDGE': me.total_edge_sel,
                 'FACE': me.total_face_sel}[which]
        names = {'VERT': "vertex", 'EDGE': "edge", 'FACE': "face"}
        parts += [which, _bucket(count)]
        label = "Edit Mesh · {}".format(_plural(names[which], count).replace("vertexs", "vertices"))
    else:
        count = len(context.selected_objects) if mode == 'OBJECT' else (1 if ob else 0)
        parts.append(_bucket(count))
        label = "{} · {}".format(mode.replace("_", " ").title(),
                                 _plural(ob.type.title(), count) if ob else "nothing selected")
    return "/".join(parts), label
