frappe.ui.form.on("Sales Invoice", {
  refresh(frm) {
    if (frm.doc.docstatus !== 1 || frm.doc.__islocal) {
      return;
    }

    frm.add_custom_button(__("Create Recurring Sale"), () => {
      createRecurringSale(frm);
    }, __("Customer Care"));

    frm.add_custom_button(__("Create Service Contract"), () => {
      createServiceContract("Sales Invoice", frm.doc.name);
    }, __("Customer Care"));

    const promptKey = `customer-care-recurring-sale:${frm.doc.name}`;
    if (sessionStorage.getItem(promptKey)) {
      return;
    }

    frappe.call({
      method: "frappe_customer_care.customer_care.api.get_customer_care_settings_flags",
      callback(flags) {
        if (!flags.message || !flags.message.enable_recurring_sale_prompt) {
          return;
        }
        frappe.call({
          method: "frappe_customer_care.customer_care.api.has_recurring_sale_for_invoice",
          args: { invoice: frm.doc.name },
          callback(r) {
            if (r.message) {
              return;
            }
            sessionStorage.setItem(promptKey, "1");
            frappe.confirm(
              __("Do you want to add this sale as a recurring replacement sale?"),
              () => createRecurringSale(frm),
              () => {}
            );
          },
        });
      },
    });
  },
});

function createRecurringSale(frm) {
  frappe.call({
    method: "frappe_customer_care.customer_care.api.create_recurring_sale_from_invoice",
    args: { invoice: frm.doc.name },
    callback(r) {
      if (r.message && r.message.recurring_sale) {
        frappe.set_route("Form", "Customer Care Recurring Sale", r.message.recurring_sale);
      }
    },
  });
}

function createServiceContract(referenceDoctype, referenceName) {
  frappe.call({
    method: "frappe_customer_care.customer_care.api.create_service_contract_from_reference",
    args: {
      reference_doctype: referenceDoctype,
      reference_name: referenceName,
    },
    callback(r) {
      if (r.message && r.message.service_contract) {
        frappe.set_route("Form", "Customer Care Service Contract", r.message.service_contract);
      }
    },
  });
}
