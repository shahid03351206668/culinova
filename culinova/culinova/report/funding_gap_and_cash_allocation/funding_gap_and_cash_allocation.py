"""Funding Gap and Cash Allocation.

Basis "Project Life" (default): monthly project cash flow (culinova.utils.project_cashflow): actual to date plus
forecast, cumulative from the project's first cash movement. Per project: first deficit month and deficit at that
point, peak funding need and its month, end position (surplus or need), receivables due, payables due.
Basis "13 Weeks": the existing weekly forecast (culinova.utils.cash), unchanged.

Cash allocation: the projects' peak funding needs are summed down the ranking and compared with company
liquidity (Bank + Cash today + credit facility). Peaks of different projects may fall in different periods, so
the total is conservative. Cash that cannot be tied to a project is shown as "Unassigned".
"""

import frappe
from frappe import _
from frappe.utils import flt, fmt_money, today

from culinova.utils.cash import get_cash_forecast, get_company_liquidity
from culinova.utils.common import is_demo_mode
from culinova.utils.project_cashflow import analyse, get_project_cashflow
from culinova.utils.project_receivables import get_payables_summary, get_receivables_summary


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.company:
		frappe.throw(_("Company is required"))

	# The 13-week basis belongs to a later phase: while the Phase 1 demo setting is on, only Project Life is shown.
	if filters.basis == "13 Weeks" and not is_demo_mode():
		return _weekly(filters)
	return _project_life(filters)


# --------------------------------------------------------------------------- project life (monthly)


def _project_life(filters):
	company = filters.company
	cf = get_project_cashflow(company)
	liq = get_company_liquidity(company)
	currency = cf["currency"]
	as_of = today()
	receivables = get_receivables_summary(company, as_of)
	payables = get_payables_summary(company, as_of)
	names = _project_names(list(cf["projects"]))

	records = []
	for project, series in cf["projects"].items():
		a = analyse(series["rows"])
		records.append(
			{
				"project": project,
				"project_name": names.get(project, ""),
				"first_deficit_month": a["first_deficit_month"],
				"deficit_at_first": a["deficit_at_first"],
				"peak_need": a["peak_need"],
				"peak_month": a["peak_month"],
				"end_position": a["end_position"],
				"surplus": max(a["end_position"], 0.0),
				"receivables_due": receivables.get(project, {}).get("due", 0.0),
				"payables_due": payables.get(project, {}).get("due", 0.0),
				"currency": currency,
			}
		)
	records.sort(key=lambda r: (r["peak_need"], -r["end_position"]), reverse=True)

	running = 0.0
	for i, r in enumerate(records, start=1):
		running += r["peak_need"]
		r["rank"] = i
		r["pct_liquidity"] = (r["peak_need"] / liq["liquidity"] * 100) if liq["liquidity"] > 0 else 0
		r["cumulative_need"] = running
		r["exceeds_liquidity"] = _("Yes") if running > liq["liquidity"] else _("No")

	total_need = sum(r["peak_need"] for r in records)
	total_surplus = sum(r["surplus"] for r in records)
	gap = liq["liquidity"] - total_need  # > 0 headroom, < 0 shortfall

	message = "<br>".join(
		[
			_("<b>Funding Gap and Cash Allocation</b>, per project, by month."),
			_(
				"Funding Gap: First Deficit Month = the first month in which the project's cumulative cash flow is below "
				"zero (Deficit at That Point = how far below). Peak Funding Need = the largest shortfall, i.e. the lowest "
				"cumulative cash flow, and the month it happens. End Position = cumulative cash flow in the last forecast "
				"month (+ surplus / - need). Cumulative cash flow starts at the project's first payment and combines "
				"actual and forecast cash, as in the Project Cash Flow Forecast report."
			),
			_(
				"Company Cash Position = bank and cash balances today ({0}). Available Liquidity = Company Cash Position + "
				"credit facility ({1}) = {2}."
			).format(
				fmt_money(liq["cash"], currency=currency),
				fmt_money(liq["facility"], currency=currency),
				fmt_money(liq["liquidity"], currency=currency),
			),
			_(
				"Cash Allocation: projects are ranked by Peak Funding Need. Cumulative Funding Need = running total "
				"down the ranking; Exceeds Available Liquidity = Yes once that total is above Available Liquidity. "
				"Total Peak Funding Need {0}: {1} {2}. Peaks of different projects may fall in different months, so "
				"the total is cautious."
			).format(
				fmt_money(total_need, currency=currency),
				_("headroom") if gap >= 0 else _("shortfall"),
				fmt_money(abs(gap), currency=currency),
			),
		]
	)

	def tile(label, value, indicator=None):
		t = {"value": value, "label": label, "datatype": "Currency", "currency": currency}
		if indicator:
			t["indicator"] = indicator
		return t

	summary = [
		tile(_("Company Cash Position"), liq["cash"]),
		tile(_("Credit Facility"), liq["facility"]),
		tile(_("Available Liquidity"), liq["liquidity"]),
		tile(_("Total Peak Funding Need"), total_need, "Red" if total_need else "Green"),
		tile(_("Headroom") if gap >= 0 else _("Shortfall"), abs(gap), "Green" if gap >= 0 else "Red"),
		tile(_("Project Surpluses (end position)"), total_surplus),
	]
	return _life_columns(), records, message, _chart(records), summary


