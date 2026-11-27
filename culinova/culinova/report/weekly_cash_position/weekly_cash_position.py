"""Weekly Cash Position: the 13-week forecast with one row per week (feeds the dashboard chart)."""

import frappe
from frappe import _

from culinova.utils.cash import get_cash_forecast


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.company:
		frappe.throw(_("Company is required"))

	pipeline = {"Yes": True, "No": False}.get(filters.include_pipeline)
	fc = get_cash_forecast(filters.company, project=filters.project or None, include_pipeline=pipeline)
	cur = {"fieldtype": "Currency", "options": "currency", "width": 130}

	columns = [
		{"fieldname": "week", "label": _("Week"), "fieldtype": "Data", "width": 110},
		{"fieldname": "week_start", "label": _("Week Start"), "fieldtype": "Date", "width": 100},
		{"fieldname": "inflows", "label": _("Inflows"), **cur},
		{"fieldname": "outflows", "label": _("Outflows"), **cur},
		{"fieldname": "net", "label": _("Net"), **cur},
		{"fieldname": "closing", "label": _("Closing Balance"), **cur},
		{"fieldname": "minimum", "label": _("Minimum Cash"), **cur},
		{"fieldname": "headroom", "label": _("Headroom"), **cur},
		{"fieldname": "liquidity", "label": _("Available Liquidity"), **cur},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]
	data = [
		{
			"week": w["label"],
			"week_start": w["start"],
			"inflows": fc["total_inflows"][i],
			"outflows": fc["total_outflows"][i],
			"net": fc["net"][i],
			"closing": fc["closing"][i],
			"minimum": fc["threshold"],
			"headroom": fc["headroom"][i],
			"liquidity": fc["liquidity"][i],
			"currency": fc["currency"],
		}
		for i, w in enumerate(fc["weeks"])
	]
	chart = {
		"data": {
			"labels": [d["week"] for d in data],
			"datasets": [
				{"name": _("Closing Balance"), "values": [d["closing"] for d in data]},
				{"name": _("Minimum Cash"), "values": [d["minimum"] for d in data]},
			],
		},
		"type": "line",
		"fieldtype": "Currency",
	}
	return columns, data, None, chart
