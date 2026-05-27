from __future__ import annotations

from datetime import datetime, timedelta
import csv
import io
from secrets import token_urlsafe
from time import sleep

import frappe
from frappe import _
from frappe.utils import add_days, add_to_date, cint, date_diff, flt, get_datetime, get_url, now_datetime, today


def _settings():
    return frappe.get_single("Customer Care Settings")


def _normalize_phone(phone: str | None) -> str:
    if not phone:
        return ""
    return "".join(ch for ch in phone if ch.isdigit() or ch == "+")


def _phone_with_country(country_code: str | None, number: str | None) -> str:
    number = _normalize_phone(number)
    country_code = _normalize_phone(country_code)
    if country_code and number and not number.startswith("+") and not number.startswith(country_code):
        return f"{country_code}{number}"
    return number


def _get_contact_for_phone(phone: str):
    normalized = _normalize_phone(phone)
    if not normalized:
        return None

    filters = [
        ["phone", "=", normalized],
        ["mobile_no", "=", normalized],
        ["whatsapp_no", "=", normalized],
    ]
    for field, _op, value in filters:
        name = frappe.db.get_value("Customer Care Contact", {field: value}, "name")
        if name:
            return name
    return None


def _get_contact_for_customer(customer: str | None):
    if not customer:
        return None
    return frappe.db.get_value("Customer Care Contact", {"customer": customer}, "name")


def _field_exists(doctype: str, fieldname: str) -> bool:
    return bool(frappe.db.exists("DocField", {"parent": doctype, "fieldname": fieldname}))


def _contact_display(contact_name: str) -> dict:
    doc = frappe.get_doc("Customer Care Contact", contact_name)
    return {
        "name": doc.name,
        "customer_name": doc.customer_name,
        "customer": doc.customer,
        "phone": doc.mobile_no or doc.phone or doc.whatsapp_no,
        "mood": getattr(doc, "mood", None),
        "risk_score": getattr(doc, "risk_score", 0),
    }


@frappe.whitelist()
def get_dashboard_summary():
    """Return compact metrics for desk/dashboard widgets."""
    called = frappe.db.count("Customer Care Contact", {"call_status": "Called"})
    not_called = frappe.db.count("Customer Care Contact", {"call_status": ["!=", "Called"]})
    open_alerts = frappe.db.count("Customer Care Alert", {"status": "Open"})
    open_projects = frappe.db.count("Customer Care Project", {"status": ["not in", ["Completed", "Cancelled"]]})
    active_contracts = frappe.db.count("Customer Care Service Contract", {"status": "Active"})
    expiring_contracts = frappe.db.count("Customer Care Service Contract", {"status": "Expiring"})
    open_slas = frappe.db.count("Customer Care SLA Tracker", {"status": ["in", ["Open", "Responded"]]})
    breached_slas = frappe.db.count("Customer Care SLA Tracker", {"status": "Breached"})

    csat = frappe.db.sql(
        """
        select avg(score)
        from `tabCustomer Care Feedback`
        where feedback_type = 'CSAT' and score is not null
        """,
        as_list=True,
    )[0][0]
    nps = frappe.db.sql(
        """
        select avg(score)
        from `tabCustomer Care Feedback`
        where feedback_type = 'NPS' and score is not null
        """,
        as_list=True,
    )[0][0]

    mood_counts = frappe.get_all(
        "Customer Care Contact",
        fields=["mood", "count(name) as total"],
        group_by="mood",
    )

    return {
        "called_customers": called,
        "not_called_customers": not_called,
        "open_alerts": open_alerts,
        "open_projects": open_projects,
        "active_contracts": active_contracts,
        "expiring_contracts": expiring_contracts,
        "open_slas": open_slas,
        "breached_slas": breached_slas,
        "csat": round(csat or 0, 2),
        "nps": round(nps or 0, 2),
        "mood_counts": {row.mood or "Unscored": row.total for row in mood_counts},
    }


@frappe.whitelist()
def get_customer_care_settings_flags():
    settings = _settings()
    return {
        "enable_recurring_sale_prompt": cint(getattr(settings, "enable_recurring_sale_prompt", 1)),
    }


@frappe.whitelist()
def get_care_command_center():
    return {
        "summary": get_dashboard_summary(),
        "follow_up_queue": get_follow_up_queue(limit=10),
        "open_alerts": get_open_alerts(limit=10),
        "sla": get_sla_dashboard(),
        "renewals": get_renewal_dashboard(),
        "agent_performance": get_agent_performance(),
        "service_contracts": get_service_contract_dashboard(),
    }


@frappe.whitelist()
def get_service_contract_dashboard():
    today_date = today()
    next_month = add_days(today_date, 30)
    contracts = frappe.get_all(
        "Customer Care Service Contract",
        fields=["name", "customer", "customer_name", "status", "contract_type", "end_date", "contract_value", "care_owner"],
        limit_page_length=100,
    )
    return {
        "active": sum(1 for row in contracts if row.status == "Active"),
        "expiring": sum(1 for row in contracts if row.status == "Expiring" or (row.end_date and today_date <= row.end_date <= next_month)),
        "expired": sum(1 for row in contracts if row.status == "Expired" or (row.end_date and row.end_date < today_date)),
        "value": sum(flt(row.contract_value) for row in contracts),
        "contracts": contracts,
    }


@frappe.whitelist()
def get_operational_report(report_name: str):
    if report_name == "SLA Compliance":
        rows = frappe.get_all("Customer Care SLA Tracker", fields=["status", "breach_type", "applies_to", "priority", "count(name) as total"], group_by="status, breach_type, applies_to, priority")
        return {"rows": rows}
    if report_name == "NPS CSAT Trend":
        rows = frappe.db.sql(
            """
            select feedback_type, date(submitted_at) as feedback_date, avg(score) as average_score, count(name) as total
            from `tabCustomer Care Feedback`
            group by feedback_type, date(submitted_at)
            order by feedback_date desc
            """,
            as_dict=True,
        )
        return {"rows": rows}
    if report_name == "Repeat Purchase Conversion":
        rows = frappe.get_all("Customer Care Recurring Sale", fields=["customer", "customer_name", "reminders_sent", "responses_received", "repeat_orders_created", "converted_amount"], order_by="modified desc")
        return {"rows": rows}
    if report_name == "Contract Renewal Pipeline":
        rows = frappe.get_all("Customer Care Service Contract", fields=["customer", "customer_name", "status", "contract_type", "end_date", "contract_value", "care_owner"], order_by="end_date asc")
        return {"rows": rows}
    if report_name == "Agent Productivity":
        return {"rows": get_agent_performance()}
    if report_name == "Missed Call Recovery":
        rows = frappe.get_all("Customer Care Call Log", filters={"status": ["in", ["Missed", "Not Answered"]]}, fields=["contact", "phone", "started_at", "status", "owner"], order_by="started_at desc")
        return {"rows": rows}
    frappe.throw(_("Unknown report."))


@frappe.whitelist()
def process_customer_care_import_jobs():
    jobs = frappe.get_all("Customer Care Import Job", filters={"status": "Pending"}, fields=["name"], limit_page_length=5)
    processed = 0
    for row in jobs:
        job = frappe.get_doc("Customer Care Import Job", row.name)
        job.status = "Processing"
        job.save(ignore_permissions=True)
        try:
            _process_import_job(job)
            job.status = "Completed"
            processed += 1
        except Exception:
            job.status = "Failed"
            job.log = (job.log or "") + "\n" + frappe.get_traceback()
        job.save(ignore_permissions=True)
    return {"processed": processed}


def _process_import_job(job):
    if not job.source_file:
        frappe.throw(_("Source CSV File is required."))
    file_doc = frappe.get_doc("File", {"file_url": job.source_file})
    content = file_doc.get_content()
    reader = csv.DictReader(io.StringIO(content.decode() if isinstance(content, bytes) else content))
    processed = 0
    failed = 0
    logs = []
    for row in reader:
        try:
            if job.import_type == "Replacement Rules":
                _import_replacement_rule(row)
            elif job.import_type == "Customer Preferences":
                _import_customer_preference(row)
            elif job.import_type == "Service Contracts":
                _import_service_contract(row)
            elif job.import_type == "Callyzer History":
                _import_callyzer_history(row)
            processed += 1
        except Exception as exc:
            failed += 1
            logs.append(f"Row {processed + failed}: {exc}")
    job.processed_rows = processed
    job.failed_rows = failed
    job.log = "\n".join(logs)


def _import_replacement_rule(row):
    name = frappe.db.get_value("Customer Care Replacement Rule", {"rule_name": row.get("rule_name")}, "name")
    doc = frappe.get_doc("Customer Care Replacement Rule", name) if name else frappe.new_doc("Customer Care Replacement Rule")
    doc.enabled = cint(row.get("enabled", 1))
    doc.rule_name = row.get("rule_name")
    doc.item_code = row.get("item_code")
    doc.item_group = row.get("item_group")
    doc.replacement_period_days = cint(row.get("replacement_period_days") or 90)
    doc.notify_before_days = cint(row.get("notify_before_days") or 14)
    doc.save(ignore_permissions=True)


def _import_customer_preference(row):
    contact = row.get("contact") or _get_contact_for_customer(row.get("customer"))
    if not contact:
        frappe.throw(_("Contact not found."))
    doc = frappe.get_doc("Customer Care Contact", contact)
    doc.allow_whatsapp_reminders = cint(row.get("allow_whatsapp_reminders", doc.allow_whatsapp_reminders))
    doc.allow_sms_reminders = cint(row.get("allow_sms_reminders", doc.allow_sms_reminders))
    doc.preferred_channel = row.get("preferred_channel") or doc.preferred_channel
    doc.opt_out_reason = row.get("opt_out_reason") or doc.opt_out_reason
    doc.save(ignore_permissions=True)


