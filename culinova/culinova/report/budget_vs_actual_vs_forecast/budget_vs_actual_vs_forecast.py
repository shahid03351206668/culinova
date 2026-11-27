"""Budget vs Actual vs Forecast.

Budget   = lines of the Approved Budget Financial Plan for the fiscal year.
Actual   = GL (Income: credit - debit, Expense: debit - credit), whole fiscal year to date.
Forecast = lines of the latest Approved Forecast Financial Plan, OPEN months only (current month onward).
Rolling forecast = actual for closed months + forecast for open months.
Variance = Rolling forecast - Budget (for Expense a positive variance is an overspend; for Income, favourable).
Full-year outlook = actual YTD (closed months) + remaining forecast (open months) = rolling forecast total;
in the Month view it is shown cumulatively.
Account type "Both" shows the P&L result: Income positive, Expense negative.
"""

import frappe
from frappe import _
from frappe.utils import flt, today

from culinova.utils.common import company_currency
from culinova.utils.plan import (
	fiscal_year_dates,
	get_actuals,
	get_pipeline_by_month,
	get_plan_amounts,
	get_plan_name,
	get_unbilled_orders_by_month,
	months_between,
)

TYPES = {"Income": ["Income"], "Expense": ["Expense"], "Both": ["Income", "Expense"]}
UNASSIGNED = "Unassigned"


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.company:
		frappe.throw(_("Company is required"))

	company = filters.company
	currency = company_currency(company)
	fiscal_year, start, end = fiscal_year_dates(company, filters.fiscal_year)
	root_types = TYPES.get(filters.account_type or "Expense", TYPES["Expense"])
	both = len(root_types) == 2
	view = filters.view_by if filters.view_by in ("Month", "Account", "Project") else "Month"

	budget_plan = get_plan_name(company, fiscal_year, "Budget")
	forecast_plan = get_plan_name(company, fiscal_year, "Forecast")
	budget_rows = get_plan_amounts(budget_plan, root_types, filters.project, filters.cost_center)
	forecast_rows = get_plan_amounts(forecast_plan, root_types, filters.project, filters.cost_center)
	actual_rows = get_actuals(company, start, end, root_types, filters.project, filters.cost_center)
	unbilled = get_unbilled_orders_by_month(company, start, end, filters.project)
	pipeline = [] if filters.project else get_pipeline_by_month(company, start, end)

	months = months_between(start, end)
	current_month = today()[:7]

	def closed(m):
		return m < current_month

	def sign(r):
		return -1 if both and r.root_type == "Expense" else 1

	def key(r):
		if view == "Month":
			return r["month"]
		if view == "Account":
			return r["account"]
		return r["project"] or UNASSIGNED

	agg = {}
	if view == "Month":
		for m in months:
			agg[m] = _blank(m)

	def slot(k, r=None):
		d = agg.get(k)
		if d is None:
			d = agg[k] = _blank(k)
		return d

	for r in budget_rows:
		slot(key(r))["budget"] += flt(r.amount) * sign(r)
	for r in actual_rows:
		d = slot(key(r))
		v = flt(r.amount) * sign(r)
		d["actual"] += v
		if closed(r.month):
			d["closed_actual"] += v
	for r in forecast_rows:
		if not closed(r.month):
			slot(key(r))["forecast"] += flt(r.amount) * sign(r)

	# Revenue forecast group (not part of budget/actual/variance).
	for r in unbilled:
		if view == "Month":
			slot(r.month)["revenue_unbilled"] += flt(r.amount)
		elif view == "Project":
			slot(r.project or UNASSIGNED)["revenue_unbilled"] += flt(r.amount)
	if view == "Month":
		for r in pipeline:
			slot(r.month)["revenue_pipeline"] += flt(r.amount)

	rows = list(agg.values())
	if view == "Month":
		rows.sort(key=lambda d: d["label"])
	else:
		rows.sort(key=lambda d: abs(d["budget"]), reverse=True)

	running = 0.0
	for d in rows:
		d["rolling"] = d["closed_actual"] + d["forecast"]
		d["variance"] = d["rolling"] - d["budget"]
		d["variance_pct"] = (d["variance"] / abs(d["budget"]) * 100) if d["budget"] else 0
		running += d["rolling"]
		d["outlook"] = running if view == "Month" else d["rolling"]
		d["currency"] = currency

	if view != "Month":  # revenue rows for the parts that don't have a month/project to sit on
		total_unbilled = sum(flt(r.amount) for r in unbilled)
		total_pipeline = sum(flt(r.amount) for r in pipeline)
		if view == "Account":
			rows.append(_revenue_row(_("Revenue Forecast (Unbilled Sales Orders + Pipeline)"), total_unbilled, total_pipeline, currency))
		else:
			rows.append(_revenue_row(_("Revenue Forecast: Pipeline (no project)"), 0.0, total_pipeline, currency))

	notes = [
		_("Fiscal year {0}. Open months (forecast used): current month onward.").format(fiscal_year),
		_("Budget plan: {0}.").format(budget_plan or _("none Approved")),
		_("Forecast plan: {0}.").format(forecast_plan or _("none Approved")),
		_("Variance = Rolling Forecast - Budget."),
	]
	return _columns(view), rows, " ".join(notes), _chart(rows, view)


