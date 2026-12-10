# SPDX-License-Identifier: GPL-2.0-or-later
# fork: Magnus's duplicate names. Copies are numbered Stol_01, Stol_02 (the original too) instead of
# Stol, Stol.001; the width grows for the whole group (01, 001, 0001) or is fixed. Object data
# follows its object's name. Scene tags: what is in one scene is named "Stol_01@Bad", so full
# scene copies need no numbers; this build draws it as "Stol_01" plus a small grey "Bad"
# (C++, HR_scene_tag.hh). Scene names are a switch per file (Properties › Scene).
# Settings: Preferences › Editing › Duplicate Names. Doc: docs/features/hr_naming.md.
# See UPSTREAM.md › Local changes › Duplicate names.

import json
import os

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, StringProperty
from bpy.types import Operator, Panel, PropertyGroup

from . import rules

ACTIVE = (not bpy.app.background) or bool(os.environ.get("HR_NAMING_FORCE"))

# Which bpy.data collections each setting covers.
CATEGORIES = {
    "objects": ("objects",),
    "collections": ("collections",),
    "data": ("meshes", "curves", "lights", "cameras", "armatures", "lattices", "metaballs",
             "grease_pencils", "volumes", "pointclouds", "hair_curves", "speakers", "lightprobes"),
    "materials": ("materials",),
    "other": ("node_groups", "images", "textures", "worlds", "scenes", "actions", "particles",
              "linestyles", "cache_files", "movieclips", "masks", "sounds", "fonts"),
}
DATA_ATTRS = set(CATEGORIES["data"])
# Data-blocks that belong to a scene and get its tag ("Stol_01@Bad").
TAG_ATTRS = {"objects", "collections", "materials", "worlds"} | DATA_ATTRS
# Objects first, so object data can take its object's name before data is numbered on its own.
ORDER = ("objects", "collections", "data", "materials", "other")

DEFAULTS = {
    "enabled": True,
    "delimiter": "_",
    "digits": "AUTO",
    "data_follows_object": True,
    "older_files": "ASK",
    "objects": True,
    "collections": True,
    "data": True,
    "materials": True,
    "other": True,
}
SETTINGS = dict(DEFAULTS)

UNDO_MESSAGE = "Number Duplicates"
TRANSFORM_PREFIXES = ("TRANSFORM_OT_", "OBJECT_OT_duplicate", "NODE_OT_duplicate")


# ---------------------------------------------------------------------------
# Settings (a small JSON file in Blender's config folder, so each channel has its own)

def _settings_path():
    return os.path.join(bpy.utils.user_resource('CONFIG'), "hr_naming.json")


def load_settings():
    SETTINGS.clear()
    SETTINGS.update(DEFAULTS)
    try:
        with open(_settings_path(), encoding="utf-8") as f:
            data = json.load(f)
        for k in DEFAULTS:
            if k in data and isinstance(data[k], type(DEFAULTS[k])):
                SETTINGS[k] = data[k]
    except (OSError, ValueError):
        pass


def save_settings():
    try:
        path = _settings_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(SETTINGS, f, indent=1)
    except OSError:
        pass


ENUMS = {"digits": ["AUTO", "2", "3", "4"], "older_files": ["ASK", "ALWAYS", "NEVER"]}


def _setting(key, kind):
    def get(self):
        if kind == "enum":
            return ENUMS[key].index(SETTINGS[key])
        return SETTINGS[key]

    def set_(self, value):
        if kind == "enum":
            value = ENUMS[key][value]
        elif kind == "delim":
            value = "".join(c for c in value if not c.isdigit() and c not in ".@")[:3]
        SETTINGS[key] = value
        save_settings()
        snapshot()
    return get, set_


def _bool(key, name, description):
    g, s = _setting(key, "bool")
    return BoolProperty(name=name, description=description, get=g, set=s)


