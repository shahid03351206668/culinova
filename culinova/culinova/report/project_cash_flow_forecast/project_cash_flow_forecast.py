"""Project Cash Flow Forecast: actual and forecast cash in/out per month with the cumulative position.

Calculation: culinova.utils.project_cashflow.get_project_cashflow (rules at the top of that module).
Past months are actual only; the current month is actual to date plus forecast for dates from today; future months
are forecast only. Leave Project empty for the All Projects summary.
"""

import frappe
from frappe import _
from frappe.utils import fmt_money

from culinova.utils.project_cashflow import analyse, get_project_cashflow


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.company:
		frappe.throw(_("Company is required"))

	project = filters.project or None
	cf = get_project_cashflow(filters.company, project=project)
	currency = cf["currency"]
	cur_month = cf["current_month"]

	if project:
		series = (cf["projects"].get(project) or {}).get("rows", [])
	else:
		series = cf["all"]["rows"]

	analysis = analyse(series)  # on the full series, so the cumulative includes history before the From date
	from_month = (str(filters.from_date) or "")[:7] if filters.from_date else None
	to_month = (str(filters.to_date) or "")[:7] if filters.to_date else None

	rows = []
	for r in series:
		if from_month and r["month"] < from_month:
			continue
		if to_month and r["month"] > to_month:
			continue
		row = dict(r)
		row["period_type"] = (
			_("Actual") if r["month"] < cur_month else _("Actual + Forecast") if r["month"] == cur_month else _("Forecast")
		)
		row["currency"] = currency
		rows.append(row)

	notes = [
		_("{0}. Past months actual only; current month = actual to date + forecast from today; future months forecast only.").format(
			project or _("All Projects")
		),
		_("Forecast in: outstanding customer invoices by due date + Planned inflow lines. Forecast out: outstanding supplier invoices, open PO commitments, Planned outflow lines and cost-to-complete estimates (see TESTING.md)."),
	]
	if analysis["first_deficit_month"]:
		notes.append(
			_("First deficit: {0} ({1}). Peak funding need {2} in {3}.").format(
				analysis["first_deficit_month"],
				fmt_money(analysis["deficit_at_first"], currency=currency),
				fmt_money(analysis["peak_need"], currency=currency),
				analysis["peak_month"],
			)
		)
	elif series:
		notes.append(_("No cash deficit in the period."))

	return _columns(), rows, " ".join(notes), _chart(rows)


def _columns():
	cur = {"fieldtype": "Currency", "options": "currency", "width": 135}
	return [
		{"fieldname": "month", "label": _("Month"), "fieldtype": "Data", "width": 90},
		{"fieldname": "period_type", "label": _("Type"), "fieldtype": "Data", "width": 120},
		{"fieldname": "actual_in", "label": _("Actual In"), **cur},
		{"fieldname": "actual_out", "label": _("Actual Out"), **cur},
		{"fieldname": "forecast_in", "label": _("Forecast In"), **cur},
		{"fieldname": "forecast_out", "label": _("Forecast Out"), **cur},
		{"fieldname": "net", "label": _("Net"), **cur},
		{"fieldname": "cumulative", "label": _("Cumulative"), **cur},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


def _chart(rows):
	if not rows:
		return None
	return {
		"data": {
			"labels": [r["month"] for r in rows],
			"datasets": [{"name": _("Cumulative"), "values": [r["cumulative"] for r in rows]}],
		},
		"type": "line",
		"fieldtype": "Currency",
	}
