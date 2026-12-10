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
 *
 * All the logic lives here. The upstream files only swap a ui:: call for the hr_naming:: one of
 * the same name and arguments (marked `fork: hr_naming`), so a merge conflict is one line.
 */

#pragma once

#include <algorithm>
#include <cstring>

#include "BKE_global.hh"
#include "BKE_main.hh"

#include "BLF_api.hh"

#include "DNA_ID.h"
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

/** Cut `str` at its scene tag, in place ("Camera@Scene_02" -> "Camera"). For edit fields. */
inline void strip_scene_tag_inplace(char *str)
{
  const int at = scene_tag_offset(str);
  if (at > 0) {
    str[at] = '\0';
  }
}

/** Remove every " Name@Scene" tag from a line of text such as the viewport info line, in place:
 * an "@" followed by a scene's tag up to the end, a space or a "|". */
inline void strip_scene_tags_in_text(char *text)
{
  const Main *bmain = G_MAIN;
  if (bmain == nullptr || text == nullptr) {
    return;
  }
  for (char *at = strchr(text, '@'); at != nullptr; at = strchr(at + 1, '@')) {
    size_t end = 1;
    while (at[end] != '\0' && at[end] != ' ' && at[end] != '|') {
      end++;
    }
    for (const Scene &scene : bmain->scenes) {
      if (at != text && scene_tag_matches(at + 1, end - 1, scene.id.name + 2)) {
        memmove(at, at + end, strlen(at + end) + 1);
        at--;
        break;
      }
    }
  }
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

/* -------------------------------------------------------------------- */
/** \name Drop-in replacements for the ui:: text functions
 *
 * Same arguments as the ui:: function of the same name. Upstream files only swap the call
 * (marked `fork: hr_naming`), so a merge conflict there is one line.
 * \{ */

/** #ui::fontstyle_draw_ex(), drawing a scene tag small and grey after the name. The returned
 * width (`r_info`) includes the tag. */
inline void fontstyle_draw_ex(const uiFontStyle *fs,
                              const rcti *rect,
                              const char *str,
                              const size_t str_len,
                              const uchar col[4],
                              const ui::FontStyleDrawParams *fs_params,
                              int *r_xofs,
                              int *r_yofs,
                              ResultBLF *r_info)
{
  const size_t len = strnlen(str, str_len);
  const int at = scene_tag_offset(str, int(len));
  if (at <= 0) {
    ui::fontstyle_draw_ex(fs, rect, str, str_len, col, fs_params, r_xofs, r_yofs, r_info);
    return;
  }
  int xofs = 0, yofs = 0;
  ResultBLF info{};
  ui::fontstyle_draw_ex(fs, rect, str, size_t(at), col, fs_params, &xofs, &yofs, &info);
  const char *tag = str + at + 1;
  const size_t tag_len = len - size_t(at) - 1;
  draw_scene_tag(fs, rect, rect->xmin + xofs + info.width, tag, tag_len, col);
  if (r_xofs) {
    *r_xofs = xofs;
  }
  if (r_yofs) {
    *r_yofs = yofs;
  }
  if (r_info) {
    *r_info = info;
    r_info->width += scene_tag_width(fs, tag, tag_len);
  }
}

/** #ui::fontstyle_draw_simple(), drawing a scene tag small and grey after the name. */
inline void fontstyle_draw_simple(
    const uiFontStyle *fs, const float x, const float y, const char *str, const uchar col[4])
{
  const int at = scene_tag_offset(str);
  if (at <= 0) {
    ui::fontstyle_draw_simple(fs, x, y, str, col);
    return;
  }
  char name[MAX_ID_NAME];
  const size_t n = std::min(size_t(at), sizeof(name) - 1);
  memcpy(name, str, n);
  name[n] = '\0';
  ui::fontstyle_draw_simple(fs, x, y, name, col);
  const char *tag = str + at + 1;
  uiFontStyle style = *fs;
  style.shadow = 0;
  style.points *= 0.8f;
  const uchar color[4] = {col[0], col[1], col[2], uchar(float(col[3]) * 0.55f)};
  const float tag_x = x + float(ui::fontstyle_string_width(fs, name)) +
                      0.35f * float(U.widget_unit);
  ui::fontstyle_draw_simple(&style, tag_x, y, tag, color);
  ui::fontstyle_set(fs);
}

/** #ui::fontstyle_string_width(), as #fontstyle_draw_simple() draws it. */
inline int fontstyle_string_width(const uiFontStyle *fs, const char *str)
{
  const int at = scene_tag_offset(str);
  if (at <= 0) {
    return ui::fontstyle_string_width(fs, str);
  }
  char name[MAX_ID_NAME];
  const size_t n = std::min(size_t(at), sizeof(name) - 1);
  memcpy(name, str, n);
  name[n] = '\0';
  const char *tag = str + at + 1;
  return ui::fontstyle_string_width(fs, name) + scene_tag_width(fs, tag, strlen(tag));
}

/** #ui::text_clip_middle_ex(): clips only the name, so the scene tag stays whole. */
inline float text_clip_middle_ex(const uiFontStyle *fstyle,
                                 char *str,
                                 const float okwidth,
                                 const float minwidth,
                                 const size_t str_maxncpy,
                                 const char rpart_sep,
                                 const bool clip_right_if_tight = true,
                                 const bool shorten_template_variables = false)
{
  const int at = scene_tag_offset(str);
  if (at <= 0) {
    return ui::text_clip_middle_ex(fstyle,
                                   str,
                                   okwidth,
                                   minwidth,
                                   str_maxncpy,
                                   rpart_sep,
                                   clip_right_if_tight,
                                   shorten_template_variables);
  }
  char tag[MAX_ID_NAME];
  const size_t tag_n = std::min(strlen(str + at), sizeof(tag) - 1);
  memcpy(tag, str + at, tag_n);
  tag[tag_n] = '\0';
  str[at] = '\0';
  const float tag_width = float(scene_tag_width(fstyle, tag + 1, strlen(tag + 1)));
  float width = tag_width;
  if (str[0] != '\0') {
    width += ui::text_clip_middle_ex(fstyle,
                                     str,
                                     std::max(okwidth - tag_width, 0.0f),
                                     minwidth,
                                     str_maxncpy,
                                     rpart_sep,
                                     clip_right_if_tight,
                                     shorten_template_variables);
  }
  const size_t used = strlen(str);
  if (used + tag_n < str_maxncpy) {
    memcpy(str + used, tag, tag_n + 1);
  }
  return width;
}

/** \} */

}  // namespace blender::hr_naming
