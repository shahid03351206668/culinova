"""Project Cash Flow: inflows and outflows by project and period.

Each Payment Entry Reference row's allocated_amount is attributed to the referenced invoice's or order's
project (header project; if only item rows carry projects and they differ -> "Mixed"). A payment's unallocated
amount goes to its own header project, else "Unassigned". Internal Transfers are excluded.
Outflows are split into supplier payments, subcontractor payments (Culinova Settings > Subcontractor Supplier
Group) and other.
"""

import frappe
from frappe import _
from frappe.utils import flt

from culinova.utils.common import company_currency
from culinova.utils.project_financials import get_payment_flows

ALL_PROJECTS = "All Projects"


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not (filters.company and filters.from_date and filters.to_date):
		frappe.throw(_("Company, From Date and To Date are required"))
	if filters.from_date > filters.to_date:
		frappe.throw(_("From Date cannot be after To Date"))

	period = filters.period if filters.period in ("Month", "Week") else "Month"
	period_only = filters.summarise == "Period Only"
	currency = company_currency(filters.company)

	flows = get_payment_flows(
		filters.company, filters.from_date, filters.to_date, period=period, project=filters.project
	)

	agg = {}
	for f in flows:
		key = (ALL_PROJECTS if period_only else f["project"], f["period"])
		d = agg.setdefault(
			key,
			{
				"project": key[0],
				"period": key[1],
				"inflow": 0.0,
				"supplier": 0.0,
				"subcontractor": 0.0,
				"other": 0.0,
				"currency": currency,
			},
		)
		d[f["category"]] += flt(f["amount"])

	data = sorted(agg.values(), key=lambda d: (d["period"], d["project"]) if period_only else (d["project"], d["period"]))
	for d in data:
		d["supplier_payments"] = d["supplier"] + d["subcontractor"]  # as in Project Financial Control
		d["outflow"] = d["supplier_payments"] + d["other"]
		d["net"] = d["inflow"] - d["outflow"]

	message = "<br>".join(
		[
			_("<b>Project Cash Flow</b> (actual payments) from {0} to {1}.").format(filters.from_date, filters.to_date),
			_(
				"Cash Collected = money received. Supplier Payments = money paid to suppliers, including subcontractors "
				"(the 'of which Subcontractors' column shows the subcontractor part again). Other Outflows = all other "
				"payments. Net Cash Flow = Cash Collected - Supplier Payments - Other Outflows."
			),
			_(
				"Each payment goes to the project of the invoice or order it settles. A payment, or the unapplied part "
				"of one, with no project is shown as 'Unassigned'. An invoice whose lines belong to different projects "
				"is shown as 'Mixed'. Internal transfers are left out. Amounts include tax."
			),
		]
	)
	return _columns(period), data, message, (_chart(data) if period_only else None)


def _columns(period):
	cur = {"fieldtype": "Currency", "options": "currency", "width": 135}
	return [
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Data", "width": 140},
		{"fieldname": "period", "label": _(period), "fieldtype": "Data", "width": 90},
		{"fieldname": "inflow", "label": _("Cash Collected"), **cur},
		{"fieldname": "supplier_payments", "label": _("Supplier Payments"), **cur},
		{"fieldname": "subcontractor", "label": _("of which Subcontractors"), **cur},
		{"fieldname": "other", "label": _("Other Outflows"), **cur},
		{"fieldname": "outflow", "label": _("Total Outflows"), **cur},
		{"fieldname": "net", "label": _("Net Cash Flow"), **cur},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


def _chart(data):
	if not data:
		return None
	return {
		"data": {
			"labels": [d["period"] for d in data],
			"datasets": [
				{"name": _("Cash Collected"), "values": [d["inflow"] for d in data]},
				{"name": _("Total Outflows"), "values": [d["outflow"] for d in data]},
			],
		},
		"type": "bar",
		"fieldtype": "Currency",
	}
