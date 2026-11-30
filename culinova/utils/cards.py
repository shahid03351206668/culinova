"""Custom Number Card methods. Each returns {"value", "fieldtype", "route"} for the company in the user's defaults.

The card widget calls the method with {"filters": ...}; every method accepts and ignores arguments.
Registered in culinova/setup/dashboards.py as Number Cards of type "Custom".
"""

import frappe
from frappe.query_builder.functions import IfNull, Sum
from frappe.utils import flt, today

from culinova.utils.common import bank_cash_balance, default_company, descendant_accounts, get_settings


def _company():
	frappe.only_for(("Accounts Manager", "System Manager"))
	company = default_company()
	if not company:
		frappe.throw("No default Company set")
	return company


def _card(value, fieldtype="Currency", route=None):
	return {"value": flt(value), "fieldtype": fieldtype, "route": route or []}


def _report(name):
	return ["query-report", name]


def _projects(company):
	"""Summary rows of Open projects as at today (Project Financial Control figures)."""
	from culinova.utils.project_financials import get_project_summary

	return get_project_summary(company, today(), status="Open")


# --------------------------------------------------------------------------- company-level cards


@frappe.whitelist()
def total_cash(*args, **kwargs):
	return _card(bank_cash_balance(_company(), today()), route=_report("Cash Forecast 13 Week"))


@frappe.whitelist()
def company_cash(*args, **kwargs):
	return _card(bank_cash_balance(_company(), today()), route=_report("Funding Gap and Cash Allocation"))


@frappe.whitelist()
def receivables(*args, **kwargs):
	return _card(_outstanding(_company(), "Sales Invoice"), route=_report("Accounts Receivable"))


@frappe.whitelist()
def payables(*args, **kwargs):
	return _card(_outstanding(_company(), "Purchase Invoice"), route=_report("Accounts Payable"))


@frappe.whitelist()
def overdue_receivables(*args, **kwargs):
	return _card(_outstanding(_company(), "Sales Invoice", overdue=True), route=_report("Accounts Receivable"))


@frappe.whitelist()
def overdue_payables(*args, **kwargs):
	return _card(_outstanding(_company(), "Purchase Invoice", overdue=True), route=_report("Accounts Payable"))


@frappe.whitelist()
def minimum_forecast_balance(*args, **kwargs):
	from culinova.utils.cash import get_cash_forecast

	return _card(get_cash_forecast(_company())["min_closing"], route=_report("Cash Forecast 13 Week"))


@frappe.whitelist()
def untagged_gl_value(*args, **kwargs):
	return _card(_untagged_gl(_company()), route=_report("Project Tagging Coverage"))


# --------------------------------------------------------------------------- project cards (Project Financial Control)


@frappe.whitelist()
def projects_below_margin(*args, **kwargs):
	rows = _projects(_company())
	return _card(sum(1 for r in rows if r["below_margin"]), fieldtype="Int", route=_report("Project Financial Control"))


@frappe.whitelist()
def contract_value(*args, **kwargs):
	return _card(sum(r["contract_value"] for r in _projects(_company())), route=_report("Project Financial Control"))


@frappe.whitelist()
def invoiced_revenue(*args, **kwargs):
	return _card(sum(r["invoiced_revenue"] for r in _projects(_company())), route=_report("Project Financial Control"))


@frappe.whitelist()
def cash_collected(*args, **kwargs):
	return _card(sum(r["cash_collected"] for r in _projects(_company())), route=_report("Project Financial Control"))


@frappe.whitelist()
def estimated_final_profit(*args, **kwargs):
	return _card(sum(r["expected_profit"] for r in _projects(_company())), route=_report("Project Financial Control"))


@frappe.whitelist()
def open_po_commitments(*args, **kwargs):
	from culinova.utils.project_financials import get_po_commitments

	company = _company()
	return _card(
		sum(flt(r.open_commitment) for r in get_po_commitments(company, to_date=today())),
		route=_report("Commitments and Unpaid POs"),
	)


@frappe.whitelist()
def receivables_due(*args, **kwargs):
	return _card(_ar_ap("receivables", "due"), route=_report("Project Receivables"))


@frappe.whitelist()
def receivables_overdue(*args, **kwargs):
	return _card(_ar_ap("receivables", "overdue"), route=_report("Project Receivables"))


@frappe.whitelist()
def payables_due(*args, **kwargs):
	return _card(_ar_ap("payables", "due"), route=_report("Project Payables"))


@frappe.whitelist()
def payables_overdue(*args, **kwargs):
	return _card(_ar_ap("payables", "overdue"), route=_report("Project Payables"))


@frappe.whitelist()
def peak_funding_need(*args, **kwargs):
	"""Sum of every project's peak funding need over its monthly life (Funding Gap, Project Life basis)."""
	from culinova.utils.project_cashflow import analyse, get_project_cashflow

	cf = get_project_cashflow(_company())
	return _card(
		sum(analyse(s["rows"])["peak_need"] for s in cf["projects"].values()),
		route=_report("Funding Gap and Cash Allocation"),
	)


# --------------------------------------------------------------------------- queries


def _ar_ap(kind, key):
	from culinova.utils.project_receivables import get_payables_summary, get_receivables_summary

	company = _company()
	summary = (get_receivables_summary if kind == "receivables" else get_payables_summary)(company, today())
	return sum(flt(r[key]) for r in summary.values())


def _outstanding(company, doctype, overdue=False):
	inv = frappe.qb.DocType(doctype)
	q = (
		frappe.qb.from_(inv)
		.select(Sum(inv.outstanding_amount * inv.conversion_rate))
		.where(inv.docstatus == 1)
		.where(inv.company == company)
		.where(inv.outstanding_amount > 0)
	)
	if overdue:
		q = q.where(inv.due_date < today())
	result = q.run()
	return flt(result[0][0]) if result else 0.0


def _untagged_gl(company):
	"""P&L GL value (debit + credit) with no Project in the current fiscal year, honouring the same exclusions as
	the Project Tagging Coverage report (overhead accounts, excluded journal voucher types, opening, closing)."""
	from culinova.utils.plan import fiscal_year_dates

	_fy, start, end = fiscal_year_dates(company)
	s = get_settings()
	overhead = descendant_accounts(s.overhead_accounts_listed)

	gl = frappe.qb.DocType("GL Entry")
	acc = frappe.qb.DocType("Account")
	q = (
		frappe.qb.from_(gl)
		.join(acc)
		.on(acc.name == gl.account)
		.select(Sum(gl.debit + gl.credit))
		.where(acc.report_type == "Profit and Loss")
		.where(gl.is_cancelled == 0)
		.where(IfNull(gl.is_opening, "No") != "Yes")
		.where(gl.voucher_type != "Period Closing Voucher")
		.where(gl.company == company)
		.where(gl.posting_date >= start)
		.where(gl.posting_date <= end)
		.where(IfNull(gl.project, "") == "")
	)
	if overhead:
		q = q.where(gl.account.notin(overhead))
	if s.excluded_voucher_types:
		jx = frappe.qb.DocType("Journal Entry")
		q = (
			q.left_join(jx)
			.on((gl.voucher_type == "Journal Entry") & (jx.name == gl.voucher_no) & jx.voucher_type.isin(s.excluded_voucher_types))
			.where(jx.name.isnull())
		)
	result = q.run()
	return flt(result[0][0]) if result else 0.0
