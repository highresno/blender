# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_naming. Scene Prefix: a switch per scene (Outliner header, saved in the .blend) that puts
# the scene's name in front of what belongs to that scene only: objects, collections, their data and
# the scene's world (Bad_Cube_01). Each data-block remembers the prefix it was given (ID.hr_prefix),
# so renaming the scene renames exactly those names, and switching off takes them away again.
# Doc: docs/features/hr_naming.md.

import bpy
from bpy.props import BoolProperty, StringProperty

from . import rules

DELIM = "_"
DATA_ATTRS = ("meshes", "curves", "lights", "cameras", "armatures", "lattices", "metaballs",
              "grease_pencils", "volumes", "pointclouds", "hair_curves", "speakers", "lightprobes")


def register_props():
    bpy.types.Scene.hr_scene_prefix = BoolProperty(
        name="Scene Prefix",
        description="Put the scene's name in front of the names of its objects, collections, their "
                    "data and its world (Bad_Cube_01), and follow when the scene is renamed. Things "
                    "used in more than one scene get no prefix",
        default=False)
    # The prefix this data-block was given. Hidden: runtime properties only show with Developer
    # Extras.
    bpy.types.ID.hr_prefix = StringProperty(name="Scene Prefix Given", default="",
                                            options={'HIDDEN'})


def unregister_props():
    del bpy.types.ID.hr_prefix
    del bpy.types.Scene.hr_scene_prefix


def signature():
    """Changes when a scene is renamed, switched, or gets or loses objects or its world."""
    return tuple((s.session_uid, s.name, bool(getattr(s, "hr_scene_prefix", False)),
                  len(s.objects), len(s.collection.children_recursive),
                  s.world.session_uid if s.world else 0)
                 for s in bpy.data.scenes)


def any_active():
    return any(getattr(s, "hr_scene_prefix", False) for s in bpy.data.scenes)


def _owners():
    """{attr: {session_uid: set(scene session_uid)}} for every kind that can get a prefix."""
    obs, cols, worlds, data = {}, {}, {}, {}
    for s in bpy.data.scenes:
        su = s.session_uid
        for o in s.objects:
            obs.setdefault(o.session_uid, set()).add(su)
        for c in s.collection.children_recursive:
            cols.setdefault(c.session_uid, set()).add(su)
        if s.world:
            worlds.setdefault(s.world.session_uid, set()).add(su)
    for o in bpy.data.objects:
        d = o.data
        if d is not None:
            data.setdefault(d.session_uid, set()).update(obs.get(o.session_uid, ()))
    out = {"objects": obs, "collections": cols, "worlds": worlds}
    for attr in DATA_ATTRS:
        out[attr] = data
    return out


def _core(name, given):
    """The name without the prefix we gave it and without a Blender .001 from a clash."""
    if given and name.startswith(given + DELIM):
        name = name[len(given) + len(DELIM):]
    m = rules.BLENDER_SUFFIX.match(name)
    return m.group("base") if m else name


def sync(known, eligible, force=()):
    """Bring every prefix in line with the scenes. known: {attr: uids} from the last snapshot (new
    data-blocks get a prefix; older ones with a name typed by hand do not). force: scene uids whose
    things all get it (switch turned on, Update button). Returns ({(attr, uid): old_name},
    [(attr, uid)] that clashed and now carry a Blender .001)."""
    scenes = {s.session_uid: s for s in bpy.data.scenes}
    owners = _owners()
    renamed, clashes = {}, []
    for attr, mapping in owners.items():
        coll = getattr(bpy.data, attr, None)
        if coll is None:
            continue
        old_uids = known.get(attr, set())
        for id_ in list(coll):
            if not eligible(id_):
                continue
            uid = id_.session_uid
            scs = mapping.get(uid, ())
            owner = scenes.get(next(iter(scs))) if len(scs) == 1 else None
            want = owner.name if owner is not None and owner.hr_scene_prefix else ""
            given = id_.hr_prefix
            name = id_.name
            if given and not name.startswith(given + DELIM):
                # Its prefix was typed away by hand: it is not ours any more.
                id_.hr_prefix = given = ""
            if given == want:
                continue
            if not given:
                if name.startswith(want + DELIM):
                    id_.hr_prefix = want  # already looks right (typed by hand or data follows)
                    continue
                if uid in old_uids and owner.session_uid not in force:
                    continue  # a name typed by hand: only the Update button prefixes it
            new = (want + DELIM if want else "") + _core(name, given)
            id_.name = new
            id_.hr_prefix = want
            renamed[(attr, uid)] = name
            if rules.BLENDER_SUFFIX.match(id_.name):
                clashes.append((attr, uid))
    return renamed, clashes