def _import_service_contract(row):
    doc = frappe.new_doc("Customer Care Service Contract")
    doc.customer = row.get("customer")
    doc.customer_name = frappe.db.get_value("Customer", doc.customer, "customer_name") or row.get("customer_name")
    doc.contact = _get_contact_for_customer(doc.customer)
    doc.status = row.get("status") or "Draft"
    doc.contract_type = row.get("contract_type") or "Service"
    doc.start_date = row.get("start_date")
    doc.end_date = row.get("end_date")
    doc.contract_value = flt(row.get("contract_value"))
    doc.renewal_notice_days = cint(row.get("renewal_notice_days") or 30)
    doc.renewal_notice_date = add_days(doc.end_date, -doc.renewal_notice_days) if doc.end_date else None
    doc.save(ignore_permissions=True)


def _import_callyzer_history(row):
    phone = _phone_with_country(row.get("client_country_code"), row.get("client_number") or row.get("phone"))
    contact = _get_contact_for_phone(phone)
    frappe.get_doc(
        {
            "doctype": "Customer Care Call Log",
            "callyzer_call_id": row.get("id") or row.get("call_id"),
            "contact": contact,
            "phone": phone,
            "direction": _map_callyzer_direction(row.get("call_type") or row.get("direction")),
            "status": row.get("status") or row.get("call_type"),
            "started_at": _parse_callyzer_datetime(row) or now_datetime(),
            "duration_seconds": cint(row.get("duration") or row.get("duration_seconds")),
        }
    ).insert(ignore_permissions=True)


@frappe.whitelist()
def get_renewal_dashboard():
    today_date = today()
    next_week = add_days(today_date, 7)
    next_month = add_days(today_date, 30)
    due_this_week = 0
    due_next_month = 0
    overdue = 0
    ignored = 0
    upcoming = []

    recurring_docs = frappe.get_all(
        "Customer Care Recurring Sale",
        filters={"status": "Active"},
        fields=["name", "customer", "customer_name", "reminders_sent", "responses_received", "repeat_orders_created", "converted_amount"],
        limit_page_length=500,
    )

    reminders_sent = 0
    responses = 0
    repeat_orders = 0
    revenue_recovered = 0
    item_counts = {}
    for row in recurring_docs:
        reminders_sent += cint(row.reminders_sent)
        responses += cint(row.responses_received)
        repeat_orders += cint(row.repeat_orders_created)
        revenue_recovered += flt(row.converted_amount)
        doc = frappe.get_doc("Customer Care Recurring Sale", row.name)
        for item in doc.items:
            if item.status != "Active" or not item.next_due_date:
                continue
            if item.next_due_date < today_date:
                overdue += 1
            if today_date <= item.next_due_date <= next_week:
                due_this_week += 1
            if today_date <= item.next_due_date <= next_month:
                due_next_month += 1
                upcoming.append(
                    {
                        "recurring_sale": doc.name,
                        "customer": doc.customer,
                        "customer_name": doc.customer_name,
                        "item_code": item.item_code,
                        "item_name": item.item_name,
                        "next_due_date": item.next_due_date,
                    }
                )
            if item.last_notified_on and not item.customer_response:
                ignored += 1
            item_counts[item.item_code] = item_counts.get(item.item_code, 0) + 1

    conversion_rate = round((repeat_orders / reminders_sent) * 100, 2) if reminders_sent else 0
    top_items = sorted(item_counts.items(), key=lambda value: value[1], reverse=True)[:5]
    upcoming.sort(key=lambda value: value["next_due_date"])
    return {
        "due_this_week": due_this_week,
        "due_next_month": due_next_month,
        "overdue": overdue,
        "ignored": ignored,
        "reminders_sent": reminders_sent,
        "responses": responses,
        "repeat_orders_created": repeat_orders,
        "conversion_rate": conversion_rate,
        "revenue_recovered": revenue_recovered,
        "top_items": [{"item_code": item_code, "count": count} for item_code, count in top_items],
        "upcoming": upcoming[:25],
    }


@frappe.whitelist()
def get_open_alerts(limit: int = 5):
    return frappe.get_all(
        "Customer Care Alert",
        fields=["name", "contact", "alert_type", "message", "due_at"],
        filters={"status": "Open"},
        order_by="modified desc",
        limit_page_length=cint(limit) or 5,
    )


@frappe.whitelist()
def close_alert(alert: str):
    doc = frappe.get_doc("Customer Care Alert", alert)
    doc.status = "Closed"
    doc.save(ignore_permissions=True)
    return {"closed": True}


@frappe.whitelist()
def get_sla_dashboard():
    trackers = frappe.get_all(
        "Customer Care SLA Tracker",
        fields=["name", "subject", "status", "priority", "applies_to", "contact", "assigned_to", "first_response_due_at", "resolution_due_at", "breach_type"],
        filters={"status": ["in", ["Open", "Responded", "Breached"]]},
        order_by="resolution_due_at asc",
        limit_page_length=100,
    )
    return {
        "open": sum(1 for row in trackers if row.status in ("Open", "Responded")),
        "breached": sum(1 for row in trackers if row.status == "Breached"),
        "response_due": sum(1 for row in trackers if row.status == "Open"),
        "resolution_due": sum(1 for row in trackers if row.status == "Responded"),
        "trackers": trackers,
    }


@frappe.whitelist()
def get_customer_timeline(contact: str, limit: int = 50):
    contact_doc = frappe.get_doc("Customer Care Contact", contact)
    items = []

    def add(kind, when, title, detail=None, route=None, meta=None):
        if when:
            items.append(
                {
                    "type": kind,
                    "when": when,
                    "title": title,
                    "detail": detail,
                    "route": route,
                    "meta": meta or {},
                }
            )

    for row in frappe.get_all(
        "Customer Care Call Log",
        filters={"contact": contact},
        fields=["name", "started_at", "direction", "status", "duration_seconds", "recording_url"],
        limit_page_length=cint(limit) or 50,
    ):
        add(
            "Call",
            row.started_at,
            _("{0} call: {1}").format(row.direction or "", row.status or ""),
            _("{0} seconds").format(row.duration_seconds or 0),
            f"/app/customer-care-call-log/{row.name}",
            {"recording_url": row.recording_url},
        )

    for row in frappe.get_all(
        "Customer Care Outreach",
        filters={"contact": contact},
        fields=["name", "modified", "channel", "status", "message"],
        limit_page_length=cint(limit) or 50,
    ):
        add("Outreach", row.modified, _("{0} message: {1}").format(row.channel, row.status), row.message, f"/app/customer-care-outreach/{row.name}")

    for row in frappe.get_all(
        "Customer Care Feedback",
        filters={"contact": contact},
        fields=["name", "submitted_at", "feedback_type", "score", "comment"],
        limit_page_length=cint(limit) or 50,
    ):
        add("Feedback", row.submitted_at, _("{0}: {1}").format(row.feedback_type, row.score), row.comment, f"/app/customer-care-feedback/{row.name}")

    for row in frappe.get_all(
        "Customer Care Project",
        filters={"contact": contact},
        fields=["name", "project", "status", "started_at", "completed_at"],
        limit_page_length=cint(limit) or 50,
    ):
        add("Project", row.started_at, _("Project started: {0}").format(row.project), row.status, f"/app/customer-care-project/{row.name}")
        add("Project", row.completed_at, _("Project completed: {0}").format(row.project), row.status, f"/app/customer-care-project/{row.name}")

    for row in frappe.get_all(
        "Customer Care Alert",
        filters={"contact": contact},
        fields=["name", "modified", "alert_type", "status", "message"],
        limit_page_length=cint(limit) or 50,
    ):
        add("Alert", row.modified, _("{0}: {1}").format(row.alert_type, row.status), row.message, f"/app/customer-care-alert/{row.name}")

    for row in frappe.get_all(
        "Customer Care SLA Tracker",
        filters={"contact": contact},
        fields=["name", "subject", "status", "resolution_due_at", "breach_type"],
        limit_page_length=cint(limit) or 50,
    ):
        add(
            "SLA",
            row.resolution_due_at,
            _("SLA: {0}").format(row.subject),
            _("{0}{1}").format(row.status, f' ({row.breach_type})' if row.breach_type else ""),
            f"/app/customer-care-sla-tracker/{row.name}",
        )

    if frappe.db.exists("DocType", "Customer Care Note"):
        for row in frappe.get_all(
            "Customer Care Note",
            filters={"contact": contact},
            fields=["name", "note", "created_at", "owner"],
            limit_page_length=cint(limit) or 50,
        ):
            add("Note", row.created_at, _("Note by {0}").format(row.owner), row.note, f"/app/customer-care-note/{row.name}")

    if contact_doc.customer and frappe.db.exists("DocType", "Sales Invoice"):
        for row in frappe.get_all(
            "Sales Invoice",
            filters={"customer": contact_doc.customer, "docstatus": 1},
            fields=["name", "posting_date", "grand_total", "currency"],
            limit_page_length=cint(limit) or 50,
        ):
            add(
                "Purchase",
                row.posting_date,
                _("Purchase: {0}").format(row.name),
                _("{0} {1}").format(row.currency, row.grand_total),
                f"/app/sales-invoice/{row.name}",
            )
        for row in frappe.get_all(
            "Customer Care Recurring Response",
            filters={"contact": contact},
            fields=["name", "response", "response_date", "item_code"],
            limit_page_length=cint(limit) or 50,
        ):
            add(
                "Renewal Response",
                row.response_date,
                _("Recurring response: {0}").format(row.response),
                row.item_code,
                f"/app/customer-care-recurring-response/{row.name}",
            )

    for row in frappe.get_all(
        "Customer Care Recurring Sale",
        filters={"contact": contact},
        fields=["name", "status", "next_due_date", "source_invoice"],
        limit_page_length=cint(limit) or 50,
    ):
        add(
            "Recurring Sale",
            row.next_due_date,
            _("Recurring sale due"),
            _("{0} from {1}").format(row.status, row.source_invoice or _("manual setup")),
            f"/app/customer-care-recurring-sale/{row.name}",
        )

    for row in frappe.get_all(
        "Customer Care Service Contract",
        filters={"contact": contact},
        fields=["name", "status", "contract_type", "start_date", "end_date", "contract_file"],
        limit_page_length=cint(limit) or 50,
    ):
        add(
            "Service Contract",
            row.end_date or row.start_date,
            _("Service contract: {0}").format(row.contract_type or row.name),
            _("{0}, ends {1}").format(row.status, row.end_date or _("not set")),
            f"/app/customer-care-service-contract/{row.name}",
            {"contract_file": row.contract_file},
        )

    if contact_doc.customer and frappe.db.exists("DocType", "Issue"):
        issue_filters = []
        if _field_exists("Issue", "customer"):
            issue_filters.append(["customer", "=", contact_doc.customer])
        if _field_exists("Issue", "raised_by") and contact_doc.phone:
            issue_filters.append(["raised_by", "=", contact_doc.phone])
        for filter_row in issue_filters[:1]:
            for row in frappe.get_all(
                "Issue",
                filters=[filter_row],
                fields=["name", "subject", "status", "priority", "creation", "modified"],
                limit_page_length=cint(limit) or 50,
            ):
                add(
                    "Complaint",
                    row.creation,
                    _("Issue: {0}").format(row.subject or row.name),
                    _("{0} priority, {1}").format(row.priority or _("No"), row.status),
                    f"/app/issue/{row.name}",
                )

    items.sort(key=lambda item: get_datetime(item["when"]), reverse=True)
    return items[: cint(limit) or 50]


