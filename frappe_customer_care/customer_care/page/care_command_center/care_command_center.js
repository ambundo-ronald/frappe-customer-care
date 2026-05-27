frappe.pages["care-command-center"].on_page_load = function (wrapper) {
  const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Care Command Center"), single_column: true });
  page.main.html(`<div class="command-center text-muted">${__("Loading...")}</div>`);
  frappe.call({
    method: "frappe_customer_care.customer_care.api.get_care_command_center",
    callback(r) {
      const data = r.message || {};
      const summary = data.summary || {};
      page.main.html(`
        <div class="row">
          ${[
            ["Open Alerts", summary.open_alerts || 0],
            ["Open SLAs", summary.open_slas || 0],
            ["Breached SLAs", summary.breached_slas || 0],
            ["Not Called", summary.not_called_customers || 0],
            ["Expiring Contracts", summary.expiring_contracts || 0],
            ["Due Renewals", (data.renewals && data.renewals.due_next_month) || 0],
          ].map(([label, value]) => `
            <div class="col-md-2 mb-3"><div class="frappe-card"><div class="card-body"><div class="text-muted small">${__(label)}</div><div class="h3 mt-2">${value}</div></div></div></div>
          `).join("")}
        </div>
        <div class="row mt-3">
          <div class="col-md-6"><div class="frappe-card"><div class="card-body"><h4>${__("Priority Follow-Ups")}</h4>${renderRows(data.follow_up_queue || [], "customer_name", "priority_label")}</div></div></div>
          <div class="col-md-6"><div class="frappe-card"><div class="card-body"><h4>${__("Open Alerts")}</h4>${renderRows(data.open_alerts || [], "alert_type", "message")}</div></div></div>
        </div>
      `);
    },
  });
};

function renderRows(rows, titleField, detailField) {
  if (!rows.length) return `<div class="text-muted">${__("Nothing pending")}</div>`;
  return rows.map((row) => `
    <div class="border-bottom py-2">
      <div class="font-weight-bold">${frappe.utils.escape_html(row[titleField] || row.name || "")}</div>
      <div class="text-muted small">${frappe.utils.escape_html(row[detailField] || "")}</div>
    </div>
  `).join("");
}

