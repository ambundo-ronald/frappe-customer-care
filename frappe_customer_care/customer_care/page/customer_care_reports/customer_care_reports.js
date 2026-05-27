frappe.pages["customer-care-reports"].on_page_load = function (wrapper) {
  const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Customer Care Reports"), single_column: true });
  const reports = ["SLA Compliance", "NPS CSAT Trend", "Repeat Purchase Conversion", "Contract Renewal Pipeline", "Agent Productivity", "Missed Call Recovery"];
  page.main.html(`
    <div class="mb-3"><select class="form-control report-select">${reports.map((name) => `<option>${name}</option>`).join("")}</select></div>
    <div class="report-output text-muted">${__("Choose a report")}</div>
  `);
  const load = () => {
    frappe.call({
      method: "frappe_customer_care.customer_care.api.get_operational_report",
      args: { report_name: page.main.find(".report-select").val() },
      callback(r) {
        const rows = (r.message && r.message.rows) || [];
        page.main.find(".report-output").html(`<pre>${frappe.utils.escape_html(JSON.stringify(rows, null, 2))}</pre>`);
      },
    });
  };
  page.main.find(".report-select").on("change", load);
  load();
};
