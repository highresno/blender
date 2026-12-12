# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_context_bar. Which context the bar is in: "EDITOR|MODE|TYPE|COUNT", read from the
# editor under the mouse, its mode, the type of the active item and whether one or more things
# are selected. See docs/features/hr_context_bar.md.

__all__ = ("context_key", "fallback_chain", "describe", "main_region")


def main_region(area):
    """The editor's main region (the one its operators expect)."""
    if area is None:
        return None
    for region in area.regions:
        if region.type == 'WINDOW':
            return region
    return None


def _count(n):
    return "0" if n <= 0 else ("1" if n == 1 else "n")


def _view3d(context):
    mode = context.mode
    ob = context.active_object
    kind = ob.type if ob else ""
    if mode == 'EDIT_MESH' and ob and ob.type == 'MESH':
        mesh = ob.data
        select_mode = context.tool_settings.mesh_select_mode
        if select_mode[2]:
            n = mesh.total_face_sel
        elif select_mode[1]:
            n = mesh.total_edge_sel
        else:
            n = mesh.total_vert_sel
        return mode, kind, _count(n)
    if mode == 'OBJECT':
        return mode, kind, _count(len(context.selected_objects))
    return mode, kind, ""


def _outliner(context):
    space = context.space_data
    ids = ()
    region = main_region(context.area)
    if region is not None:
        try:
            with context.temp_override(region=region):
                ids = tuple(context.selected_ids or ())
        except Exception:
            ids = ()
    kind = ids[0].id_type if ids else ""
    return space.display_mode, kind, _count(len(ids))


def _node(context):
    space = context.space_data
    node = context.active_node
    tree = space.edit_tree
    kind = node.bl_idname if node else ""
    n = 0
    if tree is not None:
        n = sum(1 for nd in tree.nodes if nd.select)
    return space.tree_type, kind, _count(n)


def _image(context):
    space = context.space_data
    return space.mode, "", ""


def _sequencer(context):
    strip = getattr(context, "active_strip", None)
    selected = getattr(context, "selected_strips", None) or ()
    return context.space_data.view_type, (strip.type if strip else ""), _count(len(selected))


_READERS = {
    'VIEW_3D': _view3d,
    'OUTLINER': _outliner,
    'NODE_EDITOR': _node,
    'IMAGE_EDITOR': _image,
    'SEQUENCE_EDITOR': _sequencer,
}


def context_key(context):
    """Full key for the editor in `context`, e.g. "VIEW_3D|OBJECT|MESH|1"."""
    space = context.space_data
    if space is None:
        return ""
    editor = space.type
    reader = _READERS.get(editor)
    if reader is None:
        return editor
    try:
        mode, kind, count = reader(context)
    except Exception:
        return editor
    return "|".join((editor, mode, kind, count))


def fallback_chain(key):
    """Most specific first: EDITOR|MODE|TYPE|COUNT, EDITOR|MODE|TYPE, EDITOR|MODE, EDITOR."""
    parts = key.split("|")
    chain = []
    for n in range(len(parts), 0, -1):
        sub = "|".join(parts[:n])
        if sub not in chain:
            chain.append(sub)
    return chain


_COUNT_TEXT = {"0": "nothing selected", "1": "1 selected", "n": "2+ selected"}


def describe(key):
    """Readable form for menus, e.g. "3D Viewport › Object › Mesh › 1 selected"."""
    parts = [p for p in key.split("|")]
    out = []
    for i, part in enumerate(parts):
        if not part:
            continue
        if i == 3:
            out.append(_COUNT_TEXT.get(part, part))
        else:
            out.append(part.replace("_", " ").title() if part.isupper() else part)
    return " › ".join(out)
