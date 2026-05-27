from __future__ import annotations

import frappe
from frappe.utils import now_datetime


def _first_available(doc, fields):
    for field in fields:
        if hasattr(doc, field) and doc.get(field):
            return doc.get(field)
    return None


def _upsert_contact(source_doc, source_doctype: str):
    phone = _first_available(source_doc, ["mobile_no", "phone", "phone_number"])
    whatsapp = _first_available(source_doc, ["whatsapp_no", "mobile_no", "phone"])
    existing = frappe.db.get_value(
        "Customer Care Contact",
        {source_doctype.lower().replace(" ", "_"): source_doc.name},
        "name",
    )

    values = {
        "customer_name": _first_available(source_doc, ["customer_name", "lead_name", "name"]),
        "phone": phone,
        "mobile_no": _first_available(source_doc, ["mobile_no", "phone"]),
        "whatsapp_no": whatsapp,
        "source_doctype": source_doctype,
        "source_name": source_doc.name,
    }

    if source_doctype == "Customer":
        values["customer"] = source_doc.name
    if source_doctype == "Lead":
        values["lead"] = source_doc.name

    if existing:
        contact = frappe.get_doc("Customer Care Contact", existing)
        contact.update(values)
        contact.save(ignore_permissions=True)
        return contact

    values.update({"doctype": "Customer Care Contact", "call_status": "Not Called"})
    return frappe.get_doc(values).insert(ignore_permissions=True)


def upsert_contact_from_customer(doc, method=None):
    _upsert_contact(doc, "Customer")


def upsert_contact_from_lead(doc, method=None):
    _upsert_contact(doc, "Lead")


def track_project_created(doc, method=None):
    contact = None
    if doc.get("customer"):
        contact = frappe.db.get_value("Customer Care Contact", {"customer": doc.customer}, "name")

    frappe.get_doc(
        {
            "doctype": "Customer Care Project",
            "project": doc.name,
            "customer": doc.get("customer"),
            "contact": contact,
            "status": doc.get("status") or "Open",
            "started_at": now_datetime(),
        }
    ).insert(ignore_permissions=True)


def track_project_status(doc, method=None):
    care_project = frappe.db.get_value("Customer Care Project", {"project": doc.name}, "name")
    if not care_project:
        return

    status = doc.get("status") or "Open"
    update = {"status": status}
    if status == "Completed":
        update["completed_at"] = now_datetime()
        contact = frappe.db.get_value("Customer Care Project", care_project, "contact")
        if contact:
            from frappe_customer_care.customer_care.api import create_follow_up, create_sla_tracker, send_feedback_form

            create_follow_up(contact, "Completed project check-in", priority="Medium", due_at=now_datetime())
            create_sla_tracker(
                applies_to="Project",
                subject="Completed project check-in",
                contact=contact,
                priority="Medium",
                reference_doctype="Project",
                reference_name=doc.name,
            )
            try:
                send_feedback_form(contact, "CSAT")
            except Exception:
                frappe.log_error(frappe.get_traceback(), "Customer Care Project CSAT Failed")
    frappe.db.set_value("Customer Care Project", care_project, update)


def send_purchase_thank_you(doc, method=None):
    from frappe_customer_care.customer_care.api import schedule_post_purchase_journey, send_thank_you, update_recurring_sale_conversion_from_invoice

    update_recurring_sale_conversion_from_invoice(doc)

    if not doc.get("customer"):
        return
    contact = frappe.db.get_value("Customer Care Contact", {"customer": doc.customer}, "name")
    if not contact:
        return

    try:
        send_thank_you(contact)
        schedule_post_purchase_journey(contact, doc.name, include_thank_you=False)
    except Exception:
        frappe.log_error(frappe.get_traceback(), "Customer Care Thank You Failed")


def handle_sales_invoice_submitted(doc, method=None):
    send_purchase_thank_you(doc, method)
    from frappe_customer_care.customer_care.api import run_automation_rules

    run_automation_rules(
        "Invoice Submitted",
        {
            "doctype": "Sales Invoice",
            "name": doc.name,
            "customer": doc.get("customer"),
            "amount": doc.get("grand_total"),
            "territory": doc.get("territory"),
            "customer_group": doc.get("customer_group"),
        },
    )


def handle_feedback_submitted(doc, method=None):
    from frappe_customer_care.customer_care.api import apply_escalation_rules

    apply_escalation_rules(doc.name)


def _contact_for_issue(doc):
    if doc.get("customer"):
        return frappe.db.get_value("Customer Care Contact", {"customer": doc.customer}, "name")
    if doc.get("raised_by"):
        from frappe_customer_care.customer_care.api import _get_contact_for_phone

        return _get_contact_for_phone(doc.raised_by)
    return None


def track_issue_created(doc, method=None):
    contact = _contact_for_issue(doc)
    if not contact:
        return

    from frappe_customer_care.customer_care.api import create_follow_up, create_sla_tracker

    if not frappe.db.exists("Customer Care Alert", {"contact": contact, "alert_type": "Customer Risk", "status": "Open"}):
        frappe.get_doc(
            {
                "doctype": "Customer Care Alert",
                "contact": contact,
                "alert_type": "Customer Risk",
                "status": "Open",
                "message": f"Open issue: {doc.get('subject') or doc.name}",
                "due_at": now_datetime(),
            }
        ).insert(ignore_permissions=True)
    create_follow_up(contact, f"Issue follow-up: {doc.get('subject') or doc.name}", priority="High", due_at=now_datetime())
    create_sla_tracker(
        applies_to="Issue",
        subject=f"Issue follow-up: {doc.get('subject') or doc.name}",
        contact=contact,
        priority=doc.get("priority") if doc.get("priority") in ("Low", "Medium", "High", "Urgent") else "High",
        reference_doctype="Issue",
        reference_name=doc.name,
    )


def track_issue_updated(doc, method=None):
    contact = _contact_for_issue(doc)
    if not contact:
        return
    if doc.get("status") in ("Closed", "Resolved"):
        from frappe_customer_care.customer_care.api import resolve_sla

        resolve_sla("Issue", doc.name)
        return
    from frappe_customer_care.customer_care.api import mark_sla_responded, update_customer_mood

    mark_sla_responded("Issue", doc.name)
    update_customer_mood(contact)