@frappe.whitelist()
def get_follow_up_queue(limit: int = 50):
    explicit_follow_ups = frappe.get_all(
        "Customer Care Follow Up",
        filters={"status": ["in", ["Open", "In Progress"]]},
        fields=["name", "contact", "subject", "priority", "status", "due_at", "assigned_to"],
        order_by="due_at asc",
        limit_page_length=100,
    )

    queue = []
    priority_weight = {"Urgent": 80, "High": 60, "Medium": 40, "Low": 20}
    for follow_up in explicit_follow_ups:
        contact_doc = frappe.get_doc("Customer Care Contact", follow_up.contact)
        queue.append(
            {
                "follow_up": follow_up.name,
                "contact": follow_up.contact,
                "customer_name": contact_doc.customer_name,
                "phone": contact_doc.mobile_no or contact_doc.phone or contact_doc.whatsapp_no,
                "call_status": contact_doc.call_status,
                "mood": getattr(contact_doc, "mood", None),
                "risk_score": getattr(contact_doc, "risk_score", 0),
                "priority": priority_weight.get(follow_up.priority, 40) + (getattr(contact_doc, "risk_score", 0) or 0),
                "priority_label": follow_up.priority,
                "assigned_to": follow_up.assigned_to,
                "status": follow_up.status,
                "due_at": follow_up.due_at,
                "reasons": [follow_up.subject],
            }
        )

    contacts = frappe.get_all(
        "Customer Care Contact",
        fields=[
            "name",
            "customer_name",
            "customer",
            "mobile_no",
            "phone",
            "whatsapp_no",
            "call_status",
            "last_call_at",
            "mood",
            "risk_score",
            "creation",
        ],
        limit_page_length=500,
    )

    for contact in contacts:
        score, reasons = _score_follow_up(contact)
        if score <= 0:
            continue
        if any(row["contact"] == contact.name for row in queue):
            continue
        queue.append(
            {
                "contact": contact.name,
                "customer_name": contact.customer_name,
                "phone": contact.mobile_no or contact.phone or contact.whatsapp_no,
                "call_status": contact.call_status,
                "mood": contact.mood,
                "risk_score": contact.risk_score or 0,
                "priority": score,
                "priority_label": _("Auto"),
                "reasons": reasons,
            }
        )

    queue.sort(key=lambda row: row["priority"], reverse=True)
    return queue[: cint(limit) or 50]


@frappe.whitelist()
def claim_follow_up(contact: str | None = None, follow_up: str | None = None):
    if follow_up:
        doc = frappe.get_doc("Customer Care Follow Up", follow_up)
    else:
        if not contact:
            frappe.throw(_("Contact or follow-up is required."))
        doc = create_follow_up(contact, "General customer follow-up", priority="Medium", due_at=now_datetime())
        if not doc:
            doc = frappe.get_doc(
                "Customer Care Follow Up",
                frappe.db.get_value(
                    "Customer Care Follow Up",
                    {"contact": contact, "subject": "General customer follow-up", "status": ["!=", "Completed"]},
                ),
            )

    doc.assigned_to = frappe.session.user
    doc.status = "In Progress"
    doc.save(ignore_permissions=True)
    mark_sla_responded("Customer Care Follow Up", doc.name)
    return {"follow_up": doc.name}


@frappe.whitelist()
def complete_follow_up(follow_up: str, note: str | None = None):
    doc = frappe.get_doc("Customer Care Follow Up", follow_up)
    doc.status = "Completed"
    doc.completed_at = now_datetime()
    doc.save(ignore_permissions=True)
    if note:
        add_customer_note(doc.contact, note)
    resolve_sla("Customer Care Follow Up", doc.name)
    update_customer_mood(doc.contact)
    return {"completed": True}


def _score_follow_up(contact) -> tuple[int, list[str]]:
    score = 0
    reasons = []
    if contact.call_status != "Called":
        score += 35
        reasons.append(_("Not called yet"))
    if not contact.last_call_at:
        score += 20
        reasons.append(_("New customer"))
    if (contact.risk_score or 0) >= 60:
        score += 30
        reasons.append(_("High risk"))
    if contact.customer and frappe.db.exists("DocType", "Sales Invoice"):
        total = frappe.db.sql(
            """
            select sum(grand_total)
            from `tabSales Invoice`
            where customer = %s and docstatus = 1
            """,
            contact.customer,
        )[0][0]
        if flt(total) >= 100000:
            score += 20
            reasons.append(_("High value"))

    latest_feedback = frappe.get_all(
        "Customer Care Feedback",
        filters={"contact": contact.name},
        fields=["feedback_type", "score"],
        order_by="submitted_at desc",
        limit_page_length=1,
    )
    if latest_feedback:
        feedback = latest_feedback[0]
        if (feedback.feedback_type == "NPS" and cint(feedback.score) < 7) or (feedback.feedback_type == "CSAT" and cint(feedback.score) < 3):
            score += 40
            reasons.append(_("Poor feedback"))

    completed_project = frappe.db.exists(
        "Customer Care Project",
        {"contact": contact.name, "status": "Completed"},
    )
    if completed_project:
        score += 15
        reasons.append(_("Completed project check-in"))

    return score, reasons


@frappe.whitelist()
def get_agent_performance():
    call_rows = frappe.db.sql(
        """
        select owner as agent,
               count(name) as calls_made,
               sum(case when status in ('Completed', 'Answered') then 1 else 0 end) as customers_reached,
               avg(duration_seconds) as avg_duration
        from `tabCustomer Care Call Log`
        where direction = 'Outbound'
        group by owner
        order by calls_made desc
        """,
        as_dict=True,
    )

    for row in call_rows:
        row["overdue_alerts"] = frappe.db.count("Customer Care Alert", {"owner": row.agent, "status": "Open"})
    return call_rows


@frappe.whitelist()
def get_caller_context(phone: str):
    contact = _get_contact_for_phone(phone)
    if not contact:
        return {"found": False, "phone": _normalize_phone(phone)}

    timeline = get_customer_timeline(contact, limit=5)
    open_alerts = frappe.get_all(
        "Customer Care Alert",
        filters={"contact": contact, "status": "Open"},
        fields=["name", "alert_type", "message"],
        limit_page_length=3,
    )
    return {"found": True, "contact": _contact_display(contact), "timeline": timeline, "open_alerts": open_alerts}


@frappe.whitelist()
def add_customer_note(contact: str, note: str):
    if not note:
        frappe.throw(_("Note is required."))
    doc = frappe.get_doc(
        {
            "doctype": "Customer Care Note",
            "contact": contact,
            "note": note,
            "created_at": now_datetime(),
        }
    ).insert(ignore_permissions=True)
    return {"note": doc.name}


@frappe.whitelist()
def log_call_intent(contact: str, phone: str | None = None):
    """Create a pending call log before handing dialing to the user's device."""
    doc = frappe.get_doc("Customer Care Contact", contact)
    call_phone = _normalize_phone(phone or doc.mobile_no or doc.phone or doc.whatsapp_no)
    if not call_phone:
        frappe.throw(_("No phone number is available for this contact."))

    log = frappe.get_doc(
        {
            "doctype": "Customer Care Call Log",
            "contact": doc.name,
            "phone": call_phone,
            "direction": "Outbound",
            "status": "Dial Initiated",
            "started_at": now_datetime(),
        }
    ).insert(ignore_permissions=True)

    doc.db_set("call_status", "Call Initiated")
    doc.db_set("last_call_at", now_datetime())

    return {"call_log": log.name, "dial_url": f"tel:{call_phone}"}


