"""Commitments and Unpaid POs, by project and supplier.

PO total / billed / open commitment / received-not-billed come from submitted, not Closed/Cancelled Purchase Orders
dated up to As Of (item rows, company currency). Billed-not-paid is the current outstanding on Purchase Invoices,
aged by days past due date as at As Of: 0-30 (includes not yet due), 31-60, 61-90, 90+.
"""

import frappe
from frappe import _
from frappe.utils import flt

from culinova.utils.common import company_currency
from culinova.utils.project_financials import get_payables_ageing, get_po_commitments


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.company or not filters.as_of:
		frappe.throw(_("Company and As At are required"))

	currency = company_currency(filters.company)
	merged = {}

	def row(project, supplier, supplier_group):
		return merged.setdefault(
			(project, supplier),
			{
				"project": project,
				"supplier": supplier,
				"supplier_group": supplier_group,
				"po_total": 0.0,
				"billed": 0.0,
				"open_commitment": 0.0,
				"received_not_billed": 0.0,
				"billed_not_paid": 0.0,
				"b0": 0.0,
				"b1": 0.0,
				"b2": 0.0,
				"b3": 0.0,
				"currency": currency,
			},
		)

	for r in get_po_commitments(
		filters.company, to_date=filters.as_of, by_supplier=True, supplier_group=filters.supplier_group
	):
		d = row(r.project, r.supplier, r.supplier_group)
		for k in ("po_total", "billed", "open_commitment", "received_not_billed"):
			d[k] += flt(r.get(k))

	for r in get_payables_ageing(filters.company, filters.as_of, supplier_group=filters.supplier_group):
		d = row(r.project, r.supplier, r.supplier_group)
		d["billed_not_paid"] += flt(r.total)
		for k in ("b0", "b1", "b2", "b3"):
			d[k] += flt(r.get(k))

	data = list(merged.values())
	if filters.project:
		data = [d for d in data if d["project"] == filters.project]
	data.sort(key=lambda d: (d["open_commitment"] + d["billed_not_paid"]), reverse=True)

	return _columns(), data, _message(filters.as_of), _chart(data)


def _message(as_of):
	"""Plain-language formulas shown above the table (rendered as HTML by the report page)."""
	lines = [
		_("<b>Commitments and Unpaid POs</b> as at {0}, by project and supplier.").format(as_of),
		_(
			"Open PO Commitments = value of each purchase order line less the amount already invoiced on that line "
			"(never below zero). Only submitted orders dated up to {0} are counted; closed and cancelled orders are "
			"left out."
		).format(as_of),
		_("PO Total = value of those order lines. Invoiced = the amount invoiced on them so far."),
		_("Received Not Invoiced = quantity received x rate, less the amount invoiced (goods received but no invoice yet)."),
		_(
			"Supplier Invoiced Outstanding = unpaid supplier invoices today (including tax), aged by days past the due "
			"date: not overdue or up to 30 days, 31-60, 61-90 and over 90 days."
		),
		_(
			"A supplier invoice that covers several projects appears under 'Mixed' here; the Project Payables report "
			"splits it by project."
		),
	]
	return "<br>".join(lines)


def _columns():
	cur = {"fieldtype": "Currency", "options": "currency", "width": 125}
	return [
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Data", "width": 130},
		{"fieldname": "supplier", "label": _("Supplier"), "fieldtype": "Link", "options": "Supplier", "width": 170},
		{"fieldname": "supplier_group", "label": _("Supplier Group"), "fieldtype": "Link", "options": "Supplier Group", "width": 130},
		{"fieldname": "po_total", "label": _("PO Total"), **cur},
		{"fieldname": "billed", "label": _("Invoiced"), **cur},
		{"fieldname": "open_commitment", "label": _("Open PO Commitments"), **cur},
		{"fieldname": "received_not_billed", "label": _("Received Not Invoiced"), **cur},
		{"fieldname": "billed_not_paid", "label": _("Supplier Invoiced Outstanding"), **cur},
		{"fieldname": "b0", "label": _("Not Overdue or Up to 30 Days Overdue"), **cur},
		{"fieldname": "b1", "label": _("31-60 Days Overdue"), **cur},
		{"fieldname": "b2", "label": _("61-90 Days Overdue"), **cur},
		{"fieldname": "b3", "label": _("Over 90 Days Overdue"), **cur},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


def _chart(data):
	by_project = {}
	for d in data:
		agg = by_project.setdefault(d["project"], [0.0, 0.0])
		agg[0] += d["open_commitment"]
		agg[1] += d["billed_not_paid"]
	top = sorted(by_project.items(), key=lambda kv: kv[1][0] + kv[1][1], reverse=True)[:12]
	if not top:
		return None
	return {
		"data": {
			"labels": [k for k, _v in top],
			"datasets": [
				{"name": _("Open PO Commitments"), "values": [v[0] for _k, v in top]},
				{"name": _("Supplier Invoiced Outstanding"), "values": [v[1] for _k, v in top]},
			],
		},
		"type": "bar",
		"fieldtype": "Currency",
	}
