"""Monthly project cash flow: actual + forecast, per project. `get_project_cashflow` returns a plain dict so the
Project Cash Flow Forecast report, the Funding Gap report, dashboard cards and alerts all reuse it.

Actual (up to today, from Payment Entries, attributed as in get_payment_flows): in / out per month.
Forecast (from today; never in a past month):
  In   outstanding Sales Invoices by due date (overdue -> today + overdue_receipt_delay_days), split over item
       rows/projects + Planned inflow schedule lines.
  Out  outstanding Purchase Invoices by due date (overdue -> current month)
       + open PO commitments (uninvoiced share of the PO's payment schedule rows if it has any, else item schedule
         date + default_supplier_payment_days), reduced by Planned outflow lines that reference the PO
         (a line replaces the PO's commitment up to the line amount)
       + Planned outflow schedule lines
       + cost-to-complete estimates spread evenly over Expected From..To (default: the next
         default_estimate_spread_months months), shifted by default_supplier_payment_days.
Months run from the first actual cash movement (or the project's expected start date) to the current month plus
project_cashflow_horizon_months - 1. Cash figures are gross, in company currency.
"""

import calendar
from datetime import date, timedelta

import frappe
from frappe.query_builder.functions import IfNull, Sum
from frappe.utils import add_days, add_months, cint, flt, getdate, today
from pypika.terms import Case

from culinova.utils.common import AddDays, DateFormat, get_settings, item_project
from culinova.utils.project_financials import get_payment_flows
from culinova.utils.project_receivables import invoice_allocation
from culinova.utils.project_schedule import get_planned_lines_by_month

UNASSIGNED = "Unassigned"
ACTUAL_IN, ACTUAL_OUT, FORECAST_IN, FORECAST_OUT = 0, 1, 2, 3


def month_str(d):
	return d.strftime("%Y-%m")


def months_range(first, last):
	"""['YYYY-MM', ...] from first to last inclusive (both 'YYYY-MM')."""
	out = []
	cur = getdate(first + "-01")
	end = getdate(last + "-01")
	while cur <= end:
		out.append(month_str(cur))
		cur = getdate(add_months(cur, 1))
	return out


