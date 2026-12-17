/* SPDX-License-Identifier: GPL-2.0-or-later */
/* fork: hr_context_bar. Floating Context Bar region (one per editor, shown only where the mouse
 * is) and a small SVG-to-PNG icon writer for its icons. Python (scripts/startup/hr_context_bar)
 * draws the buttons with a Header registered for region type HR_CONTEXT_BAR and stores the bar's
 * position in WindowManager["hr_context_bar"]. See docs/features/hr_context_bar.md. */

#include <algorithm>
#include <cfloat>
#include <cmath>
#include <cstdio>
#include <string>

#include "MEM_guardedalloc.h"

#include "DNA_screen_types.h"
#include "DNA_space_types.h"
#include "DNA_windowmanager_types.h"

#include "BLI_listbase.hh"
#include "BLI_rect.hh"
#include "BLI_string.hh"

#include "BKE_context.hh"
#include "BKE_idprop.hh"
#include "BKE_screen.hh"

#include "IMB_imbuf.hh"
#include "IMB_imbuf_types.hh"

#include "GPU_framebuffer.hh"

#include "WM_api.hh"
#include "WM_types.hh"

#include "ED_hr_context_bar.hh"
#include "ED_screen.hh"

#include "UI_interface_c.hh"
#include "UI_resources.hh"
#include "UI_view2d.hh"

#include "nanosvgrast.h"

extern "C" const char *blf_get_icon_svg(int icon);

