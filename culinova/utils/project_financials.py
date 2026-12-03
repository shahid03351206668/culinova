"""Project-level financial queries shared by the reports, dashboard cards and alerts.

All amounts are in company currency and computed at run time from GL Entry, Sales/Purchase Orders, invoices and
Payment Entries. Nothing is stored. Every query is one aggregate statement.

Basis (Culinova Settings > Revenue Basis):
  Contract value, invoiced revenue and open PO commitments follow the basis (Net of Tax by default). Project costs
  come from the GL and are already net of VAT, so profit compares like with like on the default basis.
  Cash, receivables, payables and payment figures are always gross.

Estimated Final Cost = actual cost (GL) + open PO commitments + sum(estimate_to_complete lines).
  Actual cost is booked cost, commitments are open POs not yet billed, estimates are remaining cost that is neither
  booked nor committed (entered by the project team). The three do not overlap if the estimates are entered as
  defined; the report never nets them against each other.
"""

import frappe
from frappe.query_builder.functions import IfNull, Sum
from frappe.utils import cint, date_diff, flt, getdate, now_datetime
from pypika import Order
from pypika.functions import Max
from pypika.terms import Case

from culinova.utils.common import (
	DateDiff,
	DateFormat,
	Greatest,
	basis_amount,
	get_settings,
	has_field,
	is_set,
	item_project,
	project_resolver,
	tax_factor,
)

UNASSIGNED = "Unassigned"
UNCATEGORISED = "Uncategorised"


# --------------------------------------------------------------------------- payments


def _payment_category(pe, sup, subcontractor_group):
	if subcontractor_group:
		supplier_label = Case().when(sup.supplier_group == subcontractor_group, "subcontractor").else_("supplier")
	else:
		supplier_label = "supplier"
	return (
		Case()
		.when(pe.payment_type == "Receive", "inflow")
		.when(pe.party_type == "Supplier", supplier_label)
		.else_("other")
	)