class HR_NamingProps(PropertyGroup):
    enabled: _bool("enabled", "Number Duplicates",
                   "Name copies Name_01, Name_02 (the original too) instead of Name, Name.001")
    delimiter: StringProperty(
        name="Delimiter",
        description="Characters between the name and the number (empty for none). "
                    "Digits, '.' and '@' are not allowed",
        maxlen=4,
        get=_setting("delimiter", "delim")[0], set=_setting("delimiter", "delim")[1])
    digits: EnumProperty(
        name="Digits",
        description="How many digits the numbers get",
        items=(
            ("AUTO", "Auto", "01 under 10 copies, then 001 for the whole group, then 0001"),
            ("2", "01", "Always at least two digits"),
            ("3", "001", "Always at least three digits"),
            ("4", "0001", "Always at least four digits"),
        ),
        get=_setting("digits", "enum")[0], set=_setting("digits", "enum")[1])
    data_follows_object: _bool("data_follows_object", "Data Follows Object",
                               "Object data (mesh, camera, light ...) used by one object gets "
                               "the object's name")
    older_files: EnumProperty(
        name="Older Files",
        description="What to do when a file without scene names is opened",
        items=(
            ("ASK", "Ask", "Ask when the file opens"),
            ("ALWAYS", "Always", "Give the file scene names without asking"),
            ("NEVER", "Never", "Keep the file's names without asking"),
        ),
        get=_setting("older_files", "enum")[0], set=_setting("older_files", "enum")[1])
    objects: _bool("objects", "Objects", "Number duplicated objects")
    collections: _bool("collections", "Collections", "Number duplicated collections")
    data: _bool("data", "Object Data", "Number duplicated meshes, cameras, lights and other data")
    materials: _bool("materials", "Materials", "Number duplicated materials")
    other: _bool("other", "Other", "Number scenes, worlds, node groups, images, actions and "
                 "other data-blocks")


# ---------------------------------------------------------------------------
# State

class _S:
    known = {}       # attr -> set of session_uid seen
    names = {}       # (attr, session_uid) -> name at the last snapshot
    counts = {}      # attr -> len
    renamed = []     # (attr, session_uid) reported by the depsgraph with a Blender suffix
    busy = False
    batches = []     # [{(attr, uid): old_name}] for undo/redo chaining
    chain = None     # "undo" / "redo" waiting in a timer
    signature = ()   # scene_signature() at the last snapshot
    owners = {}      # session_uid -> owning scene session_uid at the last snapshot
    tags = {}        # scene session_uid -> tag at the last snapshot
    retry = []       # (attr, uid) whose new name was taken; numbered on the next tick
    retried = set()
    tag_all = False  # tag everything on the next tick (new file, or the Tag All command)
    ask = False      # show the "Use scene names?" popup on the next tick
    export = None    # {"op": idname, "names": {(attr, uid): name}} while an exporter is open
    ready = False    # a snapshot exists (bpy.data is not readable while startup scripts load)


S = _S()

_ID_TYPE_ATTR = {
    "OBJECT": "objects", "COLLECTION": "collections", "MESH": "meshes", "CURVE": "curves",
    "LIGHT": "lights", "CAMERA": "cameras", "ARMATURE": "armatures", "LATTICE": "lattices",
    "META": "metaballs", "GREASEPENCIL_V3": "grease_pencils", "VOLUME": "volumes",
    "POINTCLOUD": "pointclouds", "CURVES": "hair_curves", "SPEAKER": "speakers",
    "LIGHT_PROBE": "lightprobes", "MATERIAL": "materials", "NODETREE": "node_groups",
    "IMAGE": "images", "TEXTURE": "textures", "WORLD": "worlds", "SCENE": "scenes",
    "ACTION": "actions", "PARTICLE": "particles", "LINESTYLE": "linestyles",
    "CACHEFILE": "cache_files", "MOVIECLIP": "movieclips", "MASK": "masks", "SOUND": "sounds",
    "FONT": "fonts",
}


def active_attrs():
    for cat in ORDER:
        if SETTINGS.get(cat):
            for attr in CATEGORIES[cat]:
                if hasattr(bpy.data, attr):
                    yield attr


def eligible(id_):
    return (id_.library is None and id_.override_library is None and id_.asset_data is None
            and not id_.is_embedded_data)


# ---------------------------------------------------------------------------
# Scene names per file: a custom property on every scene, saved in the .blend file.
# 1 = on, 0 = off (the user chose Keep Names), missing = not decided yet.

