# 0003: Brew Features is the one place to switch features and change their settings

Date: 2026-12-10
Status: Accepted

## Context
Magnus wants every feature we build to be in one list where it can be switched fully off, so the
AI is forced to document and place things correctly. He was grilled on it on 2026-12-10.

## Decision
- The list stays in Preferences › Add-ons, at the top, above Blender's add-on list (no own tab:
  that needs C++, and Magnus chose not to).
- One collapsed row per feature: switch, name, state; expanded: summary, settings, Copy Report.
- A feature's preference-type settings move into its row (`draw_settings`); features may not add
  Preferences panels. Controls used while working (Overlays, menus, keys, the update button) stay
  where they are used.
- Settings of a tool used while working in an editor stay next to the tool in that editor
  (Magnus 2026-12-11, confirmed 2026-12-12): Node Layout and Node Snapping in the node editor's
  sidebar › Tool, Graph Easing in the Graph Editor's sidebar › Easing. The Brew Features row is
  for the switch, state and settings that are not tied to one tool.
- Off is fully off: the Python is unregistered, and C++ parts are written to do nothing without
  it (no C++ checks of the switch).
- Updates and Brew Features stay always on (0002).
- `scripts/fork/check_features.py` enforces the switch, the "Switch off:" note and the ban on
  Preferences panels.

## Why
One place per concept and less C++, so upstream syncs stay easy. Checks, not text rules, keep the
AI from scattering settings.
