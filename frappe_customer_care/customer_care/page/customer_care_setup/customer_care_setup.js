frappe.pages["customer-care-setup"].on_page_load = function (wrapper) {
  const page = frappe.ui.make_app_page({
    parent: wrapper,
    title: __("Customer Care Setup"),
    single_column: true,
  });

  const cards = [
    ["Roles & Users", "Role", "Customer Care Agent"],
    ["Customer Care Settings", "Customer Care Settings"],
    ["Callyzer Credentials", "Customer Care Settings"],
    ["WhatsApp Settings", "Customer Care Settings"],
    ["SLA Policies", "Customer Care SLA Policy"],
    ["Renewal Sequence", "Customer Care Settings"],
    ["Replacement Rules", "Customer Care Replacement Rule"],
    ["Assignment Rules", "Customer Care Assignment Rule"],
    ["Import Jobs", "Customer Care Import Job"],
  ];

  page.main.html(`
    <div class="row">
      ${cards.map(([label, doctype, name]) => `
        <div class="col-md-4 mb-3">
          <div class="frappe-card">
            <div class="card-body">
              <h4>${__(label)}</h4>
              <button class="btn btn-sm btn-primary setup-open" data-doctype="${doctype}" data-name="${name || ""}">${__("Open")}</button>
            </div>
          </div>
        </div>
      `).join("")}
    </div>
  `);

  page.main.find(".setup-open").on("click", function () {
    const doctype = $(this).data("doctype");
    const name = $(this).data("name");
    if (name) {
      frappe.set_route("Form", doctype, name);
    } else {
      frappe.set_route("List", doctype);
    }
  });
};