FILE_PROP = "hr_scene_names"


def file_state():
    """True, False, or None when the file has not decided yet."""
    values = {sc.get(FILE_PROP) for sc in bpy.data.scenes} - {None}
    if 1 in values:
        return True
    if 0 in values:
        return False
    return None


def set_file_state(on):
    for sc in bpy.data.scenes:
        if sc.library is None:
            sc[FILE_PROP] = 1 if on else 0


def tagging():
    return SETTINGS["enabled"] and file_state() is True


def file_has_tags():
    """The file already uses scene names (saved by this build before the switch existed)."""
    tags = {rules.scene_tag(sc.name) for sc in bpy.data.scenes}
    for attr in ("objects", "collections", "materials"):
        for id_ in getattr(bpy.data, attr):
            if rules.split_tag(id_.name)[1] in tags:
                return True
    return False


def strip_tags():
    """Remove the scene tag from every name in the file. Returns how many."""
    count = 0
    S.busy = True
    try:
        parser = rules.Parser(SETTINGS["delimiter"])
        for attr in TAG_ATTRS:
            clashed = []
            for id_ in getattr(bpy.data, attr, ()):
                if not eligible(id_):
                    continue
                core, tag = rules.split_tag(id_.name)
                if tag:
                    id_.name = core
                    count += 1
                    if id_.name != core:  # Blender made it "core.001"
                        clashed.append(id_)
            if clashed and SETTINGS["enabled"]:
                # Two "Camera" from different scenes become Camera_01, Camera_02.
                _groups_for(attr, clashed, parser, SETTINGS["digits"])
    finally:
        S.busy = False
        snapshot()
    return count


def file_opened():
    """Decide scene names for the file just opened (or the startup file)."""
    S.ask = False
    if not SETTINGS["enabled"]:
        return
    if not bpy.data.filepath:
        set_file_state(True)  # new files always have scene names
        S.tag_all = True
        return
    if file_state() is not None:
        return
    if file_has_tags():
        set_file_state(True)
    elif SETTINGS["older_files"] == "ALWAYS":
        set_file_state(True)
        S.tag_all = True
    elif SETTINGS["older_files"] == "NEVER":
        set_file_state(False)
    else:
        S.ask = True


def scene_signature():
    """Changes when objects or collections move between scenes, or a scene is renamed."""
    out = []
    for sc in bpy.data.scenes:
        out.append((sc.session_uid, sc.name, len(sc.objects),
                    len(sc.collection.children_recursive),
                    sc.world.session_uid if sc.world else 0))
    return tuple(out)


def compute_owners():
    """{session_uid: scene session_uid} for every data-block that is in exactly one scene.
    Data used by several scenes (or none) has no owner and gets no tag."""
    found = {}

    def add(uid, sc):
        found.setdefault(uid, set()).add(sc)

    for sc in bpy.data.scenes:
        su = sc.session_uid
        for ob in sc.objects:
            add(ob.session_uid, su)
        for col in sc.collection.children_recursive:
            add(col.session_uid, su)
        if sc.world:
            add(sc.world.session_uid, su)
    for ob in bpy.data.objects:
        scenes = found.get(ob.session_uid)
        if not scenes:
            continue
        if ob.data is not None:
            for su in scenes:
                add(ob.data.session_uid, su)
        for slot in ob.material_slots:
            if slot.material is not None:
                for su in scenes:
                    add(slot.material.session_uid, su)
    return {uid: next(iter(s)) for uid, s in found.items() if len(s) == 1}


def scene_tags():
    return {sc.session_uid: rules.scene_tag(sc.name) for sc in bpy.data.scenes}


def snapshot():
    """Remember what exists now, without renaming anything (file load, undo, settings change)."""
    S.known.clear()
    S.names.clear()
    S.counts.clear()
    S.renamed.clear()
    for cat_attrs in CATEGORIES.values():
        for attr in cat_attrs:
            coll = getattr(bpy.data, attr, None)
            if coll is None:
                continue
            S.known[attr] = {i.session_uid for i in coll}
            for i in coll:
                S.names[(attr, i.session_uid)] = i.name
            S.counts[attr] = len(coll)
    S.signature = scene_signature()
    S.owners = compute_owners() if tagging() else {}
    S.tags = scene_tags()
    S.ready = True


