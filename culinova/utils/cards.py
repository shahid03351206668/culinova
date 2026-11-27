"""Custom Number Card methods. Each returns {"value", "fieldtype", "route"} for the company in the user's defaults.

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


@frappe.whitelist()
def total_cash(*args, **kwargs):
	company = _company()
	return _card(bank_cash_balance(company, today()), route=["query-report", "Cash Forecast 13 Week"])


@frappe.whitelist()
def receivables(*args, **kwargs):
	return _card(_outstanding(_company(), "Sales Invoice"), route=["query-report", "Accounts Receivable"])


@frappe.whitelist()
def payables(*args, **kwargs):
	return _card(_outstanding(_company(), "Purchase Invoice"), route=["query-report", "Accounts Payable"])


@frappe.whitelist()
def overdue_receivables(*args, **kwargs):
	return _card(_outstanding(_company(), "Sales Invoice", overdue=True), route=["query-report", "Accounts Receivable"])


@frappe.whitelist()
def overdue_payables(*args, **kwargs):
	return _card(_outstanding(_company(), "Purchase Invoice", overdue=True), route=["query-report", "Accounts Payable"])


@frappe.whitelist()
def minimum_forecast_balance(*args, **kwargs):
	from culinova.utils.cash import get_cash_forecast

	fc = get_cash_forecast(_company())
	return _card(fc["min_closing"], route=["query-report", "Cash Forecast 13 Week"])


@frappe.whitelist()
def projects_below_margin(*args, **kwargs):
	from culinova.utils.project_financials import get_project_summary

	company = _company()
	rows = get_project_summary(company, f"{today()[:4]}-01-01", today(), status="Open")
	return _card(sum(1 for r in rows if r["below_margin"]), fieldtype="Int", route=["query-report", "Project Financial Control"])


@frappe.whitelist()
def untagged_gl_value(*args, **kwargs):
	return _card(_untagged_gl(_company()), route=["query-report", "Project Tagging Coverage"])


# --------------------------------------------------------------------------- queries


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
