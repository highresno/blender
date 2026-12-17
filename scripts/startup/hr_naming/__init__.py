# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_naming. Magnus's duplicate names. Copies are numbered Stol_01, Stol_02 (the original too) instead of
# Stol, Stol.001; the width grows for the whole group (01, 001, 0001) or is fixed. Object data
# follows its object's name. Scene Prefix (Outliner header, scene_prefix.py) puts the scene's name
# in front of what belongs to one scene; Full Copy switches it on in the copy (scene_copy.py).
# Settings: Preferences › Add-ons › Brew Features › Duplicate Names.
# Doc: docs/features/hr_naming.md.

import json
import os

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, StringProperty
from bpy.types import Operator, PropertyGroup

from . import rules, scene_copy, scene_prefix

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
# Objects first, so object data can take its object's name before data is numbered on its own.
ORDER = ("objects", "collections", "data", "materials", "other")

DEFAULTS = {
    "enabled": True,
    "delimiter": "_",
    "digits": "AUTO",
    "data_follows_object": True,
    "scene_prefix": True,
    "objects": True,
    "collections": True,
    "data": True,
    "materials": True,
    "other": True,
}
SETTINGS = dict(DEFAULTS)
DIGITS = ("AUTO", "2", "3", "4")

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
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    for k in DEFAULTS:
        if k in data and isinstance(data[k], type(DEFAULTS[k])):
            SETTINGS[k] = data[k]
    # Values the UI cannot show or the parser cannot use fall back to the default.
    if SETTINGS["digits"] not in DIGITS:
        SETTINGS["digits"] = DEFAULTS["digits"]
    SETTINGS["delimiter"] = _clean_delimiter(SETTINGS["delimiter"])


def save_settings():
    try:
        path = _settings_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(SETTINGS, f, indent=1)
    except OSError:
        pass


def _clean_delimiter(value):
    return "".join(c for c in value if not c.isdigit() and c not in ".@")[:3]


def _setting(key, kind):
    def get(self):
        if kind == "enum":
            return DIGITS.index(SETTINGS[key])
        return SETTINGS[key]

    def set_(self, value):
        if kind == "enum":
            value = DIGITS[value]
        elif kind == "delim":
            value = _clean_delimiter(value)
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
    scene_prefix: _bool("scene_prefix", "Scene Prefix on Full Copy",
                         "Full Copy of a scene asks for its name and switches Scene Prefix on in "
                         "the new scene, so everything copied gets the name in front: Bad_Cube_01")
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
    chaining = False # True while our own chained undo/redo runs: it must never chain again
    sig = ()         # scene_prefix.signature() at the last snapshot or prefix step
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
    S.sig = scene_prefix.signature()
    S.ready = True


# ---------------------------------------------------------------------------
# Renaming

def _apply(coll, changes):
    """Rename IDs of one collection without collisions: {id: new_name}. Returns {id: old_name}."""
    old = {}
    for id_, new in changes.items():
        if id_.name != new:
            old[id_] = id_.name
    # Move every renamed ID out of the way first, so swaps and shifts never collide.
    for id_ in old:
        id_.name = "~hr_tmp_{}".format(id_.session_uid)
    for id_, name in old.items():
        id_.name = changes[id_]
    return old


def _groups_for(attr, candidates, parser, digits, renumber=False):
    """candidates: IDs of one collection to (re)number. Returns {id: old_name}."""
    coll = getattr(bpy.data, attr)
    parser = parser.with_names(i.name for i in coll)
    roots = {}
    for id_ in candidates:
        root = parser.parse(id_.name)[0]
        roots.setdefault(root, []).append(id_)
    if not roots:
        return {}
    by_root = {r: [] for r in roots}
    for id_ in coll:
        if not eligible(id_):
            continue
        r = parser.parse(id_.name)[0]
        if r in by_root:
            by_root[r].append(id_)
    changes = {}
    for root, members in by_root.items():
        by_uid = {m.session_uid: m for m in members}
        plan = rules.plan_group(parser, root, [(m.session_uid, m.name) for m in members], digits,
                                new_keys=[c.session_uid for c in roots[root]], renumber=renumber)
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