# ---------------------------------------------------------------------------
# Renaming

def _apply(coll, changes):
    """Rename IDs of one collection without collisions: {id: new_name}. Returns {id: old_name}.
    An ID whose new name is taken by something outside `changes` gets Blender's .001; it is
    queued for another round."""
    old = {}
    for id_, new in changes.items():
        if id_.name != new:
            old[id_] = id_.name
    # Move every renamed ID out of the way first, so swaps and shifts never collide.
    for id_ in old:
        id_.name = "~hr_tmp_{}".format(id_.session_uid)
    for id_, name in old.items():
        id_.name = changes[id_]
        if id_.name != changes[id_] and id_.session_uid not in S.retried:
            S.retried.add(id_.session_uid)
            S.retry.append((_ID_TYPE_ATTR.get(id_.id_type), id_.session_uid))
    return old


def _groups_for(attr, candidates, parser, digits, renumber=False, owners=None, tags=None):
    """(Re)number the groups the candidates belong to. A group is all data-blocks of one type with
    the same root name and the same scene tag. Returns {id: old_name}."""
    coll = getattr(bpy.data, attr)
    use_tags = owners is not None and attr in TAG_ATTRS

    def tag_of(id_, parsed_tag):
        if use_tags:
            su = owners.get(id_.session_uid)
            return tags.get(su, "") if su is not None else ""
        return parsed_tag

    keys = {}
    for id_ in candidates:
        root, _k, _n, _w, ptag = parser.parse(id_.name)
        keys.setdefault((root, tag_of(id_, ptag)), []).append(id_)
    if not keys:
        return {}
    groups = {k: [] for k in keys}
    for id_ in coll:
        if not eligible(id_):
            continue
        root, _k, _n, _w, ptag = parser.parse(id_.name)
        k = (root, tag_of(id_, ptag))
        if k in groups:
            groups[k].append(id_)
    changes = {}
    for (root, tag), members in groups.items():
        by_uid = {m.session_uid: m for m in members}
        args = dict(new_keys=[c.session_uid for c in keys[(root, tag)]], renumber=renumber,
                    tag=tag, tagging=use_tags)
        plan = rules.plan_group(parser, root, [(m.session_uid, m.name) for m in members], digits,
                                **args)
        # A group of one whose clean name is taken outside the group gets a number instead.
        if len(members) == 1 and plan:
            (uid, new), = plan.items()
            other = coll.get(new)
            if other is not None and other.session_uid != uid and other not in changes:
                plan = rules.plan_group(parser, root, [(uid, members[0].name)], digits,
                                        force=True, **args)
        for uid, new in plan.items():
            changes[by_uid[uid]] = new
    return _apply(coll, changes)


def _follow_data(objects):
    """Single-user object data takes its object's name. Returns {(attr, uid): old_name}."""
    old = {}
    pending = []
    for ob in objects:
        data = getattr(ob, "data", None)
        if data is None or not eligible(data) or data.users != 1 or data.name == ob.name:
            continue
        attr = _ID_TYPE_ATTR.get(data.id_type)
        if attr is None or not SETTINGS.get("data"):
            continue
        pending.append((data, ob.name, attr))
    for _round in range(3):
        rest = []
        for data, name, attr in pending:
            coll = getattr(bpy.data, attr)
            other = coll.get(name)
            if other is None:
                old[(attr, data.session_uid)] = data.name
                data.name = name
            elif other != data:
                rest.append((data, name, attr))
        if len(rest) == len(pending):
            break
        pending = rest
    return old


