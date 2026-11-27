"""Live weekly cash forecast. `get_cash_forecast` returns a plain dict so reports, dashboard cards and
the daily alert job all reuse the same numbers.

Rules (all amounts converted to company currency, all computed at run time):
  Opening     GL balance of Bank + Cash accounts as at today (or the day before start if start is in the future).
              Project-filtered forecasts start at 0 because cash is not held per project.
  Inflows     Sales Invoices outstanding by due date; overdue ones land overdue_receipt_delay_days from today.
              Unbilled Sales Order value (base_grand_total x (100 - per_billed)%) by payment-schedule rows if the
              order has them, else by delivery date (or order date) + default_customer_payment_days.
              Optional weighted Opportunities by expected close + default_customer_payment_days.
              Cash Forecast Adjustment inflows (probability weighted, recurring expanded).
  Outflows    Purchase Invoices outstanding by due date (overdue -> week 1).
              Open PO commitments (item amount - billed) by item schedule date + default_supplier_payment_days.
              Cash Forecast Adjustment outflows.
  Anything dated before the start lands in week 1.
"""

from datetime import timedelta

import frappe
from frappe.query_builder.functions import IfNull, Sum
from frappe.utils import add_days, cint, flt, getdate, today
from pypika.terms import Case

from culinova.utils.common import (
	DateDiff,
	Greatest,
	bank_cash_balance,
	get_settings,
	is_set,
	project_resolver,
	week_index,
)

UNASSIGNED = "Unassigned"

INFLOW_LINES = [
	("si", "Receivables (Sales Invoices)"),
	("so", "Unbilled Sales Orders"),
	("pipeline", "Pipeline (weighted Opportunities)"),
	("adj_in", "Manual inflows"),
]
OUTFLOW_LINES = [
	("pi", "Payables (Purchase Invoices)"),
	("po", "PO commitments (not yet invoiced)"),
	("adj_out", "Manual outflows"),
]


def this_monday():
	d = getdate(today())
	return d - timedelta(days=d.weekday())


def get_company_liquidity(company):
	"""Cash today plus the undrawn facility."""
	s = get_settings()
	cash = bank_cash_balance(company, getdate(today()))
	return {
		"cash": cash,
		"facility": flt(s.credit_facility_limit),
		"liquidity": cash + flt(s.credit_facility_limit),
		"threshold": flt(s.minimum_cash_threshold),
	}


def get_cash_forecast(company, start_date=None, project=None, include_pipeline=None, weeks=None):
	s = get_settings()
	weeks = int(weeks or s.forecast_horizon_weeks)
	start = getdate(start_date) if start_date else this_monday()
	include_pipeline = bool(cint(s.include_pipeline_in_forecast if include_pipeline in (None, "") else include_pipeline))
	today_ = getdate(today())

	flows = {}  # line -> project -> [amount per week]

	def add(line, rows):
		for r in rows:
			week = int(r.week or 0)
			if week < 0:
				week = 0
			if week >= weeks:
				continue
			proj = r.get("project") or ""
			arr = flows.setdefault(line, {}).setdefault(proj, [0.0] * weeks)
			arr[week] += flt(r.amt)

	add("si", _receivables(company, start, today_, s, project))
	add("so", _unbilled_orders(company, start, s, project))
	if include_pipeline and not project:
		add("pipeline", _pipeline(company, start, s))
	add("pi", _payables(company, start, today_, project))
	add("po", _po_commitments(company, start, s, project))
	for direction, line in (("Inflow", "adj_in"), ("Outflow", "adj_out")):
		add(line, _adjustments(company, start, weeks, project, direction))

	def line_totals(key):
		arr = [0.0] * weeks
		for vals in flows.get(key, {}).values():
			for i, v in enumerate(vals):
				arr[i] += v
		return arr

	inflows = [
		{"key": k, "label": label, "values": line_totals(k)}
		for k, label in INFLOW_LINES
		if k != "pipeline" or include_pipeline
	]
	outflows = [{"key": k, "label": label, "values": line_totals(k)} for k, label in OUTFLOW_LINES]

	total_in = [sum(line["values"][i] for line in inflows) for i in range(weeks)]
	total_out = [sum(line["values"][i] for line in outflows) for i in range(weeks)]
	net = [total_in[i] - total_out[i] for i in range(weeks)]

	opening_as_at = today_ if start <= today_ else add_days(start, -1)
	opening = 0.0 if project else bank_cash_balance(company, opening_as_at)

	threshold = flt(s.minimum_cash_threshold)
	facility = flt(s.credit_facility_limit)
	closing, running = [], opening
	for i in range(weeks):
		running += net[i]
		closing.append(running)

	min_closing = min(closing) if closing else opening
	min_week = closing.index(min_closing) if closing else 0

	return {
		"company": company,
		"currency": frappe.get_cached_value("Company", company, "default_currency"),
		"start": start,
		"project": project,
		"include_pipeline": include_pipeline,
		"weeks": [
			{
				"index": i,
				"start": start + timedelta(days=7 * i),
				"end": start + timedelta(days=7 * i + 6),
				"label": "W{} {}".format(i + 1, (start + timedelta(days=7 * i)).strftime("%d %b")),
			}
			for i in range(weeks)
		],
		"threshold": threshold,
		"facility": facility,
		"opening": opening,
		"opening_as_at": opening_as_at,
		"inflows": inflows,
		"outflows": outflows,
		"total_inflows": total_in,
		"total_outflows": total_out,
		"net": net,
		"closing": closing,
		"headroom": [c - threshold for c in closing],
		"liquidity": [c + facility for c in closing],
		"min_closing": min_closing,
		"min_closing_week": min_week,
		"below": [i for i, c in enumerate(closing) if c < threshold],
		"projects": _by_project(flows, weeks),
	}


