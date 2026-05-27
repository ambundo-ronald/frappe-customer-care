frappe.pages["customer-care-renewals"].on_page_load = function (wrapper) {
  const page = frappe.ui.make_app_page({
    parent: wrapper,
    title: __("Customer Care Renewals"),
    single_column: true,
  });

  page.main.html(`
    <div class="row renewal-metrics"></div>
    <div class="frappe-card mt-4">
      <div class="card-body">
        <h4>${__("Upcoming Renewals")}</h4>
        <div class="renewal-list text-muted">${__("Loading...")}</div>
      </div>
    </div>
  `);

  frappe.call({
    method: "frappe_customer_care.customer_care.api.get_renewal_dashboard",
    callback(r) {
      const data = r.message || {};
      const metrics = [
        ["Due This Week", data.due_this_week || 0],
        ["Due Next Month", data.due_next_month || 0],
        ["Overdue", data.overdue || 0],
        ["Ignored", data.ignored || 0],
        ["Conversion Rate", `${data.conversion_rate || 0}%`],
        ["Recovered Revenue", data.revenue_recovered || 0],
      ];
      page.main.find(".renewal-metrics").html(metrics.map(([label, value]) => `
        <div class="col-sm-6 col-md-2 mb-3">
          <div class="frappe-card">
            <div class="card-body">
              <div class="text-muted small">${__(label)}</div>
              <div class="h3 mt-2">${value}</div>
            </div>
          </div>
        </div>
      `).join(""));

      const rows = data.upcoming || [];
      if (!rows.length) {
        page.main.find(".renewal-list").text(__("No renewals due"));
        return;
      }
      page.main.find(".renewal-list").html(rows.map((row) => `
        <div class="border-bottom py-2 d-flex justify-content-between gap-3">
          <div>
            <a href="/app/customer-care-recurring-sale/${encodeURIComponent(row.recurring_sale)}">${frappe.utils.escape_html(row.customer_name || row.customer)}</a>
            <div class="text-muted small">${frappe.utils.escape_html(row.item_name || row.item_code)} | ${row.next_due_date}</div>
          </div>
          <button class="btn btn-xs btn-primary renewal-quote" data-recurring="${frappe.utils.escape_html(row.recurring_sale)}" data-item="${frappe.utils.escape_html(row.item_code)}">${__("Create Quotation")}</button>
        </div>
      `).join(""));

      page.main.find(".renewal-quote").off("click").on("click", function () {
        frappe.call({
          method: "frappe_customer_care.customer_care.api.create_repeat_quotation",
          args: {
            recurring_sale: $(this).data("recurring"),
            item_code: $(this).data("item"),
          },
          callback(res) {
            if (res.message && res.message.quotation) {
              frappe.set_route("Form", "Quotation", res.message.quotation);
            }
          },
        });
      });
    },
  });
};

