"""Queries for Financial Plan lines, GL actuals and revenue pipeline, grouped by month (YYYY-MM)."""

import frappe
from frappe.query_builder.functions import IfNull, Sum
from frappe.utils import add_months, getdate, today
from pypika.terms import Case

from culinova.utils.common import DateFormat, project_resolver


def fiscal_year_dates(company, fiscal_year=None):
	"""(fiscal_year, start_date, end_date). Defaults to the fiscal year containing today."""
	if not fiscal_year:
		from erpnext.accounts.utils import get_fiscal_year

		fiscal_year = get_fiscal_year(today(), company=company)[0]
	start, end = frappe.get_cached_value("Fiscal Year", fiscal_year, ["year_start_date", "year_end_date"])
	return fiscal_year, getdate(start), getdate(end)


def months_between(start, end):
	"""['YYYY-MM', ...] from the month of start to the month of end."""
	months, cur = [], getdate(start).replace(day=1)
	end = getdate(end)
	while cur <= end:
		months.append(cur.strftime("%Y-%m"))
		cur = getdate(add_months(cur, 1))
	return months


def get_plan_name(company, fiscal_year, version):
	"""The Approved plan to use: the Approved Budget (unique by validation) or the latest Approved Forecast."""
	names = frappe.get_all(
		"Financial Plan",
		filters={"company": company, "fiscal_year": fiscal_year, "version": version, "status": "Approved"},
		order_by="modified desc",
		limit_page_length=1,
		pluck="name",
	)
	return names[0] if names else None


def get_plan_amounts(plan, root_types, project=None, cost_center=None):
	"""Rows {month, account, project, cost_center, root_type, amount} summed from one plan's lines."""
	if not plan:
		return []
	ln = frappe.qb.DocType("Culinova Financial Plan Line")
	acc = frappe.qb.DocType("Account")
	month = DateFormat(ln.month, "%Y-%m")
	project_t = IfNull(ln.project, "")
	cc_t = IfNull(ln.cost_center, "")
	q = (
		frappe.qb.from_(ln)
		.join(acc)
		.on(acc.name == ln.account)
		.select(
			month.as_("month"),
			ln.account.as_("account"),
			project_t.as_("project"),
			cc_t.as_("cost_center"),
			acc.root_type.as_("root_type"),
			Sum(ln.amount).as_("amount"),
		)
		.where(ln.parent == plan)
		.where(ln.parenttype == "Financial Plan")
		.where(acc.root_type.isin(list(root_types)))
		.groupby(month, ln.account, project_t, cc_t, acc.root_type)
	)
	if project:
		q = q.where(ln.project == project)
	if cost_center:
		q = q.where(ln.cost_center == cost_center)
	return q.run(as_dict=True)


def get_actuals(company, start, end, root_types, project=None, cost_center=None):
	"""GL P&L actuals by month/account/project/cost center. Income = credit - debit, Expense = debit - credit."""
	gl = frappe.qb.DocType("GL Entry")
	acc = frappe.qb.DocType("Account")
	month = DateFormat(gl.posting_date, "%Y-%m")
	project_t = IfNull(gl.project, "")
	cc_t = IfNull(gl.cost_center, "")
	value = Case().when(acc.root_type == "Income", gl.credit - gl.debit).else_(gl.debit - gl.credit)
	q = (
		frappe.qb.from_(gl)
		.join(acc)
		.on(acc.name == gl.account)
		.select(
			month.as_("month"),
			gl.account.as_("account"),
			project_t.as_("project"),
			cc_t.as_("cost_center"),
			acc.root_type.as_("root_type"),
			Sum(value).as_("amount"),
		)
		.where(gl.company == company)
		.where(gl.is_cancelled == 0)
		.where(gl.posting_date >= start)
		.where(gl.posting_date <= end)
		.where(IfNull(gl.is_opening, "No") != "Yes")
		.where(gl.voucher_type != "Period Closing Voucher")
		.where(acc.root_type.isin(list(root_types)))
		.groupby(month, gl.account, project_t, cc_t, acc.root_type)
	)
	if project:
		q = q.where(gl.project == project)
	if cost_center:
		q = q.where(gl.cost_center == cost_center)
	return q.run(as_dict=True)


def get_unbilled_orders_by_month(company, start, end, project=None):
	"""Unbilled Sales Order value (base_grand_total x (100 - per_billed)%) by delivery (or order) month and project.

	VERIFY: base_grand_total includes taxes; a net-of-tax basis would need base_net_total.
	"""
	so = frappe.qb.DocType("Sales Order")
	items, term = project_resolver(so, "Sales Order Item", "Sales Order", "so_items")
	when = IfNull(so.delivery_date, so.transaction_date)
	month = DateFormat(when, "%Y-%m")
	q = (
		frappe.qb.from_(so)
		.left_join(items)
		.on(items.parent == so.name)
		.select(month.as_("month"), term.as_("project"), Sum(so.base_grand_total * (100 - so.per_billed) / 100).as_("amount"))
		.where(so.docstatus == 1)
		.where(so.company == company)
		.where(so.per_billed < 100)
		.where(so.status.notin(["Closed", "Cancelled"]))
		.where(when >= start)
		.where(when <= end)
		.groupby(month, term)
	)
	if project:
		q = q.where(term == project)
	return q.run(as_dict=True)


def get_pipeline_by_month(company, start, end):
	"""Opportunity amount x probability by expected close month (open pipeline only, no project)."""
	op = frappe.qb.DocType("Opportunity")
	month = DateFormat(op.expected_closing, "%Y-%m")
	return (
		frappe.qb.from_(op)
		.select(month.as_("month"), Sum(op.base_opportunity_amount * op.probability / 100).as_("amount"))
		.where(op.company == company)
		.where(op.status.isin(["Open", "Quotation", "Replied"]))
		.where(op.expected_closing >= start)
		.where(op.expected_closing <= end)
		.groupby(month)
		.run(as_dict=True)
	)
