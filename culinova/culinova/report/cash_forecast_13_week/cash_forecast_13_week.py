"""Cash Forecast 13 Week (live; horizon is set in Culinova Settings).

All numbers come from culinova.utils.cash.get_cash_forecast."""

import frappe
from frappe import _
from frappe.utils import fmt_money

from culinova.utils.cash import get_cash_forecast


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.company:
		frappe.throw(_("Company is required"))

	pipeline = {"Yes": True, "No": False}.get(filters.include_pipeline)  # None -> use settings
	fc = get_cash_forecast(
		filters.company,
		start_date=filters.start_date or None,
		project=filters.project or None,
		include_pipeline=pipeline,
	)
	n = len(fc["weeks"])
	currency = fc["currency"]

	columns = [{"fieldname": "line", "label": _("Line"), "fieldtype": "Data", "width": 280}]
	for w in fc["weeks"]:
		columns.append(
			{
				"fieldname": f"week_{w['index']}",
				"label": w["label"],
				"fieldtype": "Currency",
				"options": "currency",
				"width": 115,
			}
		)
	columns.append({"fieldname": "total", "label": _("Total"), "fieldtype": "Currency", "options": "currency", "width": 120})
	columns.append({"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1})

	def row(label, values, total=None, flag=None, indent=0):
		d = {"line": label, "currency": currency, "indent": indent, "total": total}
		for i in range(n):
			d[f"week_{i}"] = values[i]
		d["flag_weeks"] = [f"week_{i}" for i in (flag or [])]
		return d

	opening = [fc["opening"]] + fc["closing"][:-1] if n else []
	below = fc["below"]
	data = [row(_("Opening Balance"), opening, total=fc["opening"])]
	data.append(row(_("Inflows"), [None] * n))
	for line in fc["inflows"]:
		data.append(row(line["label"], line["values"], sum(line["values"]), indent=1))
	data.append(row(_("Total Inflows"), fc["total_inflows"], sum(fc["total_inflows"])))
	data.append(row(_("Outflows"), [None] * n))
	for line in fc["outflows"]:
		data.append(row(line["label"], line["values"], sum(line["values"]), indent=1))
	data.append(row(_("Total Outflows"), fc["total_outflows"], sum(fc["total_outflows"])))
	data.append(row(_("Net Cash Flow"), fc["net"], sum(fc["net"])))
	data.append(row(_("Closing Balance"), fc["closing"], fc["closing"][-1] if n else 0, flag=below))
	data.append(
		row(
			_("Headroom vs Minimum Cash ({0})").format(fmt_money(fc["threshold"], currency=currency)),
			fc["headroom"],
			None,
			flag=below,
		)
	)
	data.append(
		row(
			_("Available Liquidity (Closing + Facility {0})").format(fmt_money(fc["facility"], currency=currency)),
			fc["liquidity"],
			None,
		)
	)

	chart = {
		"data": {
			"labels": [w["label"] for w in fc["weeks"]],
			"datasets": [
				{"name": _("Closing Balance"), "values": fc["closing"]},
				{"name": _("Minimum Cash"), "values": [fc["threshold"]] * n},
			],
		},
		"type": "line",
		"fieldtype": "Currency",
	}

	notes = [
		_("Opening balance = Bank and Cash accounts per GL as at {0}.").format(fc["opening_as_at"])
		if not fc["project"]
		else _("Project filter: opening balance is 0 (cash is not held per project); closing = cumulative net."),
		_("Weeks below the minimum are red."),
	]
	if below:
		notes.append(
			_("{0} week(s) below minimum; lowest closing {1} in {2}.").format(
				len(below),
				fmt_money(fc["min_closing"], currency=currency),
				fc["weeks"][fc["min_closing_week"]]["label"],
			)
		)
	return columns, data, " ".join(notes), chart