def process(renumber_ids=None, tag_all=False):
    """Number and tag what is new or changed since the last snapshot (or renumber the given IDs,
    or tag everything with tag_all). Returns {(attr, uid): old_name} for everything renamed."""
    if S.busy:
        return {}
    S.busy = True
    dirty = renumber_ids is not None or tag_all or bool(S.renamed) or bool(S.retry)
    try:
        parser = rules.Parser(SETTINGS["delimiter"])
        digits = SETTINGS["digits"]
        renamed = {}
        touched_objects = []
        want_uids = {}
        for attr, uid in S.renamed + S.retry:
            want_uids.setdefault(attr, set()).add(uid)
        S.renamed.clear()
        S.retry.clear()

        use_tags = tagging()
        sig = scene_signature() if use_tags else S.signature
        owners = tags = None
        moved = set()
        if use_tags:
            counts_changed = any(len(getattr(bpy.data, a, ())) != S.counts.get(a, 0)
                                 for a in TAG_ATTRS if hasattr(bpy.data, a))
            if tag_all or sig != S.signature or counts_changed or want_uids or renumber_ids:
                dirty = True
                owners = compute_owners()
                tags = scene_tags()
                for uid in set(owners) | set(S.owners):
                    if owners.get(uid) != S.owners.get(uid):
                        moved.add(uid)
                renamed_scenes = {su for su, t in tags.items() if S.tags.get(su, t) != t}
                if renamed_scenes:
                    moved |= {uid for uid, su in owners.items() if su in renamed_scenes}
            else:
                owners = S.owners
                tags = S.tags

        # Scenes first: their names are the tags.
        attrs = list(active_attrs())
        if "scenes" in attrs:
            attrs.remove("scenes")
            attrs.insert(0, "scenes")
        for attr in attrs:
            coll = getattr(bpy.data, attr)
            in_tags = use_tags and attr in TAG_ATTRS
            if renumber_ids is not None:
                candidates = [i for i in renumber_ids.get(attr, ()) if eligible(i)]
                if not candidates:
                    continue
            else:
                want = want_uids.get(attr, set())
                if attr == "scenes" and len(coll) != S.counts.get(attr, 0):
                    dirty = True
                known = S.known.get(attr, set())
                if tag_all and in_tags:
                    fresh = [i for i in coll if eligible(i)]
                elif len(coll) == S.counts.get(attr, 0) and not want and not (in_tags and moved):
                    continue
                else:
                    dirty = True
                    fresh = [i for i in coll if eligible(i) and (
                        i.session_uid not in known or i.session_uid in want
                        or (in_tags and i.session_uid in moved))]
                if in_tags:
                    # With scene tags every new, renamed or moved data-block is looked at.
                    candidates = fresh
                else:
                    candidates = [i for i in fresh if parser.is_blender_numbered(i.name)]
                    # A new "Cube" while Cube_01 and Cube_02 exist joins that group as Cube_03.
                    bare = [i for i in fresh if i.session_uid not in known
                            and parser.parse(i.name)[1] == rules.BARE]
                    if bare:
                        groups = {parser.parse(i.name)[0] for i in coll
                                  if parser.parse(i.name)[1] == rules.OURS}
                        candidates += [i for i in bare if parser.parse(i.name)[0] in groups]
            if candidates:
                old = _groups_for(attr, candidates, parser, digits,
                                  renumber=renumber_ids is not None,
                                  owners=owners if in_tags else None, tags=tags)
                for id_, name in old.items():
                    renamed[(attr, id_.session_uid)] = name
                    if attr == "objects":
                        touched_objects.append(id_)
                if attr == "scenes" and old and use_tags:
                    new_tags = scene_tags()
                    changed = {su for su, t in new_tags.items() if tags.get(su) != t}
                    tags = new_tags
                    moved |= {uid for uid, su in owners.items() if su in changed}
            if attr == "objects" and SETTINGS["data_follows_object"]:
                known = S.known.get(attr, set())
                new_obs = [o for o in coll if o.session_uid not in known]
                renamed.update(_follow_data(touched_objects + new_obs))
        return renamed
    finally:
        # Snapshot only when something changed: walking every data-block each tick is too slow
        # in big files.
        if dirty or any(len(getattr(bpy.data, a, ())) != c for a, c in S.counts.items()):
            snapshot()
        S.busy = False


# ---------------------------------------------------------------------------
# Undo: the renaming is its own undo step right after the duplicate. Undoing or redoing across
# it steps over the in-between state (with .001 names) so one Ctrl+Z still undoes one duplicate.

