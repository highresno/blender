/* SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edinterface
 *
 * fork: hr_naming. Not in upstream Blender.
 *
 * Magnus's scene tags: a data-block that belongs to one scene is named "Camera@Scene_02" (see
 * scripts/startup/hr_naming). The name stays like that in the file; this build draws it as
 * "Camera" followed by the scene name in small grey text. Only a tag that matches an existing
 * scene counts, so any other text with an "@" is drawn as it is.
 */

#pragma once

#include <cstring>

#include "BKE_global.hh"
#include "BKE_main.hh"

#include "BLF_api.hh"

#include "DNA_scene_types.h"
#include "DNA_userdef_types.h"
#include "DNA_vec_types.h"

#include "UI_interface_c.hh"

namespace blender::hr_naming {

/** The tag a scene gives its data-blocks, as `rules.scene_tag()` in Python makes it:
 * "@" becomes "-" and a trailing ".001" becomes "_001". */
inline bool scene_tag_matches(const char *tag, const size_t tag_len, const char *scene_name)
{
  const size_t len = strlen(scene_name);
  if (len != tag_len) {
    return false;
  }
  /* Where a trailing ".<digits>" starts, if any (3 or more digits, as Blender's own suffix). */
  size_t dot = len;
  size_t digits = 0;
  while (digits < len && scene_name[len - 1 - digits] >= '0' && scene_name[len - 1 - digits] <= '9')
  {
    digits++;
  }
  if (digits >= 3 && digits < len && scene_name[len - 1 - digits] == '.') {
    dot = len - 1 - digits;
  }
  for (size_t i = 0; i < len; i++) {
    char c = scene_name[i];
    if (c == '@') {
      c = '-';
    }
    else if (i == dot) {
      c = '_';
    }
    if (c != tag[i]) {
      return false;
    }
  }
  return true;
}

/**
 * Offset of the "@" that starts a scene tag in `name` (only its first `len` bytes when `len` is
 * not negative), or -1 when there is none.
 */
inline int scene_tag_offset(const char *name, const int len = -1)
{
  const Main *bmain = G_MAIN;
  if (bmain == nullptr || name == nullptr) {
    return -1;
  }
  const size_t n = (len < 0) ? strlen(name) : strnlen(name, size_t(len));
  const char *at = nullptr;
  for (size_t i = n; i > 0; i--) {
    if (name[i - 1] == '@') {
      at = name + i - 1;
      break;
    }
  }
  if (at == nullptr || at == name || size_t(at - name) + 1 >= n) {
    return -1;
  }
  const char *tag = at + 1;
  const size_t tag_len = n - size_t(tag - name);
  for (const Scene &scene : bmain->scenes) {
    if (scene_tag_matches(tag, tag_len, scene.id.name + 2)) {
      return int(at - name);
    }
  }
  return -1;
}

/** `name` without its scene tag, in `buf` when there is one; `name` itself otherwise. */
inline const char *strip_scene_tag(const char *name, char *buf, const size_t buf_maxncpy)
{
  const int at = scene_tag_offset(name);
  if (at <= 0 || size_t(at) >= buf_maxncpy) {
    return name;
  }
  memcpy(buf, name, size_t(at));
  buf[at] = '\0';
  return buf;
}

/**
 * Draw `tag` (the scene name, without the "@") small and grey, starting a little right of `x`,
 * inside `rect`. Restores `fstyle` afterwards.
 */
inline void draw_scene_tag(const uiFontStyle *fstyle,
                           const rcti *rect,
                           const int x,
                           const char *tag,
                           const size_t tag_len,
                           const uchar text_color[4])
{
  uiFontStyle style = *fstyle;
  style.shadow = 0;
  style.points *= 0.8f;
  const uchar color[4] = {
      text_color[0], text_color[1], text_color[2], uchar(float(text_color[3]) * 0.55f)};
  rcti tag_rect = *rect;
  tag_rect.xmin = x + int(0.35f * float(U.widget_unit));
  if (tag_rect.xmin < tag_rect.xmax) {
    ui::FontStyleDrawParams params{};
    params.align = ui::UI_STYLE_TEXT_LEFT;
    ui::fontstyle_draw(&style, &tag_rect, tag, tag_len, color, &params);
  }
  ui::fontstyle_set(fstyle);
}

/** Width `draw_scene_tag()` takes, including the gap before it. */
inline int scene_tag_width(const uiFontStyle *fstyle, const char *tag, const size_t tag_len)
{
  uiFontStyle style = *fstyle;
  style.points *= 0.8f;
  ui::fontstyle_set(&style);
  const int width = int(BLF_width(style.uifont_id, tag, tag_len)) +
                    int(0.35f * float(U.widget_unit));
  ui::fontstyle_set(fstyle);
  return width;
}

}  // namespace blender::hr_naming