def _project_names(projects):
	real = [p for p in projects if p not in ("Unassigned", "Mixed")]
	if not real:
		return {}
	return {
		r.name: r.project_name
		for r in frappe.get_all("Project", filters={"name": ("in", real)}, fields=["name", "project_name"])
	}


def _life_columns():
	cur = {"fieldtype": "Currency", "options": "currency", "width": 130}
	return [
		{"fieldname": "rank", "label": _("Rank"), "fieldtype": "Int", "width": 55},
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Data", "width": 130},
		{"fieldname": "project_name", "label": _("Project Name"), "fieldtype": "Data", "width": 170},
		{"fieldname": "first_deficit_month", "label": _("First Deficit Month"), "fieldtype": "Data", "width": 120},
		{"fieldname": "deficit_at_first", "label": _("Deficit at That Point"), **cur},
		{"fieldname": "peak_need", "label": _("Peak Funding Need"), **cur},
		{"fieldname": "peak_month", "label": _("Month of Peak"), "fieldtype": "Data", "width": 100},
		{"fieldname": "end_position", "label": _("End Position (+ surplus / - need)"), **cur},
		{"fieldname": "surplus", "label": _("Surplus"), **cur},
		{"fieldname": "receivables_due", "label": _("Customer Due Receivables"), **cur},
		{"fieldname": "payables_due", "label": _("Supplier Payables Due"), **cur},
		{"fieldname": "pct_liquidity", "label": _("% of Available Liquidity"), "fieldtype": "Percent", "width": 100},
		{"fieldname": "cumulative_need", "label": _("Cumulative Funding Need"), **cur},
		{
			"fieldname": "exceeds_liquidity",
			"label": _("Exceeds Available Liquidity"),
			"fieldtype": "Data",
			"width": 110,
		},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


# --------------------------------------------------------------------------- 13 weeks (existing logic)


def _weekly(filters):
	pipeline = {"Yes": True, "No": False}.get(filters.include_pipeline)
	fc = get_cash_forecast(filters.company, start_date=filters.start_date or None, include_pipeline=pipeline)
	liq = get_company_liquidity(filters.company)
	currency = fc["currency"]

	project_names = _project_names(list(fc["projects"]))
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
		"Basis: 13 weeks. Company liquidity today: cash {0} + facility {1} = {2}. Needs are summed down the ranking, "
		"so the first 'Yes' is the project at which combined peak needs exceed liquidity (peaks of different "
		"projects may fall in different weeks, so this is conservative)."
	).format(
		fmt_money(liq["cash"], currency=currency),
		fmt_money(liq["facility"], currency=currency),
		fmt_money(liq["liquidity"], currency=currency),
	)
	return _weekly_columns(), data, message, _chart(data)


def _weekly_columns():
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