def _lookup(attr, uid):
    for i in getattr(bpy.data, attr, ()):
        if i.session_uid == uid:
            return i
    return None


def _batch_matches(batch):
    for (attr, uid), name in batch.items():
        i = _lookup(attr, uid)
        if i is None or i.name != name:
            return False
    return True


def _window_override():
    wm = bpy.context.window_manager
    for win in (wm.windows if wm else ()):
        return {"window": win, "screen": win.screen}
    return None


def _chain_timer():
    what, S.chain = S.chain, None
    ov = _window_override()
    if what and ov:
        try:
            with bpy.context.temp_override(**ov):
                getattr(bpy.ops.ed, what)()
        except (RuntimeError, AttributeError):
            pass
    return None


@persistent
def _on_undo(*_args):
    snapshot()
    if S.chain is None and any(_batch_matches(b) for b in S.batches[-16:]):
        S.chain = "undo"
        bpy.app.timers.register(_chain_timer, first_interval=0.0)


@persistent
def _on_redo(*_args):
    snapshot()
    if S.chain is None and any(_batch_matches(b) for b in S.batches[-16:]):
        S.chain = "redo"
        bpy.app.timers.register(_chain_timer, first_interval=0.0)


@persistent
def _on_load(*_args):
    S.batches.clear()
    S.retried.clear()
    S.export = None
    snapshot()
    file_opened()


@persistent
def _on_depsgraph(scene, depsgraph):
    # Only collect here; renaming happens in the timer, outside depsgraph evaluation.
    if S.busy or not SETTINGS["enabled"]:
        return
    for u in depsgraph.updates:
        id_ = u.id.original if u.id else None
        if id_ is None or not rules.BLENDER_SUFFIX.match(id_.name):
            continue
        attr = _ID_TYPE_ATTR.get(id_.id_type)
        # Only names that changed since the last snapshot (an old "Foo.001" that moves is left).
        if attr and S.names.get((attr, id_.session_uid)) != id_.name:
            S.renamed.append((attr, id_.session_uid))
    # With scene tags, any rename counts (a name typed without its tag gets it back).
    if S.export or not tagging():
        return
    for u in depsgraph.updates:
        id_ = u.id.original if u.id else None
        if id_ is None or rules.BLENDER_SUFFIX.match(id_.name):
            continue
        attr = _ID_TYPE_ATTR.get(id_.id_type)
        if attr in TAG_ATTRS and S.names.get((attr, id_.session_uid)) not in (None, id_.name):
            S.renamed.append((attr, id_.session_uid))


def _modal_running():
    wm = bpy.context.window_manager
    if wm is None:
        return False
    for win in wm.windows:
        for op in win.modal_operators:
            if op.bl_idname.startswith(TRANSFORM_PREFIXES):
                return True
    return False


# ---------------------------------------------------------------------------
# Export: while an exporter's file browser is open, the active scene's data-blocks lose their
# "@Scene" tag, so FBX, glTF, OBJ, USD ... get clean names; the tags come back when it closes.

def _exporter_open():
    wm = bpy.context.window_manager
    for win in (wm.windows if wm else ()):
        for op in win.modal_operators:
            idname = op.bl_idname
            if idname.startswith("EXPORT_") or (idname.startswith("WM_OT_")
                                                and idname.endswith("_export")):
                return idname
    return None


def _export_watch():
    """Returns True while an exporter is open (no other renaming meanwhile)."""
    op = _exporter_open()
    if S.export is None:
        if op is None or not tagging():
            return False
        scene = bpy.context.scene
        owners = compute_owners()
        names = {}
        S.busy = True
        try:
            for attr in TAG_ATTRS:
                for id_ in getattr(bpy.data, attr, ()):
                    if not eligible(id_) or owners.get(id_.session_uid) != scene.session_uid:
                        continue
                    core, tag = rules.split_tag(id_.name)
                    if tag:
                        names[(attr, id_.session_uid)] = id_.name
                        id_.name = core
        finally:
            S.busy = False
        S.export = {"op": op, "names": names}
        return True
    if op is not None:
        return True
    restore_export_names()
    return False


