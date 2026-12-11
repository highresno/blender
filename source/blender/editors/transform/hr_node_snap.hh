/* SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edtransform
 *
 * fork: hr_node_snap. Ctrl while moving nodes snaps to the grid and to guides (edges and centers
 * of other nodes, Node Layout spacing, straight links). Off unless the Python feature
 * (scripts/startup/hr_node_snap/) turns it on. See docs/features/hr_node_snap.md.
 */

#pragma once

namespace blender::ed::transform {

struct TransInfo;

/** Set from Python (`SpaceNodeEditor.hr_snap_set`). Off by default. */
void hr_node_snap_set(bool enabled, float distance_px, float spacing_x, float spacing_y);

/**
 * Called first in the node editor's grid snapping. Returns true when it has snapped the
 * nodes itself (feature on and Ctrl or Shift held), so Blender's own grid snap must be skipped.
 */
bool hr_node_snap_apply(TransInfo *t);

/**
 * True when this feature owns Shift while moving nodes (X lock instead of precision), so the
 * mouse must not slow down.
 */
bool hr_node_snap_uses_shift(const TransInfo *t);

/** Draws the guide lines of the last #hr_node_snap_apply (view space). */
void hr_node_snap_draw(const TransInfo *t);

}  // namespace blender::ed::transform
