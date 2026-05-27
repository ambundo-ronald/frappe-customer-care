frappe.pages["customer-care-sla"].on_page_load = function (wrapper) {
  const page = frappe.ui.make_app_page({
    parent: wrapper,
    title: __("Customer Care SLA"),
    single_column: true,
  });

  page.main.html(`
    <div class="row sla-metrics"></div>
    <div class="frappe-card mt-4">
      <div class="card-body">
        <h4>${__("Live SLA Trackers")}</h4>
        <div class="sla-list text-muted">${__("Loading...")}</div>
      </div>
    </div>
  `);

  frappe.call({
    method: "frappe_customer_care.customer_care.api.get_sla_dashboard",
    callback(r) {
      const data = r.message || {};
      const metrics = [
        ["Open", data.open || 0],
        ["Breached", data.breached || 0],
        ["Response Due", data.response_due || 0],
        ["Resolution Due", data.resolution_due || 0],
      ];
      page.main.find(".sla-metrics").html(metrics.map(([label, value]) => `
        <div class="col-sm-6 col-md-3 mb-3">
          <div class="frappe-card">
            <div class="card-body">
              <div class="text-muted small">${__(label)}</div>
              <div class="h3 mt-2">${value}</div>
            </div>
          </div>
        </div>
      `).join(""));

      const rows = data.trackers || [];
      if (!rows.length) {
        page.main.find(".sla-list").text(__("No active SLA trackers"));
        return;
      }
      page.main.find(".sla-list").html(rows.map((row) => `
        <div class="border-bottom py-2 d-flex justify-content-between gap-3">
          <div>
            <a href="/app/customer-care-sla-tracker/${encodeURIComponent(row.name)}">${frappe.utils.escape_html(row.subject)}</a>
            <div class="text-muted small">${frappe.utils.escape_html(row.applies_to || "")} | ${frappe.utils.escape_html(row.priority || "")} | ${frappe.utils.escape_html(row.assigned_to || __("Unassigned"))}</div>
          </div>
          <div class="text-right">
            <div class="font-weight-bold">${frappe.utils.escape_html(row.status)}</div>
            <div class="small text-muted">${row.resolution_due_at || row.first_response_due_at || ""}</div>
          </div>
        </div>
      `).join(""));
    },
  });
};