def get_project_cashflow(company, project=None):
	s = get_settings()
	today_ = getdate(today())
	cur_month = month_str(today_)
	last_month = month_str(getdate(add_months(today_.replace(day=1), cint(s.project_cashflow_horizon_months) - 1)))

	data = {}  # project -> month -> [actual_in, actual_out, forecast_in, forecast_out]
	first_actual = {}  # project -> first month with an actual movement

	def add(proj, month, idx, amount):
		proj = proj or UNASSIGNED
		if project and proj != project:
			return
		if not month:
			return
		if idx >= FORECAST_IN and month < cur_month:
			month = cur_month  # a forecast is never in the past
		if month > last_month:
			return
		data.setdefault(proj, {}).setdefault(month, [0.0, 0.0, 0.0, 0.0])[idx] += flt(amount)
		if idx < FORECAST_IN and (proj not in first_actual or month < first_actual[proj]):
			first_actual[proj] = month

	# 1. Actual cash to date
	for f in get_payment_flows(company, None, str(today_), period="Month", project=project):
		add(f["project"], f["period"], ACTUAL_IN if f["category"] == "inflow" else ACTUAL_OUT, f["amount"])

	# 2. Forecast from outstanding invoices
	for doctype, idx in (("Sales Invoice", FORECAST_IN), ("Purchase Invoice", FORECAST_OUT)):
		a = invoice_allocation(doctype, company)
		if doctype == "Sales Invoice":
			when = Case().when(a.due < str(today_), AddDays(str(today_), cint(s.overdue_receipt_delay_days))).else_(a.due)
		else:
			when = Case().when(a.due < str(today_), str(today_)).else_(a.due)
		month = DateFormat(when, "%Y-%m")
		rows = (
			a.q.select(a.project.as_("project"), month.as_("month"), Sum(a.amount).as_("amt"))
			.groupby(a.project, month)
			.run(as_dict=True)
		)
		for r in rows:
			add(r.project, r.month, idx, r.amt)

	# 3. Planned schedule lines
	covered = {}  # purchase order -> amount covered by Planned outflow lines
	for r in get_planned_lines_by_month(company, project):
		if r.direction == "Inflow":
			add(r.project, r.month, FORECAST_IN, r.amt)
		else:
			add(r.project, r.month, FORECAST_OUT, r.amt)
			if r.purchase_order:
				covered[r.purchase_order] = covered.get(r.purchase_order, 0.0) + flt(r.amt)

	# 4. Open PO commitments, netted against Planned outflow lines that reference the PO
	po_rows = _po_commitment_rows(company, s)
	po_totals = {}
	for r in po_rows:  # one row per PO x project x month
		po_totals[r.po] = po_totals.get(r.po, 0.0) + flt(r.amt)
	for r in po_rows:
		total = po_totals[r.po]
		cover = min(covered.get(r.po, 0.0), total) if total > 0 else 0.0
		factor = (total - cover) / total if total > 0 else 1.0
		add(r.project, r.month, FORECAST_OUT, flt(r.amt) * factor)

	# 5. Cost-to-complete estimates, spread over their expected dates
	for ln in _estimate_lines(company, project):
		for month, amount in _spread(
			flt(ln.estimate_to_complete),
			ln.expected_from,
			ln.expected_to,
			cint(s.default_supplier_payment_days),
			cint(s.default_estimate_spread_months) or 3,
			today_,
		).items():
			add(ln.parent, month, FORECAST_OUT, amount)

	# Series
	starts = {}
	if data:
		for p in frappe.get_all(
			"Project", filters={"company": company, "name": ("in", list(data))}, fields=["name", "expected_start_date"]
		):
			if p.expected_start_date:
				starts[p.name] = month_str(getdate(p.expected_start_date))

	projects, firsts = {}, []
	for proj, by_month in data.items():
		first = first_actual.get(proj) or starts.get(proj) or cur_month
		first = min(first, cur_month)
		firsts.append(first)
		projects[proj] = {"first_month": first, "rows": _rows(months_range(first, last_month), by_month)}

	all_by_month = {}
	for by_month in data.values():
		for m, vals in by_month.items():
			tot = all_by_month.setdefault(m, [0.0, 0.0, 0.0, 0.0])
			for i in range(4):
				tot[i] += vals[i]
	first_all = min(firsts) if firsts else cur_month

	return {
		"currency": frappe.get_cached_value("Company", company, "default_currency"),
		"today": today_,
		"current_month": cur_month,
		"last_month": last_month,
		"projects": projects,
		"all": {"first_month": first_all, "rows": _rows(months_range(first_all, last_month), all_by_month)},
	}


def analyse(rows):
	"""Deficit analysis of a monthly series: first deficit, peak funding need and end position."""
	first = None
	peak, peak_month = 0.0, ""
	for r in rows:
		cum = r["cumulative"]
		if cum < 0 and first is None:
			first = (r["month"], -cum)
		if -cum > peak:
			peak, peak_month = -cum, r["month"]
	return {
		"first_deficit_month": first[0] if first else "",
		"deficit_at_first": first[1] if first else 0.0,
		"peak_need": peak,
		"peak_month": peak_month,
		"end_position": rows[-1]["cumulative"] if rows else 0.0,
	}


# --------------------------------------------------------------------------- pieces


def _rows(months, by_month):
	out, cum = [], 0.0
	for m in months:
		ai, ao, fi, fo = by_month.get(m, (0.0, 0.0, 0.0, 0.0))
		net = ai - ao + fi - fo
		cum += net
		out.append(
			{
				"month": m,
				"actual_in": ai,
				"actual_out": ao,
				"forecast_in": fi,
				"forecast_out": fo,
				"net": net,
				"cumulative": cum,
			}
		)
	return out


