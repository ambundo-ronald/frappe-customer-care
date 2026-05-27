frappe.ui.form.on("Customer Care SLA Tracker", {
  refresh(frm) {
    if (frm.doc.__islocal || ["Resolved", "Cancelled"].includes(frm.doc.status)) {
      return;
    }

    if (frm.doc.status === "Open") {
      frm.add_custom_button(__("Mark Responded"), () => {
        frappe.call({
          method: "frappe_customer_care.customer_care.api.mark_sla_tracker_responded",
          args: { tracker: frm.doc.name },
          callback() {
            frm.reload_doc();
          },
        });
      });
    }

    frm.add_custom_button(__("Resolve SLA"), () => {
      frappe.call({
        method: "frappe_customer_care.customer_care.api.resolve_sla_tracker",
        args: { tracker: frm.doc.name },
        callback() {
          frm.reload_doc();
        },
      });
    });
  },
});
