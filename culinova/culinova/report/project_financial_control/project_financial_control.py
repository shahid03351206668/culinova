"""Project Financial Control.

One row per project, columns in four groups with the client's exact labels:
  Revenue and Receivables   Contract Value ... Expected Future Collections
  Costs and Payables        Actual Project Costs ... Open PO Commitments
  Forecast                  Expected Future Payments ... Expected Final Profit Margin
  Cash                      Cash Position
Views: Summary (default), Contract and Invoice Detail (audit list of the orders/invoices counted, with an Excluded
marker) and Cost Categories (budget, actual, committed and remaining estimate per project and category).

Formulas (all figures as at "As At"):
  Estimated Final Cost = Actual Project Costs + Open PO Commitments + Cost to Complete
  Expected Final Profit = Contract Value - Estimated Final Cost
  Expected Final Profit Margin = Expected Final Profit / Contract Value (empty when Contract Value is 0)
"""

import frappe
from frappe import _
from frappe.utils import flt

from culinova.utils.common import bank_cash_balance, company_currency, get_settings
from culinova.utils.project_financials import (
	UNCATEGORISED,
	get_actual_by_category,
	get_committed_by_category,
	get_contract_invoice_detail,
	get_cost_to_complete,
	get_project_summary,
)

VIEW_SUMMARY = "Summary"
VIEW_DETAIL = "Contract and Invoice Detail"
VIEW_CATEGORIES = "Cost Categories"


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not (filters.company and filters.to_date):
		frappe.throw(_("Company and As At are required"))

	currency = company_currency(filters.company)
	settings = get_settings()
	view = filters.view or VIEW_SUMMARY

	if view == VIEW_DETAIL:
		rows = get_contract_invoice_detail(filters.company, filters.to_date, filters.project)
		for r in rows:
			r["currency"] = currency
		return _detail_columns(), rows, _detail_message(settings)

	if view == VIEW_CATEGORIES:
		return _category_columns(), _category_rows(filters, currency), _category_message()

	rows = get_project_summary(filters.company, filters.to_date, project=filters.project, status=filters.status)
	for r in rows:
		r["currency"] = currency
		r["contract_flag"] = _("No contract value") if r["no_contract_value"] else ""

	summary = _report_summary(rows[0], filters, currency) if filters.project and rows else None
	return _columns(), rows, _message(filters, settings), _chart(rows), summary


# --------------------------------------------------------------------------- summary view


def _message(filters, settings):
	msg = _(
		"As at {0}. Groups, left to right: Revenue and Receivables | Costs and Payables | Forecast | Cash. "
		"Contract Value, Invoiced Revenue and Open PO Commitments are {1} (Culinova Settings > Revenue Basis); Actual "
		"Project Costs come from the GL (net of VAT). Cash, receivables, payables and payments are always gross. "
		"Estimated Final Cost = Actual Project Costs + Open PO Commitments + Cost to Complete. Margin is empty when "
		"there is no contract value. Red = margin below {2}%; orange = cost-to-complete lines stale."
	).format(filters.to_date, settings.revenue_basis, settings.minimum_margin_percent)
	if settings.revenue_basis == "Including Tax":
		msg += " " + _("WARNING: revenue is tax-inclusive but GL costs are net, so profit mixes the two bases.")
	return msg