def _po_commitment_rows(company, s):
	"""Uninvoiced share of open POs by PO x project x month (gross cash, company currency)."""
	po = frappe.qb.DocType("Purchase Order")
	it = frappe.qb.DocType("Purchase Order Item")
	ps = frappe.qb.DocType("Payment Schedule")
	project = item_project(it, po)
	share = Case().when(po.base_net_total != 0, it.base_net_amount / po.base_net_total).else_(0)
	unbilled = (100 - po.per_billed) / 100

	def base(q):
		return (
			q.where(po.docstatus == 1)
			.where(po.company == company)
			.where(po.per_billed < 100)
			.where(po.status.notin(["Closed", "Cancelled"]))
		)

	items_join = (it.parent == po.name) & (it.parenttype == "Purchase Order")

	# With a payment schedule: each schedule row, uninvoiced share, split over item rows.
	month1 = DateFormat(ps.due_date, "%Y-%m")
	q1 = base(
		frappe.qb.from_(po)
		.join(it)
		.on(items_join)
		.join(ps)
		.on((ps.parent == po.name) & (ps.parenttype == "Purchase Order"))
	)
	with_schedule = (
		q1.select(
			po.name.as_("po"),
			project.as_("project"),
			month1.as_("month"),
			Sum(ps.payment_amount * po.conversion_rate * unbilled * share).as_("amt"),
		)
		.groupby(po.name, project, month1)
		.run(as_dict=True)
	)

	# Without: grand total uninvoiced share at item schedule date + supplier payment days.
	scheduled = frappe.qb.from_(ps).select(ps.parent).where(ps.parenttype == "Purchase Order")
	when2 = AddDays(
		IfNull(IfNull(it.schedule_date, po.schedule_date), po.transaction_date),
		cint(s.default_supplier_payment_days),
	)
	month2 = DateFormat(when2, "%Y-%m")
	q2 = base(frappe.qb.from_(po).join(it).on(items_join)).where(po.name.notin(scheduled))
	without_schedule = (
		q2.select(
			po.name.as_("po"),
			project.as_("project"),
			month2.as_("month"),
			Sum(po.base_grand_total * unbilled * share).as_("amt"),
		)
		.groupby(po.name, project, month2)
		.run(as_dict=True)
	)
	return with_schedule + without_schedule


def _estimate_lines(company, project=None):
	"""Cost-to-complete lines with an estimate (a handful of manual rows per project, not ledger data)."""
	ln = frappe.qb.DocType("Culinova Cost Forecast Line")
	p = frappe.qb.DocType("Project")
	q = (
		frappe.qb.from_(ln)
		.join(p)
		.on(p.name == ln.parent)
		.select(ln.parent, ln.estimate_to_complete, ln.expected_from, ln.expected_to)
		.where(ln.parenttype == "Project")
		.where(ln.estimate_to_complete > 0)
		.where(p.company == company)
	)
	if project:
		q = q.where(ln.parent == project)
	return q.run(as_dict=True)


def _spread(amount, start, end, lag_days, spread_months, today_):
	"""Spread an amount evenly per day over start..end (shifted by lag_days), summed by month: {'YYYY-MM': amount}."""
	first = getdate(start) if start else today_
	last = getdate(end) if end else add_days(getdate(add_months(first, spread_months)), -1)
	if last < first:
		last = first
	first, last = getdate(add_days(first, lag_days)), getdate(add_days(last, lag_days))
	total_days = (last - first).days + 1
	out, cur = {}, first
	while cur <= last:
		month_end = date(cur.year, cur.month, calendar.monthrange(cur.year, cur.month)[1])
		seg_end = min(last, month_end)
		days = (seg_end - cur).days + 1
		key = month_str(cur)
		out[key] = out.get(key, 0.0) + amount * days / total_days
		cur = seg_end + timedelta(days=1)
	return out