def _by_project(flows, weeks):
	"""Per-project weekly nets and the figures used by the funding gap report."""
	names = set()
	for per_project in flows.values():
		names.update(per_project.keys())

	def arr(line, proj):
		return flows.get(line, {}).get(proj) or [0.0] * weeks

	out = {}
	for proj in names:
		inflow = [sum(arr(k, proj)[i] for k, _ in INFLOW_LINES) for i in range(weeks)]
		outflow = [sum(arr(k, proj)[i] for k, _ in OUTFLOW_LINES) for i in range(weeks)]
		net = [inflow[i] - outflow[i] for i in range(weeks)]
		cumulative, running = [], 0.0
		for v in net:
			running += v
			cumulative.append(running)
		low = min(cumulative) if cumulative else 0.0
		out[proj or UNASSIGNED] = {
			"inflow": inflow,
			"outflow": outflow,
			"net": net,
			"cumulative": cumulative,
			"peak_need": -low if low < 0 else 0.0,
			"peak_week": cumulative.index(low) if cumulative else 0,
			"end_position": cumulative[-1] if cumulative else 0.0,
			"receivables_due": sum(arr("si", proj)),
			"unbilled_orders": sum(arr("so", proj)),
			"payables_due": sum(arr("pi", proj)),
			"po_commitments": sum(arr("po", proj)),
		}
	return out


# --------------------------------------------------------------------------- queries
# Each returns rows with: project, week (int), amt.


def _receivables(company, start, today_, s, project):
	si = frappe.qb.DocType("Sales Invoice")
	items, term = project_resolver(si, "Sales Invoice Item", "Sales Invoice", "si_items")
	due = IfNull(si.due_date, si.posting_date)
	offset = (
		Case()
		.when(due < str(today_), DateDiff(str(today_), str(start)) + cint(s.overdue_receipt_delay_days))
		.else_(DateDiff(due, str(start)))
	)
	week = week_index(offset)
	q = (
		frappe.qb.from_(si)
		.left_join(items)
		.on(items.parent == si.name)
		.select(term.as_("project"), week.as_("week"), Sum(si.outstanding_amount * si.conversion_rate).as_("amt"))
		.where(si.docstatus == 1)
		.where(si.company == company)
		.where(si.outstanding_amount > 0)
		.groupby(term, week)
	)
	if project:
		q = q.where(term == project)
	return q.run(as_dict=True)


def _payables(company, start, today_, project):
	pi = frappe.qb.DocType("Purchase Invoice")
	items, term = project_resolver(pi, "Purchase Invoice Item", "Purchase Invoice", "pi_items")
	due = IfNull(pi.due_date, pi.posting_date)
	offset = Case().when(due < str(today_), 0).else_(DateDiff(due, str(start)))
	week = week_index(offset)
	q = (
		frappe.qb.from_(pi)
		.left_join(items)
		.on(items.parent == pi.name)
		.select(term.as_("project"), week.as_("week"), Sum(pi.outstanding_amount * pi.conversion_rate).as_("amt"))
		.where(pi.docstatus == 1)
		.where(pi.company == company)
		.where(pi.outstanding_amount > 0)
		.groupby(term, week)
	)
	if project:
		q = q.where(term == project)
	return q.run(as_dict=True)


