"""Project Cash Flow Forecast: actual and forecast cash in/out per month with the cumulative position.

Calculation: culinova.utils.project_cashflow.get_project_cashflow (rules at the top of that module).
Past months are actual only; the current month is actual to date plus forecast for dates from today; future months
are forecast only. Leave Project empty for the All Projects summary.
"""

import frappe
from frappe import _
from frappe.utils import fmt_money

from culinova.utils.common import get_settings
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

	s = get_settings()
	notes = [
		_("<b>Project Cash Flow Forecast</b>: {0}.").format(project or _("All Projects")),
		_(
			"Past months show actual payments only. The current month shows actual payments to date plus the forecast "
			"from today. Future months show the forecast only."
		),
		_(
			"Net Cash Flow = Actual Cash In - Actual Cash Out + Forecast Cash In - Forecast Cash Out. Cumulative Cash "
			"Flow = running total of Net Cash Flow from the first month of the project."
		),
		_(
			"Forecast Cash In = unpaid customer invoices at their due date (overdue invoices: {0} days from today) + "
			"planned collections entered in the project's Cash Schedule."
		).format(s.overdue_receipt_delay_days),
		_(
			"Forecast Cash Out = unpaid supplier invoices at their due date (overdue ones: this month) + purchase "
			"orders not yet invoiced (by the order's payment schedule, otherwise by the required-by date + {0} days) + "
			"planned payments entered in the Cash Schedule + Cost to Complete estimates spread over their expected "
			"dates. A planned payment that names a purchase order replaces that order's own amount, so nothing is "
			"counted twice."
		).format(s.default_supplier_payment_days),
		_("Amounts include tax. A forecast is never placed in a past month."),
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

	return _columns(), rows, "<br>".join(notes), _chart(rows)


def _columns():
	cur = {"fieldtype": "Currency", "options": "currency", "width": 135}
	return [
		{"fieldname": "month", "label": _("Month"), "fieldtype": "Data", "width": 90},
		{"fieldname": "period_type", "label": _("Type"), "fieldtype": "Data", "width": 120},
		{"fieldname": "actual_in", "label": _("Actual Cash In"), **cur},
		{"fieldname": "actual_out", "label": _("Actual Cash Out"), **cur},
		{"fieldname": "forecast_in", "label": _("Forecast Cash In"), **cur},
		{"fieldname": "forecast_out", "label": _("Forecast Cash Out"), **cur},
		{"fieldname": "net", "label": _("Net Cash Flow"), **cur},
		{"fieldname": "cumulative", "label": _("Cumulative Cash Flow"), **cur},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


def _chart(rows):
	if not rows:
		return None
	return {
		"data": {
			"labels": [r["month"] for r in rows],
			"datasets": [{"name": _("Cumulative Cash Flow"), "values": [r["cumulative"] for r in rows]}],
		},
		"type": "line",
		"fieldtype": "Currency",
	}