def get_payment_flows(company, from_date=None, to_date=None, period=None, project=None):
	"""Payment Entry cash by project, category and (optionally) period.

	Each Payment Entry Reference row's allocated_amount goes to the project of the document it
	references (Purchase/Sales Invoice or Order). If that document has no project, the payment's own
	header project is used, else "Unassigned". The payment's unallocated_amount goes to the payment's
	header project, else "Unassigned". Internal Transfers are excluded.

	period: None, "Month" (YYYY-MM) or "Week" (ISO YYYY-Www).
	Categories: inflow, supplier, subcontractor, other (outflows).
	Returns a list of {project, period, category, amount}.
	"""
	subcontractor_group = get_settings().subcontractor_supplier_group

	pe = frappe.qb.DocType("Payment Entry")
	ref = frappe.qb.DocType("Payment Entry Reference")
	sup = frappe.qb.DocType("Supplier")
	pi = frappe.qb.DocType("Purchase Invoice")
	si = frappe.qb.DocType("Sales Invoice")
	po = frappe.qb.DocType("Purchase Order")
	so = frappe.qb.DocType("Sales Order")

	pi_items, pi_project = project_resolver(pi, "Purchase Invoice Item", "Purchase Invoice", "pi_items")
	si_items, si_project = project_resolver(si, "Sales Invoice Item", "Sales Invoice", "si_items")
	po_items, po_project = project_resolver(po, "Purchase Order Item", "Purchase Order", "po_items")
	so_items, so_project = project_resolver(so, "Sales Order Item", "Sales Order", "so_items")

	ref_project = (
		Case()
		.when(ref.reference_doctype == "Purchase Invoice", pi_project)
		.when(ref.reference_doctype == "Sales Invoice", si_project)
		.when(ref.reference_doctype == "Purchase Order", po_project)
		.when(ref.reference_doctype == "Sales Order", so_project)
		.else_("")
	)
	pe_project = IfNull(pe.project, "")
	category = _payment_category(pe, sup, subcontractor_group)

	q = (
		frappe.qb.from_(ref)
		.join(pe)
		.on(pe.name == ref.parent)
		.left_join(sup)
		.on((pe.party_type == "Supplier") & (sup.name == pe.party))
		.left_join(pi)
		.on((ref.reference_doctype == "Purchase Invoice") & (pi.name == ref.reference_name))
		.left_join(pi_items)
		.on(pi_items.parent == pi.name)
		.left_join(si)
		.on((ref.reference_doctype == "Sales Invoice") & (si.name == ref.reference_name))
		.left_join(si_items)
		.on(si_items.parent == si.name)
		.left_join(po)
		.on((ref.reference_doctype == "Purchase Order") & (po.name == ref.reference_name))
		.left_join(po_items)
		.on(po_items.parent == po.name)
		.left_join(so)
		.on((ref.reference_doctype == "Sales Order") & (so.name == ref.reference_name))
		.left_join(so_items)
		.on(so_items.parent == so.name)
		.where(ref.parenttype == "Payment Entry")
	)
	q = _payment_filters(q, pe, company, from_date, to_date)

	select = [
		ref_project.as_("ref_project"),
		pe_project.as_("pe_project"),
		category.as_("category"),
		Sum(ref.allocated_amount).as_("amount"),
	]
	group_by = [ref_project, pe_project, category]
	period_term = _period_term(pe, period)
	if period_term is not None:
		select.append(period_term.as_("period"))
		group_by.append(period_term)
	allocated = q.select(*select).groupby(*group_by).run(as_dict=True)

	# Unallocated part of each payment (advances not tied to a document).
	category2 = _payment_category(pe, sup, subcontractor_group)
	pe_project2 = IfNull(pe.project, "")
	q2 = (
		frappe.qb.from_(pe)
		.left_join(sup)
		.on((pe.party_type == "Supplier") & (sup.name == pe.party))
		.where(pe.unallocated_amount > 0)
	)
	q2 = _payment_filters(q2, pe, company, from_date, to_date)
	select2 = [pe_project2.as_("pe_project"), category2.as_("category"), Sum(pe.unallocated_amount).as_("amount")]
	group_by2 = [pe_project2, category2]
	period_term2 = _period_term(pe, period)
	if period_term2 is not None:
		select2.append(period_term2.as_("period"))
		group_by2.append(period_term2)
	unallocated = q2.select(*select2).groupby(*group_by2).run(as_dict=True)

	totals = {}
	for r in allocated:
		key = (r.ref_project or r.pe_project or UNASSIGNED, r.get("period") or "", r.category)
		totals[key] = totals.get(key, 0.0) + flt(r.amount)
	for r in unallocated:
		key = (r.pe_project or UNASSIGNED, r.get("period") or "", r.category)
		totals[key] = totals.get(key, 0.0) + flt(r.amount)

	return [
		{"project": k[0], "period": k[1], "category": k[2], "amount": v}
		for k, v in totals.items()
		if not project or k[0] == project
	]


def _payment_filters(q, pe, company, from_date, to_date):
	q = (
		q.where(pe.docstatus == 1)
		.where(pe.company == company)
		.where(pe.payment_type != "Internal Transfer")
	)
	if from_date:
		q = q.where(pe.posting_date >= from_date)
	if to_date:
		q = q.where(pe.posting_date <= to_date)
	return q


def _period_term(pe, period):
	if period == "Month":
		return DateFormat(pe.posting_date, "%Y-%m")
	if period == "Week":
		return DateFormat(pe.posting_date, "%x-W%v")
	return None


# --------------------------------------------------------------------------- contract value and invoiced revenue


def _allocated_documents(doctype, company, basis):
	"""Query pieces for item-level allocation of a Sales Order / Sales Invoice: each item row's amount (on the
	configured basis) goes to the row's project, else the header project, else "" (untagged)."""
	h = frappe.qb.DocType(doctype)
	it = frappe.qb.DocType(f"{doctype} Item")
	project = item_project(it, h)
	amount = basis_amount(h, it, basis)
	q = (
		frappe.qb.from_(it)
		.join(h)
		.on(h.name == it.parent)
		.where(it.parenttype == doctype)
		.where(h.company == company)
	)
	return frappe._dict(q=q, h=h, it=it, project=project, amount=amount)