def restore_export_names():
    if S.export is None:
        return
    names, S.export = S.export["names"], None
    S.busy = True
    try:
        by_attr = {}
        for (attr, uid), name in names.items():
            by_attr.setdefault(attr, {})[uid] = name
        for attr, wanted in by_attr.items():
            ids = [i for i in getattr(bpy.data, attr, ()) if i.session_uid in wanted]
            for id_ in ids:  # out of the way first, so nothing clashes
                id_.name = "~hr_tmp_{}".format(id_.session_uid)
            for id_ in ids:
                id_.name = wanted[id_.session_uid]
    finally:
        S.busy = False
        snapshot()


def _ask():
    S.ask = False
    ov = _window_override()
    if ov is None:
        return
    with bpy.context.temp_override(**ov):
        bpy.ops.hr_naming.ask_scene_names('INVOKE_DEFAULT')


def tick():
    if not SETTINGS["enabled"] or S.chain:
        return 0.5
    try:
        if not S.ready:
            snapshot()
            file_opened()
            return 0.25
        if _export_watch():
            return 0.1
        if S.ask:
            _ask()
            return 0.25
        if _modal_running():
            return 0.2
        tag_all, S.tag_all = S.tag_all and tagging(), False
        renamed = process(tag_all=tag_all)
    except Exception:  # never let the timer die
        hr_features.report_error("hr_naming")
        return 1.0
    if renamed:
        S.batches.append(renamed)
        del S.batches[:-16]
        ov = _window_override()
        if ov:
            try:
                with bpy.context.temp_override(**ov):
                    bpy.ops.ed.undo_push(message=UNDO_MESSAGE)
            except RuntimeError:
                pass
    return 0.25


# ---------------------------------------------------------------------------
# UI

def _ids_from_context(context):
    ids = list(getattr(context, "selected_ids", None) or ())
    if not ids:
        ids = list(getattr(context, "selected_objects", None) or ())
    out = {}
    for id_ in ids:
        attr = _ID_TYPE_ATTR.get(id_.id_type)
        if attr:
            out.setdefault(attr, []).append(id_)
    return out


class HR_NAMING_OT_renumber(Operator):
    """Renumber the groups of the selected items: close gaps and fit the digits to the count"""
    bl_idname = "hr_naming.renumber"
    bl_label = "Renumber"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(_ids_from_context(context))

    def execute(self, context):
        renamed = process(renumber_ids=_ids_from_context(context))
        self.report({'INFO'}, "Renamed {} item{}".format(len(renamed), "" if len(renamed) == 1 else "s"))
        return {'FINISHED'}


class HR_NAMING_OT_tag_all(Operator):
    """Give every data-block in this file its scene tag and number duplicates within each scene"""
    bl_idname = "hr_naming.tag_all"
    bl_label = "Tag All Names in File"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return tagging()

    def execute(self, context):
        renamed = process(tag_all=True)
        self.report({'INFO'}, "Renamed {} item{}".format(len(renamed), "" if len(renamed) == 1 else "s"))
        return {'FINISHED'}


def _set_scene_names(on):
    set_file_state(on)
    if on:
        S.tag_all = True
        return 0
    return strip_tags()


class HR_NAMING_OT_ask_scene_names(Operator):
    """This file does not use scene names yet"""
    bl_idname = "hr_naming.ask_scene_names"
    bl_label = "Scene Names"
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(
            self, width=360, title="Use Scene Names in This File?", confirm_text="Use Scene Names")

    def draw(self, context):
        col = self.layout.column(align=True)
        col.label(text="Data in one scene is named Camera@Scene, shown as")
        col.label(text="Camera with the scene name small and grey beside it.")
        col.label(text="Other Blender versions show Camera@Scene.")
        self.layout.operator(HR_NAMING_OT_keep_names.bl_idname)

    def execute(self, context):
        _set_scene_names(True)
        return {'FINISHED'}


class HR_NAMING_OT_keep_names(Operator):
    """Keep this file's names as they are (switch on later in Properties > Scene)"""
    bl_idname = "hr_naming.keep_names"
    bl_label = "Keep Names"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        set_file_state(False)
        return {'FINISHED'}


