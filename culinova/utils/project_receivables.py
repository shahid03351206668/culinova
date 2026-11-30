"""Receivables and payables by project: due / overdue / upcoming, ageing and invoice detail.

Allocation: an invoice's outstanding amount (company currency, gross, credit notes negative) is split over its
item rows by each row's share of the invoice net total, and each share goes to the row's project, else the
header project, else "Unassigned".

Definitions at the As At date (invariants):
	Outstanding = Due + Upcoming
	Due      = due_date <= As At
	Overdue  = due_date <  As At        (a subset of Due), aged 1-30 / 31-60 / 61-90 / 90+ days
	Upcoming = due_date >  As At
Invoices whose net total is 0 cannot be split and are not included (VERIFY on the site: rare).
"""

import frappe
from frappe.query_builder.functions import IfNull, Sum
from frappe.utils import flt
from pypika import Order
from pypika.functions import Max
from pypika.terms import Case

from culinova.utils.common import AddDays, DateDiff, Greatest, get_settings, item_project

UNASSIGNED = "Unassigned"
PARTY_FIELD = {"Sales Invoice": "customer", "Purchase Invoice": "supplier"}


def invoice_allocation(doctype, company):
	"""Shared query pieces: one row per invoice item, with the item's allocated outstanding amount.

	Returns a _dict with q (query, joined and filtered, nothing selected), inv, item, project, amount, due.
	"""
	inv = frappe.qb.DocType(doctype)
	it = frappe.qb.DocType(f"{doctype} Item")
	project = item_project(it, inv)
	share = Case().when(inv.base_net_total != 0, it.base_net_amount / inv.base_net_total).else_(0)
	amount = inv.outstanding_amount * inv.conversion_rate * share
	due = IfNull(inv.due_date, inv.posting_date)
	q = (
		frappe.qb.from_(inv)
		.join(it)
		.on((it.parent == inv.name) & (it.parenttype == doctype))
		.where(inv.docstatus == 1)
		.where(inv.company == company)
		.where(inv.outstanding_amount != 0)
	)
	return frappe._dict(q=q, inv=inv, item=it, project=project, amount=amount, due=due)


def _filtered(a, doctype, project=None, party=None, supplier_group=None):
	q = a.q
	if project and project != UNASSIGNED:
		q = q.where(a.project == project)
	elif project == UNASSIGNED:
		q = q.where(a.project == "")
	if party:
		q = q.where(getattr(a.inv, PARTY_FIELD[doctype]) == party)
	if supplier_group and doctype == "Purchase Invoice":
		sup = frappe.qb.DocType("Supplier")
		q = q.left_join(sup).on(sup.name == a.inv.supplier).where(sup.supplier_group == supplier_group)
	return q


def get_summary(doctype, company, as_of, project=None, party=None, supplier_group=None):
	"""Per project: total, due, overdue, upcoming, ageing buckets b1..b4 and max days overdue."""
	a = invoice_allocation(doctype, company)
	q = _filtered(a, doctype, project, party, supplier_group)
	days = DateDiff(str(as_of), a.due)  # > 0 overdue, 0 due today, < 0 upcoming
	amount = a.amount

	def total_where(condition):
		return Sum(Case().when(condition, amount).else_(0))

	rows = (
		q.select(
			a.project.as_("project"),
			Sum(amount).as_("total"),
			total_where(days >= 0).as_("due"),
			total_where(days > 0).as_("overdue"),
			total_where(days < 0).as_("upcoming"),
			total_where((days >= 1) & (days <= 30)).as_("b1"),
			total_where((days >= 31) & (days <= 60)).as_("b2"),
			total_where((days >= 61) & (days <= 90)).as_("b3"),
			total_where(days >= 91).as_("b4"),
			Max(Case().when(days > 0, days).else_(0)).as_("max_days"),
		)
		.groupby(a.project)
		.run(as_dict=True)
	)
	out = []
	for r in rows:
		out.append(
			{
				"project": r.project or UNASSIGNED,
				"total": flt(r.total),
				"due": flt(r.due),
				"overdue": flt(r.overdue),
				"upcoming": flt(r.upcoming),
				"b1": flt(r.b1),
				"b2": flt(r.b2),
				"b3": flt(r.b3),
				"b4": flt(r.b4),
				"max_days": int(r.max_days or 0),
			}
		)
	return out


def get_detail(doctype, company, as_of, project=None, party=None, supplier_group=None, limit=3000):
	"""Per invoice and project: allocated outstanding, days overdue and expected collection/payment date.

	Receivables: expected = due date, or As At + overdue_receipt_delay_days when overdue.
	Payables:    expected = due date, or As At when overdue.
	"""
	s = get_settings()
	a = invoice_allocation(doctype, company)
	q = _filtered(a, doctype, project, party, supplier_group)
	days = DateDiff(str(as_of), a.due)
	party_field = getattr(a.inv, PARTY_FIELD[doctype])

	if doctype == "Sales Invoice":
		overdue_expected = AddDays(str(as_of), int(s.overdue_receipt_delay_days))
	else:
		overdue_expected = str(as_of)
	expected = Case().when(days > 0, overdue_expected).else_(a.due)

	rows = (
		q.select(
			a.inv.name.as_("invoice"),
			party_field.as_("party"),
			a.project.as_("project"),
			a.due.as_("due_date"),
			Sum(a.amount).as_("outstanding"),
			Greatest(days, 0).as_("days_overdue"),
			expected.as_("expected_date"),
		)
		.groupby(a.inv.name, party_field, a.project, a.due)
		.orderby(days, order=Order.desc)
		.limit(limit)
		.run(as_dict=True)
	)
	for r in rows:
		r["project"] = r.project or UNASSIGNED
		r["outstanding"] = flt(r.outstanding)
		r["days_overdue"] = int(r.days_overdue or 0)
	return rows


def get_receivables_summary(company, as_of):
	"""{project: summary row} for Sales Invoices. Reused by the main report, cards and cash flow."""
	return {r["project"]: r for r in get_summary("Sales Invoice", company, as_of)}


def get_payables_summary(company, as_of):
	"""{project: summary row} for Purchase Invoices."""
	return {r["project"]: r for r in get_summary("Purchase Invoice", company, as_of)}