def _columns():
	cur = {"fieldtype": "Currency", "options": "currency", "width": 135}
	return [
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Link", "options": "Project", "width": 130},
		{"fieldname": "project_name", "label": _("Project Name"), "fieldtype": "Data", "width": 170},
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 80},
		# Revenue and Receivables
		{"fieldname": "contract_value", "label": _("Contract Value"), **cur},
		{"fieldname": "invoiced_revenue", "label": _("Invoiced Revenue"), **cur},
		{"fieldname": "cash_collected", "label": _("Cash Collected"), **cur},
		{"fieldname": "receivables_outstanding", "label": _("Customer Invoiced Outstanding"), **cur},
		{"fieldname": "receivables_due", "label": _("Customer Due Receivables"), **cur},
		{"fieldname": "receivables_overdue", "label": _("Customer Overdue Receivables"), **cur},
		{"fieldname": "receivables_upcoming", "label": _("Customer Upcoming Receivables"), **cur},
		{"fieldname": "expected_collections", "label": _("Expected Future Collections"), **cur},
		# Costs and Payables
		{"fieldname": "actual_cost", "label": _("Actual Project Costs"), **cur},
		{"fieldname": "supplier_payments", "label": _("Supplier Payments"), **cur},
		{"fieldname": "payables_outstanding", "label": _("Supplier Invoiced Outstanding"), **cur},
		{"fieldname": "payables_due", "label": _("Supplier Payables Due"), **cur},
		{"fieldname": "payables_overdue", "label": _("Supplier Overdue Payables"), **cur},
		{"fieldname": "payables_upcoming", "label": _("Supplier Upcoming Payables"), **cur},
		{"fieldname": "open_commitments", "label": _("Open PO Commitments"), **cur},
		# Forecast
		{"fieldname": "expected_payments", "label": _("Expected Future Payments"), **cur},
		{"fieldname": "cost_to_complete", "label": _("Cost to Complete"), **cur},
		{"fieldname": "estimated_final_cost", "label": _("Estimated Final Cost"), **cur},
		{"fieldname": "expected_profit", "label": _("Expected Final Profit"), **cur},
		{"fieldname": "margin_pct", "label": _("Expected Final Profit Margin"), "fieldtype": "Percent", "width": 130},
		{"fieldname": "contract_flag", "label": _("Contract Flag"), "fieldtype": "Data", "width": 120},
		{"fieldname": "forecast_updated", "label": _("Forecast Last Updated"), "fieldtype": "Datetime", "width": 150},
		{"fieldname": "forecast_status", "label": _("Forecast Status"), "fieldtype": "Data", "width": 160},
		# Cash
		{"fieldname": "cash_position", "label": _("Cash Position"), **cur},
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
				{"name": _("Estimated Final Cost"), "values": [flt(r["estimated_final_cost"]) for r in top]},
				{"name": _("Expected Final Profit"), "values": [flt(r["expected_profit"]) for r in top]},
			],
		},
		"type": "bar",
		"fieldtype": "Currency",
	}


def _report_summary(r, filters, currency):
	"""KPI tiles when one project is selected."""

	def tile(label, value, datatype="Currency", indicator=None):
		t = {"value": value, "label": label, "datatype": datatype}
		if datatype == "Currency":
			t["currency"] = currency
		if indicator:
			t["indicator"] = indicator
		return t

	profit_indicator = "Red" if r["expected_profit"] < 0 else "Green"
	margin = r["margin_pct"]
	return [
		tile(_("Contract Value"), r["contract_value"]),
		tile(_("Invoiced Revenue"), r["invoiced_revenue"]),
		tile(_("Cash Collected"), r["cash_collected"]),
		tile(_("Customer Overdue Receivables"), r["receivables_overdue"], indicator="Red" if r["receivables_overdue"] else "Green"),
		tile(_("Actual Project Costs"), r["actual_cost"]),
		tile(_("Open PO Commitments"), r["open_commitments"]),
		tile(_("Cost to Complete"), r["cost_to_complete"]),
		tile(_("Estimated Final Cost"), r["estimated_final_cost"]),
		tile(_("Expected Final Profit"), r["expected_profit"], indicator=profit_indicator),
		tile(
			_("Expected Final Profit Margin"),
			margin if margin is not None else 0,
			datatype="Percent",
			indicator=("Red" if r["below_margin"] else "Green") if margin is not None else "Grey",
		),
		tile(_("Cash Position"), r["cash_position"]),
		tile(_("Company Cash Position"), bank_cash_balance(filters.company, filters.to_date)),
	]


# --------------------------------------------------------------------------- contract and invoice detail


