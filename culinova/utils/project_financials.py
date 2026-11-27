"""Project-level financial queries shared by the reports, dashboard cards and alerts.

All amounts are in company currency and computed at run time from GL Entry, Sales/Purchase Orders,
invoices and Payment Entries. Nothing is stored. Every query is one aggregate statement.

Project resolution: a document's project is its header Project, else the single project shared by
all its item rows, else "Mixed" (item rows disagree), else "" (untagged -> shown as "Unassigned").
"""

import frappe
from frappe.query_builder.functions import IfNull, Sum
from frappe.utils import date_diff, flt, getdate, now_datetime, today
from pypika.terms import Case

from culinova.utils.common import (
	DateDiff,
	DateFormat,
	Greatest,
	get_settings,
	is_set,
	project_resolver,
)

UNASSIGNED = "Unassigned"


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


# --------------------------------------------------------------------------- contract, billing, cost


def get_contract_values(company):
	"""{project: sum of submitted Sales Order base_grand_total}. Mixed/untagged orders are skipped."""
	so = frappe.qb.DocType("Sales Order")
	items, term = project_resolver(so, "Sales Order Item", "Sales Order", "so_items")
	rows = (
		frappe.qb.from_(so)
		.left_join(items)
		.on(items.parent == so.name)
		.select(term.as_("project"), Sum(so.base_grand_total).as_("amt"))
		.where(so.docstatus == 1)
		.where(so.company == company)
		.groupby(term)
		.run(as_dict=True)
	)
	return {r.project: flt(r.amt) for r in rows if r.project and r.project != "Mixed"}


def get_billed(company, to_date):
	"""{project: Sales Invoice base_grand_total up to to_date} (credit notes reduce it)."""
	si = frappe.qb.DocType("Sales Invoice")
	items, term = project_resolver(si, "Sales Invoice Item", "Sales Invoice", "si_items")
	rows = (
		frappe.qb.from_(si)
		.left_join(items)
		.on(items.parent == si.name)
		.select(term.as_("project"), Sum(si.base_grand_total).as_("amt"))
		.where(si.docstatus == 1)
		.where(si.company == company)
		.where(si.posting_date <= to_date)
		.groupby(term)
		.run(as_dict=True)
	)
	return {r.project: flt(r.amt) for r in rows if r.project and r.project != "Mixed"}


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


def get_outstanding_by_project(company, doctype):
	"""{project: outstanding company-currency amount} of submitted Sales or Purchase Invoices (positive only)."""
	inv = frappe.qb.DocType(doctype)
	items, term = project_resolver(inv, f"{doctype} Item", doctype, "inv_items")
	rows = (
		frappe.qb.from_(inv)
		.left_join(items)
		.on(items.parent == inv.name)
		.select(term.as_("project"), Sum(inv.outstanding_amount * inv.conversion_rate).as_("amt"))
		.where(inv.docstatus == 1)
		.where(inv.company == company)
		.where(inv.outstanding_amount > 0)
		.groupby(term)
		.run(as_dict=True)
	)
	return {(r.project or UNASSIGNED): flt(r.amt) for r in rows}


# --------------------------------------------------------------------------- commitments


def get_po_commitments(company, to_date=None, from_date=None, by_supplier=False, supplier_group=None):
	"""Open Purchase Order commitments grouped by project (and supplier).

	Rows: project, supplier, supplier_group, po_total, billed, open_commitment, received_not_billed.
	Item-level project wins over the header project. Closed/Cancelled and draft POs are excluded.
	open_commitment = max(item amount - billed amount, 0); received_not_billed = max(received value - billed, 0).
	All converted to company currency with the PO's conversion_rate.
	"""
	po = frappe.qb.DocType("Purchase Order")
	it = frappe.qb.DocType("Purchase Order Item")
	sup = frappe.qb.DocType("Supplier")

	project = Case().when(is_set(it.project), it.project).else_(IfNull(po.project, ""))
	rate = po.conversion_rate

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
		Sum(it.amount * rate).as_("po_total"),
		Sum(it.billed_amt * rate).as_("billed"),
		Sum(Greatest(it.amount - it.billed_amt, 0) * rate).as_("open_commitment"),
		Sum(Greatest(it.received_qty * it.rate - it.billed_amt, 0) * rate).as_("received_not_billed"),
	]
	group_by = [project]
	if by_supplier:
		select += [po.supplier.as_("supplier"), sup.supplier_group.as_("supplier_group")]
		group_by += [po.supplier, sup.supplier_group]

	rows = q.select(*select).groupby(*group_by).run(as_dict=True)
	for r in rows:
		r["project"] = r.project or UNASSIGNED
	return rows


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


# --------------------------------------------------------------------------- forecast lines


def get_forecast_lines(projects):
	"""Culinova Cost Forecast Line rows for the given project names, ordered."""
	if not projects:
		return []
	ln = frappe.qb.DocType("Culinova Cost Forecast Line")
	return (
		frappe.qb.from_(ln)
		.select(
			ln.name,
			ln.parent,
			ln.cost_category,
			ln.account,
			ln.original_budget,
			ln.forecast_final_cost,
			ln.last_updated,
		)
		.where(ln.parenttype == "Project")
		.where(ln.parent.isin(list(projects)))
		.orderby(ln.parent)
		.orderby(ln.idx)
		.run(as_dict=True)
	)