def _blank(label):
	return {
		"label": label,
		"budget": 0.0,
		"actual": 0.0,
		"closed_actual": 0.0,
		"forecast": 0.0,
		"revenue_unbilled": 0.0,
		"revenue_pipeline": 0.0,
	}


def _revenue_row(label, unbilled, pipeline, currency):
	row = _blank(label)
	row.update(
		{
			"revenue_unbilled": unbilled,
			"revenue_pipeline": pipeline,
			"rolling": 0.0,
			"variance": 0.0,
			"variance_pct": 0.0,
			"outlook": 0.0,
			"currency": currency,
		}
	)
	return row


def _columns(view):
	cur = {"fieldtype": "Currency", "options": "currency", "width": 130}
	label = {"Month": _("Month"), "Account": _("Account"), "Project": _("Project")}[view]
	return [
		{"fieldname": "label", "label": label, "fieldtype": "Data", "width": 260},
		{"fieldname": "budget", "label": _("Budget"), **cur},
		{"fieldname": "actual", "label": _("Actual"), **cur},
		{"fieldname": "forecast", "label": _("Forecast (Open Months)"), **cur},
		{"fieldname": "rolling", "label": _("Rolling Forecast"), **cur},
		{"fieldname": "variance", "label": _("Variance"), **cur},
		{"fieldname": "variance_pct", "label": _("Variance %"), "fieldtype": "Percent", "width": 100},
		{"fieldname": "outlook", "label": _("Full-Year Outlook"), **cur},
		{"fieldname": "revenue_unbilled", "label": _("Revenue: Unbilled Sales Orders"), **cur},
		{"fieldname": "revenue_pipeline", "label": _("Revenue: Pipeline (Weighted)"), **cur},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


def _chart(rows, view):
	chart_rows = [r for r in rows if "rolling" in r and not r["label"].startswith(_("Revenue Forecast"))]
	if view != "Month":
		chart_rows = sorted(chart_rows, key=lambda d: abs(d["budget"]), reverse=True)[:10]
	if not chart_rows:
		return None
	return {
		"data": {
			"labels": [r["label"] for r in chart_rows],
			"datasets": [
				{"name": _("Budget"), "values": [r["budget"] for r in chart_rows]},
				{"name": _("Actual"), "values": [r["actual"] for r in chart_rows]},
				{"name": _("Rolling Forecast"), "values": [r["rolling"] for r in chart_rows]},
			],
		},
		"type": "bar" if view != "Month" else "line",
		"fieldtype": "Currency",
	}
