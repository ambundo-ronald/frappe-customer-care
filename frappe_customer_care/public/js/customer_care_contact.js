frappe.ui.form.on("Customer Care Contact", {
  refresh(frm) {
    if (!frm.doc.__islocal) {
      renderCustomerCare360(frm);

      frm.add_custom_button(__("Call"), () => {
        frappe.call({
          method: "frappe_customer_care.customer_care.api.log_call_intent",
          args: {
            contact: frm.doc.name,
            phone: frm.doc.mobile_no || frm.doc.phone || frm.doc.whatsapp_no,
          },
          callback(r) {
            if (r.message && r.message.dial_url) {
              window.location.href = r.message.dial_url;
            }
          },
        });
      });

      frm.add_custom_button(__("WhatsApp Thank You"), () => {
        frappe.call({
          method: "frappe_customer_care.customer_care.api.send_thank_you",
          args: { contact: frm.doc.name },
        });
      });

      frm.add_custom_button(__("Text"), () => {
        const phone = frm.doc.mobile_no || frm.doc.phone || frm.doc.whatsapp_no;
        if (phone) {
          window.location.href = `sms:${phone}`;
        }
      });

      frm.add_custom_button(__("Send CSAT"), () => {
        frappe.call({
          method: "frappe_customer_care.customer_care.api.send_feedback_form",
          args: { contact: frm.doc.name, feedback_type: "CSAT" },
        });
      });

      frm.add_custom_button(__("Send NPS"), () => {
        frappe.call({
          method: "frappe_customer_care.customer_care.api.send_feedback_form",
          args: { contact: frm.doc.name, feedback_type: "NPS" },
        });
      });

      frm.add_custom_button(__("Add Care Note"), () => {
        frappe.prompt(
          [{ fieldname: "note", fieldtype: "Text", label: __("Note"), reqd: 1 }],
          (values) => {
            frappe.call({
              method: "frappe_customer_care.customer_care.api.add_customer_note",
              args: { contact: frm.doc.name, note: values.note },
              callback() {
                renderCustomerCare360(frm);
              },
            });
          },
          __("Add Care Note"),
          __("Save")
        );
      });

      frm.add_custom_button(__("Claim Follow-Up"), () => {
        frappe.call({
          method: "frappe_customer_care.customer_care.api.claim_follow_up",
          args: { contact: frm.doc.name },
          callback() {
            frappe.show_alert({ message: __("Follow-up claimed"), indicator: "green" });
          },
        });
      });
    }
  },
});

function renderCustomerCare360(frm) {
  frm.dashboard.wrapper.find(".cc-panel-wrap").remove();

  frappe.call({
    method: "frappe_customer_care.customer_care.api.get_customer_timeline",
    args: { contact: frm.doc.name, limit: 12 },
    callback(r) {
      const items = r.message || [];
      const timeline = items.length
        ? items.map((item) => `
            <div class="cc-timeline-item">
              <div class="cc-timeline-type">${frappe.utils.escape_html(item.type)}</div>
              <div>
                <a href="${item.route || "#"}">${frappe.utils.escape_html(item.title || "")}</a>
                <div class="text-muted small">${frappe.datetime.str_to_user(item.when)} ${item.detail ? "· " + frappe.utils.escape_html(item.detail) : ""}</div>
              </div>
            </div>
          `).join("")
        : `<div class="text-muted">${__("No customer care activity yet")}</div>`;

      frm.dashboard.add_section(`
        <div class="cc-panel cc-panel-wrap">
          <div class="cc-panel-title">${__("Customer 360 Timeline")}</div>
          ${timeline}
        </div>
      `, __("Customer 360"));
    },
  });

  frappe.call({
    method: "frappe_customer_care.customer_care.api.get_whatsapp_conversation",
    args: { contact: frm.doc.name, limit: 8 },
    callback(r) {
      const messages = r.message || [];
      const body = messages.length
        ? messages.map((msg) => `
            <div class="cc-message">
              <div class="small text-muted">${frappe.utils.escape_html(msg.direction)} · ${frappe.datetime.str_to_user(msg.when)}</div>
              <div>${frappe.utils.escape_html(msg.message || "")}</div>
            </div>
          `).join("")
        : `<div class="text-muted">${__("No WhatsApp messages yet")}</div>`;

      frm.dashboard.add_section(`
        <div class="cc-panel cc-panel-wrap">
          <div class="cc-panel-title">${__("WhatsApp Conversation")}</div>
          <div class="mb-2">
            <button class="btn btn-xs btn-default cc-template" data-template="thank_you">${__("Thank You")}</button>
            <button class="btn btn-xs btn-default cc-template" data-template="delivery_follow_up">${__("Delivery Follow-Up")}</button>
            <button class="btn btn-xs btn-default cc-template" data-template="callback">${__("Callback")}</button>
          </div>
          ${body}
        </div>
      `, __("WhatsApp"));

      setTimeout(() => {
        frm.dashboard.wrapper.find(".cc-template").off("click").on("click", function () {
          frappe.call({
            method: "frappe_customer_care.customer_care.api.send_whatsapp_template",
            args: { contact: frm.doc.name, template: $(this).data("template") },
            callback() {
              renderCustomerCare360(frm);
            },
          });
        });
      }, 0);
    },
  });
}