def get_contract_values(company):
	"""{project: contract value}: submitted Sales Orders allocated by item row, on the revenue basis.

	Valid order = docstatus 1 (cancelled orders and the originals of amended orders are docstatus 2, so amendments
	never double count). Closed orders count unless the setting says otherwise. Orders flagged
	culinova_exclude_from_contract (replacement orders that were not cancelled) are left out.
	"""
	s = get_settings()
	a = _allocated_documents("Sales Order", company, s.revenue_basis)
	q = a.q.where(a.h.docstatus == 1).where(a.h.status != "Cancelled")
	if not cint(s.closed_orders_count_in_contract):
		q = q.where(a.h.status != "Closed")
	if has_field("Sales Order", "culinova_exclude_from_contract"):
		q = q.where(IfNull(a.h.culinova_exclude_from_contract, 0) == 0)
	rows = q.select(a.project.as_("project"), Sum(a.amount).as_("amt")).groupby(a.project).run(as_dict=True)
	return {r.project: flt(r.amt) for r in rows if r.project}


def get_invoiced_revenue(company, to_date):
	"""{project: invoiced revenue up to to_date}: submitted Sales Invoices allocated by item row, on the revenue
	basis. Credit notes (returns) carry negative amounts and reduce it."""
	s = get_settings()
	a = _allocated_documents("Sales Invoice", company, s.revenue_basis)
	rows = (
		a.q.where(a.h.docstatus == 1)
		.where(a.h.posting_date <= to_date)
		.select(a.project.as_("project"), Sum(a.amount).as_("amt"))
		.groupby(a.project)
		.run(as_dict=True)
	)
	return {r.project: flt(r.amt) for r in rows if r.project}


def get_contract_invoice_detail(company, to_date, project=None, limit=3000):
	"""Audit list: every order and invoice (any docstatus) allocated to a project, with an Excluded marker.

	Rows: doctype, name, project, date, party, status, amount (allocated, on the basis), counted, excluded.
	"""
	s = get_settings()
	rows = []
	for doctype, date_field in (("Sales Order", "transaction_date"), ("Sales Invoice", "posting_date")):
		a = _allocated_documents(doctype, company, s.revenue_basis)
		h = a.h
		date = getattr(h, date_field)
		flag = None
		select = [
			h.name.as_("name"),
			h.status.as_("status"),
			h.docstatus.as_("docstatus"),
			date.as_("date"),
			h.customer.as_("party"),
			a.project.as_("project"),
			Sum(a.amount).as_("amount"),
		]
		group_by = [h.name, h.status, h.docstatus, date, h.customer, a.project]
		if doctype == "Sales Order" and has_field("Sales Order", "culinova_exclude_from_contract"):
			flag = IfNull(h.culinova_exclude_from_contract, 0)
			select.append(flag.as_("exclude_flag"))
			group_by.append(flag)
		q = a.q.where(date <= to_date).where(is_set(a.project))
		if project:
			q = q.where(a.project == project)
		for r in q.select(*select).groupby(*group_by).orderby(date, order=Order.desc).limit(limit).run(as_dict=True):
			reason = ""
			if r.docstatus == 2:
				reason = "Cancelled"
			elif r.docstatus == 0:
				reason = "Draft"
			elif doctype == "Sales Order" and cint(r.get("exclude_flag")):
				reason = "Excluded: replacement order flag"
			elif doctype == "Sales Order" and r.status == "Closed" and not cint(s.closed_orders_count_in_contract):
				reason = "Excluded: Closed order (setting)"
			amount = flt(r.amount)
			rows.append(
				{
					"doctype": doctype,
					"name": r.name,
					"project": r.project,
					"date": r.date,
					"party": r.party,
					"status": r.status,
					"amount": amount,
					"counted": 0.0 if reason else amount,
					"excluded": reason,
				}
			)
	rows.sort(key=lambda d: str(d["date"]), reverse=True)
	return rows[:limit]


# --------------------------------------------------------------------------- costs