def _detail_message(settings):
	return _(
		"Every Sales Order and Sales Invoice allocated to a project, item row by item row (item project, else "
		"header project), on the {0} basis. Counted = Amount unless Excluded. Cancelled and Draft documents are "
		"listed as Excluded. Credit notes carry negative amounts. Orders flagged 'Exclude from Project Contract "
		"Value' (replacement orders that were not cancelled) are excluded; Closed orders are {1}."
	).format(
		settings.revenue_basis,
		_("counted") if settings.closed_orders_count_in_contract else _("excluded"),
	)


def _detail_columns():
	cur = {"fieldtype": "Currency", "options": "currency", "width": 130}
	return [
		{"fieldname": "doctype", "label": _("Document Type"), "fieldtype": "Link", "options": "DocType", "width": 120},
		{"fieldname": "name", "label": _("Document"), "fieldtype": "Dynamic Link", "options": "doctype", "width": 170},
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Link", "options": "Project", "width": 130},
		{"fieldname": "date", "label": _("Date"), "fieldtype": "Date", "width": 95},
		{"fieldname": "party", "label": _("Customer"), "fieldtype": "Link", "options": "Customer", "width": 160},
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 110},
		{"fieldname": "amount", "label": _("Amount"), **cur},
		{"fieldname": "counted", "label": _("Counted"), **cur},
		{"fieldname": "excluded", "label": _("Excluded"), "fieldtype": "Data", "width": 240},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


# --------------------------------------------------------------------------- cost categories


def _category_message():
	return _(
		"Per project and Cost Category: Original Budget and Remaining Estimate come from the Cost to Complete lines; "
		"Actual is GL expense with the project, grouped by the account mapping of each Cost Category (unmapped "
		"accounts = Uncategorised); Committed is open PO value grouped by the PO item's expense account (blank = "
		"Uncategorised). Estimated Final = Actual + Committed + Remaining Estimate."
	)


def _category_columns():
	cur = {"fieldtype": "Currency", "options": "currency", "width": 135}
	return [
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Link", "options": "Project", "width": 130},
		{"fieldname": "category", "label": _("Cost Category"), "fieldtype": "Data", "width": 170},
		{"fieldname": "original_budget", "label": _("Original Budget"), **cur},
		{"fieldname": "actual", "label": _("Actual"), **cur},
		{"fieldname": "committed", "label": _("Committed"), **cur},
		{"fieldname": "remaining_estimate", "label": _("Remaining Estimate"), **cur},
		{"fieldname": "estimated_final", "label": _("Estimated Final"), **cur},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


def _category_rows(filters, currency):
	project_filters = {"company": filters.company}
	if filters.status:
		project_filters["status"] = filters.status
	if filters.project:
		project_filters["name"] = filters.project
	names = frappe.get_all("Project", filters=project_filters, pluck="name")
	if not names:
		return []

	actual = get_actual_by_category(filters.company, filters.to_date, filters.project)
	committed = get_committed_by_category(filters.company, filters.to_date, filters.project)

	table = {}

	def cell(project, category):
		return table.setdefault(
			(project, category),
			{
				"project": project,
				"category": category,
				"original_budget": 0.0,
				"actual": 0.0,
				"committed": 0.0,
				"remaining_estimate": 0.0,
			},
		)

	for project, cats in actual.items():
		if project in names:
			for cat, amt in cats.items():
				cell(project, cat)["actual"] += flt(amt)
	for project, cats in committed.items():
		if project in names:
			for cat, amt in cats.items():
				cell(project, cat)["committed"] += flt(amt)
	for r in get_cost_to_complete(names):
		c = cell(r.project, r.category or UNCATEGORISED)
		c["original_budget"] += flt(r.budget)
		c["remaining_estimate"] += flt(r.estimate)

	rows = sorted(table.values(), key=lambda d: (d["project"], d["category"]))
	for r in rows:
		r["estimated_final"] = r["actual"] + r["committed"] + r["remaining_estimate"]
		r["currency"] = currency
	return rows