def get_line_metrics(company, project, accounts, to_date=None):
	"""(actual, committed) for one project per account in `accounts` (aligned list; None entries -> zeros).

	Actual = GL (debit - credit) for the project on the account and its children.
	Committed = open PO item amounts whose expense_account is the account or a child (VERIFY: PO Item
	expense_account is often blank for non-stock items, then committed is 0 for the line).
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

	po = frappe.qb.DocType("Purchase Order")
	it = frappe.qb.DocType("Purchase Order Item")
	acc2 = frappe.qb.DocType("Account")
	item_project = Case().when(is_set(it.project), it.project).else_(IfNull(po.project, ""))
	committed_rows = (
		frappe.qb.from_(it)
		.join(po)
		.on(po.name == it.parent)
		.join(acc2)
		.on(acc2.name == it.expense_account)
		.select(acc2.lft.as_("lft"), Sum(Greatest(it.amount - it.billed_amt, 0) * po.conversion_rate).as_("amt"))
		.where(it.parenttype == "Purchase Order")
		.where(po.docstatus == 1)
		.where(po.company == company)
		.where(po.status.notin(["Closed", "Cancelled"]))
		.where(item_project == project)
		.groupby(acc2.lft)
		.run(as_dict=True)
	)

	for i, account in enumerate(accounts):
		if not account or account not in ranges:
			continue
		lft, rgt = ranges[account]
		actual = sum(flt(r.amt) for r in actual_rows if r.lft is not None and lft <= r.lft <= rgt)
		committed = sum(flt(r.amt) for r in committed_rows if r.lft is not None and lft <= r.lft <= rgt)
		result[i] = (actual, committed)
	return result


# --------------------------------------------------------------------------- project summary


def _has_override_field():
	return frappe.get_meta("Project").has_field("contract_value_override")


def get_project_summary(company, from_date, to_date, project=None, status=None):
	"""One dict per project: contract, billed, collected, cost, commitments, EAC, profit, cash, flags.

	Cumulative measures (contract, billed, collected, actual, commitments) run up to to_date.
	Cash in/out/net use from_date..to_date. Outstanding receivables/payables are current balances.
	"""
	settings = get_settings()
	filters = {"company": company}
	if status:
		filters["status"] = status
	if project:
		filters["name"] = project
	fields = ["name", "project_name", "status", "customer"]
	has_override = _has_override_field()
	if has_override:
		fields.append("contract_value_override")
	projects = frappe.get_all("Project", filters=filters, fields=fields, order_by="name")
	if not projects:
		return []
	names = [p.name for p in projects]

	contract = get_contract_values(company)
	billed = get_billed(company, to_date)
	actual = get_actual_costs(company, to_date)
	commit = {}
	for r in get_po_commitments(company, to_date=to_date):
		commit[r.project] = commit.get(r.project, 0.0) + flt(r.open_commitment)
	receivables = get_outstanding_by_project(company, "Sales Invoice")
	payables = get_outstanding_by_project(company, "Purchase Invoice")

	collected, cash_in, cash_out = {}, {}, {}
	for f in get_payment_flows(company, None, to_date):
		if f["category"] == "inflow":
			collected[f["project"]] = collected.get(f["project"], 0.0) + f["amount"]
	for f in get_payment_flows(company, from_date, to_date):
		bucket = cash_in if f["category"] == "inflow" else cash_out
		bucket[f["project"]] = bucket.get(f["project"], 0.0) + f["amount"]

	lines = {}
	for ln in get_forecast_lines(names):
		lines.setdefault(ln.parent, []).append(ln)

	now = now_datetime()
	rows = []
	for p in projects:
		name = p.name
		override = flt(p.get("contract_value_override")) if has_override else 0
		contract_value = override or contract.get(name, 0.0)
		act = actual.get(name, 0.0)
		com = commit.get(name, 0.0)
		proj_lines = lines.get(name, [])
		if proj_lines:
			eac = sum(flt(ln.forecast_final_cost) for ln in proj_lines)
			updated = max((ln.last_updated for ln in proj_lines if ln.last_updated), default=None)
			if updated is None:
				forecast_status, stale = "Stale (never updated)", True
			else:
				age = date_diff(getdate(now), getdate(updated))
				stale = age > settings.stale_forecast_days
				forecast_status = f"Stale ({age} days)" if stale else "Current"
		else:
			eac, updated, stale = act + com, None, False
			forecast_status = "No forecast lines"

		profit = contract_value - eac
		margin = (profit / contract_value * 100) if contract_value else 0.0
		cin, cout = cash_in.get(name, 0.0), cash_out.get(name, 0.0)
		rows.append(
			{
				"project": name,
				"project_name": p.project_name,
				"status": p.status,
				"customer": p.customer,
				"contract_value": contract_value,
				"billed": billed.get(name, 0.0),
				"collected": collected.get(name, 0.0),
				"actual_cost": act,
				"commitments": com,
				"eac": eac,
				"expected_profit": profit,
				"margin_pct": margin,
				"cash_in": cin,
				"cash_out": cout,
				"net_cash": cin - cout,
				"payables": payables.get(name, 0.0),
				"receivables": receivables.get(name, 0.0),
				"forecast_updated": updated,
				"forecast_status": forecast_status,
				"stale": stale,
				"below_margin": bool(contract_value) and margin < flt(settings.minimum_margin_percent),
			}
		)
	return rows