def get_actual_costs(company, to_date):
	"""{project: GL expense (debit - credit) on Expense root accounts with a Project, up to to_date}."""
	gl = frappe.qb.DocType("GL Entry")
	acc = frappe.qb.DocType("Account")
	rows = (
		frappe.qb.from_(gl)
		.join(acc)
		.on(acc.name == gl.account)
		.select(gl.project, Sum(gl.debit - gl.credit).as_("amt"))
		.where(gl.company == company)
		.where(gl.is_cancelled == 0)
		.where(gl.posting_date <= to_date)
		.where(acc.root_type == "Expense")
		.where(gl.voucher_type != "Period Closing Voucher")
		.where(is_set(gl.project))
		.groupby(gl.project)
		.run(as_dict=True)
	)
	return {r.project: flt(r.amt) for r in rows}


def get_category_ranges():
	"""[(category, lft, rgt)] for every account mapped to a Culinova Cost Category."""
	cat = frappe.qb.DocType("Culinova Cost Category Account")
	acc = frappe.qb.DocType("Account")
	return (
		frappe.qb.from_(cat)
		.join(acc)
		.on(acc.name == cat.account)
		.select(cat.parent.as_("category"), acc.lft.as_("lft"), acc.rgt.as_("rgt"))
		.where(cat.parenttype == "Culinova Cost Category")
		.run(as_dict=True)
	)


def category_for(lft, ranges):
	"""Category whose mapped account group contains the account (smallest group wins), else Uncategorised."""
	best, width = UNCATEGORISED, None
	if lft is None:
		return best
	for r in ranges:
		if r.lft is not None and r.lft <= lft <= r.rgt:
			w = r.rgt - r.lft
			if width is None or w < width:
				best, width = r.category, w
	return best


def get_actual_by_category(company, to_date, project=None):
	"""{project: {category: GL expense}} grouped by the Cost Category account mapping."""
	gl = frappe.qb.DocType("GL Entry")
	acc = frappe.qb.DocType("Account")
	q = (
		frappe.qb.from_(gl)
		.join(acc)
		.on(acc.name == gl.account)
		.select(gl.project.as_("project"), acc.lft.as_("lft"), Sum(gl.debit - gl.credit).as_("amt"))
		.where(gl.company == company)
		.where(gl.is_cancelled == 0)
		.where(gl.posting_date <= to_date)
		.where(acc.root_type == "Expense")
		.where(gl.voucher_type != "Period Closing Voucher")
		.where(is_set(gl.project))
		.groupby(gl.project, acc.lft)
	)
	if project:
		q = q.where(gl.project == project)
	ranges = get_category_ranges()
	out = {}
	for r in q.run(as_dict=True):  # one row per project x account, not per entry
		cat = category_for(r.lft, ranges)
		bucket = out.setdefault(r.project, {})
		bucket[cat] = bucket.get(cat, 0.0) + flt(r.amt)
	return out


# --------------------------------------------------------------------------- commitments


def _po_amounts(po, it, basis):
	"""(po_total, billed, open, received_not_billed) SQL terms in company currency on the revenue basis.

	VERIFY: billed_amt is in the PO currency and measured against the item's net amount.
	"""
	rate = po.conversion_rate
	factor = tax_factor(po) if basis == "Including Tax" else None

	def scaled(expr):
		expr = expr * rate
		return expr * factor if factor is not None else expr

	return (
		scaled(it.net_amount),
		scaled(it.billed_amt),
		scaled(Greatest(it.net_amount - it.billed_amt, 0)),
		scaled(Greatest(it.received_qty * it.net_rate - it.billed_amt, 0)),
	)