def _get_scene_names(self):
    return file_state() is True


def _set_scene_names_prop(self, value):
    _set_scene_names(bool(value))


class SCENE_PT_hr_scene_names(Panel):
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = "scene"
    bl_label = "Scene Names"
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return SETTINGS["enabled"]

    def draw_header(self, context):
        self.layout.prop(context.scene, "hr_scene_names", text="")

    def draw(self, context):
        col = self.layout.column(align=True)
        col.active = context.scene.hr_scene_names
        col.label(text="Data in one scene is named Name@Scene.")
        col.label(text="Turning this off removes the scene names.")


class USERPREF_PT_hr_naming(Panel):
    bl_space_type = 'PREFERENCES'
    bl_region_type = 'WINDOW'
    bl_context = "editing"
    bl_label = "Duplicate Names"

    def draw_header(self, context):
        self.layout.prop(context.window_manager.hr_naming, "enabled", text="")

    def draw(self, context):
        p = context.window_manager.hr_naming
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        col = layout.column()
        col.active = p.enabled
        col.prop(p, "delimiter")
        col.prop(p, "digits")
        example = rules.Parser(SETTINGS["delimiter"])
        w = 2 if SETTINGS["digits"] == "AUTO" else int(SETTINGS["digits"])
        row = col.row()
        row.alignment = 'RIGHT'
        row.label(text="Example: {}, {}".format(example.build("Chair", 1, w),
                                                 example.build("Chair", 2, w)))
        col.separator()
        col.prop(p, "data_follows_object")
        col.separator()
        col.prop(p, "older_files")
        col.separator()
        sub = col.column(heading="Number")
        sub.prop(p, "objects")
        sub.prop(p, "collections")
        sub.prop(p, "data")
        sub.prop(p, "materials")
        sub.prop(p, "other")


def draw_menu(self, context):
    self.layout.separator()
    self.layout.operator(HR_NAMING_OT_renumber.bl_idname)


MENUS = ("OUTLINER_MT_object", "OUTLINER_MT_collection", "OUTLINER_MT_context_menu",
         "OUTLINER_MT_id_data")

classes = (HR_NamingProps, HR_NAMING_OT_renumber, HR_NAMING_OT_tag_all,
           HR_NAMING_OT_ask_scene_names, HR_NAMING_OT_keep_names, SCENE_PT_hr_scene_names,
           USERPREF_PT_hr_naming)

HANDLERS = (
    ("load_post", _on_load),
    ("undo_post", _on_undo),
    ("redo_post", _on_redo),
    ("depsgraph_update_post", _on_depsgraph),
)


def _register():
    if not ACTIVE:
        return
    load_settings()
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.hr_naming = bpy.props.PointerProperty(type=HR_NamingProps)
    bpy.types.Scene.hr_scene_names = BoolProperty(
        name="Scene Names",
        description="Data in one scene is named Name@Scene, shown as the name with the scene "
                    "name small and grey beside it. Saved in this file; turning it off removes "
                    "the scene names",
        get=_get_scene_names, set=_set_scene_names_prop)
    for name in MENUS:
        menu = getattr(bpy.types, name, None)
        if menu:
            menu.append(draw_menu)
    for name, fn in HANDLERS:
        getattr(bpy.app.handlers, name).append(fn)
    if not bpy.app.background:
        bpy.app.timers.register(tick, first_interval=1.0, persistent=True)


def _unregister():
    if not ACTIVE:
        return
    if bpy.app.timers.is_registered(tick):
        bpy.app.timers.unregister(tick)
    for name, fn in HANDLERS:
        lst = getattr(bpy.app.handlers, name)
        if fn in lst:
            lst.remove(fn)
    for name in MENUS:
        menu = getattr(bpy.types, name, None)
        if menu:
            menu.remove(draw_menu)
    restore_export_names()
    del bpy.types.Scene.hr_scene_names
    del bpy.types.WindowManager.hr_naming
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


# fork: hr_features. On/off switch and error capture (Preferences › Add-ons › Brew Features).
import hr_features  # noqa: E402

register, unregister = hr_features.gate("hr_naming", _register, _unregister)
