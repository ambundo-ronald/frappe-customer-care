frappe.ui.form.on("Project", {
  refresh(frm) {
    if (frm.doc.__islocal) {
      return;
    }

    frm.add_custom_button(__("Create Service Contract"), () => {
      frappe.call({
        method: "frappe_customer_care.customer_care.api.create_service_contract_from_reference",
        args: {
          reference_doctype: "Project",
          reference_name: frm.doc.name,
        },
        callback(r) {
          if (r.message && r.message.service_contract) {
            frappe.set_route("Form", "Customer Care Service Contract", r.message.service_contract);
          }
        },
      });
    }, __("Customer Care"));
  },
});