def get_po_commitments(company, to_date=None, from_date=None, by_supplier=False, supplier_group=None):
	"""Open Purchase Order commitments grouped by project (and supplier).

	Rows: project, supplier, supplier_group, po_total, billed, open_commitment, received_not_billed.
	Item-level project wins over the header project. Closed/Cancelled and draft POs are excluded.
	open_commitment = max(item net amount - billed amount, 0) (uninvoiced), converted with the PO conversion_rate.
	"""
	s = get_settings()
	po = frappe.qb.DocType("Purchase Order")
	it = frappe.qb.DocType("Purchase Order Item")
	sup = frappe.qb.DocType("Supplier")
	project = item_project(it, po)
	total_t, billed_t, open_t, rnb_t = _po_amounts(po, it, s.revenue_basis)

	q = (
		frappe.qb.from_(it)
		.join(po)
		.on(po.name == it.parent)
		.left_join(sup)
		.on(sup.name == po.supplier)
		.where(it.parenttype == "Purchase Order")
		.where(po.docstatus == 1)
		.where(po.company == company)
		.where(po.status.notin(["Closed", "Cancelled"]))
	)
	if to_date:
		q = q.where(po.transaction_date <= to_date)
	if from_date:
		q = q.where(po.transaction_date >= from_date)
	if supplier_group:
		q = q.where(sup.supplier_group == supplier_group)

	select = [
		project.as_("project"),
		Sum(total_t).as_("po_total"),
		Sum(billed_t).as_("billed"),
		Sum(open_t).as_("open_commitment"),
		Sum(rnb_t).as_("received_not_billed"),
	]
	group_by = [project]
	if by_supplier:
		select += [po.supplier.as_("supplier"), sup.supplier_group.as_("supplier_group")]
		group_by += [po.supplier, sup.supplier_group]

	rows = q.select(*select).groupby(*group_by).run(as_dict=True)
	for r in rows:
		r["project"] = r.project or UNASSIGNED
	return rows


def get_committed_by_category(company, to_date, project=None):
	"""{project: {category: open commitment}} using the PO item's expense_account (blank -> Uncategorised)."""
	s = get_settings()
	po = frappe.qb.DocType("Purchase Order")
	it = frappe.qb.DocType("Purchase Order Item")
	acc = frappe.qb.DocType("Account")
	pr = item_project(it, po)
	_total, _billed, open_t, _rnb = _po_amounts(po, it, s.revenue_basis)
	q = (
		frappe.qb.from_(it)
		.join(po)
		.on(po.name == it.parent)
		.left_join(acc)
		.on(acc.name == it.expense_account)
		.select(pr.as_("project"), acc.lft.as_("lft"), Sum(open_t).as_("amt"))
		.where(it.parenttype == "Purchase Order")
		.where(po.docstatus == 1)
		.where(po.company == company)
		.where(po.status.notin(["Closed", "Cancelled"]))
		.where(po.transaction_date <= to_date)
		.groupby(pr, acc.lft)
	)
	if project:
		q = q.where(pr == project)
	ranges = get_category_ranges()
	out = {}
	for r in q.run(as_dict=True):
		if not r.project:
			continue
		cat = category_for(r.lft, ranges)
		bucket = out.setdefault(r.project, {})
		bucket[cat] = bucket.get(cat, 0.0) + flt(r.amt)
	return out


def get_payables_ageing(company, as_of, supplier_group=None):
	"""Outstanding Purchase Invoices by project and supplier, aged by days past due date at as_of.

	Buckets: 0-30 (includes not yet due), 31-60, 61-90, 90+.
	Rows: project, supplier, supplier_group, b0, b1, b2, b3, total.
	"""
	pi = frappe.qb.DocType("Purchase Invoice")
	sup = frappe.qb.DocType("Supplier")
	items, project = project_resolver(pi, "Purchase Invoice Item", "Purchase Invoice", "pi_items")
	amount = pi.outstanding_amount * pi.conversion_rate
	age = DateDiff(str(as_of), pi.due_date)

	q = (
		frappe.qb.from_(pi)
		.left_join(items)
		.on(items.parent == pi.name)
		.left_join(sup)
		.on(sup.name == pi.supplier)
		.where(pi.docstatus == 1)
		.where(pi.company == company)
		.where(pi.outstanding_amount > 0)
	)
	if supplier_group:
		q = q.where(sup.supplier_group == supplier_group)

	rows = (
		q.select(
			project.as_("project"),
			pi.supplier.as_("supplier"),
			sup.supplier_group.as_("supplier_group"),
			Sum(Case().when(age <= 30, amount).else_(0)).as_("b0"),
			Sum(Case().when((age > 30) & (age <= 60), amount).else_(0)).as_("b1"),
			Sum(Case().when((age > 60) & (age <= 90), amount).else_(0)).as_("b2"),
			Sum(Case().when(age > 90, amount).else_(0)).as_("b3"),
			Sum(amount).as_("total"),
		)
		.groupby(project, pi.supplier, sup.supplier_group)
		.run(as_dict=True)
	)
	for r in rows:
		r["project"] = r.project or UNASSIGNED
	return rows


