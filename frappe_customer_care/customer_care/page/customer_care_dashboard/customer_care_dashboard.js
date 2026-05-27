frappe.pages["customer-care-dashboard"].on_page_load = function (wrapper) {
  const page = frappe.ui.make_app_page({
    parent: wrapper,
    title: __("Customer Care Dashboard"),
    single_column: true,
  });

  page.main.html(`
    <div class="customer-care-dashboard">
      <div class="row customer-care-metrics"></div>
      <div class="row mt-4">
        <div class="col-md-7">
          <div class="frappe-card mb-4">
            <div class="card-body">
              <h4>${__("Smart Follow-Up Queue")}</h4>
              <div class="customer-care-queue text-muted">${__("Loading...")}</div>
            </div>
          </div>
          <div class="frappe-card">
            <div class="card-body">
              <h4>${__("Open Alerts")}</h4>
              <div class="customer-care-alert-list text-muted">${__("Loading...")}</div>
            </div>
          </div>
        </div>
        <div class="col-md-5">
          <div class="frappe-card">
            <div class="card-body">
              <h4>${__("Agent Performance")}</h4>
              <div class="customer-care-agent-list text-muted">${__("Loading...")}</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  `);

  const refreshQueue = () => {
    frappe.call({
      method: "frappe_customer_care.customer_care.api.get_follow_up_queue",
      args: { limit: 12 },
      callback(r) {
        const rows = r.message || [];
        if (!rows.length) {
          page.main.find(".customer-care-queue").text(__("No follow-ups due"));
          return;
        }

        page.main.find(".customer-care-queue").html(rows.map((row) => `
          <div class="border-bottom py-2 cc-queue-row" data-contact="${frappe.utils.escape_html(row.contact)}" data-follow-up="${frappe.utils.escape_html(row.follow_up || "")}">
            <div class="d-flex justify-content-between gap-3">
              <div>
                <a href="/app/customer-care-contact/${encodeURIComponent(row.contact)}">${frappe.utils.escape_html(row.customer_name || row.contact)}</a>
                <div class="text-muted small">${(row.reasons || []).map((reason) => frappe.utils.escape_html(reason)).join(", ")}</div>
                <div class="text-muted small">${__("Owner")}: ${frappe.utils.escape_html(row.assigned_to || __("Unassigned"))} | ${__("Status")}: ${frappe.utils.escape_html(row.status || __("Open"))}</div>
              </div>
              <div class="text-right">
                <div class="font-weight-bold">${frappe.utils.escape_html(row.priority_label || String(row.priority))}</div>
                <div class="small text-muted">${frappe.utils.escape_html(row.mood || "")}</div>
              </div>
            </div>
            <div class="mt-2">
              <button class="btn btn-xs btn-default cc-claim">${__("Claim")}</button>
              ${row.follow_up ? `<button class="btn btn-xs btn-primary cc-complete">${__("Complete")}</button>` : ""}
              <a class="btn btn-xs btn-default" href="/app/customer-care-contact/${encodeURIComponent(row.contact)}">${__("Open")}</a>
            </div>
          </div>
        `).join(""));

        page.main.find(".cc-claim").off("click").on("click", function () {
          const row = $(this).closest(".cc-queue-row");
          frappe.call({
            method: "frappe_customer_care.customer_care.api.claim_follow_up",
            args: {
              contact: row.data("contact"),
              follow_up: row.data("follow-up") || null,
            },
            callback: refreshQueue,
          });
        });

        page.main.find(".cc-complete").off("click").on("click", function () {
          const row = $(this).closest(".cc-queue-row");
          frappe.prompt(
            [{ fieldname: "note", fieldtype: "Small Text", label: __("Completion Note") }],
            (values) => {
              frappe.call({
                method: "frappe_customer_care.customer_care.api.complete_follow_up",
                args: {
                  follow_up: row.data("follow-up"),
                  note: values.note,
                },
                callback: refreshQueue,
              });
            },
            __("Complete Follow-Up"),
            __("Complete")
          );
        });
      },
    });
  };

  frappe.call({
    method: "frappe_customer_care.customer_care.api.get_dashboard_summary",
    callback(r) {
      const data = r.message || {};
      const metrics = [
        ["Called", data.called_customers || 0],
        ["Not Called", data.not_called_customers || 0],
        ["Open Alerts", data.open_alerts || 0],
        ["Open Projects", data.open_projects || 0],
        ["Active Contracts", data.active_contracts || 0],
        ["Expiring Contracts", data.expiring_contracts || 0],
        ["Open SLAs", data.open_slas || 0],
        ["Breached SLAs", data.breached_slas || 0],
        ["CSAT", data.csat || 0],
        ["NPS", data.nps || 0],
      ];
      page.main.find(".customer-care-metrics").html(metrics.map(([label, value]) => `
        <div class="col-sm-6 col-md-2 mb-3">
          <div class="frappe-card">
            <div class="card-body">
              <div class="text-muted small">${__(label)}</div>
              <div class="h3 mt-2">${value}</div>
            </div>
          </div>
        </div>
      `).join(""));
    },
  });

  frappe.call({
    method: "frappe_customer_care.customer_care.api.get_open_alerts",
    args: { limit: 10 },
    callback(r) {
      const alerts = r.message || [];
      if (!alerts.length) {
        page.main.find(".customer-care-alert-list").text(__("No open alerts"));
        return;
      }
      page.main.find(".customer-care-alert-list").html(alerts.map((alert) => `
        <div class="border-bottom py-2 d-flex justify-content-between gap-3">
          <div>
            <a href="/app/customer-care-alert/${encodeURIComponent(alert.name)}">${frappe.utils.escape_html(alert.alert_type)}</a>
            <div class="text-muted">${frappe.utils.escape_html(alert.message || alert.contact || "")}</div>
          </div>
          <button class="btn btn-xs btn-default cc-close-alert" data-alert="${frappe.utils.escape_html(alert.name)}">${__("Close")}</button>
        </div>
      `).join(""));

      page.main.find(".cc-close-alert").off("click").on("click", function () {
        const button = $(this);
        frappe.call({
          method: "frappe_customer_care.customer_care.api.close_alert",
          args: { alert: button.data("alert") },
          callback() {
            button.closest(".border-bottom").remove();
          },
        });
      });
    },
  });

  refreshQueue();

  frappe.call({
    method: "frappe_customer_care.customer_care.api.get_agent_performance",
    callback(r) {
      const rows = r.message || [];
      if (!rows.length) {
        page.main.find(".customer-care-agent-list").text(__("No agent activity yet"));
        return;
      }
      page.main.find(".customer-care-agent-list").html(rows.map((row) => `
        <div class="border-bottom py-2">
          <div class="font-weight-bold">${frappe.utils.escape_html(row.agent)}</div>
          <div class="text-muted small">
            ${__("Calls")}: ${row.calls_made || 0} |
            ${__("Reached")}: ${row.customers_reached || 0} |
            ${__("Open Alerts")}: ${row.overdue_alerts || 0}
          </div>
        </div>
      `).join(""));
    },
  });
};
