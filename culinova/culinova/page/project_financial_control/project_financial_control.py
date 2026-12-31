# Copyright (c) 2026, Codes Soft and contributors
# For license information, please see license.txt

from collections import defaultdict
from functools import cached_property

import frappe
from frappe import _
from frappe.utils import date_diff, flt, today

ROLES = ("Accounts Manager", "Projects Manager", "System Manager")  # keep in sync with the Page roles
BUCKETS = ((30, "1-30"), (60, "31-60"), (90, "61-90"), (float("inf"), "90+"))
FLOW = ("actual_in", "actual_out", "forecast_in", "forecast_out")

# a journal entry belongs to a project when all of its tagged lines name the same one
JOURNAL_PROJECTS = """(select parent as name, min(project) as project from `tabJournal Entry Account`
	where docstatus = 1 and ifnull(project, '') != '' group by parent having count(distinct project) = 1)"""

# fieldname: (label, fieldtype[, options]) - the detail tables pick their columns from here
FIELDS = {
	"doctype": ("Type", "Data"),
	"name": ("Document", "Doc"),  # links to the row's own doctype
	"project": ("Project", "Link", "Project"),
	"project_name": ("Project Name", "Data"),
	"account": ("Account", "Link", "Account"),
	"party": ("Party", "Data"),
	"date": ("Date", "Date"),
	"due_date": ("Due Date", "Date"),
	"status": ("Status", "Data"),
	"mode_of_payment": ("Mode of Payment", "Data"),
	"category": ("Category", "Data"),
	"account_type": ("Type", "Data"),
	"bucket": ("Aging (Days)", "Data"),
	"period": ("Month", "Data"),
	"per_billed": ("Billed", "Percent"),
	"margin": ("Margin", "Percent"),
	"age": ("Invoice Age (Days)", "Int"),
	"overdue": ("Days Overdue", "Int"),
	"term": ("Payment Term", "Data"),
	"completion": ("Completion %", "Percent"),  # delivered / installed share of the milestone
	"payment": ("Payment %", "Percent"),  # collected share of the payment term's amount
	**{
		field: (label, "Currency")
		for field, label in {
			"amount": "Amount",
			"net": "Net Amount",
			"gross": "Total incl. Tax",
			"contract": "Contract Value",
			"actual": "Actual Cost",
			"committed": "Open POs",
			"estimated": "Estimates",
			"final_cost": "Est. Final Cost",
			"profit": "Expected Profit",
			"actual_in": "Actual In",
			"actual_out": "Actual Out",
			"forecast_in": "Forecast In",
			"forecast_out": "Forecast Out",
			"cumulative": "Cumulative",
			"deficit": "Deficit",
			"need": "Peak Funding Need",
			"balance": "Net Position",
			"outstanding": "Outstanding",
		}.items()
	},
}


def bucket(days_overdue):
	"""The aging bucket of an amount that is this many days past due ("" when it is not past due)."""
	return next(b for limit, b in BUCKETS if days_overdue <= limit) if days_overdue > 0 else ""


def received_by_order(orders):
	"""What has been received or settled for each of the sales `orders`: payment entries and journal entries
	against the order itself or against its invoices.

	A journal entry that applies a credit note moves no money, so it is left out.
	"""
	if not orders:
		return {}
	rows = frappe.db.sql(
		"""
		select x.so as name, sum(r.amount) as amount
		from (
			select ref.reference_doctype as dt, ref.reference_name as doc, ref.allocated_amount as amount
			from `tabPayment Entry Reference` ref
			join `tabPayment Entry` pe on pe.name = ref.parent and pe.docstatus = 1 and pe.payment_type = 'Receive'
			union all
			select jea.reference_type, jea.reference_name, jea.credit - jea.debit
			from `tabJournal Entry Account` jea
			join `tabJournal Entry` je on je.name = jea.parent and je.docstatus = 1
			where jea.party_type = 'Customer' and jea.reference_type in ('Sales Order', 'Sales Invoice')
				and not exists (
					select 1 from `tabJournal Entry Account` other
					join `tabSales Invoice` cn on cn.name = other.reference_name and cn.is_return = 1
					where other.parent = jea.parent and other.reference_type = 'Sales Invoice'
				)
		) r
		join (
			select name as so, name as doc, 'Sales Order' as dt from `tabSales Order` where name in %(orders)s
			union
			select distinct sales_order, parent, 'Sales Invoice' from `tabSales Invoice Item`
			where docstatus = 1 and sales_order in %(orders)s
		) x on x.dt = r.dt and x.doc = r.doc
		group by x.so""",
		{"orders": tuple(orders)},
		as_dict=True,
	)
	return {r.name: flt(r.amount) for r in rows}


