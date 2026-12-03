"""Shared builder for the Project Receivables and Project Payables script reports.

Column labels use the client's section names (Customer Invoiced Outstanding, Customer Due Receivables, Customer
Overdue Receivables, Customer Upcoming Receivables; Supplier Invoiced Outstanding, Supplier Payables Due, Supplier
Overdue Payables, Supplier Upcoming Payables).
"""

import frappe
from frappe import _
from frappe.utils import flt

from culinova.utils.common import company_currency, get_settings
from culinova.utils.project_receivables import get_detail, get_summary

CONFIG = {
	"Sales Invoice": {
		"title": "Project Receivables",
		"party_label": "Customer",
		"party_options": "Customer",
		"party_filter": "customer",
		"word": "collection",
		"total": "Customer Invoiced Outstanding",
		"due": "Customer Due Receivables",
		"overdue": "Customer Overdue Receivables",
		"upcoming": "Customer Upcoming Receivables",
	},
	"Purchase Invoice": {
		"title": "Project Payables",
		"party_label": "Supplier",
		"party_options": "Supplier",
		"party_filter": "supplier",
		"word": "payment",
		"total": "Supplier Invoiced Outstanding",
		"due": "Supplier Payables Due",
		"overdue": "Supplier Overdue Payables",
		"upcoming": "Supplier Upcoming Payables",
	},
}


def build(doctype, filters):
	filters = frappe._dict(filters or {})
	if not (filters.company and filters.as_of):
		frappe.throw(_("Company and As At are required"))

	cfg = CONFIG[doctype]
	currency = company_currency(filters.company)
	party = filters.get(cfg["party_filter"])
	supplier_group = filters.get("supplier_group") if doctype == "Purchase Invoice" else None
	detail = filters.view == "Detail"
	message = _message(doctype, cfg, filters.as_of)

	if detail:
		rows = get_detail(doctype, filters.company, filters.as_of, filters.project, party, supplier_group)
		for r in rows:
			r["currency"] = currency
		return _detail_columns(doctype, cfg), rows, message

	rows = get_summary(doctype, filters.company, filters.as_of, filters.project, party, supplier_group)
	rows.sort(key=lambda r: r["total"], reverse=True)
	for r in rows:
		r["currency"] = currency
	if rows:
		total = {k: sum(flt(r[k]) for r in rows) for k in ("total", "due", "overdue", "upcoming", "b1", "b2", "b3", "b4")}
		total.update({"project": _("Total"), "max_days": max(r["max_days"] for r in rows), "currency": currency})
		rows.append(total)
	chart = _chart(rows[:-1], cfg) if rows else None
	return _summary_columns(cfg), rows, message, chart


def _message(doctype, cfg, as_of):
	"""Plain-language formulas shown above the table (rendered as HTML by the report page)."""
	if doctype == "Sales Invoice":
		expected = _(
			"In the Detail view, Expected Collection Date = the due date; for an overdue invoice it is {0} + {1} days."
		).format(as_of, get_settings().overdue_receipt_delay_days)
	else:
		expected = _(
			"In the Detail view, Expected Payment Date = the due date; for an overdue invoice it is {0} (to be paid now)."
		).format(as_of)

	lines = [
		_("<b>{0}</b> as at {1}. Amounts include tax and are in company currency.").format(_(cfg["title"]), as_of),
		_("{0} = unpaid balance of the invoices today = {1} + {2}.").format(
			_(cfg["total"]), _(cfg["due"]), _(cfg["upcoming"])
		),
		_("{0} = the part whose due date is on or before {1}.").format(_(cfg["due"]), as_of),
		_(
			"{0} = the part whose due date is before {1} (it is included in the due amount), aged by days past the due "
			"date: 1-30, 31-60, 61-90 and over 90 days. Max Days Overdue = the oldest overdue invoice."
		).format(_(cfg["overdue"]), as_of),
		_("{0} = the part whose due date is after {1}.").format(_(cfg["upcoming"]), as_of),
		_(
			"An invoice that covers several projects is split by each line's share of the invoice net amount. Credit "
			"notes are negative. The unpaid balance is always today's balance; the As At date decides only which part "
			"is due, overdue or upcoming."
		),
		expected,
	]
	return "<br>".join(lines)


def _summary_columns(cfg):
	cur = {"fieldtype": "Currency", "options": "currency", "width": 125}
	return [
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Data", "width": 150},
		{"fieldname": "total", "label": _(cfg["total"]), **cur},
		{"fieldname": "due", "label": _(cfg["due"]), **cur},
		{"fieldname": "overdue", "label": _(cfg["overdue"]), **cur},
		{"fieldname": "b1", "label": _("Overdue 1-30 Days"), **cur},
		{"fieldname": "b2", "label": _("Overdue 31-60 Days"), **cur},
		{"fieldname": "b3", "label": _("Overdue 61-90 Days"), **cur},
		{"fieldname": "b4", "label": _("Overdue Over 90 Days"), **cur},
		{"fieldname": "max_days", "label": _("Max Days Overdue"), "fieldtype": "Int", "width": 110},
		{"fieldname": "upcoming", "label": _(cfg["upcoming"]), **cur},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


def _detail_columns(doctype, cfg):
	return [
		{"fieldname": "invoice", "label": _(doctype), "fieldtype": "Link", "options": doctype, "width": 160},
		{"fieldname": "party", "label": _(cfg["party_label"]), "fieldtype": "Link", "options": cfg["party_options"], "width": 170},
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Data", "width": 130},
		{"fieldname": "due_date", "label": _("Due Date"), "fieldtype": "Date", "width": 100},
		{"fieldname": "outstanding", "label": _(cfg["total"]), "fieldtype": "Currency", "options": "currency", "width": 150},
		{"fieldname": "days_overdue", "label": _("Days Overdue"), "fieldtype": "Int", "width": 100},
		{
			"fieldname": "expected_date",
			"label": _("Expected {0} Date").format(_(cfg["word"]).title()),
			"fieldtype": "Date",
			"width": 140,
		},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


def _chart(rows, cfg):
	top = sorted(rows, key=lambda r: r["total"], reverse=True)[:12]
	if not top:
		return None
	return {
		"data": {
			"labels": [r["project"] for r in top],
			"datasets": [
				{"name": _(cfg["overdue"]), "values": [r["overdue"] for r in top]},
				{"name": _("Due, Not Yet Overdue"), "values": [r["due"] - r["overdue"] for r in top]},
				{"name": _(cfg["upcoming"]), "values": [r["upcoming"] for r in top]},
			],
		},
		"type": "bar",
		"fieldtype": "Currency",
		"barOptions": {"stacked": 1},
	}