def process(renumber_ids=None):
    """Number what is new since the last snapshot (or renumber the given IDs).
    Returns {(attr, uid): old_name} for everything renamed."""
    if S.busy:
        return {}
    if not S.ready:
        snapshot()  # Without a snapshot every object would look new (Renumber right after start).
    S.busy = True
    dirty = renumber_ids is not None or bool(S.renamed)
    try:
        parser = rules.Parser(SETTINGS["delimiter"])
        digits = SETTINGS["digits"]
        renamed = {}
        touched_objects = []
        renamed_uids = {}
        for attr, uid in S.renamed:
            renamed_uids.setdefault(attr, set()).add(uid)
        S.renamed.clear()

        for attr in active_attrs():
            coll = getattr(bpy.data, attr)
            if renumber_ids is not None:
                candidates = [i for i in renumber_ids.get(attr, ()) if eligible(i)]
                if not candidates:
                    continue
            else:
                want = renamed_uids.get(attr, set())
                if len(coll) == S.counts.get(attr, 0) and not want:
                    continue
                dirty = True
                known = S.known.get(attr, set())
                fresh = [i for i in coll
                         if (i.session_uid not in known or i.session_uid in want) and eligible(i)]
                candidates = [i for i in fresh if parser.is_blender_numbered(i.name)]
                # A new "Cube" while Cube_01 and Cube_02 exist joins that group as Cube_03.
                bare = [i for i in fresh if i.session_uid not in known
                        and parser.parse(i.name)[1] == rules.BARE]
                if bare:
                    p = parser.with_names(i.name for i in coll)
                    groups = {p.parse(i.name)[0] for i in coll
                              if p.parse(i.name)[1] == rules.OURS}
                    candidates += [i for i in bare if i.name in groups]
            if candidates:
                old = _groups_for(attr, candidates, parser, digits,
                                  renumber=renumber_ids is not None)
                for id_, name in old.items():
                    renamed[(attr, id_.session_uid)] = name
                    if attr == "objects":
                        touched_objects.append(id_)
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


def _counts_changed():
    return any(len(getattr(bpy.data, a, ())) != c for a, c in S.counts.items())


def scene_copy_step():
    """A Full Copy of a scene since the last snapshot: give the new scene the next free name and
    switch its Scene Prefix on, so prefix_step() prefixes what it made. Returns {(attr, uid):
    old_name}, empty if there was none."""
    if not SETTINGS["scene_prefix"] or S.busy or not S.ready:
        return {}
    scene = scene_copy.find(S.known, eligible)
    if scene is None:
        return {}
    old = scene.name
    parser = rules.Parser(SETTINGS["delimiter"], (s.name for s in bpy.data.scenes))
    scene_copy.apply(scene, scene_copy.suggest(parser, scene, SETTINGS["digits"]))
    return {("scenes", scene.session_uid): old}


def prefix_step(force=()):
    """Scene Prefix: bring prefixes in line after scenes were renamed or switched, or things were
    added or moved. force: scene uids whose things all get the prefix. Does not snapshot, so
    process() still sees what is new. Returns {(attr, uid): old_name}."""
    if S.busy or not S.ready:
        return {}
    was_on = {e[0] for e in S.sig if e[2]}
    if not was_on and not scene_prefix.any_active():
        # Nobody uses Scene Prefix: skip signature(), which walks every scene's collections. An
        # empty S.sig means "none was on", so switching one on later still counts as switched on.
        S.sig = ()
        return {}
    sig = scene_prefix.signature()
    now_on = {e[0] for e in sig if e[2]}
    if sig == S.sig and not force and not _counts_changed():
        return {}
    S.busy = True
    try:
        renamed, clashes = scene_prefix.sync(S.known, eligible, force=set(force) | (now_on - was_on))
        S.renamed.extend(clashes)  # numbered by process()
        S.sig = scene_prefix.signature()
        return renamed
    finally:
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
            S.chaining = True
            with bpy.context.temp_override(**ov):
                getattr(bpy.ops.ed, what)()
        except RuntimeError:
            pass  # Nothing left to undo/redo.
        except Exception:
            hr_features.report_error("hr_naming")
        finally:
            S.chaining = False
    return None


def _after_undo_redo(what):
    try:
        snapshot()
        # One Ctrl+Z steps over at most one extra step. Without the S.chaining check the chained
        # undo fired undo_post again, matched an older batch and undid step after step.
        if S.chain is None and not S.chaining and any(_batch_matches(b) for b in S.batches[-16:]):
            S.chain = what
            bpy.app.timers.register(_chain_timer, first_interval=0.0)
    except Exception:
        S.chain = None
        hr_features.report_error("hr_naming")


@persistent
def _on_undo(*_args):
    _after_undo_redo("undo")


@persistent
def _on_redo(*_args):
    _after_undo_redo("redo")


@persistent
def _on_load(*_args):
    S.batches.clear()
    try:
        snapshot()
    except Exception:
        S.ready = False  # the timer tries again
        hr_features.report_error("hr_naming")


