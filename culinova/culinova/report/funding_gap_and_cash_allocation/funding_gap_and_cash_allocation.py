"""Funding Gap and Cash Allocation.

For each project: cumulative forecast net cash over the horizon (same logic as the 13 Week Cash Forecast,
per project). Peak funding need = most negative cumulative point. Projects are ranked by funding need and a
running total is compared with company liquidity (Bank + Cash today + credit facility).
Cash that cannot be tied to a project (including manual lines without a project) is shown as "Unassigned".
"""

import frappe
from frappe import _
from frappe.utils import flt, fmt_money

from culinova.utils.cash import get_cash_forecast, get_company_liquidity


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.company:
		frappe.throw(_("Company is required"))

	pipeline = {"Yes": True, "No": False}.get(filters.include_pipeline)
	fc = get_cash_forecast(filters.company, start_date=filters.start_date or None, include_pipeline=pipeline)
	liq = get_company_liquidity(filters.company)
	currency = fc["currency"]

	names = [p for p in fc["projects"] if p not in ("Unassigned", "Mixed")]
	project_names = {}
	if names:
		project_names = {
			r.name: r.project_name
			for r in frappe.get_all("Project", filters={"name": ("in", names)}, fields=["name", "project_name"])
		}

	ranked = sorted(
		fc["projects"].items(),
		key=lambda kv: (kv[1]["peak_need"], -kv[1]["end_position"]),
		reverse=True,
	)

	data, running = [], 0.0
	for i, (project, p) in enumerate(ranked, start=1):
		running += p["peak_need"]
		data.append(
			{
				"rank": i,
				"project": project,
				"project_name": project_names.get(project, ""),
				"peak_need": p["peak_need"],
				"peak_week": fc["weeks"][p["peak_week"]]["label"] if p["peak_need"] else "",
				"end_position": p["end_position"],
				"receivables_due": p["receivables_due"],
				"unbilled_orders": p["unbilled_orders"],
				"payables_due": p["payables_due"],
				"po_commitments": p["po_commitments"],
				"pct_liquidity": (p["peak_need"] / liq["liquidity"] * 100) if liq["liquidity"] > 0 else 0,
				"cumulative_need": running,
				"exceeds_liquidity": _("Yes") if running > liq["liquidity"] else _("No"),
				"currency": currency,
			}
		)

	message = _(
		"Company liquidity today: cash {0} + facility {1} = {2}. Needs are summed down the ranking, so the first "
		"'Yes' is the project at which combined peak needs exceed liquidity (peaks of different projects may fall in "
		"different weeks, so this is conservative)."
	).format(
		fmt_money(liq["cash"], currency=currency),
		fmt_money(liq["facility"], currency=currency),
		fmt_money(liq["liquidity"], currency=currency),
	)
	return _columns(), data, message, _chart(data)


def _columns():
	cur = {"fieldtype": "Currency", "options": "currency", "width": 130}
	return [
		{"fieldname": "rank", "label": _("Rank"), "fieldtype": "Int", "width": 55},
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Data", "width": 130},
		{"fieldname": "project_name", "label": _("Project Name"), "fieldtype": "Data", "width": 170},
		{"fieldname": "peak_need", "label": _("Peak Funding Need"), **cur},
		{"fieldname": "peak_week", "label": _("Week of Peak"), "fieldtype": "Data", "width": 100},
		{"fieldname": "end_position", "label": _("Cumulative Net at Horizon"), **cur},
		{"fieldname": "receivables_due", "label": _("Receivables Due"), **cur},
		{"fieldname": "unbilled_orders", "label": _("Unbilled Orders"), **cur},
		{"fieldname": "payables_due", "label": _("Payables Due"), **cur},
		{"fieldname": "po_commitments", "label": _("PO Commitments"), **cur},
		{"fieldname": "pct_liquidity", "label": _("% of Liquidity"), "fieldtype": "Percent", "width": 100},
		{"fieldname": "cumulative_need", "label": _("Cumulative Need"), **cur},
		{"fieldname": "exceeds_liquidity", "label": _("Exceeds Liquidity"), "fieldtype": "Data", "width": 110},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


def _chart(data):
	top = [d for d in data if d["peak_need"] > 0][:15]
	if not top:
		return None
	return {
		"data": {
			"labels": [d["project"] for d in top],
			"datasets": [{"name": _("Peak Funding Need"), "values": [flt(d["peak_need"]) for d in top]}],
		},
		"type": "bar",
		"fieldtype": "Currency",
	}