@frappe.whitelist()
def sync_callyzer_calls():
    """Sync Callyzer calls from the call-log history endpoint."""
    calls = fetch_callyzer_calls()
    imported = 0

    for row in calls:
        external_id = row.get("id") or row.get("call_id")
        if not external_id or frappe.db.exists("Customer Care Call Log", {"callyzer_call_id": external_id}):
            continue

        phone = _phone_with_country(
            row.get("client_country_code"),
            row.get("client_number") or row.get("customer_number") or row.get("phone"),
        )
        contact = _get_contact_for_phone(phone)
        started_at = _parse_callyzer_datetime(row) or now_datetime()
        status = row.get("crm_status") or row.get("status") or row.get("call_type") or "Completed"

        log = frappe.get_doc(
            {
                "doctype": "Customer Care Call Log",
                "callyzer_call_id": external_id,
                "contact": contact,
                "phone": phone,
                "direction": _map_callyzer_direction(row.get("call_type") or row.get("direction")),
                "status": status,
                "started_at": started_at,
                "duration_seconds": cint(row.get("duration") or row.get("duration_seconds")),
                "agent_phone": _phone_with_country(row.get("emp_country_code"), row.get("emp_number")),
                "recording_url": row.get("call_recording_url") or row.get("recording_url"),
            }
        ).insert(ignore_permissions=True)

        if contact:
            contact_doc = frappe.get_doc("Customer Care Contact", contact)
            contact_doc.call_status = "Called" if log.status in ("Completed", "Answered") else "Call Attempted"
            contact_doc.last_call_at = started_at
            contact_doc.last_call_status = status
            contact_doc.save(ignore_permissions=True)
            if status in ("Missed", "Not Answered") or row.get("call_type") == "Missed":
                _create_unique_alert(contact, "Missed Call", _("Missed call from customer."), now_datetime())
                create_follow_up(contact, "Return missed call", priority="High", due_at=now_datetime())
                create_sla_tracker(
                    applies_to="Missed Call",
                    subject=_("Return missed call"),
                    contact=contact,
                    priority="High",
                    reference_doctype="Customer Care Call Log",
                    reference_name=log.name,
                )
            update_customer_mood(contact_doc.name)

        imported += 1

    return {"imported": imported}


@frappe.whitelist(allow_guest=True)
def receive_callyzer_call_event(token: str, phone: str, status: str | None = None, call_type: str | None = None):
    settings = _settings()
    expected = settings.get_password("callyzer_webhook_secret") if getattr(settings, "callyzer_webhook_secret", None) else None
    if expected and token != expected:
        frappe.throw(_("Invalid Callyzer webhook token."))

    contact = _get_contact_for_phone(phone)
    if contact:
        direction = _map_callyzer_direction(call_type)
        frappe.get_doc(
            {
                "doctype": "Customer Care Call Log",
                "contact": contact,
                "phone": _normalize_phone(phone),
                "direction": direction,
                "status": status or call_type or "Incoming",
                "started_at": now_datetime(),
            }
        ).insert(ignore_permissions=True)

        if (status in ("Missed", "Not Answered")) or call_type == "Missed":
            _create_unique_alert(contact, "Missed Call", _("Missed call from customer."), now_datetime())
            create_follow_up(contact, "Return missed call", priority="High", due_at=now_datetime())
            create_sla_tracker(
                applies_to="Missed Call",
                subject=_("Return missed call"),
                contact=contact,
                priority="High",
            )
        update_customer_mood(contact)

    return get_caller_context(phone)