def _unbilled_orders(company, start, s, project):
	so = frappe.qb.DocType("Sales Order")
	ps = frappe.qb.DocType("Payment Schedule")
	items, term = project_resolver(so, "Sales Order Item", "Sales Order", "so_items")

	def base(q):
		q = (
			q.left_join(items)
			.on(items.parent == so.name)
			.where(so.docstatus == 1)
			.where(so.company == company)
			.where(so.per_billed < 100)
			.where(so.status.notin(["Closed", "Cancelled"]))
		)
		if project:
			q = q.where(term == project)
		return q

	# Orders with a payment schedule: each schedule row, scaled by the unbilled share.
	week1 = week_index(DateDiff(ps.due_date, str(start)))
	q1 = base(
		frappe.qb.from_(so).join(ps).on((ps.parent == so.name) & (ps.parenttype == "Sales Order"))
	)
	with_schedule = (
		q1.select(
			term.as_("project"),
			week1.as_("week"),
			Sum(ps.payment_amount * (100 - so.per_billed) / 100 * so.conversion_rate).as_("amt"),
		)
		.groupby(term, week1)
		.run(as_dict=True)
	)

	# Orders without one: delivery (or order) date + customer payment days.
	scheduled = frappe.qb.from_(ps).select(ps.parent).where(ps.parenttype == "Sales Order")
	week2 = week_index(
		DateDiff(IfNull(so.delivery_date, so.transaction_date), str(start)) + cint(s.default_customer_payment_days)
	)
	q2 = base(frappe.qb.from_(so)).where(so.name.notin(scheduled))
	without_schedule = (
		q2.select(
			term.as_("project"),
			week2.as_("week"),
			Sum(so.base_grand_total * (100 - so.per_billed) / 100).as_("amt"),
		)
		.groupby(term, week2)
		.run(as_dict=True)
	)
	return with_schedule + without_schedule


def _pipeline(company, start, s):
	op = frappe.qb.DocType("Opportunity")
	week = week_index(DateDiff(op.expected_closing, str(start)) + cint(s.default_customer_payment_days))
	return (
		frappe.qb.from_(op)
		.select(week.as_("week"), Sum(op.base_opportunity_amount * op.probability / 100).as_("amt"))
		.where(op.company == company)
		.where(op.status.isin(["Open", "Quotation", "Replied"]))
		.where(op.expected_closing.isnotnull())
		.groupby(week)
		.run(as_dict=True)
	)


def _po_commitments(company, start, s, project):
	po = frappe.qb.DocType("Purchase Order")
	it = frappe.qb.DocType("Purchase Order Item")
	term = Case().when(is_set(it.project), it.project).else_(IfNull(po.project, ""))
	when = IfNull(IfNull(it.schedule_date, po.schedule_date), po.transaction_date)
	week = week_index(DateDiff(when, str(start)) + cint(s.default_supplier_payment_days))
	q = (
		frappe.qb.from_(it)
		.join(po)
		.on(po.name == it.parent)
		.select(
			term.as_("project"),
			week.as_("week"),
			Sum(Greatest(it.amount - it.billed_amt, 0) * po.conversion_rate).as_("amt"),
		)
		.where(it.parenttype == "Purchase Order")
		.where(po.docstatus == 1)
		.where(po.company == company)
		.where(po.status.notin(["Closed", "Cancelled"]))
		.groupby(term, week)
	)
	if project:
		q = q.where(term == project)
	return q.run(as_dict=True)


def _adjustments(company, start, weeks, project, direction):
	"""Cash Forecast Adjustment rows expanded over the horizon (a handful of manual rows, not ledger data)."""
	filters = {"company": company, "direction": direction}
	if project:
		filters["project"] = project
	rows = frappe.get_all(
		"Cash Forecast Adjustment",
		filters=filters,
		fields=[
			"week_start",
			"project",
			"amount",
			"probability",
			"recurring",
			"repeat_every_weeks",
			"repeat_until",
		],
	)
	end = start + timedelta(days=7 * weeks)
	out = []
	for r in rows:
		if not r.week_start:
			continue
		probability = 100 if r.probability is None else flt(r.probability)
		value = flt(r.amount) * probability / 100
		d = getdate(r.week_start)
		if not cint(r.recurring):
			occurrences = [d]
		else:
			step = timedelta(days=7 * max(cint(r.repeat_every_weeks), 1))
			until = getdate(r.repeat_until) if r.repeat_until else end
			if d < start:  # jump to the first occurrence on/after start
				skip = -(-(start - d).days // step.days)
				d = d + step * skip
			occurrences = []
			while d < end and d <= until:
				occurrences.append(d)
				d += step
		for occ in occurrences:
			idx = (occ - start).days // 7
			if 0 <= idx < weeks:
				out.append(frappe._dict(project=r.project or "", week=idx, amt=value))
	return out
