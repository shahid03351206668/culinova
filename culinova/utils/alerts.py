"""Daily alerts (scheduler) and the "Send test alerts now" button.

Every job is wrapped so one failure never stops the others. Budget overrun alerts are NOT here: they use the
native Budget actions (see TESTING.md).
"""

import frappe
from frappe import _
from frappe.query_builder.functions import Count, Sum
from frappe.utils import add_days, escape_html, flt, fmt_money, getdate, today
from pypika import Order
from pypika.functions import Min

from culinova.utils.common import company_currency, get_settings, is_alerts_enabled, is_demo_mode

TABLE_STYLE = "border-collapse:collapse;font-size:12px"
TH_STYLE = "text-align:left;padding:4px 10px;border-bottom:1px solid #999;background:#f4f5f6"
TD_STYLE = "padding:4px 10px;border-bottom:1px solid #e5e5e5"


# --------------------------------------------------------------------------- entry points


def run_daily_alerts():
	"""Scheduler entry point (daily). Does nothing unless "Send alert emails" is ticked in Culinova Settings (off by
	default, so no emails go out during the Phase 1 demo)."""
	if not is_alerts_enabled() or is_demo_mode():
		return
	for job in (cash_shortage_alert, overdue_summary_alert, project_margin_alert):
		try:
			job()
		except Exception:
			frappe.log_error(title=f"Culinova alert failed: {job.__name__}", message=frappe.get_traceback())


@frappe.whitelist()
def send_test_alerts():
	"""Run all alert jobs now, ignoring the once-a-day guard. System Manager only. Refused while the Phase 1 demo
	setting is on (the button is also hidden then)."""
	frappe.only_for("System Manager")
	if is_demo_mode():
		frappe.throw(_("Test alerts are switched off while the Phase 1 demo setting is on."))
	results = []
	for label, job in (
		(_("Cash shortage"), cash_shortage_alert),
		(_("Overdue payments"), overdue_summary_alert),
		(_("Project margin / forecast"), project_margin_alert),
	):
		try:
			results.append(f"<b>{escape_html(label)}</b>: {escape_html(job(force=True) or _('nothing to report'))}")
		except Exception:
			frappe.log_error(title=f"Culinova test alert failed: {job.__name__}", message=frappe.get_traceback())
			results.append(f"<b>{escape_html(label)}</b>: {escape_html(_('failed, see Error Log'))}")
	return "<br>".join(results)


# --------------------------------------------------------------------------- jobs


def cash_shortage_alert(force=False):
	from culinova.utils.cash import get_cash_forecast

	recipients = _recipient_emails()
	if not recipients:
		return _("No alert recipients configured in Culinova Settings")

	last = frappe.db.get_single_value("Culinova Settings", "last_cash_alert_date")
	if not force and last and str(last) == today():
		return _("Already sent today")

	sections, any_short = [], False
	for company in frappe.get_all("Company", pluck="name"):
		try:
			fc = get_cash_forecast(company)
		except Exception:
			frappe.log_error(title=f"Culinova cash alert: forecast failed for {company}", message=frappe.get_traceback())
			continue
		if not fc["below"]:
			continue
		any_short = True
		cur = fc["currency"]
		rows = [
			[
				fc["weeks"][i]["label"],
				fmt_money(fc["closing"][i], currency=cur),
				fmt_money(fc["threshold"], currency=cur),
				fmt_money(fc["threshold"] - fc["closing"][i], currency=cur),
			]
			for i in fc["below"]
		]
		sections.append(
			f"<h4>{escape_html(company)}</h4>"
			+ _table([_("Week"), _("Forecast Closing Balance"), _("Minimum Cash"), _("Shortfall")], rows)
		)

	if not any_short:
		return _("No week below the minimum cash threshold")

	subject = _("Cash shortage forecast")
	body = "<p>" + escape_html(_("The weekly cash forecast falls below the minimum cash threshold:")) + "</p>" + "".join(sections)
	_send(recipients, subject, body)
	if not force:
		frappe.db.set_single_value("Culinova Settings", "last_cash_alert_date", today())
	return _("Sent to {0} recipient(s)").format(len(recipients))