@persistent
def _on_depsgraph(scene, depsgraph):
    # Only collect here; renaming happens in the timer, outside depsgraph evaluation.
    if S.busy or not SETTINGS["enabled"]:
        return
    try:
        for u in depsgraph.updates:
            id_ = u.id.original if u.id else None
            if id_ is None or not rules.BLENDER_SUFFIX.match(id_.name):
                continue
            attr = _ID_TYPE_ATTR.get(id_.id_type)
            # Only names that changed since the last snapshot (an old "Foo.001" that moves is left).
            if attr and S.names.get((attr, id_.session_uid)) != id_.name:
                S.renamed.append((attr, id_.session_uid))
    except Exception:
        hr_features.report_error("hr_naming")


def _modal_running():
    wm = bpy.context.window_manager
    if wm is None:
        return False
    for win in wm.windows:
        for op in win.modal_operators:
            if op.bl_idname.startswith(TRANSFORM_PREFIXES):
                return True
    return False


def tick():
    numbering = SETTINGS["enabled"]
    if S.chain:
        return 0.5
    try:
        if not S.ready:
            snapshot()
            return 0.25
        if _modal_running():
            return 0.2
        copied = scene_copy_step()
        renamed = dict(copied)
        renamed.update(prefix_step())
        if numbering:
            renamed.update(process())
        elif renamed or _counts_changed():
            snapshot()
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
                    if copied:
                        bpy.ops.hr_naming.name_scene_copy('INVOKE_DEFAULT')
            except RuntimeError:
                pass  # No undo stack or dialog possible right now.
            except Exception:  # never let the timer die
                hr_features.report_error("hr_naming")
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


class HR_NAMING_OT_scene_prefix_update(Operator):
    """Give everything that belongs only to this scene its prefix, also names typed by hand"""
    bl_idname = "hr_naming.scene_prefix_update"
    bl_label = "Update Scene Prefix"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.scene is not None and context.scene.hr_scene_prefix

    def execute(self, context):
        if not S.ready:
            snapshot()
        renamed = prefix_step(force={context.scene.session_uid})
        if SETTINGS["enabled"]:
            renamed.update(process())
        snapshot()
        self.report({'INFO'}, "Renamed {} item{}".format(len(renamed), "" if len(renamed) == 1 else "s"))
        return {'FINISHED'}


def draw_outliner_header(self, context):
    space = context.space_data
    if space.display_mode not in {'VIEW_LAYER', 'SCENES'} or context.scene is None:
        return
    row = self.layout.row(align=True)
    row.prop(context.scene, "hr_scene_prefix", text="", icon='SCENE_DATA')
    sub = row.row(align=True)
    sub.active = context.scene.hr_scene_prefix
    sub.operator(HR_NAMING_OT_scene_prefix_update.bl_idname, text="", icon='FILE_REFRESH')


def _draw_settings(layout, context):
    # Drawn in this feature's row in Brew Features (Preferences › Add-ons).
    p = context.window_manager.hr_naming
    layout.use_property_split = True
    layout.use_property_decorate = False
    layout.prop(p, "enabled")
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
    sub = col.column(heading="Number")
    sub.prop(p, "objects")
    sub.prop(p, "collections")
    sub.prop(p, "data")
    sub.prop(p, "materials")
    sub.prop(p, "other")
    layout.separator()
    layout.prop(p, "scene_prefix")


def draw_menu(self, context):
    self.layout.separator()
    self.layout.operator(HR_NAMING_OT_renumber.bl_idname)


MENUS = ("OUTLINER_MT_object", "OUTLINER_MT_collection", "OUTLINER_MT_context_menu",
         "OUTLINER_MT_id_data")

classes = (HR_NamingProps, HR_NAMING_OT_renumber, scene_copy.HR_NAMING_OT_name_scene_copy,
           HR_NAMING_OT_scene_prefix_update)

HANDLERS = (
    ("load_post", _on_load),
    ("undo_post", _on_undo),
    ("redo_post", _on_redo),
    ("depsgraph_update_post", _on_depsgraph),
)


def _reset_state():
    """Forget the snapshot: while the feature was off nothing was watched, so the first tick takes
    a fresh one instead of numbering everything made or loaded in between."""
    S.ready = False
    S.busy = False
    S.chain = None
    S.renamed.clear()
    S.batches.clear()
    scene_copy.Pending.scene_uid = None


def _register():
    if not ACTIVE:
        return
    _reset_state()
    load_settings()
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.hr_naming = bpy.props.PointerProperty(type=HR_NamingProps)
    scene_prefix.register_props()
    bpy.types.OUTLINER_HT_header.append(draw_outliner_header)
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
    bpy.types.OUTLINER_HT_header.remove(draw_outliner_header)
    scene_prefix.unregister_props()
    del bpy.types.WindowManager.hr_naming
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    _reset_state()


# On/off switch and error capture (Preferences › Add-ons › Brew Features).
import hr_features  # noqa: E402

register, unregister = hr_features.gate("hr_naming", _register, _unregister,
                                        draw_settings=_draw_settings)