def fetch_callyzer_calls():
    settings = _settings()
    if not settings.enable_callyzer_sync or not settings.callyzer_api_key:
        return []

    import requests

    base_url = (settings.callyzer_api_base_url or "https://api1.callyzer.co/api/v2.1").rstrip("/")
    lookback_days = cint(getattr(settings, "callyzer_sync_lookback_days", 2)) or 2
    synced_to = int(now_datetime().timestamp())
    synced_from = int((now_datetime() - timedelta(days=lookback_days)).timestamp())
    headers = {
        "Authorization": f"Bearer {settings.get_password('callyzer_api_key')}",
        "Content-Type": "application/json",
    }

    rows = []
    page_no = 1
    page_size = 100
    while True:
        response = requests.post(
            f"{base_url}/call-log/history",
            json={
                "synced_from": synced_from,
                "synced_to": synced_to,
                "page_no": page_no,
                "page_size": page_size,
            },
            headers=headers,
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        result = payload.get("result") or []
        rows.extend(result)

        total_records = cint(payload.get("total_records"))
        if not result or len(rows) >= total_records:
            break
        page_no += 1
        sleep(2)

    return rows


def _map_callyzer_direction(call_type: str | None) -> str:
    return "Inbound" if call_type == "Incoming" else "Outbound"


def _parse_callyzer_datetime(row: dict):
    if row.get("started_at"):
        return get_datetime(row.get("started_at"))
    if not row.get("call_date") or not row.get("call_time"):
        return None
    return datetime.strptime(f"{row.get('call_date')} {row.get('call_time')}", "%Y-%m-%d %H:%M:%S")


@frappe.whitelist()
def send_thank_you(contact: str, template: str | None = None):
    doc = frappe.get_doc("Customer Care Contact", contact)
    message = template or _settings().thank_you_message
    if not message:
        message = _("Thank you for buying from us. We appreciate your business.")
    return send_whatsapp_message(doc, message)


@frappe.whitelist()
def send_feedback_form(contact: str, feedback_type: str = "CSAT"):
    doc = frappe.get_doc("Customer Care Contact", contact)
    settings = _settings()
    form_url = settings.csat_form_url if feedback_type == "CSAT" else settings.nps_form_url
    if not form_url:
        form_url = get_url(f"/customer-care-feedback?contact={doc.name}&type={feedback_type}")
    message = _("Please rate your experience with us: {0}").format(form_url or "")
    return send_whatsapp_message(doc, message)


@frappe.whitelist(allow_guest=True)
def capture_feedback(contact: str, feedback_type: str, score: int, comment: str | None = None):
    if feedback_type not in ("CSAT", "NPS"):
        frappe.throw(_("Feedback type must be CSAT or NPS."))

    feedback = frappe.get_doc(
        {
            "doctype": "Customer Care Feedback",
            "contact": contact,
            "feedback_type": feedback_type,
            "score": cint(score),
            "comment": comment,
            "submitted_at": now_datetime(),
        }
    ).insert(ignore_permissions=True)
    apply_escalation_rules(feedback.name)
    return {"feedback": feedback.name}


@frappe.whitelist()
def apply_escalation_rules(feedback: str):
    doc = frappe.get_doc("Customer Care Feedback", feedback)
    is_low = (doc.feedback_type == "NPS" and cint(doc.score) < 7) or (doc.feedback_type == "CSAT" and cint(doc.score) < 3)
    if not is_low:
        update_customer_mood(doc.contact)
        return {"escalated": False}

    _create_unique_alert(
        doc.contact,
        "Poor Feedback",
        _("{0} score was {1}. Manager callback required.").format(doc.feedback_type, doc.score),
        now_datetime(),
    )

    create_follow_up(doc.contact, "Poor feedback recovery", priority="High", due_at=now_datetime())
    create_sla_tracker(
        applies_to="Feedback",
        subject=_("Poor feedback recovery"),
        contact=doc.contact,
        priority="High",
        reference_doctype="Customer Care Feedback",
        reference_name=doc.name,
    )
    update_customer_mood(doc.contact)
    return {"escalated": True}


def create_follow_up(contact: str, subject: str, priority: str = "Medium", due_at=None):
    if frappe.db.exists("Customer Care Follow Up", {"contact": contact, "subject": subject, "status": ["!=", "Completed"]}):
        return None
    assigned_to = get_assignment_for_context("Follow Up", contact=contact, priority=priority)
    doc = frappe.get_doc(
        {
            "doctype": "Customer Care Follow Up",
            "contact": contact,
            "subject": subject,
            "priority": priority,
            "status": "Open",
            "due_at": due_at or now_datetime(),
            "assigned_to": assigned_to,
        }
    ).insert(ignore_permissions=True)
    create_sla_tracker(
        applies_to="Follow Up",
        subject=subject,
        contact=contact,
        priority=priority,
        reference_doctype="Customer Care Follow Up",
        reference_name=doc.name,
        assigned_to=doc.assigned_to,
    )
    return doc


def get_assignment_for_context(applies_to: str, contact: str | None = None, customer: str | None = None, priority: str | None = None, contract_owner: str | None = None):
    customer = customer or (frappe.db.get_value("Customer Care Contact", contact, "customer") if contact else None)
    customer_group = frappe.db.get_value("Customer", customer, "customer_group") if customer else None
    territory = frappe.db.get_value("Customer", customer, "territory") if customer and _field_exists("Customer", "territory") else None
    rules = frappe.get_all(
        "Customer Care Assignment Rule",
        filters={"enabled": 1, "applies_to": applies_to},
        fields=["name", "territory", "customer_group", "contract_owner", "assigned_to"],
        order_by="priority asc",
        limit_page_length=100,
    )
    for rule in rules:
        if rule.territory and rule.territory != territory:
            continue
        if rule.customer_group and rule.customer_group != customer_group:
            continue
        if rule.contract_owner and rule.contract_owner != contract_owner:
            continue
        return rule.assigned_to
    return None


@frappe.whitelist()
def run_automation_rules(event: str, context: dict | None = None):
    context = frappe._dict(context or {})
    rules = frappe.get_all(
        "Customer Care Automation Rule",
        filters={"enabled": 1, "event": event},
        fields=["name"],
        order_by="priority asc",
        limit_page_length=100,
    )
    executed = 0
    for row in rules:
        rule = frappe.get_doc("Customer Care Automation Rule", row.name)
        if not _automation_conditions_match(rule, context):
            continue
        for action in rule.actions:
            _run_automation_action(action, context)
            executed += 1
    return {"executed": executed}


def _automation_conditions_match(rule, context):
    for condition in rule.conditions:
        actual = context.get(condition.field)
        expected = condition.value
        operator = condition.operator
        if operator == "equals" and str(actual) != expected:
            return False
        if operator == "not equals" and str(actual) == expected:
            return False
        if operator == "greater than" and flt(actual) <= flt(expected):
            return False
        if operator == "less than" and flt(actual) >= flt(expected):
            return False
        if operator == "contains" and expected not in str(actual):
            return False
    return True


def _run_automation_action(action, context):
    contact = context.get("contact") or _get_contact_for_customer(context.get("customer"))
    subject = action.template or _("Customer care automation: {0}").format(context.get("name") or context.get("doctype") or "")
    assigned_to = action.assigned_to or get_assignment_for_context("Escalation", contact=contact, customer=context.get("customer"), priority=action.priority)
    if action.action_type == "Follow Up" and contact:
        create_follow_up(contact, subject, priority=action.priority or "Medium", due_at=now_datetime())
    elif action.action_type == "ToDo" and assigned_to:
        _create_user_todo(assigned_to, subject, context.get("doctype"), context.get("name"))
    elif action.action_type == "WhatsApp" and contact:
        send_whatsapp_message(frappe.get_doc("Customer Care Contact", contact), subject)
    elif action.action_type == "Escalation" and contact:
        _create_unique_alert(contact, "Customer Risk", subject, now_datetime())
    elif action.action_type == "SLA":
        create_sla_tracker("Follow Up", subject, contact=contact, customer=context.get("customer"), priority=action.priority or "Medium", reference_doctype=context.get("doctype"), reference_name=context.get("name"), assigned_to=assigned_to)
    elif action.action_type == "Quotation" and context.get("recurring_sale"):
        create_repeat_quotation(context.get("recurring_sale"))


def create_sla_tracker(
    applies_to: str,
    subject: str,
    contact: str | None = None,
    customer: str | None = None,
    priority: str = "Medium",
    reference_doctype: str | None = None,
    reference_name: str | None = None,
    assigned_to: str | None = None,
    contract_type: str | None = None,
):
    settings = _settings()
    if not cint(getattr(settings, "enable_sla_tracking", 1)):
        return None
    if reference_doctype and reference_name and frappe.db.exists(
        "Customer Care SLA Tracker",
        {
            "reference_doctype": reference_doctype,
            "reference_name": reference_name,
            "subject": subject,
            "status": ["not in", ["Resolved", "Cancelled"]],
        },
    ):
        return None

    contact_doc = frappe.get_doc("Customer Care Contact", contact) if contact else None
    customer = customer or (contact_doc.customer if contact_doc else None)
    policy = _match_sla_policy(applies_to, priority, customer, contract_type)
    response_hours = flt(policy.response_hours if policy else getattr(settings, "default_sla_response_hours", 4)) or 4
    resolution_hours = flt(policy.resolution_hours if policy else getattr(settings, "default_sla_resolution_hours", 24)) or 24
    assigned_to = assigned_to or (policy.assigned_to if policy else None)
    started_at = now_datetime()

    return frappe.get_doc(
        {
            "doctype": "Customer Care SLA Tracker",
            "subject": subject,
            "status": "Open",
            "priority": priority,
            "sla_policy": policy.name if policy else None,
            "applies_to": applies_to,
            "contact": contact,
            "customer": customer,
            "assigned_to": assigned_to,
            "reference_doctype": reference_doctype,
            "reference_name": reference_name,
            "started_at": started_at,
            "first_response_due_at": add_to_date(started_at, hours=response_hours),
            "resolution_due_at": add_to_date(started_at, hours=resolution_hours),
        }
    ).insert(ignore_permissions=True)


def _match_sla_policy(applies_to: str, priority: str, customer: str | None, contract_type: str | None = None):
    customer_group = frappe.db.get_value("Customer", customer, "customer_group") if customer else None
    policies = frappe.get_all(
        "Customer Care SLA Policy",
        filters={"enabled": 1, "applies_to": applies_to},
        fields=["name", "priority", "customer_group", "contract_type", "response_hours", "resolution_hours", "warning_before_hours", "assigned_to"],
        order_by="modified desc",
        limit_page_length=100,
    )
    for policy in policies:
        if policy.priority and policy.priority != priority:
            continue
        if policy.customer_group and policy.customer_group != customer_group:
            continue
        if policy.contract_type and policy.contract_type != contract_type:
            continue
        return policy
    return None


def mark_sla_responded(reference_doctype: str, reference_name: str):
    tracker = frappe.db.get_value("Customer Care SLA Tracker", {"reference_doctype": reference_doctype, "reference_name": reference_name, "status": "Open"}, "name")
    if not tracker:
        return
    frappe.db.set_value("Customer Care SLA Tracker", tracker, {"status": "Responded", "first_responded_at": now_datetime()})


def resolve_sla(reference_doctype: str, reference_name: str):
    tracker = frappe.db.get_value("Customer Care SLA Tracker", {"reference_doctype": reference_doctype, "reference_name": reference_name, "status": ["!=", "Resolved"]}, "name")
    if not tracker:
        return
    frappe.db.set_value("Customer Care SLA Tracker", tracker, {"status": "Resolved", "resolved_at": now_datetime()})


@frappe.whitelist()
def mark_sla_tracker_responded(tracker: str):
    doc = frappe.get_doc("Customer Care SLA Tracker", tracker)
    if doc.status == "Open":
        doc.status = "Responded"
        doc.first_responded_at = now_datetime()
        doc.save(ignore_permissions=True)
    return {"responded": True}


@frappe.whitelist()
def resolve_sla_tracker(tracker: str):
    doc = frappe.get_doc("Customer Care SLA Tracker", tracker)
    doc.status = "Resolved"
    doc.resolved_at = now_datetime()
    doc.save(ignore_permissions=True)
    return {"resolved": True}


@frappe.whitelist()
def process_sla_trackers():
    settings = _settings()
    if not cint(getattr(settings, "enable_sla_tracking", 1)):
        return {"processed": 0, "disabled": True}

    warning_hours = flt(getattr(settings, "sla_warning_before_hours", 1)) or 1
    now = now_datetime()
    processed = 0
    trackers = frappe.get_all(
        "Customer Care SLA Tracker",
        filters={"status": ["in", ["Open", "Responded"]]},
        fields=["name", "subject", "status", "contact", "assigned_to", "first_response_due_at", "resolution_due_at", "warning_sent_at"],
        limit_page_length=500,
    )
    for row in trackers:
        breach_type = None
        due_at = row.first_response_due_at if row.status == "Open" else row.resolution_due_at
        if not due_at:
            continue
        if due_at <= now:
            breach_type = "Response" if row.status == "Open" else "Resolution"
            frappe.db.set_value("Customer Care SLA Tracker", row.name, {"status": "Breached", "breached_at": now, "breach_type": breach_type})
            _create_sla_alert(row, "SLA Breach", _("SLA breached: {0}").format(row.subject))
            processed += 1
            continue
        warning_at = add_to_date(due_at, hours=-warning_hours)
        if not row.warning_sent_at and warning_at <= now:
            frappe.db.set_value("Customer Care SLA Tracker", row.name, "warning_sent_at", now)
            _create_sla_alert(row, "SLA Warning", _("SLA due soon: {0}").format(row.subject))
            processed += 1
    return {"processed": processed}


def _create_sla_alert(tracker, alert_type: str, message: str):
    if tracker.contact:
        _create_unique_alert(tracker.contact, alert_type, message, now_datetime())
    if tracker.assigned_to:
        _create_user_todo(tracker.assigned_to, message, "Customer Care SLA Tracker", tracker.name)


@frappe.whitelist()
def has_recurring_sale_for_invoice(invoice: str):
    return bool(frappe.db.exists("Customer Care Recurring Sale", {"source_invoice": invoice}))


@frappe.whitelist()
def create_recurring_sale_from_invoice(invoice: str):
    if frappe.db.exists("Customer Care Recurring Sale", {"source_invoice": invoice}):
        return {"recurring_sale": frappe.db.get_value("Customer Care Recurring Sale", {"source_invoice": invoice}, "name")}

    invoice_doc = frappe.get_doc("Sales Invoice", invoice)
    settings = _settings()
    contact = _get_contact_for_customer(invoice_doc.customer)
    posting_date = invoice_doc.get("posting_date") or today()

    sales_user = getattr(settings, "default_sales_user", None) or invoice_doc.owner
    if getattr(invoice_doc, "sales_team", None):
        for row in invoice_doc.sales_team:
            if row.get("sales_person"):
                user = frappe.db.get_value("Sales Person", row.sales_person, "employee")
                if user and frappe.db.exists("Employee", user):
                    sales_user = frappe.db.get_value("Employee", user, "user_id") or sales_user
                break

    recurring = frappe.get_doc(
        {
            "doctype": "Customer Care Recurring Sale",
            "customer": invoice_doc.customer,
            "customer_name": invoice_doc.customer_name,
            "contact": contact,
            "sales_user": sales_user,
            "status": "Active",
            "source_invoice": invoice_doc.name,
            "source_sales_order": _first_sales_order(invoice_doc),
            "notification_channel": getattr(settings, "default_recurring_notification_channel", None) or "WhatsApp",
            "notify_customer": 1,
            "notify_sales_user": 1,
            "notify_customer_care": 1,
            "default_notify_before_days": default_notify,
            "items": [],
        }
    )

    for item in invoice_doc.items:
        rule = get_replacement_rule_for_item(item.item_code)
        smart_period = get_smart_replacement_period(invoice_doc.customer, item.item_code)
        replacement_period = smart_period or cint(rule.get("replacement_period_days")) or cint(getattr(settings, "recurring_sale_default_period_days", 90)) or 90
        notify_before = cint(rule.get("notify_before_days")) or cint(getattr(settings, "recurring_sale_default_notify_before_days", 14)) or 14
        next_due_date = add_days(posting_date, replacement_period)
        recurring.append(
            "items",
            {
                "item_code": item.item_code,
                "item_name": item.item_name,
                "qty": item.qty,
                "uom": item.uom,
                "replacement_period_days": replacement_period,
                "last_purchase_date": posting_date,
                "next_due_date": next_due_date,
                "notify_before_days": notify_before,
                "source_sales_invoice": invoice_doc.name,
                "status": "Active",
            },
        )
        for suggested in rule.get("suggested_items", []):
            recurring.append(
                "items",
                {
                    "item_code": suggested.get("item_code"),
                    "item_name": suggested.get("item_name"),
                    "qty": suggested.get("qty") or 1,
                    "replacement_period_days": replacement_period,
                    "last_purchase_date": posting_date,
                    "next_due_date": next_due_date,
                    "notify_before_days": notify_before,
                    "status": "Active",
                },
            )

    recurring.next_due_date = _min_child_due_date(recurring)
    recurring.insert(ignore_permissions=True)
    return {"recurring_sale": recurring.name, "route": f"/app/customer-care-recurring-sale/{recurring.name}"}


def update_recurring_sale_conversion_from_invoice(invoice_doc):
    source_quotations = {
        item.get("prevdoc_docname")
        for item in invoice_doc.items
        if item.get("prevdoc_docname")
    }
    for item in invoice_doc.items:
        conditions = ["item_code = %s"]
        values = [item.item_code]
        if source_quotations:
            conditions.append("repeat_quotation in %s")
            values.append(tuple(source_quotations))
        recurring_names = frappe.db.sql(
            f"""
            select parent
            from `tabCustomer Care Recurring Sale Item`
            where {" and ".join(conditions)}
            """,
            tuple(values),
            as_dict=True,
        )
        for row in recurring_names:
            current = flt(frappe.db.get_value("Customer Care Recurring Sale", row.parent, "converted_amount"))
            frappe.db.set_value("Customer Care Recurring Sale", row.parent, "converted_amount", current + flt(item.amount))


def _first_sales_order(invoice_doc):
    for item in invoice_doc.items:
        if item.get("sales_order"):
            return item.sales_order
    return None


def _min_child_due_date(doc):
    dates = [row.next_due_date for row in doc.items if row.status == "Active" and row.next_due_date]
    return min(dates) if dates else None


def get_replacement_rule_for_item(item_code: str) -> dict:
    if not item_code:
        return {}
    item_group = frappe.db.get_value("Item", item_code, "item_group") if frappe.db.exists("DocType", "Item") else None
    rule_name = frappe.db.get_value("Customer Care Replacement Rule", {"enabled": 1, "item_code": item_code}, "name")
    if not rule_name and item_group:
        rule_name = frappe.db.get_value("Customer Care Replacement Rule", {"enabled": 1, "item_group": item_group}, "name")
    if not rule_name:
        return {}
    rule = frappe.get_doc("Customer Care Replacement Rule", rule_name)
    return {
        "replacement_period_days": rule.replacement_period_days,
        "notify_before_days": rule.notify_before_days,
        "suggested_items": [
            {"item_code": row.item_code, "item_name": row.item_name, "qty": row.qty}
            for row in rule.suggested_items
        ],
    }


def get_smart_replacement_period(customer: str, item_code: str):
    rows = frappe.db.sql(
        """
        select si.posting_date
        from `tabSales Invoice Item` sii
        join `tabSales Invoice` si on si.name = sii.parent
        where si.customer = %s and sii.item_code = %s and si.docstatus = 1
        order by si.posting_date desc
        limit 4
        """,
        (customer, item_code),
        as_dict=True,
    )
    if len(rows) < 2:
        return None
    intervals = []
    for index in range(len(rows) - 1):
        intervals.append(abs(date_diff(rows[index].posting_date, rows[index + 1].posting_date)))
    average = int(sum(intervals) / len(intervals)) if intervals else 0
    return average if average >= 7 else None


@frappe.whitelist()
def recalculate_recurring_sale_dates(recurring_sale: str):
    doc = frappe.get_doc("Customer Care Recurring Sale", recurring_sale)
    for row in doc.items:
        if row.last_purchase_date and row.replacement_period_days:
            row.next_due_date = add_days(row.last_purchase_date, cint(row.replacement_period_days))
        if not row.notify_before_days:
            row.notify_before_days = doc.default_notify_before_days
    doc.next_due_date = _min_child_due_date(doc)
    doc.save(ignore_permissions=True)
    return {"next_due_date": doc.next_due_date}


@frappe.whitelist()
def process_recurring_sale_reminders():
    settings = _settings()
    if not cint(getattr(settings, "enable_recurring_sale_reminders", 1)):
        return {"processed": 0, "disabled": True}

    today_date = today()
    reminders = frappe.get_all(
        "Customer Care Recurring Sale",
        filters={"status": "Active"},
        fields=["name", "customer", "customer_name", "contact", "sales_user", "notification_channel", "notify_customer", "notify_sales_user", "notify_customer_care"],
        limit_page_length=500,
    )
    processed = 0

    for reminder in reminders:
        doc = frappe.get_doc("Customer Care Recurring Sale", reminder.name)
        changed = False
        for item in doc.items:
            if item.status != "Active" or not item.next_due_date:
                continue
            for sequence in _recurring_reminder_sequence(item, doc):
                if sequence["date"] > today_date:
                    continue
                if _sequence_already_sent(doc.name, item.item_code, sequence["name"], today_date):
                    continue
                _send_recurring_sale_reminder(doc, item, sequence)
                item.last_notified_on = today_date
                changed = True
                processed += 1

        if changed:
            doc.next_due_date = _min_child_due_date(doc)
            doc.save(ignore_permissions=True)

    return {"processed": processed}


def _recurring_reminder_sequence(item, doc):
    settings = _settings()
    if getattr(settings, "renewal_sequence", None):
        sequence = []
        for row in settings.renewal_sequence:
            if not row.enabled:
                continue
            sequence.append(
                {
                    "name": row.step_name,
                    "date": add_days(item.next_due_date, cint(row.days_from_due_date)),
                    "audience": row.audience,
                    "priority": row.priority,
                    "send_customer_message": row.send_customer_message,
                    "create_follow_up": row.create_follow_up,
                    "create_sales_todo": row.create_sales_todo,
                }
            )
        if sequence:
            return sequence

    notify_before = cint(item.notify_before_days or doc.default_notify_before_days or 14)
    return [
        {"name": f"{notify_before} days before", "date": add_days(item.next_due_date, -notify_before), "audience": "Customer", "priority": "Low", "send_customer_message": 1, "create_follow_up": 1, "create_sales_todo": 1},
        {"name": "3 days before", "date": add_days(item.next_due_date, -3), "audience": "Sales", "priority": "Medium", "send_customer_message": 0, "create_follow_up": 0, "create_sales_todo": 1},
        {"name": "Due date", "date": item.next_due_date, "audience": "Customer", "priority": "High", "send_customer_message": 1, "create_follow_up": 1, "create_sales_todo": 1},
        {"name": "7 days after", "date": add_days(item.next_due_date, 7), "audience": "Customer Care", "priority": "High", "send_customer_message": 0, "create_follow_up": 1, "create_sales_todo": 0},
    ]


def _sequence_already_sent(recurring_sale: str, item_code: str, sequence_step: str, sent_on: str):
    return frappe.db.exists(
        "Customer Care Recurring Reminder Log",
        {
            "recurring_sale": recurring_sale,
            "item_code": item_code,
            "sequence_step": sequence_step,
            "sent_on": sent_on,
        },
    )


def _send_recurring_sale_reminder(doc, item, sequence):
    contact = doc.contact or _get_contact_for_customer(doc.customer)
    if not contact:
        return

    settings = _settings()
    contact_doc = frappe.get_doc("Customer Care Contact", contact)
    if not _channel_allowed(contact_doc, doc.notification_channel):
        return

    message_template = item.message or getattr(settings, "recurring_sale_message", None)
    response_links = _recurring_response_links(doc.name, item.item_code)
    message = (message_template or _("Hello {customer_name}, it may be time to replace {item_name}. Would you like us to order again?")).format(
        customer_name=doc.customer_name or contact_doc.customer_name,
        item_name=item.item_name or item.item_code,
        next_due_date=item.next_due_date,
    ) + "\n\n" + response_links
    subject = _("Repeat purchase follow-up: {0}").format(item.item_name or item.item_code)

    if doc.notify_customer and sequence.get("send_customer_message") and doc.notification_channel in ("WhatsApp", "Both") and contact_doc.allow_whatsapp_reminders:
        send_whatsapp_message(contact_doc, message)
    if doc.notify_customer and sequence.get("send_customer_message") and doc.notification_channel in ("SMS", "Both") and contact_doc.allow_sms_reminders:
        _queue_sms(contact_doc, message)

    if doc.notify_customer_care and sequence.get("create_follow_up"):
        create_follow_up(contact, subject, priority=sequence["priority"], due_at=now_datetime())
        _create_unique_alert(contact, "Repeat Purchase", subject, now_datetime())
        create_sla_tracker(
            applies_to="Recurring Sale",
            subject=subject,
            contact=contact,
            priority=sequence["priority"],
            reference_doctype="Customer Care Recurring Sale",
            reference_name=doc.name,
        )

    if doc.notify_sales_user and doc.sales_user and sequence.get("create_sales_todo"):
        _create_user_todo(doc.sales_user, subject, "Customer Care Recurring Sale", doc.name)

    frappe.get_doc(
        {
            "doctype": "Customer Care Recurring Reminder Log",
            "recurring_sale": doc.name,
            "item_code": item.item_code,
            "sequence_step": sequence["name"],
            "sent_on": today(),
            "channel": doc.notification_channel,
            "status": "Sent",
        }
    ).insert(ignore_permissions=True)
    doc.db_set("reminders_sent", cint(doc.reminders_sent) + 1)


def _channel_allowed(contact_doc, channel: str):
    if contact_doc.opt_out_reason:
        return False
    if channel == "WhatsApp":
        return bool(contact_doc.allow_whatsapp_reminders)
    if channel == "SMS":
        return bool(contact_doc.allow_sms_reminders)
    if channel == "Both":
        return bool(contact_doc.allow_whatsapp_reminders or contact_doc.allow_sms_reminders)
    return True


def _recurring_response_links(recurring_sale: str, item_code: str):
    settings = _settings()
    base = (getattr(settings, "public_response_base_url", None) or get_url("/customer-care-renewal")).rstrip("/")
    tokens = {
        action: _get_or_create_renewal_token(recurring_sale, item_code, action)
        for action in ("yes", "later", "no")
    }
    return "\n".join(
        [
            _("Yes, reorder: {0}?token={1}").format(base, tokens["yes"]),
            _("Remind me later: {0}?token={1}").format(base, tokens["later"]),
            _("I don't need this: {0}?token={1}").format(base, tokens["no"]),
        ]
    )


@frappe.whitelist(allow_guest=True)
def capture_recurring_response(token: str):
    token_doc = _validate_renewal_token(token)
    recurring_sale = token_doc.recurring_sale
    item_code = token_doc.item_code
    response = token_doc.action
    response_map = {
        "yes": "Yes, reorder",
        "later": "Remind me later",
        "no": "I don't need this",
    }
    response_value = response_map.get(response, response)
    doc = frappe.get_doc("Customer Care Recurring Sale", recurring_sale)
    item_row = None
    for row in doc.items:
        if row.item_code == item_code:
            item_row = row
            break
    if not item_row:
        frappe.throw(_("Item not found on recurring sale."))

    item_row.customer_response = response_value
    item_row.response_date = now_datetime()
    settings = _settings()
    if response_value == "Remind me later":
        item_row.next_due_date = add_days(today(), cint(getattr(settings, "remind_me_later_days", 14)) or 14)
        item_row.last_notified_on = None
    elif response_value == "I don't need this":
        item_row.status = "Paused"
    elif response_value == "Yes, reorder" and cint(getattr(settings, "create_quotation_on_yes_response", 1)):
        quotation = create_repeat_quotation(recurring_sale, item_code)
        item_row.repeat_quotation = quotation.get("quotation")
    doc.responses_received = cint(doc.responses_received) + 1
    doc.next_due_date = _min_child_due_date(doc)
    doc.save(ignore_permissions=True)

    frappe.get_doc(
        {
            "doctype": "Customer Care Recurring Response",
            "recurring_sale": doc.name,
            "item_code": item_code,
            "response": response_value,
            "response_date": now_datetime(),
            "customer": doc.customer,
            "contact": doc.contact,
        }
    ).insert(ignore_permissions=True)
    token_doc.status = "Used"
    token_doc.used_on = now_datetime()
    token_doc.save(ignore_permissions=True)
    return {"response": response_value}


def _get_or_create_renewal_token(recurring_sale: str, item_code: str, action: str):
    settings = _settings()
    existing = frappe.db.get_value(
        "Customer Care Renewal Action Token",
        {
            "recurring_sale": recurring_sale,
            "item_code": item_code,
            "action": action,
            "status": "Open",
        },
        "token",
    )
    if existing:
        return existing
    token = token_urlsafe(24)
    frappe.get_doc(
        {
            "doctype": "Customer Care Renewal Action Token",
            "token": token,
            "recurring_sale": recurring_sale,
            "item_code": item_code,
            "action": action,
            "status": "Open",
            "expires_on": add_days(today(), cint(getattr(settings, "renewal_token_expiry_days", 45)) or 45),
        }
    ).insert(ignore_permissions=True)
    return token


def _validate_renewal_token(token: str):
    if not token:
        frappe.throw(_("Invalid renewal link."))
    token_name = frappe.db.get_value("Customer Care Renewal Action Token", {"token": token}, "name")
    if not token_name:
        frappe.throw(_("Invalid renewal link."))
    token_doc = frappe.get_doc("Customer Care Renewal Action Token", token_name)
    if token_doc.status != "Open":
        frappe.throw(_("This renewal link has already been used."))
    if token_doc.expires_on and get_datetime(token_doc.expires_on) < now_datetime():
        token_doc.status = "Expired"
        token_doc.save(ignore_permissions=True)
        frappe.throw(_("This renewal link has expired."))
    return token_doc


@frappe.whitelist()
def create_repeat_quotation(recurring_sale: str, item_code: str | None = None):
    doc = frappe.get_doc("Customer Care Recurring Sale", recurring_sale)
    settings = _settings()
    if not frappe.db.exists("DocType", "Quotation"):
        frappe.throw(_("Quotation is not available on this site."))

    quotation_data = {
        "doctype": "Quotation",
        "quotation_to": "Customer",
        "party_name": doc.customer,
        "items": [],
    }
    source_invoice = frappe.get_doc("Sales Invoice", doc.source_invoice) if doc.source_invoice else None
    if source_invoice:
        if cint(getattr(settings, "copy_source_invoice_pricing", 1)):
            for field in ("company", "currency", "selling_price_list", "price_list_currency", "plc_conversion_rate", "conversion_rate", "territory", "customer_group"):
                if hasattr(source_invoice, field) and source_invoice.get(field):
                    quotation_data[field] = source_invoice.get(field)
        if cint(getattr(settings, "copy_source_invoice_taxes", 1)) and hasattr(source_invoice, "taxes"):
            quotation_data["taxes"] = []
            for tax in source_invoice.taxes:
                quotation_data["taxes"].append(tax.as_dict())

    quotation = frappe.get_doc(
        quotation_data
    )
    for row in doc.items:
        if item_code and row.item_code != item_code:
            continue
        if row.status != "Active":
            continue
        quotation.append(
            "items",
            {
                "item_code": row.item_code,
                "item_name": row.item_name,
                "qty": row.qty or 1,
                "uom": row.uom,
            },
        )
    if not quotation.items:
        frappe.throw(_("No active recurring items found."))
    quotation.insert(ignore_permissions=True)
    doc.db_set("repeat_orders_created", cint(doc.repeat_orders_created) + 1)
    for row in doc.items:
        if item_code and row.item_code != item_code:
            continue
        if row.status == "Active":
            row.repeat_quotation = quotation.name
            row.source_quotation = quotation.name
    doc.save(ignore_permissions=True)
    return {"quotation": quotation.name, "route": f"/app/quotation/{quotation.name}"}


def _queue_sms(contact_doc, message: str):
    phone = _normalize_phone(contact_doc.mobile_no or contact_doc.phone or contact_doc.whatsapp_no)
    if not phone:
        return None
    return frappe.get_doc(
        {
            "doctype": "Customer Care Outreach",
            "contact": contact_doc.name,
            "channel": "SMS",
            "recipient": phone,
            "message": message,
            "status": "Queued",
        }
    ).insert(ignore_permissions=True)


def _create_user_todo(user: str, description: str, reference_type: str, reference_name: str):
    if not frappe.db.exists("DocType", "ToDo"):
        return None
    return frappe.get_doc(
        {
            "doctype": "ToDo",
            "allocated_to": user,
            "description": description,
            "reference_type": reference_type,
            "reference_name": reference_name,
            "status": "Open",
        }
    ).insert(ignore_permissions=True)


def _create_unique_alert(contact: str, alert_type: str, message: str, due_at=None):
    if frappe.db.exists("Customer Care Alert", {"contact": contact, "alert_type": alert_type, "message": message, "status": "Open"}):
        return None
    return frappe.get_doc(
        {
            "doctype": "Customer Care Alert",
            "contact": contact,
            "alert_type": alert_type,
            "status": "Open",
            "message": message,
            "due_at": due_at,
        }
    ).insert(ignore_permissions=True)


def schedule_post_purchase_journey(contact: str, invoice: str | None = None, include_thank_you: bool = True):
    settings = _settings()
    steps = []
    if include_thank_you:
        steps.append(("Thank You", 0, _("Send thank-you message")))
    steps.extend([
        ("CSAT", cint(getattr(settings, "csat_after_days", 1)) or 1, _("Send CSAT survey")),
        ("NPS", cint(getattr(settings, "nps_after_days", 7)) or 7, _("Send NPS survey")),
    ])
    for step_type, delay_days, subject in steps:
        frappe.get_doc(
            {
                "doctype": "Customer Care Journey Step",
                "contact": contact,
                "reference_doctype": "Sales Invoice" if invoice else None,
                "reference_name": invoice,
                "step_type": step_type,
                "subject": subject,
                "status": "Pending",
                "due_at": add_days(today(), delay_days),
            }
        ).insert(ignore_permissions=True)


@frappe.whitelist()
def run_due_journey_steps():
    steps = frappe.get_all(
        "Customer Care Journey Step",
        filters={"status": "Pending", "due_at": ["<=", now_datetime()]},
        fields=["name", "contact", "step_type"],
        limit_page_length=100,
    )
    completed = 0
    for step in steps:
        try:
            if step.step_type == "Thank You":
                send_thank_you(step.contact)
            elif step.step_type in ("CSAT", "NPS"):
                send_feedback_form(step.contact, step.step_type)
            frappe.db.set_value("Customer Care Journey Step", step.name, {"status": "Completed", "completed_at": now_datetime()})
            completed += 1
        except Exception:
            frappe.db.set_value("Customer Care Journey Step", step.name, "status", "Failed")
            frappe.log_error(frappe.get_traceback(), f"Customer Care Journey Step Failed: {step.name}")
    return {"completed": completed}


def send_whatsapp_message(contact_doc, message: str):
    whatsapp_no = _normalize_phone(contact_doc.whatsapp_no or contact_doc.mobile_no or contact_doc.phone)
    if not whatsapp_no:
        frappe.throw(_("No WhatsApp number is available for this contact."))

    outreach = frappe.get_doc(
        {
            "doctype": "Customer Care Outreach",
            "contact": contact_doc.name,
            "channel": "WhatsApp",
            "recipient": whatsapp_no,
            "message": message,
            "status": "Queued",
        }
    ).insert(ignore_permissions=True)

    if not frappe.db.exists("DocType", "WhatsApp Message"):
        return {"queued": True, "outreach": outreach.name}

    try:
        whatsapp = frappe.get_doc(
            {
                "doctype": "WhatsApp Message",
                "to": whatsapp_no,
                "message": message,
            }
        ).insert(ignore_permissions=True)
    except Exception:
        frappe.log_error(frappe.get_traceback(), "Customer Care WhatsApp Send Failed")
        return {"queued": True, "outreach": outreach.name}
    outreach.db_set("status", "Sent")
    outreach.db_set("sent_at", now_datetime())
    return {"sent": True, "message": whatsapp.name}


@frappe.whitelist()
def get_whatsapp_conversation(contact: str, limit: int = 20):
    doc = frappe.get_doc("Customer Care Contact", contact)
    number = _normalize_phone(doc.whatsapp_no or doc.mobile_no or doc.phone)
    messages = []

    for row in frappe.get_all(
        "Customer Care Outreach",
        filters={"contact": contact, "channel": "WhatsApp"},
        fields=["name", "creation", "recipient", "message", "status"],
        order_by="creation desc",
        limit_page_length=cint(limit) or 20,
    ):
        messages.append({"direction": "Outbound", "when": row.creation, "message": row.message, "status": row.status})

    if frappe.db.exists("DocType", "WhatsApp Message"):
        fields = ["name", "creation"]
        for candidate in ("message", "content", "text"):
            if _field_exists("WhatsApp Message", candidate):
                fields.append(candidate)
                break
        for row in frappe.get_all(
            "WhatsApp Message",
            filters=[["to", "=", number]],
            fields=fields,
            order_by="creation desc",
            limit_page_length=cint(limit) or 20,
        ):
            messages.append({"direction": "Outbound", "when": row.creation, "message": row.get("message") or row.get("content") or row.get("text"), "status": "Sent"})

    messages.sort(key=lambda item: get_datetime(item["when"]), reverse=True)
    return messages[: cint(limit) or 20]


@frappe.whitelist()
def send_whatsapp_template(contact: str, template: str):
    doc = frappe.get_doc("Customer Care Contact", contact)
    templates = {
        "thank_you": _settings().thank_you_message or _("Thank you for buying from us."),
        "delivery_follow_up": _("Hello {0}, we are checking in to confirm everything was delivered well.").format(doc.customer_name),
        "project_follow_up": _("Hello {0}, your project has been completed. How was your experience?").format(doc.customer_name),
        "callback": _("Hello {0}, we tried reaching you. Please let us know a good time to call.").format(doc.customer_name),
    }
    message = templates.get(template, template)
    return send_whatsapp_message(doc, message)


@frappe.whitelist()
def update_customer_mood(contact: str):
    doc = frappe.get_doc("Customer Care Contact", contact)
    score = 0

    if doc.call_status != "Called":
        score += 20
    open_alerts = frappe.db.count("Customer Care Alert", {"contact": contact, "status": "Open"})
    score += min(open_alerts * 15, 45)

    latest_feedback = frappe.get_all(
        "Customer Care Feedback",
        filters={"contact": contact},
        fields=["feedback_type", "score"],
        order_by="submitted_at desc",
        limit_page_length=3,
    )
    for feedback in latest_feedback:
        if feedback.feedback_type == "NPS":
            score += max(0, 10 - cint(feedback.score)) * 5
        elif feedback.feedback_type == "CSAT":
            score += max(0, 5 - cint(feedback.score)) * 10

    if frappe.db.exists("Customer Care Project", {"contact": contact, "status": ["not in", ["Completed", "Cancelled"]]}):
        score += 10

    score = min(score, 100)
    mood = "Happy"
    if score >= 75:
        mood = "Needs Attention"
    elif score >= 50:
        mood = "At Risk"
    elif score >= 25:
        mood = "Neutral"

    doc.db_set("risk_score", score)
    doc.db_set("mood", mood)
    return {"risk_score": score, "mood": mood}


def recalculate_all_customer_moods():
    for contact in frappe.get_all("Customer Care Contact", pluck="name"):
        update_customer_mood(contact)


def create_overdue_call_alerts():
    settings = _settings()
    threshold = add_days(today(), -cint(settings.call_due_after_days or 1))
    contacts = frappe.get_all(
        "Customer Care Contact",
        filters={
            "call_status": ["!=", "Called"],
            "creation": ["<=", threshold],
        },
        pluck="name",
    )

    created = 0
    for contact in contacts:
        if frappe.db.exists("Customer Care Alert", {"contact": contact, "status": "Open", "alert_type": "Call Due"}):
            continue
        frappe.get_doc(
            {
                "doctype": "Customer Care Alert",
                "contact": contact,
                "alert_type": "Call Due",
                "status": "Open",
                "message": _("Customer has not been called yet."),
            }
        ).insert(ignore_permissions=True)
        created += 1
    return {"created": created}


@frappe.whitelist()
def create_service_contract_from_reference(reference_doctype: str, reference_name: str):
    settings = _settings()
    source = frappe.get_doc(reference_doctype, reference_name)
    customer = source.get("customer")
    if not customer and reference_doctype == "Sales Invoice":
        customer = source.customer
    if not customer:
        frappe.throw(_("No customer found on this document."))

    customer_name = frappe.db.get_value("Customer", customer, "customer_name") or customer
    contact = _get_contact_for_customer(customer)
    existing = frappe.db.get_value(
        "Customer Care Service Contract",
        {
            "project" if reference_doctype == "Project" else "sales_invoice": reference_name,
        },
        "name",
    )
    if existing:
        return {"service_contract": existing}

    start_date = source.get("posting_date") or source.get("expected_start_date") or today()
    end_date = add_days(start_date, 365)
    notice_days = cint(getattr(settings, "service_contract_default_notice_days", 30)) or 30
    review_days = cint(getattr(settings, "service_contract_default_review_days", 90)) or 90
    contract = frappe.get_doc(
        {
            "doctype": "Customer Care Service Contract",
            "customer": customer,
            "customer_name": customer_name,
            "contact": contact,
            "status": "Draft",
            "owner_user": getattr(settings, "default_service_contract_owner", None) or source.owner,
            "care_owner": getattr(settings, "default_service_contract_owner", None),
            "project": reference_name if reference_doctype == "Project" else None,
            "sales_invoice": reference_name if reference_doctype == "Sales Invoice" else None,
            "start_date": start_date,
            "end_date": end_date,
            "renewal_notice_days": notice_days,
            "renewal_notice_date": add_days(end_date, -notice_days),
            "review_every_days": review_days,
            "next_review_date": add_days(start_date, review_days),
            "contract_value": source.get("grand_total") or source.get("total_billing_amount") or 0,
            "notify_customer": 1,
            "notify_sales_user": 1,
            "notify_customer_care": 1,
            "covered_items": [],
        }
    )
    if reference_doctype == "Sales Invoice" and getattr(source, "items", None):
        for item in source.items:
            contract.append(
                "covered_items",
                {
                    "item_code": item.item_code,
                    "item_name": item.item_name,
                    "qty": item.qty,
                    "coverage_start": start_date,
                    "coverage_end": end_date,
                },
            )
    contract.insert(ignore_permissions=True)
    return {"service_contract": contract.name}


@frappe.whitelist()
def process_service_contract_reminders():
    settings = _settings()
    if not cint(getattr(settings, "enable_service_contract_reminders", 1)):
        return {"processed": 0, "disabled": True}

    processed = 0
    for row in frappe.get_all(
        "Customer Care Service Contract",
        filters={"status": ["in", ["Active", "Expiring"]]},
        fields=["name", "customer_name", "contact", "end_date", "renewal_notice_date", "last_reminder_on", "next_review_date"],
        limit_page_length=500,
    ):
        contract = frappe.get_doc("Customer Care Service Contract", row.name)
        changed = False
        if row.end_date and (not row.renewal_notice_date or row.renewal_notice_date <= today()) and (not row.last_reminder_on or row.last_reminder_on < today()):
            _send_service_contract_reminder(contract)
            contract.status = "Expiring" if contract.end_date >= today() else "Expired"
            contract.last_reminder_on = today()
            contract.reminders_sent = cint(contract.reminders_sent) + 1
            changed = True
            processed += 1
        if row.next_review_date and row.next_review_date <= today():
            _create_service_contract_review(contract)
            if contract.review_every_days:
                contract.next_review_date = add_days(today(), cint(contract.review_every_days))
            changed = True
            processed += 1
        if changed:
            contract.save(ignore_permissions=True)
    return {"processed": processed}


def _send_service_contract_reminder(contract):
    if not contract.contact:
        return
    settings = _settings()
    contact_doc = frappe.get_doc("Customer Care Contact", contract.contact)
    contract_label = contract.contract_type.lower() if contract.contract_type else _("service contract")
    message = (getattr(settings, "service_contract_message", None) or _("Hello {customer_name}, your service contract for {contract_name} is coming up for renewal on {end_date}.")).format(
        customer_name=contract.customer_name or contact_doc.customer_name,
        contract_name=contract_label,
        end_date=contract.end_date,
    )
    if contract.notify_customer and contact_doc.allow_whatsapp_reminders:
        send_whatsapp_message(contact_doc, message)
    subject = _("Service contract renewal: {0}").format(contract.customer_name or contract.customer)
    if contract.notify_customer_care:
        create_follow_up(contract.contact, subject, priority="High", due_at=now_datetime())
        _create_unique_alert(contract.contact, "Contract Renewal", subject, now_datetime())
        create_sla_tracker(
            applies_to="Service Contract",
            subject=subject,
            contact=contract.contact,
            customer=contract.customer,
            priority="High",
            reference_doctype="Customer Care Service Contract",
            reference_name=contract.name,
            assigned_to=contract.care_owner,
            contract_type=contract.contract_type,
        )
    if contract.notify_sales_user and contract.owner_user:
        _create_user_todo(contract.owner_user, subject, "Customer Care Service Contract", contract.name)


def _create_service_contract_review(contract):
    if not contract.contact:
        return
    subject = _("Service contract review: {0}").format(contract.customer_name or contract.customer)
    create_follow_up(contract.contact, subject, priority="Medium", due_at=now_datetime())
    _create_unique_alert(contract.contact, "Contract Review", subject, now_datetime())
    create_sla_tracker(
        applies_to="Service Contract",
        subject=subject,
        contact=contract.contact,
        customer=contract.customer,
        priority="Medium",
        reference_doctype="Customer Care Service Contract",
        reference_name=contract.name,
        assigned_to=contract.care_owner,
        contract_type=contract.contract_type,
    )
    if contract.care_owner:
        _create_user_todo(contract.care_owner, subject, "Customer Care Service Contract", contract.name)
