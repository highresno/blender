# Glossary

Names in Magnus's Blender (Blender Brew). One row per concept. Code names are generic and stable;
UI names can change (keep the old name under Notes). Blender's own terms are not listed.

## Process

| UI name | Code name | Where defined | Notes / old names |
| --- | --- | --- | --- |
| Feature | feature id (`hr_<name>`) | `scripts/startup/hr_features/registry.py` | One thing Magnus asked for that upstream does not have. Has one doc, one switch (if switchable), one package. Avoid: plugin, add-on, mod. |
| Feature doc | `docs/features/<id>.md` | `docs/features/_template.md` | The one place that describes a feature: what, why, files, commits, debug, on sync, remove. |
| Brew Features | `hr_features` | `scripts/startup/hr_features/` | The list at the top of Preferences › Add-ons: one collapsed row per feature (switch, state; expanded: summary, settings, Copy Report). Not a separate Preferences tab (Magnus chose Add-ons, 2026-12-10). |
| Switch | `hr_features.gate()`, `is_on()` | `scripts/startup/hr_features/__init__.py` | Turns a whole feature on or off: off means none of its Python runs and its C++ does nothing on its own. Not the same as a feature's own settings (e.g. "Number Duplicates"). |
| Feature settings | `draw_settings(layout, context)` | the feature's `__init__.py`, passed to `gate()` | Preference-type settings of a feature, drawn in its Brew Features row. Avoid: own Preferences panel. |
| Feature report | `report_text()` | `scripts/startup/hr_features/__init__.py` | "Copy Report": version, commit, states and errors to paste to the AI. |
| Fork marker | `# fork: <id>` / `/* fork: <id> */` | AGENTS.md | Comment on every edit in an upstream file, naming the feature. Older markers name only the package or say `fork:`. |
| Feature trailer | `Feature: <id>` | AGENTS.md | Last line of every commit body; `git log --grep "Feature: <id>"` finds a feature's commits. |
| Upstream | `upstream` remote | `UPSTREAM.md` | The official Blender (github.com/blender/blender). |
| Fork Tooling | `fork_tooling` | `docs/features/fork_tooling.md` | Rules, docs and checks; nothing that runs in Blender. |

## Features

| UI name | Code name | Where defined | Notes / old names |
| --- | --- | --- | --- |
| Updates | `hr_update` | `scripts/startup/hr_update/`, `scripts/fork/hr.ps1` | Round button in the top bar and its popover. |
| Stable / Experimental | `E.STABLE` / `E.EXPERIMENTAL` (channel) | `scripts/startup/hr_update/engine.py` | Branches `main` / `experimental`. |
| Blender Brew <version> | `BLENDER_HR_APP_NAME` | `scripts/fork/hr.ps1` | App name. Old: BlenderM, Blender HR. |
| Duplicate Names | `hr_naming` | `scripts/startup/hr_naming/` | `Name_01` instead of `Name.001`. |
| Scene tag | tag (`@`) | `scripts/startup/hr_naming/rules.py` | `Name_01@Scene` on data in one scene. Drawn as `Name_01` + small grey `Scene` (`HR_scene_tag.hh`). |
| Scene Names (switch) | `hr_scene_names` (Scene property, custom prop on every scene) | `scripts/startup/hr_naming/__init__.py` | Per file, Properties › Scene. Old: "Scene Tags" setting in Preferences. |
| Straighten Links | `hr_node_straighten` | `scripts/startup/hr_node_straighten/` | Shift+E in the node editor. |
| Preview Active | `hr_node_preview` | `scripts/startup/hr_node_preview/` | Alt+V; helper nodes carry `hr_preview`. |
| Node Previews | `hr_node_thumbnails` | `scripts/startup/hr_node_thumbnails/` | Alt+H; picture (Shader) or value text (Geometry Nodes) above every node. Not the same as Preview Active. |