def cols(*fields, **labels):
	"""Column definitions for the detail table; `labels` overrides the default label of a field.

	A project column is always followed by the project's name.
	"""
	out = []
	for field in [g for f in fields for g in ((f, "project_name") if f == "project" else (f,))]:
		label, fieldtype, *options = FIELDS[field]
		out.append(
			{
				"fieldname": field,
				"label": labels.get(field, label),
				"fieldtype": fieldtype,
				"options": options[0] if options else None,
			}
		)
	return out


def _roll(events, size=None):
	"""Net cash flow per day (or per month with size=7) with the running balance."""
	periods = {}
	for e in sorted(events, key=lambda e: e["date"]):
		p = periods.setdefault(e["date"][:size], dict.fromkeys(FLOW, 0))
		p[e["kind"]] += e["amount"]

	rows, balance = [], 0
	for period, p in periods.items():
		net = p["actual_in"] + p["forecast_in"] - p["actual_out"] - p["forecast_out"]
		balance += net
		rows.append({"period": period, **p, "net": net, "cumulative": balance})
	return rows


@frappe.whitelist()
def get_data(filters, card=None):
	"""Headline (value, count and, for the profit card, margin) of every card, or one card with its detail rows."""
	frappe.only_for(ROLES)
	ctx = Ctx(frappe.parse_json(filters), detail=bool(card))

	if card:
		data = ctx.card(card)
		for row in data["rows"]:
			if "project" in row:
				row["project_name"] = ctx.project_names.get(row["project"], "")
		return {**data, "currency": ctx.currency}

	cards = {}
	for key in CARDS:
		c = ctx.card(key)
		cards[key] = {k: c[k] for k in ("value", "count", "margin") if k in c}
	return {"currency": ctx.currency, "cards": cards}