# --------------------------------------------------------------------------- cost to complete lines


def get_forecast_lines(projects):
	"""Culinova Cost Forecast Line rows (cost to complete) for the given project names, ordered."""
	if not projects:
		return []
	ln = frappe.qb.DocType("Culinova Cost Forecast Line")
	return (
		frappe.qb.from_(ln)
		.select(
			ln.name,
			ln.parent,
			ln.category,
			ln.cost_category,
			ln.account,
			ln.original_budget,
			ln.estimate_to_complete,
			ln.expected_from,
			ln.expected_to,
			ln.last_updated,
		)
		.where(ln.parenttype == "Project")
		.where(ln.parent.isin(list(projects)))
		.orderby(ln.parent)
		.orderby(ln.idx)
		.run(as_dict=True)
	)


def get_cost_to_complete(projects):
	"""Per project and category: original budget, estimate to complete, last updated."""
	if not projects:
		return []
	ln = frappe.qb.DocType("Culinova Cost Forecast Line")
	category = (
		Case()
		.when(is_set(ln.category), ln.category)
		.when(is_set(ln.cost_category), ln.cost_category)
		.else_(UNCATEGORISED)
	)
	return (
		frappe.qb.from_(ln)
		.select(
			ln.parent.as_("project"),
			category.as_("category"),
			Sum(ln.original_budget).as_("budget"),
			Sum(ln.estimate_to_complete).as_("estimate"),
			Max(ln.last_updated).as_("last_updated"),
		)
		.where(ln.parenttype == "Project")
		.where(ln.parent.isin(list(projects)))
		.groupby(ln.parent, category)
		.run(as_dict=True)
	)


def get_line_metrics(company, project, accounts, to_date=None):
	"""(actual, committed) for one project per account in `accounts` (aligned list; None entries -> zeros).

	Legacy helper kept for compatibility: no longer used by the main formula.
	"""
	result = [(0.0, 0.0) for _ in accounts]
	listed = [a for a in accounts if a]
	if not listed or not project:
		return result

	ranges = {
		r.name: (r.lft, r.rgt)
		for r in frappe.get_all("Account", filters={"name": ("in", listed)}, fields=["name", "lft", "rgt"])
	}

	gl = frappe.qb.DocType("GL Entry")
	acc = frappe.qb.DocType("Account")
	q = (
		frappe.qb.from_(gl)
		.join(acc)
		.on(acc.name == gl.account)
		.select(acc.lft.as_("lft"), Sum(gl.debit - gl.credit).as_("amt"))
		.where(gl.company == company)
		.where(gl.is_cancelled == 0)
		.where(gl.project == project)
		.where(gl.voucher_type != "Period Closing Voucher")
		.groupby(acc.lft)
	)
	if to_date:
		q = q.where(gl.posting_date <= to_date)
	actual_rows = q.run(as_dict=True)

	for i, account in enumerate(accounts):
		if not account or account not in ranges:
			continue
		lft, rgt = ranges[account]
		actual = sum(flt(r.amt) for r in actual_rows if r.lft is not None and lft <= r.lft <= rgt)
		result[i] = (actual, 0.0)
	return result


# --------------------------------------------------------------------------- project summary


