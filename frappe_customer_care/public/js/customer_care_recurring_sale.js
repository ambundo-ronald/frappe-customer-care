frappe.ui.form.on("Customer Care Recurring Sale", {
  refresh(frm) {
    if (!frm.doc.__islocal) {
      frm.add_custom_button(__("Recalculate Dates"), () => {
        frappe.call({
          method: "frappe_customer_care.customer_care.api.recalculate_recurring_sale_dates",
          args: { recurring_sale: frm.doc.name },
          callback() {
            frm.reload_doc();
          },
        });
      });
    }

    frm.add_custom_button(__("Create Repeat Quotation"), () => {
      frappe.call({
        method: "frappe_customer_care.customer_care.api.create_repeat_quotation",
        args: { recurring_sale: frm.doc.name },
        callback(r) {
          if (r.message && r.message.quotation) {
            frappe.set_route("Form", "Quotation", r.message.quotation);
          }
        },
      });
    });

    frm.add_custom_button(__("Renewals Dashboard"), () => {
      frappe.set_route("customer-care-renewals");
    });
  },
});

frappe.ui.form.on("Customer Care Recurring Sale Item", {
  replacement_period_days(frm, cdt, cdn) {
    updateNextDueDate(cdt, cdn);
  },
  last_purchase_date(frm, cdt, cdn) {
    updateNextDueDate(cdt, cdn);
  },
});

function updateNextDueDate(cdt, cdn) {
  const row = locals[cdt][cdn];
  if (row.last_purchase_date && row.replacement_period_days) {
    frappe.model.set_value(cdt, cdn, "next_due_date", frappe.datetime.add_days(row.last_purchase_date, row.replacement_period_days));
  }
}
