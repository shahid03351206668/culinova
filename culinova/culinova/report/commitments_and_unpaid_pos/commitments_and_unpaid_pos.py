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
		frappe.throw(_("Company and As Of are required"))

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

	return _columns(), data, _message(), _chart(data)


def _message():
	return _(
		"Open commitment = PO item amount less billed amount. Received-not-billed = received qty x rate less billed. "
		"Billed-not-paid = outstanding Purchase Invoices (current balance), aged by days past due date."
	)


def _columns():
	cur = {"fieldtype": "Currency", "options": "currency", "width": 125}
	return [
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Data", "width": 130},
		{"fieldname": "supplier", "label": _("Supplier"), "fieldtype": "Link", "options": "Supplier", "width": 170},
		{"fieldname": "supplier_group", "label": _("Supplier Group"), "fieldtype": "Link", "options": "Supplier Group", "width": 130},
		{"fieldname": "po_total", "label": _("PO Total"), **cur},
		{"fieldname": "billed", "label": _("Billed"), **cur},
		{"fieldname": "open_commitment", "label": _("Open Commitment"), **cur},
		{"fieldname": "received_not_billed", "label": _("Received Not Billed"), **cur},
		{"fieldname": "billed_not_paid", "label": _("Billed Not Paid"), **cur},
		{"fieldname": "b0", "label": _("0-30"), **cur},
		{"fieldname": "b1", "label": _("31-60"), **cur},
		{"fieldname": "b2", "label": _("61-90"), **cur},
		{"fieldname": "b3", "label": _("90+"), **cur},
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
				{"name": _("Open Commitment"), "values": [v[0] for _k, v in top]},
				{"name": _("Billed Not Paid"), "values": [v[1] for _k, v in top]},
			],
		},
		"type": "bar",
		"fieldtype": "Currency",
	}
