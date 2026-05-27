import frappe


def after_install():
    for role in ("Customer Care Agent", "Customer Care Manager", "Customer Care Viewer"):
        if not frappe.db.exists("Role", role):
            frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)

    settings = frappe.get_single("Customer Care Settings")
    if not settings.renewal_sequence:
        for row in (
            {
                "step_name": "Soft customer reminder",
                "days_from_due_date": -14,
                "audience": "Customer",
                "priority": "Low",
                "send_customer_message": 1,
                "create_follow_up": 1,
                "create_sales_todo": 1,
            },
            {
                "step_name": "Sales follow-up",
                "days_from_due_date": -3,
                "audience": "Sales",
                "priority": "Medium",
                "send_customer_message": 0,
                "create_follow_up": 0,
                "create_sales_todo": 1,
            },
            {
                "step_name": "Due date customer reminder",
                "days_from_due_date": 0,
                "audience": "Customer",
                "priority": "High",
                "send_customer_message": 1,
                "create_follow_up": 1,
                "create_sales_todo": 1,
            },
            {
                "step_name": "Care recovery follow-up",
                "days_from_due_date": 7,
                "audience": "Customer Care",
                "priority": "High",
                "send_customer_message": 0,
                "create_follow_up": 1,
                "create_sales_todo": 0,
            },
        ):
            settings.append("renewal_sequence", {"enabled": 1, **row})
        settings.save(ignore_permissions=True)

    if not frappe.db.exists("Customer Care SLA Policy", {"policy_name": "Default Customer Care SLA"}):
        frappe.get_doc(
            {
                "doctype": "Customer Care SLA Policy",
                "enabled": 1,
                "policy_name": "Default Customer Care SLA",
                "applies_to": "Follow Up",
                "priority": "Medium",
                "response_hours": 4,
                "resolution_hours": 24,
                "warning_before_hours": 1,
            }
        ).insert(ignore_permissions=True)
