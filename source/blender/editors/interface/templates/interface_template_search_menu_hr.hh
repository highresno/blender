/* SPDX-FileCopyrightText: 2026 Blender Brew
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/* fork: hr_contextual_search
 *
 * Contextual Search (Alt+Space) on top of the F3 menu search. Included once, in the middle of
 * interface_template_search_menu.cc, so it can use that file's own types. Python
 * (scripts/startup/hr_contextual_search) sets the string ID property
 * `WindowManager["hr_contextual_search"]` and calls `wm.search_menu`. Without that property
 * (plain F3, or the feature switched off) none of this runs.
 *
 * The property holds one instruction per line, fields split by tabs:
 *   M <menu idname>                  also scan this context menu (its rows go to the empty list)
 *   S <key> [<label> <icon>]         starred: first in the empty list, and first among the best
 *                                    matches when typing; shown with a star icon
 *   L <key> [<label> <icon>]         learned (most used first): the first HR_MAX_LEARNED that
 *                                    have a usable row go to the empty list after the stars
 *   G <key> [<label> <icon>]         suggested: in the empty list after those, in this order
 *   F <key> [<label> <icon>]         fallback (most used anywhere): only when the empty list
 *                                    would otherwise be empty
 *   W <key> <weight>                 ranks equally good typed matches (learned use)
 *
 * A key is an operator call without "bpy.ops." ("object.modifier_add(type='SUBSURF')"; the
 * arguments given must all be on the menu row) or "prop:<Struct>.<property>[=<enum item>]".
 * A starred or suggested key with a label that no menu row has gets its own row, run through
 * the Python operator WM_OT_hr_contextual_search_run.
 *
 * Choosing a row calls WM_OT_hr_contextual_search_pick with its key (to learn), and with
 * Ctrl held (Ctrl+click, Ctrl+Enter) it only toggles the star there instead of running it. */

#pragma once

#include "BKE_idprop.hh"

#include "RNA_enum_types.hh"

namespace blender::ui {

/** Most used rows in the empty list. */
static constexpr int HR_MAX_LEARNED = 6;
/** Right-click menu rows in the empty list, so it stays short. */
static constexpr int HR_MAX_CONTEXT_ROWS = 8;
/** Added to a starred row's weight when typing: above any learned use among equal matches. */
static constexpr float HR_STAR_WEIGHT = 1000.0f;
/** Fallback rows when nothing else fits the context. */
static constexpr int HR_MAX_FALLBACK = 8;

struct HrSearchSpec {
  std::string key;
  std::string label;
  std::string icon;
};

struct HrSearchKey {
  std::string full;
  std::string bare;
  Vector<std::string> args;
};

struct HrSearch {
  Vector<std::string> menus;
  Vector<HrSearchSpec> stars;
  Vector<HrSearchSpec> learned;
  Vector<HrSearchSpec> suggestions;
  Vector<HrSearchSpec> fallback;
  Vector<std::pair<std::string, float>> weights;

