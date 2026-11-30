"""Shared builder for the Project Receivables and Project Payables script reports."""

import frappe
from frappe import _
from frappe.utils import flt

from culinova.utils.common import company_currency
from culinova.utils.project_receivables import get_detail, get_summary

CONFIG = {
	"Sales Invoice": {
		"party_label": "Customer",
		"party_options": "Customer",
		"party_filter": "customer",
		"word": "collection",
	},
	"Purchase Invoice": {
		"party_label": "Supplier",
		"party_options": "Supplier",
		"party_filter": "supplier",
		"word": "payment",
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

	message = _(
		"Outstanding = Due + Upcoming. Due = due date on or before {0}; Overdue = due date before {0} (a subset of "
		"Due); Upcoming = due date after {0}. Amounts are gross, in company currency, split over invoice item rows "
		"by net amount and allocated to each row's project (else the header project, else Unassigned). Credit "
		"notes/returns are negative."
	).format(filters.as_of)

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
	chart = _chart(rows[:-1]) if rows else None
	return _summary_columns(), rows, message, chart


def _summary_columns():
	cur = {"fieldtype": "Currency", "options": "currency", "width": 125}
	return [
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Data", "width": 150},
		{"fieldname": "total", "label": _("Total Outstanding"), **cur},
		{"fieldname": "due", "label": _("Due"), **cur},
		{"fieldname": "overdue", "label": _("Overdue"), **cur},
		{"fieldname": "b1", "label": _("Overdue 1-30"), **cur},
		{"fieldname": "b2", "label": _("Overdue 31-60"), **cur},
		{"fieldname": "b3", "label": _("Overdue 61-90"), **cur},
		{"fieldname": "b4", "label": _("Overdue 90+"), **cur},
		{"fieldname": "max_days", "label": _("Max Days Overdue"), "fieldtype": "Int", "width": 110},
		{"fieldname": "upcoming", "label": _("Upcoming"), **cur},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


def _detail_columns(doctype, cfg):
	return [
		{"fieldname": "invoice", "label": _(doctype), "fieldtype": "Link", "options": doctype, "width": 160},
		{"fieldname": "party", "label": _(cfg["party_label"]), "fieldtype": "Link", "options": cfg["party_options"], "width": 170},
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Data", "width": 130},
		{"fieldname": "due_date", "label": _("Due Date"), "fieldtype": "Date", "width": 100},
		{"fieldname": "outstanding", "label": _("Outstanding"), "fieldtype": "Currency", "options": "currency", "width": 130},
		{"fieldname": "days_overdue", "label": _("Days Overdue"), "fieldtype": "Int", "width": 100},
		{
			"fieldname": "expected_date",
			"label": _("Expected {0} Date").format(_(cfg["word"]).title()),
			"fieldtype": "Date",
			"width": 140,
		},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


def _chart(rows):
	top = sorted(rows, key=lambda r: r["total"], reverse=True)[:12]
	if not top:
		return None
	return {
		"data": {
			"labels": [r["project"] for r in top],
			"datasets": [
				{"name": _("Overdue"), "values": [r["overdue"] for r in top]},
				{"name": _("Due Not Overdue"), "values": [r["due"] - r["overdue"] for r in top]},
				{"name": _("Upcoming"), "values": [r["upcoming"] for r in top]},
			],
		},
		"type": "bar",
		"fieldtype": "Currency",
		"barOptions": {"stacked": 1},
	}
