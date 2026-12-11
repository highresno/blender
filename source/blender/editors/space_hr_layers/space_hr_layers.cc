/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * fork: hr_paint_layers. Brew's "Layers" editor (Editor Type menu). This is only a shell: a
 * header and a panel region. Everything in it is drawn by Python panels and headers with
 * `bl_space_type = 'BREW_LAYERS'` (scripts/startup/hr_paint_layers/). When the feature is off,
 * no Python is registered and the editor only shows how to turn it on.
 * The space data is a plain SpaceLink (no DNA struct of its own). The official Blender does not
 * know this space type and opens such areas as a 3D Viewport.
 * See docs/features/hr_paint_layers.md.
 */

#include "BLI_listbase.hh"
#include "BLI_string.hh"
#include "BLI_string_utf8.hh"

#include "BKE_context.hh"
#include "BKE_screen.hh"

#include "BLT_translation.hh"

#include "DNA_space_types.h"

#include "ED_screen.hh"
#include "ED_space_api.hh"

#include "MEM_guardedalloc.h"

#include "WM_api.hh"
#include "WM_types.hh"

#include "UI_interface.hh"
#include "UI_interface_layout.hh"
#include "UI_resources.hh"
#include "UI_view2d.hh"

#include "BLO_read_write.hh"

namespace blender {

static SpaceLink *hr_layers_create(const ScrArea * /*area*/, const Scene * /*scene*/)
{
  SpaceLink *space = MEM_new<SpaceLink>("hr layers space");
  space->spacetype = SPACE_HR_LAYERS;

  {
    /* Header. */
    ARegion *region = BKE_area_region_new();
    BLI_addtail(&space->regionbase, region);
    region->regiontype = RGN_TYPE_HEADER;
    region->alignment = RGN_ALIGN_TOP;
  }
  {
    /* Main region: Python panels. */
    ARegion *region = BKE_area_region_new();
    BLI_addtail(&space->regionbase, region);
    region->regiontype = RGN_TYPE_WINDOW;
  }

  return space;
}

static void hr_layers_free(SpaceLink * /*sl*/) {}

static void hr_layers_init(wmWindowManager * /*wm*/, ScrArea * /*area*/) {}

static SpaceLink *hr_layers_duplicate(SpaceLink *sl)
{
  return MEM_dupalloc(sl);
}

static void hr_layers_blend_write(BlendWriter *writer, SpaceLink *sl)
{
  writer->write_struct(sl);
}

/* -------------------------------------------------------------------- */
/** \name Main Region
 * \{ */

static void hr_layers_main_region_init(wmWindowManager *wm, ARegion *region)
{
  region->v2d.scroll = V2D_SCROLL_RIGHT | V2D_SCROLL_VERTICAL_HIDE;
  ED_region_panels_init(wm, region);
}

static void hr_layers_main_region_listener(const wmRegionListenerParams *params)
{
  /* The layers follow the active object and material, and show image thumbnails. */
  switch (params->notifier->category) {
    case NC_SCENE:
    case NC_OBJECT:
    case NC_MATERIAL:
    case NC_NODE:
    case NC_IMAGE:
    case NC_TEXTURE:
    case NC_BRUSH:
    case NC_WINDOW:
    case NC_WM:
    case NC_SPACE:
      ED_region_tag_redraw(params->region);
      break;
    default:
      break;
  }
}

/* Shown only when no Python panel is registered (feature switched off). */
static bool hr_layers_fallback_panel_poll(const bContext *C, PanelType * /*pt*/)
{
  const ARegion *region = CTX_wm_region(C);
  return region && BLI_listbase_is_single(&region->runtime->type->paneltypes);
}

static void hr_layers_fallback_panel_draw(const bContext * /*C*/, Panel *panel)
{
  ui::Layout &col = panel->layout->column(false);
  col.label(IFACE_("Layers is switched off."), ICON_INFO);
  col.label(IFACE_("Turn on Paint Layers in Preferences > Add-ons > Brew Features."), ICON_NONE);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Header Region
 * \{ */

static void hr_layers_header_region_init(wmWindowManager * /*wm*/, ARegion *region)
{
  ED_region_header_init(region);
}

static void hr_layers_header_region_draw(const bContext *C, ARegion *region)
{
  ED_region_header(C, region);
}

/* Only the editor type menu, when no Python header is registered (feature switched off). */
static bool hr_layers_fallback_header_poll(const bContext *C, HeaderType * /*ht*/)
{
  const ARegion *region = CTX_wm_region(C);
  return region && BLI_listbase_is_single(&region->runtime->type->headertypes);
}

static void hr_layers_fallback_header_draw(const bContext *C, Header *header)
{
  ui::template_header(header->layout, const_cast<bContext *>(C));
}

/** \} */

void ED_spacetype_hr_layers()
{
  std::unique_ptr<SpaceType> st = std::make_unique<SpaceType>();
  ARegionType *art;

  st->spaceid = SPACE_HR_LAYERS;
  STRNCPY(st->name, "Layers");
  st->struct_size = sizeof(SpaceLink);

  st->create = hr_layers_create;
  st->free = hr_layers_free;
  st->init = hr_layers_init;
  st->duplicate = hr_layers_duplicate;
  st->blend_write = hr_layers_blend_write;

  /* Main region. */
  art = MEM_new_zeroed<ARegionType>("spacetype hr layers region");
  art->regionid = RGN_TYPE_WINDOW;
  art->init = hr_layers_main_region_init;
  art->layout = ED_region_panels_layout;
  art->draw = ED_region_panels_draw;
  art->listener = hr_layers_main_region_listener;
  art->keymapflag = ED_KEYMAP_UI | ED_KEYMAP_FRAMES;
  {
    PanelType *pt = MEM_new_zeroed<PanelType>("hr layers fallback panel");
    STRNCPY_UTF8(pt->idname, "BREW_LAYERS_PT_switched_off");
    STRNCPY_UTF8(pt->label, N_("Layers"));
    STRNCPY_UTF8(pt->translation_context, BLT_I18NCONTEXT_DEFAULT_BPYRNA);
    pt->space_type = SPACE_HR_LAYERS;
    pt->region_type = RGN_TYPE_WINDOW;
    pt->poll = hr_layers_fallback_panel_poll;
    pt->draw = hr_layers_fallback_panel_draw;
    pt->flag = PANEL_TYPE_NO_HEADER | PANEL_TYPE_NO_SEARCH;
    BLI_addtail(&art->paneltypes, pt);
  }
  BLI_addhead(&st->regiontypes, art);

  /* Header. */
  art = MEM_new_zeroed<ARegionType>("spacetype hr layers region");
  art->regionid = RGN_TYPE_HEADER;
  art->prefsizey = HEADERY;
  art->keymapflag = ED_KEYMAP_UI | ED_KEYMAP_VIEW2D | ED_KEYMAP_HEADER;
  art->init = hr_layers_header_region_init;
  art->draw = hr_layers_header_region_draw;
  {
    HeaderType *ht = MEM_new_zeroed<HeaderType>("hr layers fallback header");
    STRNCPY_UTF8(ht->idname, "BREW_LAYERS_HT_switched_off");
    ht->space_type = SPACE_HR_LAYERS;
    ht->region_type = RGN_TYPE_HEADER;
    ht->poll = hr_layers_fallback_header_poll;
    ht->draw = hr_layers_fallback_header_draw;
    BLI_addtail(&art->headertypes, ht);
  }
  BLI_addhead(&st->regiontypes, art);

  BKE_spacetype_register(std::move(st));
}

}  // namespace blender
