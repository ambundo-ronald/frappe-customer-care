frappe.ready(() => {
  const params = new URLSearchParams(window.location.search);
  frappe.call({
    method: "frappe_customer_care.customer_care.api.capture_recurring_response",
    args: {
      token: params.get("token"),
    },
    callback(r) {
      const response = r.message && r.message.response ? r.message.response : "";
      document.getElementById("renewal-status").textContent = __("Your response has been received: {0}", [response]);
    },
    error() {
      document.getElementById("renewal-status").textContent = __("We could not record the response. Please contact us directly.");
    },
  });
});