def get_project_summary(company, as_of, project=None, status=None):
	"""One dict per project with every Project Financial Control figure, as at `as_of`.

	Cumulative figures (contract, invoiced, collected, actual cost, commitments, payments) run up to as_of;
	receivables/payables are the allocated outstanding balances split by due date at as_of.
	"""
	from culinova.utils.project_receivables import get_payables_summary, get_receivables_summary
	from culinova.utils.project_schedule import get_planned_totals

	settings = get_settings()
	filters = {"company": company}
	if status:
		filters["status"] = status
	if project:
		filters["name"] = project
	fields = ["name", "project_name", "status", "customer"]
	has_override = has_field("Project", "contract_value_override")
	if has_override:
		fields.append("contract_value_override")
	projects = frappe.get_all("Project", filters=filters, fields=fields, order_by="name")
	if not projects:
		return []
	names = [p.name for p in projects]

	contract = get_contract_values(company)
	invoiced = get_invoiced_revenue(company, as_of)
	actual = get_actual_costs(company, as_of)
	commit = {}
	for r in get_po_commitments(company, to_date=as_of):
		commit[r.project] = commit.get(r.project, 0.0) + flt(r.open_commitment)
	receivables = get_receivables_summary(company, as_of)
	payables = get_payables_summary(company, as_of)
	planned = get_planned_totals(company)

	cash_in, cash_out, supplier_paid = {}, {}, {}
	for f in get_payment_flows(company, None, as_of):
		if f["category"] == "inflow":
			cash_in[f["project"]] = cash_in.get(f["project"], 0.0) + f["amount"]
		else:
			cash_out[f["project"]] = cash_out.get(f["project"], 0.0) + f["amount"]
			if f["category"] in ("supplier", "subcontractor"):
				supplier_paid[f["project"]] = supplier_paid.get(f["project"], 0.0) + f["amount"]

	ctc, ctc_updated, has_lines = {}, {}, set()
	for r in get_cost_to_complete(names):  # one row per project x category
		has_lines.add(r.project)
		ctc[r.project] = ctc.get(r.project, 0.0) + flt(r.estimate)
		if r.last_updated and (ctc_updated.get(r.project) is None or r.last_updated > ctc_updated[r.project]):
			ctc_updated[r.project] = r.last_updated

	now = now_datetime()
	rows = []
	for p in projects:
		name = p.name
		override = flt(p.get("contract_value_override")) if has_override else 0
		contract_value = override or contract.get(name, 0.0)
		act = actual.get(name, 0.0)
		com = commit.get(name, 0.0)
		cost_to_complete = ctc.get(name, 0.0)
		final_cost = act + com + cost_to_complete
		profit = contract_value - final_cost
		margin = (profit / contract_value * 100) if contract_value else None

		updated = ctc_updated.get(name)
		if name in has_lines:
			if updated is None:
				forecast_status, stale = "Out of date (never updated)", True
			else:
				age = date_diff(getdate(now), getdate(updated))
				stale = age > cint(settings.stale_forecast_days)
				forecast_status = f"Out of date ({age} days)" if stale else "Up to date"
		else:
			stale, forecast_status = False, "Not entered"

		rec = receivables.get(name, {})
		pay = payables.get(name, {})
		plan = planned.get(name, {})
		cin, cout = cash_in.get(name, 0.0), cash_out.get(name, 0.0)
		rows.append(
			{
				"project": name,
				"project_name": p.project_name,
				"status": p.status,
				"customer": p.customer,
				"contract_value": contract_value,
				"invoiced_revenue": invoiced.get(name, 0.0),
				"cash_collected": cin,
				"receivables_outstanding": rec.get("total", 0.0),
				"receivables_due": rec.get("due", 0.0),
				"receivables_overdue": rec.get("overdue", 0.0),
				"receivables_upcoming": rec.get("upcoming", 0.0),
				"expected_collections": plan.get("Inflow", 0.0),
				"actual_cost": act,
				"supplier_payments": supplier_paid.get(name, 0.0),
				"payables_outstanding": pay.get("total", 0.0),
				"payables_due": pay.get("due", 0.0),
				"payables_overdue": pay.get("overdue", 0.0),
				"payables_upcoming": pay.get("upcoming", 0.0),
				"open_commitments": com,
				"expected_payments": plan.get("Outflow", 0.0),
				"cost_to_complete": cost_to_complete,
				"estimated_final_cost": final_cost,
				"expected_profit": profit,
				"margin_pct": margin,
				"no_contract_value": not contract_value,
				"cash_position": cin - cout,
				"forecast_updated": updated,
				"forecast_status": forecast_status,
				"stale": stale,
				"below_margin": bool(contract_value) and margin < flt(settings.minimum_margin_percent),
			}
		)
	return rows
