# SPDX-License-Identifier: GPL-2.0-or-later
# fork: hr_features. The one list of Magnus's features (no bpy, so scripts/fork/check_features.py
# can read it). Every feature has a doc in docs/features/<id>.md. See AGENTS.md › Features.

from collections import namedtuple

# id: the feature's one name in code, docs, `fork: <id>` markers and `Feature: <id>` commit
#     trailers. For a Python feature it is the package name in scripts/startup/.
# name: the name Magnus sees (Preferences › Add-ons › Brew Features).
# switch: True if it can be turned off in Preferences; False for features that must always run.
# package: the Python package in scripts/startup/, or None (docs/tooling only).
# uses: ids of other features whose code this one needs (its doc's "Depends on" line). Before
#     removing a feature, remove these users too or move the shared parts to them (see the used
#     feature's Remove section). Checked by scripts/fork/check_features.py.
Feature = namedtuple("Feature", "id name switch package summary uses", defaults=((),))

FEATURES = (
    Feature("fork_tooling", "Fork Tooling", False, None,
            "Rules, docs and checks for this copy of Blender."),
    Feature("hr_features", "Brew Features", False, "hr_features",
            "This list: turn features on and off, see their errors."),
    Feature("hr_update", "Updates", False, "hr_update",
            "Round update button in the status bar, local build, rollback."),
    Feature("hr_naming", "Duplicate Names", True, "hr_naming",
            "Copies are named Name_01, Name_02 instead of Name.001."),
    Feature("hr_node_straighten", "Node Layout", True, "hr_node_straighten",
            "Shift+E pie: Clean Up, Straighten Links, Space Horizontally/Vertically."),
    Feature("hr_node_preview", "Preview Active", True, "hr_node_preview",
            "Alt+V shows the active node's result in the viewport."),
    Feature("hr_node_thumbnails", "Node Previews", True, "hr_node_thumbnails",
            "Alt+H shows each node's result above it (picture or value).",
            uses=("hr_node_preview",)),
    Feature("hr_node_snap", "Node Snapping", True, "hr_node_snap",
            "Ctrl while moving nodes: grid plus guides to other nodes, spacing and straight links.",
            uses=("hr_node_straighten",)),
    Feature("hr_graph_easing", "Graph Easing", True, "hr_graph_easing",
            "Graph Editor sidebar › Easing: drag an easing curve onto selected keys, presets, "
            "copy/paste easing."),
    Feature("hr_view_sync", "Workspace View Sync", True, "hr_view_sync",
            "Same 3D view, shading and overlays in every workspace; each workspace chooses what "
            "it syncs."),
    Feature("hr_paint_layers", "Paint Layers", True, "hr_paint_layers",
            "Layers editor (Editor Type menu): the active material's paint layers like Photoshop, "
            "on top of Ucupaint (downloaded once, pinned version)."),
    Feature("hr_render_presets", "Render Presets", True, "hr_render_presets",
            "Render tab: save all render settings as a preset; each camera can have its own "
            "preset, resolution, frames and output; Output tab: Render Each Camera."),
    Feature("hr_keymap_tweaks", "Keymap Tweaks", True, "hr_keymap_tweaks",
            "Ctrl+Space opens the F3 search; Alt+Space maximizes the area."),
    Feature("hr_context_bar", "Context Bar", True, "hr_context_bar",
            "Floating bar with up to 8 buttons you choose, that follows what is selected."),
)

BY_ID = {f.id: f for f in FEATURES}


def used_by(feature_id):
    """The features that need this one's code."""
    return [f for f in FEATURES if feature_id in f.uses]

# Environment variable that turns features off for one session without saving:
# "all" or a comma-separated list of ids (e.g. "hr_naming,hr_node_preview").
ENV_OFF = "BLENDER_HR_FEATURES_OFF"


def doc_path(feature_id):
    return "docs/features/{}.md".format(feature_id)
