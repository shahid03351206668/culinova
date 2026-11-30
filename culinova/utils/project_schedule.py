"""Project cash schedule lines (child table on Project): queries and "Fetch from Orders".

Counting rules (documented in TESTING.md and the report messages):
  * Only lines with status Planned count as forecast.
  * Once an invoice is linked and the line is set to Invoiced, the invoice's outstanding takes over: the line is
    not counted again. Settled and Cancelled lines are ignored.
  * A Planned outflow line that references a Purchase Order replaces that PO's default-timed commitment, up to
    the line amount (netting is done in utils/project_cashflow.py).
Amounts on the lines are cash amounts, gross, in company currency.
"""

import frappe
from frappe import _
from frappe.query_builder.functions import Sum
from frappe.utils import cint, flt, getdate

from culinova.utils.common import get_settings, project_resolver

SCHEDULE_DOCTYPE = "Culinova Project Cash Schedule Line"
TABLE = "culinova_cash_schedule"
EDIT_ROLES = {"Projects Manager", "Accounts Manager", "System Manager"}


def get_planned_totals(company):
	"""{project: {"Inflow": amount, "Outflow": amount}} of Planned schedule lines of the company's projects."""
	ln = frappe.qb.DocType(SCHEDULE_DOCTYPE)
	p = frappe.qb.DocType("Project")
	rows = (
		frappe.qb.from_(ln)
		.join(p)
		.on(p.name == ln.parent)
		.select(ln.parent.as_("project"), ln.direction.as_("direction"), Sum(ln.amount).as_("amt"))
		.where(ln.parenttype == "Project")
		.where(ln.status == "Planned")
		.where(p.company == company)
		.groupby(ln.parent, ln.direction)
		.run(as_dict=True)
	)
	out = {}
	for r in rows:
		out.setdefault(r.project, {"Inflow": 0.0, "Outflow": 0.0})[r.direction] = flt(r.amt)
	return out


def get_planned_lines_by_month(company, project=None):
	"""Planned lines grouped by project, direction, month (YYYY-MM) and purchase_order (for outflow netting)."""
	from culinova.utils.common import DateFormat

	ln = frappe.qb.DocType(SCHEDULE_DOCTYPE)
	p = frappe.qb.DocType("Project")
	month = DateFormat(ln.expected_date, "%Y-%m")
	q = (
		frappe.qb.from_(ln)
		.join(p)
		.on(p.name == ln.parent)
		.select(
			ln.parent.as_("project"),
			ln.direction.as_("direction"),
			month.as_("month"),
			ln.expected_date.as_("expected_date"),
			ln.purchase_order.as_("purchase_order"),
			Sum(ln.amount).as_("amt"),
		)
		.where(ln.parenttype == "Project")
		.where(ln.status == "Planned")
		.where(p.company == company)
		.groupby(ln.parent, ln.direction, month, ln.expected_date, ln.purchase_order)
	)
	if project:
		q = q.where(ln.parent == project)
	return q.run(as_dict=True)


@frappe.whitelist()
def fetch_from_orders(project):
	"""Create Planned schedule lines on a Project from unbilled Sales Order and unpaid Purchase Order payment
	schedule rows. Idempotent: rows already present (same direction, order and expected date) are skipped."""
	frappe.has_permission("Project", "write", project, throw=True)
	if not (set(frappe.get_roles()) & EDIT_ROLES):
		frappe.throw(_("Only Projects Manager, Accounts Manager or System Manager can edit the cash schedule"), frappe.PermissionError)

	doc = frappe.get_doc("Project", project)
	if not doc.company:
		frappe.throw(_("The project has no company"))

	existing = {
		(ln.direction, ln.sales_order or "", ln.purchase_order or "", str(getdate(ln.expected_date)))
		for ln in (doc.get(TABLE) or [])
		if ln.expected_date
	}
	added = 0

	for r in _sales_order_rows(doc.company, project):
		key = ("Inflow", r.order, "", str(getdate(r.due_date)))
		if key in existing:
			continue
		doc.append(
			TABLE,
			{
				"direction": "Inflow",
				"category": "Milestone",
				"description": r.description or r.payment_term or _("Sales Order {0} payment schedule").format(r.order),
				"party_type": "Customer",
				"party": r.party,
				"sales_order": r.order,
				"expected_date": r.due_date,
				"amount": flt(r.amount, 2),
				"status": "Planned",
			},
		)
		existing.add(key)
		added += 1

	subcontractor_group = get_settings().subcontractor_supplier_group
	for r in _purchase_order_rows(doc.company, project):
		key = ("Outflow", "", r.order, str(getdate(r.due_date)))
		if key in existing:
			continue
		doc.append(
			TABLE,
			{
				"direction": "Outflow",
				"category": "Subcontractor" if subcontractor_group and r.supplier_group == subcontractor_group else "Supplier",
				"description": r.description or r.payment_term or _("Purchase Order {0} payment schedule").format(r.order),
				"party_type": "Supplier",
				"party": r.party,
				"purchase_order": r.order,
				"expected_date": r.due_date,
				"amount": flt(r.amount, 2),
				"status": "Planned",
			},
		)
		existing.add(key)
		added += 1

	if added:
		doc.save()
	return {"added": added}


def _sales_order_rows(company, project):
	so = frappe.qb.DocType("Sales Order")
	ps = frappe.qb.DocType("Payment Schedule")
	items, term = project_resolver(so, "Sales Order Item", "Sales Order", "so_items")
	return (
		frappe.qb.from_(so)
		.join(ps)
		.on((ps.parent == so.name) & (ps.parenttype == "Sales Order"))
		.left_join(items)
		.on(items.parent == so.name)
		.select(
			so.name.as_("order"),
			so.customer.as_("party"),
			ps.payment_term.as_("payment_term"),
			ps.description.as_("description"),
			ps.due_date.as_("due_date"),
			(ps.payment_amount * (100 - so.per_billed) / 100 * so.conversion_rate).as_("amount"),
		)
		.where(so.docstatus == 1)
		.where(so.company == company)
		.where(so.per_billed < 100)
		.where(so.status.notin(["Closed", "Cancelled"]))
		.where(term == project)
		.run(as_dict=True)
	)


def _purchase_order_rows(company, project):
	po = frappe.qb.DocType("Purchase Order")
	ps = frappe.qb.DocType("Payment Schedule")
	sup = frappe.qb.DocType("Supplier")
	items, term = project_resolver(po, "Purchase Order Item", "Purchase Order", "po_items")
	return (
		frappe.qb.from_(po)
		.join(ps)
		.on((ps.parent == po.name) & (ps.parenttype == "Purchase Order"))
		.left_join(items)
		.on(items.parent == po.name)
		.left_join(sup)
		.on(sup.name == po.supplier)
		.select(
			po.name.as_("order"),
			po.supplier.as_("party"),
			sup.supplier_group.as_("supplier_group"),
			ps.payment_term.as_("payment_term"),
			ps.description.as_("description"),
			ps.due_date.as_("due_date"),
			(ps.payment_amount * (100 - po.per_billed) / 100 * po.conversion_rate).as_("amount"),
		)
		.where(po.docstatus == 1)
		.where(po.company == company)
		.where(po.per_billed < 100)
		.where(po.status.notin(["Closed", "Cancelled"]))
		.where(term == project)
		.run(as_dict=True)
	)