def overdue_summary_alert(force=False):
	s = get_settings()
	recipients = _recipient_emails()
	if not recipients:
		return _("No alert recipients configured in Culinova Settings")

	sections = []
	horizon = add_days(today(), 7)
	overdue_before = add_days(today(), -int(s.overdue_alert_days))

	for company in frappe.get_all("Company", pluck="name"):
		cur = company_currency(company)
		receivables = _outstanding_by_party("Sales Invoice", "customer", company, due_before=overdue_before)
		payables = _outstanding_by_party("Purchase Invoice", "supplier", company, due_before=add_days(horizon, 1))
		if not receivables and not payables:
			continue
		part = f"<h4>{escape_html(company)}</h4>"
		if receivables:
			part += "<p><b>" + escape_html(
				_("Receivables overdue by more than {0} days").format(s.overdue_alert_days)
			) + "</b></p>"
			part += _table(
				[_("Customer"), _("Invoices"), _("Oldest Due"), _("Outstanding")],
				[[r.party, str(r.n), str(r.oldest), fmt_money(r.amt, currency=cur)] for r in receivables],
			)
		if payables:
			part += "<p><b>" + escape_html(_("Payables due within 7 days (including overdue)")) + "</b></p>"
			part += _table(
				[_("Supplier"), _("Invoices"), _("Oldest Due"), _("Outstanding")],
				[[r.party, str(r.n), str(r.oldest), fmt_money(r.amt, currency=cur)] for r in payables],
			)
		sections.append(part)

	if not sections:
		return _("No overdue receivables or payables due soon")

	_send(recipients, _("Overdue payments summary"), "".join(sections))
	return _("Sent to {0} recipient(s)").format(len(recipients))


def project_margin_alert(force=False):
	from culinova.utils.project_financials import get_project_summary

	recipients = _recipient_emails()
	if not recipients:
		return _("No alert recipients configured in Culinova Settings")

	s = get_settings()
	sections = []
	for company in frappe.get_all("Company", pluck="name"):
		cur = company_currency(company)
		flagged = [r for r in get_project_summary(company, today(), status="Open") if r["below_margin"] or r["stale"]]
		if not flagged:
			continue
		rows = [
			[
				r["project"],
				r["project_name"] or "",
				fmt_money(r["contract_value"], currency=cur),
				fmt_money(r["expected_profit"], currency=cur),
				f"{flt(r['margin_pct']):.1f}%" if r["margin_pct"] is not None else _("No contract value"),
				r["forecast_status"],
			]
			for r in flagged
		]
		sections.append(
			f"<h4>{escape_html(company)}</h4>"
			+ _table(
				[_("Project"), _("Name"), _("Contract Value"), _("Expected Profit"), _("Margin"), _("Forecast")], rows
			)
		)

	if not sections:
		return _("No project below minimum margin or with a stale forecast")

	intro = _("Projects with expected final profit margin below {0}% or cost-to-complete lines not updated for {1} days:").format(
		s.minimum_margin_percent, s.stale_forecast_days
	)
	_send(recipients, _("Project margin and forecast alert"), "<p>" + escape_html(intro) + "</p>" + "".join(sections))
	return _("Sent to {0} recipient(s)").format(len(recipients))


# --------------------------------------------------------------------------- helpers


def _recipient_emails():
	users = get_settings().alert_recipients
	if not users:
		return []
	return frappe.get_all("User", filters={"name": ("in", users), "enabled": 1}, pluck="email")


def _outstanding_by_party(doctype, party_field, company, due_before):
	"""Outstanding invoices due before the given date, by party, largest first (top 30)."""
	inv = frappe.qb.DocType(doctype)
	amount = Sum(inv.outstanding_amount * inv.conversion_rate)
	return (
		frappe.qb.from_(inv)
		.select(
			getattr(inv, party_field).as_("party"),
			Count("*").as_("n"),
			Min(inv.due_date).as_("oldest"),
			amount.as_("amt"),
		)
		.where(inv.docstatus == 1)
		.where(inv.company == company)
		.where(inv.outstanding_amount > 0)
		.where(inv.due_date < due_before)
		.groupby(getattr(inv, party_field))
		.orderby(amount, order=Order.desc)
		.limit(30)
		.run(as_dict=True)
	)


def _table(headers, rows):
	head = "".join(f"<th style='{TH_STYLE}'>{escape_html(str(h))}</th>" for h in headers)
	body = "".join(
		"<tr>" + "".join(f"<td style='{TD_STYLE}'>{escape_html(str(c))}</td>" for c in row) + "</tr>"
		for row in rows
	)
	return f"<table style='{TABLE_STYLE}'><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _send(recipients, subject, html):
	if is_demo_mode():
		return  # last line of defence: no email is ever queued while the Phase 1 demo setting is on
	frappe.sendmail(recipients=recipients, subject=subject, message=html)
	for user in get_settings().alert_recipients:
		try:
			frappe.get_doc(
				{
					"doctype": "Notification Log",
					"subject": subject,
					"for_user": user,
					"email_content": html,
					"document_type": "Culinova Settings",
					"document_name": "Culinova Settings",
				}
			).insert(ignore_permissions=True)
		except Exception:
			frappe.log_error(title="Culinova alert: Notification Log failed", message=frappe.get_traceback())