namespace blender {

/* -------------------------------------------------------------------- */
/** \name Settings written by Python
 *
 * WindowManager["hr_context_bar"] exists only while the feature is on. It holds
 * `pos_<spacetype>` = [x, y] (pixels at UI scale 1, from the top left of the editor's main
 * region) and `off_<spacetype>` = 1 for editors where the bar is switched off.
 * \{ */

static IDProperty *cb_settings(const wmWindowManager *wm)
{
  if (wm == nullptr || wm->id.properties == nullptr) {
    return nullptr;
  }
  IDProperty *group = IDP_GetPropertyFromGroup(wm->id.properties, "hr_context_bar");
  return (group && group->type == IDP_GROUP) ? group : nullptr;
}

static bool cb_space_on(const IDProperty *group, const int spacetype)
{
  char key[32];
  SNPRINTF(key, "off_%d", spacetype);
  const IDProperty *prop = IDP_GetPropertyFromGroup(group, key);
  return !(prop && prop->type == IDP_INT && IDP_int_get(prop) != 0);
}

static bool cb_pos_get(const IDProperty *group, const int spacetype, int r_pos[2])
{
  char key[32];
  SNPRINTF(key, "pos_%d", spacetype);
  const IDProperty *prop = IDP_GetPropertyFromGroup(group, key);
  if (prop == nullptr || prop->type != IDP_ARRAY || prop->subtype != IDP_INT || prop->len < 2) {
    return false;
  }
  const int *values = IDP_array_int_get(prop);
  r_pos[0] = values[0];
  r_pos[1] = values[1];
  return true;
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Region type
 * \{ */

static void cb_region_hide(ScrArea *area, ARegion *region)
{
  region->flag |= RGN_FLAG_HIDDEN;
  /* Like the redo panel: an empty rect so events never reach a hidden bar. */
  BLI_rcti_init(&region->winrct, 0, 0, 0, 0);
  ED_area_tag_redraw(area);
}

/** Turn the stored top-left position into the floating region's offsets. */
static void cb_apply_position(const bContext *C, ScrArea *area, ARegion *region)
{
  const IDProperty *group = cb_settings(CTX_wm_manager(C));
  const ARegion *region_main = BKE_area_find_region_type(area, RGN_TYPE_WINDOW);
  if (group == nullptr || region_main == nullptr) {
    return;
  }
  int pos[2] = {40, 12};
  cb_pos_get(group, area->spacetype, pos);

  /* Floating regions are placed from the lower left of the area, inset by a quarter unit. */
  const int base_x = area->totrct.xmin + UI_UNIT_X / 4;
  const int base_y = area->totrct.ymin + UI_UNIT_Y / 4;
  const int height = std::max(int(region->winy), int(HEADERY * UI_SCALE_FAC));
  const int want_x = region_main->winrct.xmin + int(pos[0] * UI_SCALE_FAC);
  const int want_y = region_main->winrct.ymax - int(pos[1] * UI_SCALE_FAC) - height;
  const float offset_x = float(std::max(0, want_x - base_x));
  const float offset_y = float(std::max(0, want_y - base_y));

  if (region->runtime->offset_x != offset_x || region->runtime->offset_y != offset_y) {
    region->runtime->offset_x = offset_x;
    region->runtime->offset_y = offset_y;
    ED_area_tag_region_size_update(area, region);
    ED_area_tag_redraw(area);
  }
}

static void cb_region_init(wmWindowManager * /*wm*/, ARegion *region)
{
  ED_region_header_init(region);
  region->flag &= ~RGN_FLAG_INDICATE_OVERFLOW;
  ui::region_handlers_add(&region->runtime->handlers);
}

static void cb_region_layout(const bContext *C, ARegion *region)
{
  ScrArea *area = CTX_wm_area(C);
  if (area != nullptr) {
    cb_apply_position(C, area, region);
  }
  ED_region_header_layout(C, region);
}

static void cb_region_draw(const bContext *C, ARegion *region)
{
  ui::view2d_view_restore(C);
  GPU_clear_color(0.0f, 0.0f, 0.0f, 0.0f);

  if (region->runtime->uiblocks.is_empty()) {
    return;
  }

  /* A rounded backdrop in the editor's header color, so the bar reads like Blender's own
   * floating header sections. */
  float color[4];
  ui::theme::get_color_4fv(TH_HEADER, color);
  color[3] = std::max(color[3], 0.94f);
  rctf rect;
  BLI_rctf_init(&rect, 0.0f, float(region->winx), 0.0f, float(region->winy));
  ui::draw_roundbox_corner_set(ui::CNR_ALL);
  ui::draw_roundbox_aa(&rect, true, 6.0f * UI_SCALE_FAC, color);

  ui::view2d_view_ortho(&region->v2d);
  ui::blocklist_update_window_matrix(C, &region->runtime->uiblocks);
  ui::blocklist_draw(C, &region->runtime->uiblocks);
  ui::view2d_view_restore(C);
}

static void cb_region_listener(const wmRegionListenerParams *params)
{
  /* The bar follows the selection, mode and active item, which many notifiers can change.
   * The region is one row of buttons, so redrawing it often is cheap. */
  switch (params->notifier->category) {
    case NC_WM:
    case NC_WINDOW:
    case NC_SCREEN:
    case NC_SCENE:
    case NC_OBJECT:
    case NC_GEOM:
    case NC_MATERIAL:
    case NC_NODE:
    case NC_SPACE:
    case NC_ID:
    case NC_TEXTURE:
    case NC_LAMP:
    case NC_CAMERA:
    case NC_WORLD:
    case NC_IMAGE:
    case NC_ANIMATION:
      ED_region_tag_redraw(params->region);
      break;
    default:
      break;
  }
}

static ARegionType *cb_region_type_create()
{
  ARegionType *art = MEM_new_zeroed<ARegionType>(__func__);
  art->regionid = RGN_TYPE_HR_CONTEXT_BAR;
  art->keymapflag = ED_KEYMAP_UI | ED_KEYMAP_VIEW2D;
  art->prefsizex = AREAMINX;
  art->prefsizey = HEADERY;
  art->init = cb_region_init;
  art->layout = cb_region_layout;
  art->draw = cb_region_draw;
  art->listener = cb_region_listener;
  return art;
}

void ED_hr_context_bar_register_region_types()
{
  for (const std::unique_ptr<SpaceType> &st : BKE_spacetypes_list()) {
    if (ELEM(st->spaceid, SPACE_TOPBAR, SPACE_STATUSBAR, SPACE_EMPTY)) {
      continue;
    }
    if (BKE_regiontype_from_id(st.get(), RGN_TYPE_HR_CONTEXT_BAR) != nullptr) {
      continue;
    }
    BLI_addtail(&st->regiontypes, cb_region_type_create());
  }
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Follow the mouse
 * \{ */

static ARegion *cb_region_add(ScrArea *area, ARegionType *art)
{
  ARegion *region = BKE_area_region_new();
  ARegion *region_win = BKE_area_find_region_type(area, RGN_TYPE_WINDOW);
  if (region_win) {
    BLI_insertlinkbefore(&area->regionbase, region_win, region);
  }
  else {
    BLI_addtail(&area->regionbase, region);
  }
  region->regiontype = RGN_TYPE_HR_CONTEXT_BAR;
  region->alignment = RGN_ALIGN_FLOAT;
  region->overlap = true;
  region->flag |= RGN_FLAG_DYNAMIC_SIZE;
  region->runtime->type = art;
  return region;
}

void ED_hr_context_bar_follow_mouse(bContext *C, wmWindow *win, bScreen *screen, ScrArea *area)
{
  if (area == nullptr || ED_area_is_global(area)) {
    /* Over the top bar, status bar or outside: keep the bar where it is. */
    return;
  }
  if (C == nullptr) {
    /* ED_screens_init() calls ED_screen_set_active_region() without a context while a file
     * loads (at startup too). The next mouse move places the bar. */
    return;
  }
  wmWindowManager *wm = CTX_wm_manager(C);
  const IDProperty *group = cb_settings(wm);

  ED_screen_areas_iter (win, screen, area_iter) {
    if (ED_area_is_global(area_iter) || area_iter->type == nullptr) {
      continue;
    }
    ARegionType *art = BKE_regiontype_from_id(area_iter->type, RGN_TYPE_HR_CONTEXT_BAR);
    if (art == nullptr) {
      continue;
    }
    ARegion *region = BKE_area_find_region_type(area_iter, RGN_TYPE_HR_CONTEXT_BAR);
    const bool want = group != nullptr && area_iter == area &&
                      cb_space_on(group, area_iter->spacetype) &&
                      !art->headertypes.is_empty();
    if (!want) {
      if (region && !(region->flag & RGN_FLAG_HIDDEN)) {
        cb_region_hide(area_iter, region);
      }
      continue;
    }
    if (region == nullptr) {
      region = cb_region_add(area_iter, art);
      region->flag |= RGN_FLAG_HIDDEN;
    }
    if (region->flag & RGN_FLAG_HIDDEN) {
      region->flag &= ~RGN_FLAG_HIDDEN;
      ED_area_tag_region_size_update(area_iter, region);
      ED_area_update_region_sizes(wm, win, area_iter);
      ED_region_floating_init(region);
      ED_region_tag_redraw(region);
      ED_area_tag_redraw(area_iter);
    }
  }
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Icon writer
 * \{ */

bool ED_hr_context_bar_icon_write(const char *svg,
                                  const int builtin_icon,
                                  const char *filepath,
                                  int size,
                                  const bool fit,
                                  const float padding,
                                  const float color[4],
                                  const bool keep_colors)
{
  std::string source;
  if (svg && svg[0]) {
    source = svg;
  }
  else {
    const char *builtin = blf_get_icon_svg(builtin_icon);
    if (builtin == nullptr || builtin[0] == '\0') {
      return false;
    }
    source = builtin;
  }
  size = std::clamp(size, 8, 512);

  /* nanosvg does not know `currentColor` (Tabler, Lucide, most icon sets): draw it white. */
  for (size_t at = source.find("currentColor"); at != std::string::npos;
       at = source.find("currentColor", at))
  {
    source.replace(at, 12, "#ffffff");
  }

  /* nsvgParse changes the text it reads. */
  NSVGimage *image = nsvgParse(source.data(), "px", 96.0f);
  if (image == nullptr) {
    return false;
  }
  if (image->width <= 0.0f || image->height <= 0.0f) {
    nsvgDelete(image);
    return false;
  }

  /* The area to show: the whole image, or the bounding box of what is drawn (strokes included). */
  float box[4] = {0.0f, 0.0f, image->width, image->height};
  if (fit) {
    float found[4] = {FLT_MAX, FLT_MAX, -FLT_MAX, -FLT_MAX};
    for (NSVGshape *shape = image->shapes; shape; shape = shape->next) {
      if (!(shape->flags & NSVG_FLAGS_VISIBLE) ||
          (shape->fill.type == NSVG_PAINT_NONE && shape->stroke.type == NSVG_PAINT_NONE))
      {
        /* Invisible helper shapes (Tabler's 24x24 frame) must not count. */
        continue;
      }
      const float half_stroke = (shape->stroke.type != NSVG_PAINT_NONE) ?
                                    shape->strokeWidth * 0.5f :
                                    0.0f;
      found[0] = std::min(found[0], shape->bounds[0] - half_stroke);
      found[1] = std::min(found[1], shape->bounds[1] - half_stroke);
      found[2] = std::max(found[2], shape->bounds[2] + half_stroke);
      found[3] = std::max(found[3], shape->bounds[3] + half_stroke);
    }
    if (found[2] > found[0] && found[3] > found[1]) {
      std::copy(found, found + 4, box);
    }
  }

  /* Square the box around its center, then add the padding (given out of 16 icon pixels). */
  const float side_raw = std::max(box[2] - box[0], box[3] - box[1]);
  const float side = side_raw * (1.0f + 2.0f * std::max(0.0f, padding) / 16.0f);
  const float center_x = (box[0] + box[2]) * 0.5f;
  const float center_y = (box[1] + box[3]) * 0.5f;
  const float scale = float(size) / side;
  const float tx = -(center_x - side * 0.5f) * scale;
  const float ty = -(center_y - side * 0.5f) * scale;

  NSVGrasterizer *rast = nsvgCreateRasterizer();
  if (rast == nullptr) {
    nsvgDelete(image);
    return false;
  }
  ImBuf *ibuf = IMB_allocImBuf(size, size, ImBufFlags::ByteData);
  if (ibuf == nullptr) {
    nsvgDeleteRasterizer(rast);
    nsvgDelete(image);
    return false;
  }
  uchar *pixels = ibuf->byte_data_for_write();
  nsvgRasterize(rast, image, tx, ty, scale, pixels, size, size, size * 4);
  nsvgDeleteRasterizer(rast);
  nsvgDelete(image);

  if (!keep_colors && color) {
    const uchar rgb[3] = {uchar(std::clamp(color[0], 0.0f, 1.0f) * 255.0f + 0.5f),
                          uchar(std::clamp(color[1], 0.0f, 1.0f) * 255.0f + 0.5f),
                          uchar(std::clamp(color[2], 0.0f, 1.0f) * 255.0f + 0.5f)};
    for (int i = 0; i < size * size; i++) {
      pixels[i * 4 + 0] = rgb[0];
      pixels[i * 4 + 1] = rgb[1];
      pixels[i * 4 + 2] = rgb[2];
    }
  }

  IMB_flipy(ibuf);
  ibuf->ftype = IMB_FTYPE_PNG;
  const bool ok = IMB_save_image(ibuf, filepath, ImBufFlags::ByteData);
  IMB_freeImBuf(ibuf);
  return ok;
}

/** \} */

}  // namespace blender
