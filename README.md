# Frappe Customer Care

Customer care app for Frappe/ERPNext that tracks new customers, Callyzer calls, WhatsApp outreach, CSAT/NPS feedback, and project follow-ups.

## Features

- Track customer contacts from ERPNext CRM records.
- Sync Callyzer call logs and mark customers as called or not yet called.
- Send thank-you messages and feedback forms through a Frappe WhatsApp installation when available.
- Track project creation and completion follow-ups.
- Click-to-call support with `tel:` links so desktop/mobile devices can hand off dialing to the configured phone handler.
- Dashboard summary API for open follow-ups, call status, feedback, and projects.
- Customer 360 timeline, smart follow-up queue, mood/risk scoring, escalation alerts, agent metrics, and post-purchase journey steps.
- Recurring sale reminders for replacement products, with WhatsApp/SMS customer reminders and sales/customer-care follow-ups.
- Renewal engine with item replacement rules, smart timing from purchase history, response links, reminder sequences, draft repeat quotations, opt-out preferences, and conversion metrics.
- Service contracts linked to projects or invoices, with attached contract files, SLA/coverage tracking, renewal reminders, and care/sales follow-ups.
- App-wide SLA policies and trackers for issues, follow-ups, low feedback, missed calls, projects, renewals, and service contracts.
- Setup wizard, automation rules, assignment rules, operational reports, command center, and bulk import jobs.
- Optional Callyzer event endpoint for caller-context pop-ups:

```text
/api/method/frappe_customer_care.customer_care.api.receive_callyzer_call_event
```

## Install in a Bench

```bash
bench get-app /path/to/Frappe Customer Care
bench --site your-site.local install-app frappe_customer_care
bench --site your-site.local migrate
```

After install, open **Customer Care Settings** and configure Callyzer and WhatsApp options.
