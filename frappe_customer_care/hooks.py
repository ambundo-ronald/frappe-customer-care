app_name = "frappe_customer_care"
app_title = "Frappe Customer Care"
app_publisher = "Norwa Africa"
app_description = "Customer care automation for Frappe, ERPNext CRM, Callyzer, and WhatsApp."
app_email = "support@example.com"
app_license = "MIT"

required_apps = ["frappe", "erpnext"]

after_install = "frappe_customer_care.setup.install.after_install"

doctype_js = {
    "Customer Care Contact": "public/js/customer_care_contact.js",
    "Sales Invoice": "public/js/sales_invoice.js",
    "Project": "public/js/project.js",
    "Customer Care Recurring Sale": "public/js/customer_care_recurring_sale.js",
    "Customer Care Service Contract": "public/js/customer_care_service_contract.js",
    "Customer Care SLA Tracker": "public/js/customer_care_sla_tracker.js",
}

app_include_js = [
    "/assets/frappe_customer_care/js/customer_care_alerts.js",
]

app_include_css = [
    "/assets/frappe_customer_care/css/customer_care.css",
]

scheduler_events = {
    "hourly": [
        "frappe_customer_care.customer_care.api.sync_callyzer_calls",
        "frappe_customer_care.customer_care.api.run_due_journey_steps",
        "frappe_customer_care.customer_care.api.process_sla_trackers",
    ],
    "daily": [
        "frappe_customer_care.customer_care.api.create_overdue_call_alerts",
        "frappe_customer_care.customer_care.api.recalculate_all_customer_moods",
        "frappe_customer_care.customer_care.api.process_recurring_sale_reminders",
        "frappe_customer_care.customer_care.api.process_service_contract_reminders",
        "frappe_customer_care.customer_care.api.process_customer_care_import_jobs",
    ],
}

doc_events = {
    "Customer": {
        "after_insert": "frappe_customer_care.customer_care.events.upsert_contact_from_customer",
    },
    "Lead": {
        "after_insert": "frappe_customer_care.customer_care.events.upsert_contact_from_lead",
    },
    "Project": {
        "after_insert": "frappe_customer_care.customer_care.events.track_project_created",
        "on_update": "frappe_customer_care.customer_care.events.track_project_status",
    },
    "Sales Invoice": {
        "on_submit": "frappe_customer_care.customer_care.events.handle_sales_invoice_submitted",
    },
    "Issue": {
        "after_insert": "frappe_customer_care.customer_care.events.track_issue_created",
        "on_update": "frappe_customer_care.customer_care.events.track_issue_updated",
    },
    "Customer Care Feedback": {
        "after_insert": "frappe_customer_care.customer_care.events.handle_feedback_submitted",
    },
}
