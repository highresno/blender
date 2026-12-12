/* fork: hr_context_bar. F3 "pick mode" for the Context Bar: when Python asks for it, the menu
 * search does not run the chosen item, it describes it in WindowManager["hr_context_bar_picked"]
 * and calls HR_CONTEXT_BAR_OT_store. Included once by interface_template_search_menu.cc, after
 * MenuSearch_Item / MenuSearch_Data are defined (inside namespace blender::ui). See docs/features/hr_context_bar.md. */

#pragma once

/* Included inside `namespace blender::ui`; the .cc includes BKE_idprop.hh and BKE_idtype.hh. */

/** Read and clear WindowManager["hr_context_bar_pick"] (the slot to fill), or -1. */
static int hr_cb_pick_begin(bContext *C)
{
  wmWindowManager *wm = CTX_wm_manager(C);
  if (wm == nullptr || wm->id.properties == nullptr) {
    return -1;
  }
  IDProperty *prop = IDP_GetPropertyFromGroup_null(wm->id.properties, "hr_context_bar_pick");
  if (prop == nullptr) {
    return -1;
  }
  const int slot = (prop->type == IDP_INT) ? IDP_int_get(prop) : -1;
  IDP_FreeFromGroup(wm->id.properties, prop);
  return slot;
}

static void hr_cb_append_field(std::string &out, const StringRef value)
{
  out += '\t';
  for (const char c : value) {
    out += ELEM(c, '\t', '\n', '\r') ? ' ' : c;
  }
}

/**
 * In pick mode, describe the item instead of running it.
 * Line: slot, kind ("op" / "prop"), icon, name, menu path, then
 * op:   python call (`bpy.ops.x.y(...)`)
 * prop: ID type name, ID name, path from ID, struct identifier, property identifier, enum
 *       identifier, index.
 * \return true when the item was handled (picked), false to run it normally.
 */
static bool hr_cb_pick_exec(bContext *C, const MenuSearch_Data *data, MenuSearch_Item *item)
{
  if (data == nullptr || data->hr_cb_slot < 0) {
    return false;
  }
  wmWindowManager *wm = CTX_wm_manager(C);
  if (wm == nullptr) {
    return false;
  }

  std::string line = std::to_string(data->hr_cb_slot);
  if (auto *op_data = std::get_if<MenuSearch_Item::OperatorData>(&item->data)) {
    hr_cb_append_field(line, "op");
    hr_cb_append_field(line, std::to_string(item->icon));
    hr_cb_append_field(line, item->drawstr);
    hr_cb_append_field(line, item->drawwstr_full);
    hr_cb_append_field(
        line, WM_operator_pystring_ex(C, nullptr, false, false, op_data->type, op_data->opptr));
  }
  else if (auto *rna_data = std::get_if<MenuSearch_Item::PropertyData>(&item->data)) {
    PointerRNA *ptr = &rna_data->ptr;
    PropertyRNA *prop = rna_data->prop;
    hr_cb_append_field(line, "prop");
    hr_cb_append_field(line, std::to_string(item->icon));
    hr_cb_append_field(line, item->drawstr);
    hr_cb_append_field(line, item->drawwstr_full);
    const ID *id = ptr->owner_id;
    hr_cb_append_field(line, id ? BKE_idtype_idcode_to_name(GS(id->name)) : "");
    hr_cb_append_field(line, id ? id->name + 2 : "");
    hr_cb_append_field(line, RNA_path_from_ID_to_property(ptr, prop).value_or(""));
    hr_cb_append_field(line, RNA_struct_identifier(ptr->type));
    hr_cb_append_field(line, RNA_property_identifier(prop));
    const char *enum_id = "";
    if (RNA_property_type(prop) == PROP_ENUM) {
      RNA_property_enum_identifier(C, ptr, prop, rna_data->enum_value, &enum_id);
    }
    hr_cb_append_field(line, enum_id ? enum_id : "");
    hr_cb_append_field(line, std::to_string(rna_data->index));
  }
  else {
    return false;
  }

  if (wm->id.properties == nullptr) {
    wm->id.properties = bke::idprop::create_group("").release();
  }
  IDP_ReplaceInGroup(wm->id.properties, IDP_NewString(line, "hr_context_bar_picked"));
  WM_operator_name_call(
      C, "HR_CONTEXT_BAR_OT_store", wm::OpCallContext::ExecDefault, nullptr, nullptr);
  return true;
}

