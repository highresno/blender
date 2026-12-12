/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * fork: hr_paint_layers. Reading old Experimental files: Brew's Layers editor had space type 64
 * until 2026-12-12, now SPACE_HR_LAYERS (31, below 32 because space types are used as bits).
 * Called from direct_link_area() in screen.cc. See docs/features/hr_paint_layers.md.
 */

#pragma once

#include "DNA_screen_types.h"
#include "DNA_space_types.h"

#include "BLI_listbase.hh"

namespace blender {

inline void hr_layers_version_space_type(ScrArea *area)
{
  constexpr char old_space_type = 64;
  if (area->spacetype == old_space_type) {
    area->spacetype = SPACE_HR_LAYERS;
  }
  for (SpaceLink &sl : area->spacedata) {
    if (sl.spacetype == old_space_type) {
      sl.spacetype = SPACE_HR_LAYERS;
    }
  }
}

}  // namespace blender
