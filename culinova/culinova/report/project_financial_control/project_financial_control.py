"""Project Financial Control.

One row per project. Cumulative measures (contract, billed, collected, actual cost, commitments) run
up to the "As At" date. Cash in/out/net use Cash From .. As At. Receivables/payables are current balances.
EAC (estimate at completion) = sum of the project's forecast final cost lines; if it has none, actual + open
commitments. Expected final profit = contract value - EAC.
"""

import frappe
from frappe import _
from frappe.utils import flt

from culinova.utils.common import company_currency
from culinova.utils.project_financials import get_forecast_lines, get_line_metrics, get_project_summary


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.company:
		frappe.throw(_("Company is required"))
	if not (filters.from_date and filters.to_date):
		frappe.throw(_("Dates are required"))
	if filters.from_date > filters.to_date:
		frappe.throw(_("Cash From cannot be after As At"))

	currency = company_currency(filters.company)
	rows = get_project_summary(
		filters.company, filters.from_date, filters.to_date, project=filters.project, status=filters.status
	)
	message = _(
		"Contract, billed, collected, cost and commitments are cumulative to {0}. Cash columns cover {1} to {0}. "
		"Red = margin below the minimum in Culinova Settings; orange = forecast lines stale."
	).format(filters.to_date, filters.from_date)

	if filters.show_cost_lines:
		return _line_columns(), _line_rows(filters, rows, currency), message

	for r in rows:
		r["currency"] = currency
	return _columns(), rows, message, _chart(rows)


def _columns():
	cur = {"fieldtype": "Currency", "options": "currency", "width": 130}
	return [
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Link", "options": "Project", "width": 130},
		{"fieldname": "project_name", "label": _("Project Name"), "fieldtype": "Data", "width": 170},
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 80},
		{"fieldname": "contract_value", "label": _("Contract Value"), **cur},
		{"fieldname": "billed", "label": _("Billed"), **cur},
		{"fieldname": "collected", "label": _("Collected"), **cur},
		{"fieldname": "actual_cost", "label": _("Actual Cost"), **cur},
		{"fieldname": "commitments", "label": _("Open Commitments"), **cur},
		{"fieldname": "eac", "label": _("Estimate at Completion"), **cur},
		{"fieldname": "expected_profit", "label": _("Expected Final Profit"), **cur},
		{"fieldname": "margin_pct", "label": _("Expected Margin %"), "fieldtype": "Percent", "width": 110},
		{"fieldname": "cash_in", "label": _("Cash In"), **cur},
		{"fieldname": "cash_out", "label": _("Cash Out"), **cur},
		{"fieldname": "net_cash", "label": _("Net Cash"), **cur},
		{"fieldname": "receivables", "label": _("Receivables Outstanding"), **cur},
		{"fieldname": "payables", "label": _("Payables Outstanding"), **cur},
		{"fieldname": "forecast_updated", "label": _("Forecast Last Updated"), "fieldtype": "Datetime", "width": 150},
		{"fieldname": "forecast_status", "label": _("Forecast Status"), "fieldtype": "Data", "width": 150},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


def _chart(rows):
	top = sorted(rows, key=lambda r: abs(r["contract_value"]), reverse=True)[:15]
	if not top:
		return None
	return {
		"data": {
			"labels": [r["project"] for r in top],
			"datasets": [
				{"name": _("Contract Value"), "values": [flt(r["contract_value"]) for r in top]},
				{"name": _("Estimate at Completion"), "values": [flt(r["eac"]) for r in top]},
				{"name": _("Expected Final Profit"), "values": [flt(r["expected_profit"]) for r in top]},
			],
		},
		"type": "bar",
		"fieldtype": "Currency",
	}


# --------------------------------------------------------------------------- cost line view


def _line_columns():
	cur = {"fieldtype": "Currency", "options": "currency", "width": 130}
	return [
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Link", "options": "Project", "width": 130},
		{"fieldname": "cost_category", "label": _("Cost Category"), "fieldtype": "Data", "width": 170},
		{"fieldname": "account", "label": _("Account"), "fieldtype": "Link", "options": "Account", "width": 200},
		{"fieldname": "original_budget", "label": _("Original Budget"), **cur},
		{"fieldname": "forecast_final_cost", "label": _("Forecast Final Cost"), **cur},
		{"fieldname": "actual", "label": _("Actual"), **cur},
		{"fieldname": "committed", "label": _("Committed"), **cur},
		{"fieldname": "remaining", "label": _("Forecast - Actual - Committed"), **cur},
		{"fieldname": "last_updated", "label": _("Last Updated"), "fieldtype": "Datetime", "width": 150},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


def _line_rows(filters, summary_rows, currency):
	"""Per-line actual and committed. Runs 2 queries per project that has lines: use the Project filter on big sites."""
	names = [r["project"] for r in summary_rows]
	by_project = {}
	for ln in get_forecast_lines(names):
		by_project.setdefault(ln.parent, []).append(ln)

	out = []
	for project, lines in by_project.items():
		metrics = get_line_metrics(filters.company, project, [ln.account for ln in lines], filters.to_date)
		for ln, (actual, committed) in zip(lines, metrics):
			out.append(
				{
					"project": project,
					"cost_category": ln.cost_category,
					"account": ln.account,
					"original_budget": flt(ln.original_budget),
					"forecast_final_cost": flt(ln.forecast_final_cost),
					"actual": actual,
					"committed": committed,
					"remaining": flt(ln.forecast_final_cost) - actual - committed,
					"last_updated": ln.last_updated,
					"currency": currency,
				}
			)
	return out
