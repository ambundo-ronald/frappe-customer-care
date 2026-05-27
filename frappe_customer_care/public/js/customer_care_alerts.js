frappe.provide("frappe_customer_care");

frappe_customer_care.show_open_alerts = function () {
  if (!frappe.session || frappe.session.user === "Guest") {
    return;
  }

  frappe.call({
    method: "frappe_customer_care.customer_care.api.get_open_alerts",
    args: { limit: 3 },
    callback(r) {
      const alerts = r.message || [];
      alerts.forEach((alert) => {
        const seenKey = `customer_care_alert:${alert.name}`;
        if (localStorage.getItem(seenKey)) {
          return;
        }
        localStorage.setItem(seenKey, "1");
        frappe.show_alert({
          indicator: "orange",
          message: `${__(alert.alert_type)}: ${alert.message || alert.contact || alert.name}`,
        }, 8);
      });
    },
  });
};

$(document).on("startup", () => {
  frappe_customer_care.show_open_alerts();
});