class Ctx:
	"""One dashboard request: resolves the project scope once and caches the datasets the cards share.

	Money is in company currency. Revenue, cost and profit figures are net of tax;
	cash, receivables, payables and the contract value card are gross.
	"""

	def __init__(self, filters, detail=False):
		self.detail = detail  # a card's detail view also needs data the headline numbers don't (e.g. installation progress)
		self.today = today()
		self.company = (
			filters.get("company")
			or frappe.defaults.get_user_default("Company")
			or frappe.db.get_single_value("Global Defaults", "default_company")
		)
		if not self.company:
			frappe.throw(_("Please select a Company"))

		scope = {"company": self.company}
		if filters.get("customer"):
			scope["customer"] = filters["customer"]
		if filters.get("project"):
			scope["name"] = filters["project"]
		# purchases that name no project belong to no customer or project, only to the company as a whole
		self.company_wide = not (filters.get("customer") or filters.get("project"))
		projects = frappe.get_all("Project", filters=scope, fields=["name", "project_name"])
		self.project_names = {p.name: p.project_name for p in projects}
		self.projects = tuple(self.project_names)
		self.currency = frappe.get_cached_value("Company", self.company, "default_currency")
		# the "estimated additional cost" typed on the page; it belongs to the selected project
		self.estimate = flt(filters.get("estimate")) if filters.get("project") else 0

	def q(self, sql, **params):
		if "%(projects)s" in sql and not self.projects:
			return []
		params.update(projects=self.projects, today=self.today, company=self.company)
		return frappe.db.sql(sql, params, as_dict=True)

	def card(self, key):
		if key not in CARDS:
			frappe.throw(_("Unknown card: {0}").format(key))
		return getattr(self, f"card_{key}")()

	# -- datasets ------------------------------------------------------------

	@cached_property
	def orders(self):
		"""Submitted sales orders, leaving out any that a newer amendment has replaced."""
		return self.q("""
			select 'Sales Order' as doctype, name, project, customer_name as party,
				transaction_date as date, status, per_billed,
				base_grand_total as amount, base_net_total as net
			from `tabSales Order` so
			where docstatus = 1 and project in %(projects)s
				and not exists (
					select 1 from `tabSales Order` a where a.amended_from = so.name and a.docstatus < 2
				)
			order by transaction_date desc""")

	def _invoices(self, dt):
		party = "customer" if dt == "Sales Invoice" else "supplier"
		rows = self.q(
			f"""
			select %(dt)s as doctype, name, project, {party}_name as party, posting_date as date, return_against,
				coalesce(due_date, posting_date) as due_date,
				base_net_total as net, base_grand_total as gross,
				if(party_account_currency = currency, outstanding_amount * conversion_rate, outstanding_amount) as amount
			from `tab{dt}`
			where docstatus = 1 and project in %(projects)s
			order by posting_date desc""",
			dt=dt,
		)
		for r in rows:  # amount is the outstanding balance; negative overdue = days until due
			r.age = date_diff(self.today, r.date)
			r.overdue = date_diff(self.today, r.due_date)
			r.bucket = bucket(r.overdue)
		return rows

	@cached_property
	def sales_invoices(self):
		return self._invoices("Sales Invoice")

	@cached_property
	def purchase_invoices(self):
		return self._invoices("Purchase Invoice")

	@cached_property
	def receivables(self):
		"""Invoices with money still to collect, after any open return against them is taken off."""
		returns = defaultdict(float)
		for r in self.sales_invoices:
			if r.amount < 0 and r.return_against:
				returns[r.return_against] += r.amount
		out = []
		for r in self.sales_invoices:
			amount = r.amount + returns.get(r.name, 0)
			if r.amount > 0 and amount > 0.005:
				out.append(frappe._dict(r, amount=amount))
		return out

	@cached_property
	def payables(self):
		return [r for r in self.purchase_invoices if r.amount > 0]

	def _payments(self, ptype):
		"""Entries tagged with the project, plus entries allocated to the project's own invoices, orders or journal
		entries. Money refunded to a customer is taken off what was received.
		"""
		customer = ptype == "Receive"
		party_type, moved = ("Customer", "pe.base_received_amount") if customer else ("Supplier", "pe.base_paid_amount")
		docs = ("Sales Invoice", "Sales Order") if customer else ("Purchase Invoice", "Purchase Order")
		sources = [(dt, f"`tab{dt}`") for dt in docs] + [("Journal Entry", JOURNAL_PROJECTS)]

		def entries(payment_type, whole, share):
			"""`whole` is counted for an entry with a project, else `share` of each reference to a project document."""
			where = f"pe.docstatus = 1 and pe.payment_type = '{payment_type}' and pe.party_type = %(party_type)s"

			def select(project, amount):
				return (
					f"select 'Payment Entry' as doctype, pe.name, {project} as project, pe.party_name as party, "
					f"pe.posting_date as date, pe.mode_of_payment, {amount} as amount from `tabPayment Entry` pe"
				)

			return [f"{select('pe.project', whole)} where {where} and pe.project in %(projects)s"] + [
				f"{select('d.project', share)} "
				f"join `tabPayment Entry Reference` ref on ref.parent = pe.name "
				f"join (select parent, sum(allocated_amount) as total from `tabPayment Entry Reference` group by parent) t "
				f"on t.parent = pe.name "
				f"join {table} d on d.name = ref.reference_name "
				f"where ref.reference_doctype = '{dt}' and {where} "
				f"and ifnull(pe.project, '') = '' and d.project in %(projects)s"
				for dt, table in sources
			]

		# never count more than the entry itself moved (deductions can push the allocations above it)
		parts = entries(ptype, moved, f"ref.allocated_amount * case when t.total > {moved} then {moved} / t.total else 1 end")
		if customer:
			parts += entries("Pay", "-pe.base_paid_amount", "-abs(ref.allocated_amount)")
		return self.q(" union all ".join(parts) + " order by date desc", party_type=party_type)

	@cached_property
	def pay_in(self):
		return self._payments("Receive")

	@cached_property
	def pay_out(self):
		return self._payments("Pay")

	def _schedule(self, dt, general=False):
		"""Not-yet-invoiced value of open orders, spread over their payment-schedule rows.

		What is already billed, plus advances paid and not yet allocated, is consumed from the earliest rows.
		`general` takes the company's orders that name no project instead of the projects' orders.
		"""
		scope = "ifnull(o.project, '') = '' and o.company = %(company)s" if general else "o.project in %(projects)s"
		party, fallback = ("customer", "delivery_date") if dt == "Sales Order" else ("supplier", "schedule_date")
		rows = self.q(
			f"""
			select o.name, o.project, o.{party}_name as party, o.grand_total, o.per_billed, o.advance_paid,
				o.conversion_rate, coalesce(ps.due_date, o.{fallback}, o.transaction_date) as due_date,
				coalesce(ps.payment_amount, o.grand_total) as payment_amount
			from `tab{dt}` o
			left join `tabPayment Schedule` ps on ps.parent = o.name and ps.parenttype = %(dt)s
			where o.docstatus = 1 and o.status != 'Closed' and o.per_billed < 100 and {scope}
			order by o.name, due_date""",
			dt=dt,
		)
		covered, out = {}, []
		for r in rows:
			done = covered.get(r.name, flt(r.grand_total) * flt(r.per_billed) / 100 + flt(r.advance_paid))
			covered[r.name] = max(done - flt(r.payment_amount), 0)
			amount = max(flt(r.payment_amount) - done, 0) * flt(r.conversion_rate or 1)
			if amount > 0:
				out.append(
					frappe._dict(
						doctype=dt, name=r.name, project=r.project, party=r.party, due_date=r.due_date, amount=amount
					)
				)
		return out

	@cached_property
	def so_schedule(self):
		return self._schedule("Sales Order")

	@cached_property
	def po_schedule(self):
		return self._schedule("Purchase Order")

	@cached_property
	def general_po_schedule(self):
		"""Cash still to be paid on general (stock, overhead) orders: a commitment, but no project's cost yet."""
		return self._schedule("Purchase Order", general=True) if self.company_wide else []

	@cached_property
	def so_terms(self):
		"""Every payment-schedule row of the open sales orders, with its progress and payment status.

		Payments are checked against the sales order: everything received or settled for it (payment and journal
		entries against the order itself and against all its invoices) is spread over its rows in due-date order. `payment` is the paid
		share of a row. `completion` is the progress of the row's milestone, from its Payment Term Type:
		Delivery = the order's delivered share, Installation = installed qty of the ordered qty (other types
		have none). The status is Paid (all paid). A row with a milestone is judged by its completion: none done =
		Not Due; some done and nothing paid = Overdue; paid less than the done share = Partially Due; paid at
		least the done share = Partially Paid. An Advance row is Not Due until the order has an invoice or a
		delivery, then Overdue (Partially Due if part is paid). Any other row is judged by its due date: once
		passed Overdue (nothing paid) or Partially Due; before it Not Due or Partially Paid.
		Amounts are in company currency.
		"""
		rows = self.q("""
			select o.name, o.project, o.customer_name as party, o.transaction_date as date, o.per_delivered, o.per_billed,
				o.conversion_rate, coalesce(ps.due_date, o.delivery_date, o.transaction_date) as due_date,
				ps.payment_term, coalesce(ps.invoice_portion, 100) as invoice_portion,
				coalesce(ps.payment_amount, o.grand_total) as payment_amount, pt.payment_term_type
			from `tabSales Order` o
			left join `tabPayment Schedule` ps on ps.parent = o.name and ps.parenttype = 'Sales Order'
			left join `tabPayment Term` pt on pt.name = ps.payment_term
			where o.docstatus = 1 and o.status != 'Closed' and o.project in %(projects)s
				and not exists (select 1 from `tabSales Order` a where a.amended_from = o.name and a.docstatus < 2)
			order by o.name, due_date, ps.idx""")
		if not rows:
			return []

		received = received_by_order({r.name for r in rows})
		# installation progress is only shown in the detail view
		installation = tuple({r.name for r in rows if r.payment_term_type == "Installation"}) if self.detail else ()
		installed = {
			r.name: min(flt(r.installed) / flt(r.ordered) * 100, 100) if flt(r.ordered) else 0
			for r in (
				self.q(
					"""
					select i.parent as name, sum(i.qty) as ordered,
						(select sum(d.installed_qty) from `tabDelivery Note Item` d
							where d.docstatus = 1 and d.against_sales_order = i.parent) as installed
					from `tabSales Order Item` i
					where i.parent in %(orders)s
					group by i.parent""",
					orders=installation,
				)
				if installation
				else []
			)
		}

		out = []
		for r in rows:
			amount = flt(r.payment_amount) * flt(r.conversion_rate or 1)
			cleared = min(received.get(r.name, 0), amount)
			received[r.name] = received.get(r.name, 0) - cleared
			kind = r.payment_term_type
			days = date_diff(self.today, r.due_date)
			payment = cleared / amount * 100 if amount > 0.005 else 100
			# only these two milestones are tracked in ERPNext; other term types have no completion
			completion = {"Delivery": flt(r.per_delivered), "Installation": installed.get(r.name, 0)}.get(kind)
			if payment >= 99.9:
				status = "Paid"
			elif completion is not None:
				# what is owed follows the milestone: nothing is due until some of it is done, then the done
				# share must be paid (nothing paid = Overdue, less than the done share = Partially Due)
				if completion <= 0:
					status = "Partially Paid" if payment > 0 else "Not Due"
				elif payment <= 0:
					status = "Overdue"
				else:
					status = "Partially Due" if payment + 0.1 < completion else "Partially Paid"
			elif kind == "Advance":
				# an advance is owed once the work has begun: an invoice raised or goods delivered
				if flt(r.per_billed) > 0 or flt(r.per_delivered) > 0:
					status = "Partially Due" if payment > 0 else "Overdue"
				else:
					status = "Partially Paid" if payment > 0 else "Not Due"
			elif days > 0:  # no milestone: by the due date
				status = "Partially Due" if payment > 0 else "Overdue"
			else:
				status = "Partially Paid" if payment > 0 else "Not Due"
			out.append(
				frappe._dict(
					doctype="Sales Order",
					name=r.name,
					project=r.project,
					party=r.party,
					date=r.date,
					term=f"{round(flt(r.invoice_portion), 2):g}% {kind or r.payment_term or ''}".strip(),
					due_date=r.due_date,
					amount=amount,
					outstanding=max(amount - cleared, 0),
					overdue=days,  # negative = days until due
					bucket=bucket(days),
					completion=completion,
					payment=payment,
					status=_(status),
				)
			)
		return out

	@cached_property
	def loose_invoices(self):
		"""Receivable invoices that no open sales order accounts for: no order, or one that is closed or out of scope."""
		orders = tuple({t.name for t in self.so_terms})
		if not (orders and self.receivables):
			return self.receivables

		covered = {
			r.invoice
			for r in self.q(
				"""
				select distinct parent as invoice from `tabSales Invoice Item`
				where docstatus = 1 and parent in %(invoices)s and sales_order in %(orders)s""",
				invoices=tuple(r.name for r in self.receivables),
				orders=orders,
			)
		}
		return [r for r in self.receivables if r.name not in covered]

	@cached_property
	def commitments(self):
		"""Open purchase orders: net value not yet invoiced."""
		return self.q("""
			select 'Purchase Order' as doctype, name, project, supplier_name as party,
				transaction_date as date, base_net_total * (100 - per_billed) / 100 as amount
			from `tabPurchase Order`
			where docstatus = 1 and status != 'Closed' and per_billed < 100 and project in %(projects)s
			order by transaction_date desc""")

	@cached_property
	def estimates(self):
		if not (self.estimate and self.projects):
			return []
		return [
			frappe._dict(
				doctype="Estimate", name="", project=self.projects[0], party=_("Estimated additional cost"), date=None, amount=self.estimate
			)
		]

	@cached_property
	def stock_costs(self):
		"""Cost of stock a project consumed (delivered, sold from stock or issued) beyond what its own purchase
		invoices already carry for the same item: that quantity is already a cost and is not counted again.
		"""
		moves = []
		for voucher, item_table, party, condition in (
			("Delivery Note", "Delivery Note Item", "d.customer_name", ""),
			("Sales Invoice", "Sales Invoice Item", "d.customer_name", ""),
			("Stock Entry", "Stock Entry Detail", "''", "and d.purpose = 'Material Issue'"),
		):
			moves.append(f"""
				select sle.voucher_type as doctype, sle.voucher_no as name, sle.posting_date as date, sle.creation,
					coalesce(nullif(i.project, ''), d.project) as project, {party} as party, sle.item_code,
					it.item_group as category, -sle.actual_qty as qty, -sle.stock_value_difference as amount
				from `tabStock Ledger Entry` sle
				join `tab{voucher}` d on d.name = sle.voucher_no
				join `tabItem` it on it.name = sle.item_code
				left join `tab{item_table}` i on i.name = sle.voucher_detail_no
				where sle.voucher_type = '{voucher}' and sle.is_cancelled = 0 {condition}""")
		consumed = self.q(
			f"select * from ({' union all '.join(moves)}) m where project in %(projects)s order by date, creation"
		)
		if not consumed:
			return []

		# bought on the project's purchase invoices and not yet matched to a consumption
		bought = {
			(r.project, r.item_code): flt(r.qty)
			for r in self.q("""
				select coalesce(nullif(pii.project, ''), pi.project) as project, pii.item_code, sum(pii.stock_qty) as qty
				from `tabPurchase Invoice` pi
				join `tabPurchase Invoice Item` pii on pii.parent = pi.name
				where pi.docstatus = 1 and coalesce(nullif(pii.project, ''), pi.project) in %(projects)s
				group by coalesce(nullif(pii.project, ''), pi.project), pii.item_code""")
		}
		extra, out = defaultdict(float), {}
		for r in consumed:
			key, qty = (r.project, r.item_code), flt(r.qty)
			if qty > 0:
				covered = min(qty, max(bought.get(key, 0), 0))
				bought[key] = bought.get(key, 0) - covered
				counted = qty - covered
			else:  # a return first takes back what was counted here
				counted = -min(-qty, extra[key])
				bought[key] = bought.get(key, 0) - qty + counted
			if not counted:
				continue
			extra[key] += counted
			row = out.setdefault(
				(r.doctype, r.name, r.project, r.category),
				frappe._dict(
					doctype=r.doctype, name=r.name, project=r.project, date=r.date, party=r.party,
					category=r.category, amount=0,
				),
			)
			row.amount += flt(r.amount) * counted / qty
		return list(out.values())

	@cached_property
	def costs(self):
		"""Purchase invoices by item group, stock consumed that they do not cover, plus journal / expense-claim
		postings to expense accounts. A purchase line's own project wins over the invoice's.
		"""
		rows = self.q("""
			select 'Purchase Invoice' as doctype, pi.name, coalesce(nullif(pii.project, ''), pi.project) as project,
				pi.posting_date as date, pi.supplier_name as party, pii.item_group as category,
				sum(pii.base_net_amount) as amount
			from `tabPurchase Invoice` pi
			join `tabPurchase Invoice Item` pii on pii.parent = pi.name
			where pi.docstatus = 1 and coalesce(nullif(pii.project, ''), pi.project) in %(projects)s
			group by pi.name, coalesce(nullif(pii.project, ''), pi.project), pii.item_group
			union all
			select gle.voucher_type, gle.voucher_no, gle.project, min(gle.posting_date), '', gle.account,
				sum(gle.debit - gle.credit)
			from `tabGL Entry` gle
			join `tabAccount` acc on acc.name = gle.account and acc.root_type = 'Expense'
			where gle.is_cancelled = 0 and gle.voucher_type in ('Journal Entry', 'Expense Claim')
				and gle.project in %(projects)s
			group by gle.voucher_type, gle.voucher_no, gle.project, gle.account
			having sum(gle.debit - gle.credit) != 0""")
		return sorted(rows + self.stock_costs, key=lambda r: str(r.date), reverse=True)

	@cached_property
	def accounts(self):
		return self.q("""
			select acc.name as account, acc.account_type, sum(gle.debit - gle.credit) as amount
			from `tabAccount` acc
			join `tabGL Entry` gle on gle.account = acc.name
			where acc.company = %(company)s and acc.is_group = 0 and acc.account_type in ('Bank', 'Cash')
				and gle.is_cancelled = 0 and gle.posting_date <= %(today)s
			group by acc.name, acc.account_type
			order by amount desc""")

	@cached_property
	def events(self):
		"""Every actual and forecast cash movement. A forecast that is already late is expected today."""
		out = []

		def add(rows, kind, date="date"):
			for r in rows:
				d = str(r[date])
				out.append(
					{
						"project": r.project,
						"kind": kind,
						"amount": r.amount,
						"date": d if kind.startswith("actual") else max(d, self.today),
					}
				)

		add(self.pay_in, "actual_in")
		add(self.pay_out, "actual_out")
		add(self.receivables + self.so_schedule, "forecast_in", "due_date")
		add(self.payables + self.po_schedule, "forecast_out", "due_date")
		return out

	@cached_property
	def by_project(self):
		"""Contract value, cost and the resulting profit per project."""
		rows = defaultdict(lambda: dict.fromkeys(("contract", "actual", "committed", "estimated"), 0))
		# profit compares like with like, so the contract counts at its net (tax-free) value
		for key, data, field in (
			("contract", self.orders, "net"),
			("actual", self.costs, "amount"),
			("committed", self.commitments, "amount"),
			("estimated", self.estimates, "amount"),
		):
			for r in data:
				rows[r.project][key] += flt(r[field])

		out = []
		for project, v in rows.items():
			final = v["actual"] + v["committed"] + v["estimated"]
			profit = v["contract"] - final
			margin = profit / v["contract"] * 100 if v["contract"] else None
			out.append({"project": project, **v, "final_cost": final, "profit": profit, "margin": margin})
		return sorted(out, key=lambda r: -r["contract"])

	@cached_property
	def totals(self):
		t = {
			k: sum(r[k] for r in self.by_project)
			for k in ("contract", "actual", "committed", "estimated", "final_cost", "profit")
		}
		t["margin"] = t["profit"] / t["contract"] * 100 if t["contract"] else None
		return t

	# -- card builders -------------------------------------------------------

	@staticmethod
	def _card(rows, columns, key="amount", **extra):
		return {"value": sum(flt(r[key]) for r in rows), "count": len(rows), "rows": rows, "columns": columns, **extra}

	def _open(self, rows, party):
		return self._card(
			rows, cols("name", "date", "due_date", "party", "project", "amount", party=party, amount="Outstanding")
		)

	def _overdue(self, rows, party):
		rows = sorted((r for r in rows if r.overdue > 0), key=lambda r: -r.overdue)
		by_bucket = defaultdict(float)
		for r in rows:
			by_bucket[r.bucket] += r.amount
		return self._card(
			rows,
			cols(
				"name", "due_date", "party", "project", "amount", "overdue", "age", "bucket",
				party=party, amount="Outstanding",
			),
			summary=[(f"{bucket} days", by_bucket[bucket]) for _limit, bucket in BUCKETS],
		)

	def _upcoming(self, rows, scheduled, party):
		"""Invoices not yet due, plus the not-yet-invoiced part of open orders, by due date."""
		rows = sorted([r for r in rows if r.overdue < 0] + scheduled, key=lambda r: str(r.due_date))
		return self._card(rows, cols("doctype", "name", "due_date", "party", "project", "amount", party=party))

	# -- customer side -------------------------------------------------------

	def card_contract_value(self):
		return self._card(
			self.orders,
			cols(
				"name", "date", "party", "project", "status", "per_billed", "net", "amount",
				party="Customer", net="Net Amount", amount="Contract Value (Grand Total)",
			),
		)

	def card_invoiced_revenue(self):
		return self._card(
			self.sales_invoices,
			cols("name", "date", "party", "project", "net", "gross", party="Customer", net="Revenue (Net)"),
			key="net",
		)

	def card_cash_collected(self):
		return self._card(self.pay_in, cols("name", "date", "party", "project", "mode_of_payment", "amount", party="Customer"))

	def card_receivable_outstanding(self):
		return self._open(self.receivables, "Customer")

	def card_receivable_due(self):  # due date today or earlier
		return self._by_order(
			lambda days: days >= 0,
			("doctype", "name", "date", "due_date", "party", "project", "amount"),
			("term", "due_date", "amount", "outstanding", "completion", "payment", "status"),
			lambda r: str(r.due_date),
		)

	def card_receivable_overdue(self):  # due date already passed
		return self._by_order(
			lambda days: days > 0,
			("doctype", "name", "due_date", "party", "project", "amount", "overdue", "bucket"),
			("term", "due_date", "amount", "outstanding", "overdue", "bucket", "completion", "payment", "status"),
			lambda r: -r.overdue,
			aging=True,
		)

	def card_receivable_upcoming(self):  # due date still ahead
		return self._by_order(
			lambda days: days < 0,
			("doctype", "name", "due_date", "party", "project", "amount"),
			("term", "due_date", "amount", "outstanding", "completion", "payment", "status"),
			lambda r: str(r.due_date),
		)

	def _by_order(self, pick, columns, term_columns, sort, aging=False):
		"""Customer receivables, sales-order wise. An order is listed when it has an unpaid payment term that `pick`
		accepts (by days overdue) and only those terms are added up; all its terms are shown under it, the ones
		that are not counted (paid, or in another bucket) greyed. Invoices that no order accounts for stay plain rows."""
		orders = defaultdict(list)
		for t in self.so_terms:
			orders[t.name].append(t)
		counted = lambda t: t.outstanding > 0.005 and pick(t.overdue)
		loose = [r for r in self.loose_invoices if pick(r.overdue)]

		rows, by_bucket = list(loose), defaultdict(float)
		for r in loose:
			by_bucket[r.bucket] += r.amount
		for order, terms in orders.items():
			due = [t for t in terms if counted(t)]
			if not due:  # fully paid (or nothing in this bucket): the order is not part of this card
				continue
			oldest = max(t.overdue for t in due)
			rows.append(
				frappe._dict(
					doctype="Sales Order", name=order, date=due[0].date, party=due[0].party, project=due[0].project,
					due_date=due[0].due_date, amount=sum(t.outstanding for t in due), overdue=oldest, bucket=bucket(oldest),
					children=[
						{
							"title": "Payment Terms (greyed rows are not counted in the total)",
							"columns": cols(*term_columns, amount="Term Amount"),
							"rows": [
								frappe._dict(t, muted=not counted(t), overdue=t.overdue if t.overdue > 0 else None)  # days past due only
								for t in terms
							],
						}
					],
				)
			)
			for t in due:
				by_bucket[t.bucket] += t.outstanding

		extra = {"summary": [(f"{b} days", by_bucket[b]) for _limit, b in BUCKETS]} if aging else {}
		return self._card(sorted(rows, key=sort), cols(*columns, party="Customer", amount="Outstanding"), **extra)

	# -- supplier side -------------------------------------------------------

	def card_actual_costs(self):
		by_category = defaultdict(float)
		for r in self.costs:
			by_category[r.category] += flt(r.amount)
		top = sorted(by_category.items(), key=lambda kv: -abs(kv[1]))[:8]
		return self._card(
			self.costs,
			cols("doctype", "name", "date", "party", "category", "project", "amount", amount="Cost (Net)"),
			summary=top,
		)

	def card_supplier_payments(self):
		return self._card(self.pay_out, cols("name", "date", "party", "project", "mode_of_payment", "amount", party="Supplier"))

	def card_payable_outstanding(self):
		return self._open(self.payables, "Supplier")

	def card_payable_due(self):
		return self._open([r for r in self.payables if r.overdue >= 0], "Supplier")  # due date today or earlier

	def card_payable_overdue(self):
		return self._overdue(self.payables, "Supplier")

	def card_payable_upcoming(self):
		return self._upcoming(self.payables, self.po_schedule, "Supplier")

	# -- forecast and profit -------------------------------------------------

	def card_future_payments(self):
		rows = sorted(self.po_schedule + self.general_po_schedule, key=lambda r: str(r.due_date))
		return self._card(
			rows,
			cols("name", "due_date", "party", "project", "amount", party="Supplier", amount="Expected Payment"),
			summary=[
				("Project Orders", sum(r.amount for r in self.po_schedule)),
				("General Orders (no project)", sum(r.amount for r in self.general_po_schedule)),
			],
		)

	def card_cost_to_complete(self):
		t = self.totals
		return self._card(
			self.commitments + self.estimates,
			cols(
				"doctype", "name", "party", "project", "date", "amount",
				party="Supplier / Item", date="PO Date", amount="Remaining Cost (Net)",
			),
			summary=[
				("Actual Cost", t["actual"]),
				("Open PO Commitments", t["committed"]),
				("Estimates", t["estimated"]),
				("Estimated Final Cost", t["final_cost"]),
			],
		)

	def card_expected_profit(self):
		t = self.totals
		return self._card(
			self.by_project,
			cols(
				"project", "contract", "actual", "committed", "estimated", "final_cost", "profit", "margin",
				contract="Contract Value (Net)",
			),
			key="profit",
			summary=[
				("Contract Value (Net)", t["contract"]),
				("Estimated Final Cost", t["final_cost"]),
				("Expected Profit", t["profit"]),
				("Margin", t["margin"], "Percent"),
			],
			margin=t["margin"],
		)

	# -- cash ----------------------------------------------------------------

	def card_cash_flow(self):
		return self._card(
			_roll(self.events, 7), cols("period", *FLOW, "net", "cumulative", net="Net Cash Flow"), key="net"
		)

	def card_funding_gap(self):
		rows = [
			{**r, "date": r["period"], "deficit": -r["cumulative"]} for r in _roll(self.events) if r["cumulative"] < 0
		]
		peak = max(rows, key=lambda r: r["deficit"], default=None)
		card = self._card(
			rows,
			cols("date", "net", "cumulative", "deficit", net="Net Cash Flow", cumulative="Cash Balance"),
			key="deficit",
			summary=[
				("Peak Funding Need", peak["deficit"]),
				("Peak Date", peak["date"], "Date"),
				("First Deficit", rows[0]["date"], "Date"),
			]
			if peak
			else [],
		)
		card["value"] = peak["deficit"] if peak else 0
		return card

	def card_cash_position(self):
		return self._card(self.accounts, cols("account", "account_type", "amount", amount="Balance"))

	def card_cash_allocation(self):
		by_project = defaultdict(list)
		for e in self.events:
			by_project[e["project"]].append(e)

		rows = []
		for project, events in by_project.items():
			flow = _roll(events)
			rows.append(
				{
					"project": project,
					"need": max(0, -min(r["cumulative"] for r in flow)),
					"balance": flow[-1]["cumulative"],
				}
			)
		rows.sort(key=lambda r: -r["need"])

		liquidity = sum(a.amount for a in self.accounts)
		need = sum(r["need"] for r in rows)
		card = self._card(
			rows,
			cols("project", "need", "balance", balance="Net Position (incl. forecast)"),
			key="need",
			summary=[
				("Company Liquidity", liquidity),
				("Project Funding Needs", need),
				("Project Surpluses", sum(r["balance"] for r in rows if r["balance"] > 0)),
				("Headroom", liquidity - need),
			],
		)
		card["value"] = liquidity - need
		return card


CARDS = [name[5:] for name in vars(Ctx) if name.startswith("card_")]