  Set<const MenuSearch_Parent *> context_roots;
  Map<const MenuSearch_Item *, HrSearchKey> keys;
  Map<const MenuSearch_Item *, float> weight;
  Set<const MenuSearch_Item *> starred;
  Set<const MenuSearch_Item *> hidden;
  Vector<MenuSearch_Item *> empty_list;
};

static HrSearchKey hr_search_parse_key(StringRef full)
{
  HrSearchKey key;
  key.full = std::string(full);
  if (full.startswith("prop:")) {
    key.bare = std::string(full);
    return key;
  }
  const int64_t open = full.find('(');
  if (open == StringRef::not_found) {
    key.bare = std::string(full);
    return key;
  }
  key.bare = std::string(full.substr(0, open));
  StringRef args = full.drop_prefix(open + 1);
  if (args.endswith(")")) {
    args = args.drop_suffix(1);
  }
  while (!args.is_empty()) {
    const int64_t sep = args.find(", ");
    if (sep == StringRef::not_found) {
      key.args.append(std::string(args));
      break;
    }
    key.args.append(std::string(args.substr(0, sep)));
    args = args.drop_prefix(sep + 2);
  }
  if (key.args.is_empty()) {
    key.full = key.bare;
  }
  return key;
}

static bool hr_search_key_matches(const HrSearchKey &spec, const HrSearchKey &item)
{
  if (spec.bare != item.bare) {
    return false;
  }
  for (const std::string &arg : spec.args) {
    if (!item.args.contains(arg)) {
      return false;
    }
  }
  return true;
}

/** Read and remove the instructions Python left for this search, or null for a plain search. */
static HrSearch *hr_search_begin(bContext *C, ResourceScope &scope, const char *single_menu)
{
  wmWindowManager *wm = CTX_wm_manager(C);
  if (single_menu != nullptr || wm == nullptr || wm->id.properties == nullptr) {
    return nullptr;
  }
  IDProperty *prop = IDP_GetPropertyFromGroup(wm->id.properties, "hr_contextual_search");
  if (prop == nullptr) {
    return nullptr;
  }
  if (prop->type != IDP_STRING) {
    IDP_FreeFromGroup(wm->id.properties, prop);
    return nullptr;
  }
  const std::string text = IDP_string_get(prop);
  IDP_FreeFromGroup(wm->id.properties, prop);

  HrSearch &hr = scope.construct<HrSearch>();
  StringRef rest = text;
  while (!rest.is_empty()) {
    int64_t end = rest.find('\n');
    const StringRef line = end == StringRef::not_found ? rest : rest.substr(0, end);
    rest = end == StringRef::not_found ? StringRef() : rest.drop_prefix(end + 1);

    Vector<std::string> fields;
    StringRef field_rest = line;
    while (true) {
      const int64_t tab = field_rest.find('\t');
      if (tab == StringRef::not_found) {
        fields.append(std::string(field_rest));
        break;
      }
      fields.append(std::string(field_rest.substr(0, tab)));
      field_rest = field_rest.drop_prefix(tab + 1);
    }
    if (fields.size() < 2 || fields[1].empty()) {
      continue;
    }
    const std::string &kind = fields[0];
    if (kind == "M") {
      hr.menus.append(fields[1]);
    }
    else if (kind == "S" || kind == "L" || kind == "G" || kind == "F") {
      HrSearchSpec spec{fields[1],
                        fields.size() > 2 ? fields[2] : std::string(),
                        fields.size() > 3 ? fields[3] : std::string()};
      Vector<HrSearchSpec> &list = kind == "S" ? hr.stars :
                                   kind == "L" ? hr.learned :
                                   kind == "G" ? hr.suggestions :
                                                 hr.fallback;
      list.append(std::move(spec));
    }
    else if (kind == "W" && fields.size() > 2) {
      hr.weights.append({fields[1], float(atof(fields[2].c_str()))});
    }
  }
  return &hr;
}

/** Scan the context menus Python named, after the editor's own menus. */
static void hr_search_push_menus(HrSearch &hr,
                                 ResourceScope &scope,
                                 Set<MenuType *> &menu_tagged,
                                 Stack<MenuStackEntry> &menu_stack)
{
  for (const std::string &idname : hr.menus) {
    MenuType *mt = WM_menutype_find(idname.c_str(), false);
    if (mt == nullptr) {
      continue;
    }
    MenuSearch_Parent &root = scope.construct<MenuSearch_Parent>();
    root.parent = nullptr;
    root.temp_child = nullptr;
    root.drawstr = scope.allocator().copy_string(IFACE_("Context Menu"));
    hr.context_roots.add(&root);
    /* Context menus are normally left out of the search (tagged), take them back. */
    menu_tagged.remove(mt);
    menu_tagged.add(mt);
    /* The stack runs the last pushed first: these go below the editor menus pushed after. */
    menu_stack.push({mt, &root});
  }
}

static std::string hr_search_item_key(bContext *C, const MenuSearch_Item &item)
{
  if (const auto *op_data = std::get_if<MenuSearch_Item::OperatorData>(&item.data)) {
    std::string str = WM_operator_pystring_ex(
        C, nullptr, false, false, op_data->type, op_data->opptr);
    const StringRef prefix = "bpy.ops.";
    if (StringRef(str).startswith(prefix)) {
      str = str.substr(size_t(prefix.size()));
    }
    return str;
  }
  if (const auto *rna_data = std::get_if<MenuSearch_Item::PropertyData>(&item.data)) {
    PointerRNA ptr = rna_data->ptr;
    std::string str = std::string("prop:") + RNA_struct_identifier(ptr.type) + "." +
                      RNA_property_identifier(rna_data->prop);
    if (RNA_property_type(rna_data->prop) == PROP_ENUM) {
      const char *identifier = nullptr;
      if (RNA_property_enum_identifier(
              C, &ptr, rna_data->prop, rna_data->enum_value, &identifier) &&
          identifier)
      {
        str += std::string("=") + identifier;
      }
    }
    return str;
  }
  return std::string();
}

/** The operator's Python name ("mesh.subdivide") or the property key: cheap, for every row. */
static std::string hr_search_item_bare(bContext *C, const MenuSearch_Item &item)
{
  if (const auto *op_data = std::get_if<MenuSearch_Item::OperatorData>(&item.data)) {
    char idname_py[OP_MAX_TYPENAME];
    WM_operator_py_idname(idname_py, op_data->type->idname);
    return idname_py;
  }
  return hr_search_parse_key(hr_search_item_key(C, item)).bare;
}

static bool hr_search_is_context_item(const HrSearch &hr, const MenuSearch_Item &item)
{
  const MenuSearch_Parent *parent = item.menu_parent;
  while (parent && parent->parent) {
    parent = parent->parent;
  }
  return parent && hr.context_roots.contains(parent);
}

/** A row Python asked for that no menu has: run through WM_OT_hr_contextual_search_run. */
static MenuSearch_Item *hr_search_add_own_row(MenuSearch_Data *data,
                                              HrSearch &hr,
                                              const HrSearchSpec &spec)
{
  wmOperatorType *ot = WM_operatortype_find("WM_OT_hr_contextual_search_run", true);
  if (spec.label.empty() || ot == nullptr) {
    return nullptr;
  }
  ResourceScope &scope = data->scope;
  MenuSearch_Item &item = scope.construct<MenuSearch_Item>();
  item.data = MenuSearch_Item::OperatorData();
  auto &op_data = std::get<MenuSearch_Item::OperatorData>(item.data);
  op_data.type = ot;
  op_data.opcontext = wm::OpCallContext::InvokeRegionWin;
  op_data.context = nullptr;
  op_data.opptr = MEM_new<PointerRNA>(__func__, WM_operator_properties_create_ptr(ot));
  RNA_string_set(op_data.opptr, "key", spec.key.c_str());

  item.drawstr = scope.allocator().copy_string(spec.label);
  item.drawwstr_full = item.drawstr;
  int icon = ICON_NONE;
  if (!spec.icon.empty()) {
    RNA_enum_value_from_id(rna_enum_icon_items, spec.icon.c_str(), &icon);
  }
  item.icon = icon;
  data->items.append(item);
  hr.keys.add(&item, hr_search_parse_key(spec.key));
  return &item;
}

/** Work out keys, stars, the empty list and weights, once all menus are read. */
static void hr_search_prepare(bContext *C, MenuSearch_Data *data)
{
  HrSearch &hr = *data->hr;

  /* Full keys (WM_operator_pystring_ex) are only made for rows whose operator Python named or
   * that a context menu has: a few dozen instead of every row on each open. The key of any other
   * row is made when it is chosen (hr_search_exec). */
  Set<std::string> wanted;
  for (const Vector<HrSearchSpec> *list : {&hr.stars, &hr.learned, &hr.suggestions, &hr.fallback})
  {
    for (const HrSearchSpec &spec : *list) {
      wanted.add(hr_search_parse_key(spec.key).bare);
    }
  }
  for (const std::pair<std::string, float> &entry : hr.weights) {
    wanted.add(hr_search_parse_key(entry.first).bare);
  }
  Vector<std::pair<MenuSearch_Item *, std::string>> bares;
  Set<const MenuSearch_Item *> is_context;
  for (MenuSearch_Item &item : data->items) {
    std::string bare = hr_search_item_bare(C, item);
    if (bare.empty()) {
      continue;
    }
    if (hr_search_is_context_item(hr, item)) {
      is_context.add(&item);
      wanted.add(bare);
    }
    bares.append({&item, std::move(bare)});
  }

  Map<std::string, Vector<MenuSearch_Item *>> by_bare;
  Map<std::string, MenuSearch_Item *> regular_by_full;
  Vector<MenuSearch_Item *> context_items;
  for (const std::pair<MenuSearch_Item *, std::string> &entry : bares) {
    MenuSearch_Item &item = *entry.first;
    if (!wanted.contains(entry.second)) {
      continue;
    }
    HrSearchKey key = hr_search_parse_key(hr_search_item_key(C, item));
    if (key.full.empty()) {
      continue;
    }
    by_bare.lookup_or_add_default(key.bare).append(&item);
    if (is_context.contains(&item)) {
      context_items.append(&item);
    }
    else {
      regular_by_full.add(key.full, &item);
    }
    hr.keys.add(&item, std::move(key));
  }

  /* A context menu row that a regular menu also has shows (and is found) under the regular
   * menu's path. */
  Map<MenuSearch_Item *, MenuSearch_Item *> twin;
  for (MenuSearch_Item *item : context_items) {
    if (MenuSearch_Item *regular = regular_by_full.lookup_default(hr.keys.lookup(item).full,
                                                                  nullptr))
    {
      hr.hidden.add(item);
      twin.add(item, regular);
    }
  }

  auto find = [&](const HrSearchSpec &spec) -> MenuSearch_Item * {
    const HrSearchKey key = hr_search_parse_key(spec.key);
    MenuSearch_Item *found = nullptr;
    if (const Vector<MenuSearch_Item *> *list = by_bare.lookup_ptr(key.bare)) {
      for (MenuSearch_Item *item : *list) {
        if (hr.hidden.contains(item) || !hr_search_key_matches(key, hr.keys.lookup(item))) {
          continue;
        }
        if (found == nullptr ||
            (hr_search_is_context_item(hr, *found) && !hr_search_is_context_item(hr, *item)))
        {
          found = item;
        }
      }
    }
    if (found == nullptr) {
      found = hr_search_add_own_row(data, hr, spec);
      if (found) {
        by_bare.lookup_or_add_default(key.bare).append(found);
      }
    }
    return found;
  };

  Set<MenuSearch_Item *> listed;
  for (const HrSearchSpec &spec : hr.stars) {
    MenuSearch_Item *item = find(spec);
    if (item == nullptr) {
      continue;
    }
    /* The same call in other menus is starred too. */
    const std::string &full = hr.keys.lookup(item).full;
    for (MenuSearch_Item *other : by_bare.lookup(hr.keys.lookup(item).bare)) {
      if (hr.keys.lookup(other).full == full) {
        hr.starred.add(other);
      }
    }
    if (listed.add(item)) {
      hr.empty_list.append(item);
    }
  }
  auto usable = [](const MenuSearch_Item *item) {
    return (item->state & (BUT_DISABLED | BUT_INACTIVE)) == 0;
  };
  /* Capped here, after the checks, so rows that cannot be shown do not take the slots. */
  int learned = 0;
  for (const HrSearchSpec &spec : hr.learned) {
    if (learned >= HR_MAX_LEARNED) {
      break;
    }
    MenuSearch_Item *item = find(spec);
    if (item && usable(item) && listed.add(item)) {
      hr.empty_list.append(item);
      learned++;
    }
  }
  for (const HrSearchSpec &spec : hr.suggestions) {
    MenuSearch_Item *item = find(spec);
    if (item && usable(item) && listed.add(item)) {
      hr.empty_list.append(item);
    }
  }
  int context_rows = 0;
  for (MenuSearch_Item *item : context_items) {
    if (context_rows >= HR_MAX_CONTEXT_ROWS) {
      break;
    }
    MenuSearch_Item *shown = twin.lookup_default(item, item);
    if (usable(shown) && listed.add(shown)) {
      hr.empty_list.append(shown);
      context_rows++;
    }
  }
  if (hr.empty_list.is_empty()) {
    for (const HrSearchSpec &spec : hr.fallback) {
      if (hr.empty_list.size() >= HR_MAX_FALLBACK) {
        break;
      }
      MenuSearch_Item *item = find(spec);
      if (item && usable(item) && listed.add(item)) {
        hr.empty_list.append(item);
      }
    }
  }

  for (const std::pair<std::string, float> &entry : hr.weights) {
    const HrSearchKey key = hr_search_parse_key(entry.first);
    if (const Vector<MenuSearch_Item *> *list = by_bare.lookup_ptr(key.bare)) {
      for (MenuSearch_Item *item : *list) {
        if (hr_search_key_matches(key, hr.keys.lookup(item))) {
          hr.weight.lookup_or_add(item, 0.0f) += entry.second;
        }
      }
    }
  }
}

static void hr_search_add_row(const HrSearch &hr,
                              SearchItems *items,
                              MenuSearch_Item *item,
                              bool &full)
{
  if (full) {
    return;
  }
  /* A star replaces the row's icon. The name stays as F3 has it, so F3's recent searches (which
   * match the shown name) still lift it. */
  if (!search_item_add(items,
                       item->drawwstr_full,
                       item,
                       hr.starred.contains(item) ? int(ICON_SOLO_ON) : item->icon,
                       item->state,
                       0))
  {
    full = true;
  }
}

/** The list: the empty list before typing, else F3's search with stars and use first. */
static bool hr_search_update(MenuSearch_Data *data, const char *str, SearchItems *items)
{
  if (data->hr == nullptr) {
    return false;
  }
  const HrSearch &hr = *data->hr;
  bool full = false;
  if (str[0] == '\0') {
    for (MenuSearch_Item *item : hr.empty_list) {
      hr_search_add_row(hr, items, item, full);
    }
    return true;
  }

  /* StringSearch uses weights only among the best matches, so a star goes first there but not
   * above a clearly better match. */
  string_search::StringSearch<MenuSearch_Item> search;
  for (MenuSearch_Item &item : data->items) {
    if (!hr.hidden.contains(&item)) {
      const float star = hr.starred.contains(&item) ? HR_STAR_WEIGHT : 0.0f;
      search.add(item.drawwstr_full,
                 &item,
                 item.weight + hr.weight.lookup_default(&item, 0.0f) + star);
    }
  }
  for (MenuSearch_Item *item : search.query(str)) {
    hr_search_add_row(hr, items, item, full);
  }
  return true;
}

/** Tell Python which row was chosen. True when Ctrl was held: only the star changes. */
static bool hr_search_exec(bContext *C, MenuSearch_Data *data, const MenuSearch_Item *item)
{
  if (data == nullptr || data->hr == nullptr) {
    return false;
  }
  wmOperatorType *ot = WM_operatortype_find("WM_OT_hr_contextual_search_pick", true);
  if (ot == nullptr) {
    return false;
  }
  /* Rows Python did not ask about get their key only now (hr_search_prepare). */
  const HrSearchKey *key = data->hr->keys.lookup_ptr(item);
  HrSearchKey made;
  if (key == nullptr) {
    made = hr_search_parse_key(hr_search_item_key(C, *item));
    if (made.full.empty()) {
      return false;
    }
    key = &made;
  }
  wmWindow *win = CTX_wm_window(C);
  const bool star = win && win->runtime->eventstate &&
                    (win->runtime->eventstate->modifier & KM_CTRL);
  if (!star && (item->state & BUT_DISABLED)) {
    return false;
  }
  PointerRNA ptr = WM_operator_properties_create_ptr(ot);
  RNA_string_set(&ptr, "key", key->full.c_str());
  RNA_boolean_set(&ptr, "star", star);
  WM_operator_name_call_ptr(C, ot, wm::OpCallContext::ExecDefault, &ptr, nullptr);
  WM_operator_properties_free(&ptr);
  return star;
}

}  // namespace blender::ui
