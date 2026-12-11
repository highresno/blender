# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

# fork: hr_paint_layers. Brew's Layers editor: an empty editor whose contents are drawn by Python
# (scripts/startup/hr_paint_layers/). See docs/features/hr_paint_layers.md.

set(INC
  ../include
)

set(INC_SYS
)

set(SRC
  space_hr_layers.cc
)

set(LIB
  PRIVATE bf::blenkernel
  PRIVATE bf::blenlib
  PRIVATE bf::blenloader
  PRIVATE bf::blentranslation
  PRIVATE bf::dna
  PRIVATE bf::intern::guardedalloc
  PRIVATE bf::windowmanager
)

blender_add_lib(bf_editor_space_hr_layers "${SRC}" "${INC}" "${INC_SYS}" "${LIB}")
