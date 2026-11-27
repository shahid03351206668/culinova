"""Project Tagging Coverage

Shows what share of POs, SOs, invoices, payments and journals carry a Project.
Everything is computed at run time with aggregate queries (no per-document loops).

Bucket codes used throughout:
	T  tagged       (header Project set, or every item/account row tagged;
	                 for Payment Entry: header Project set)
	V  via invoices (Payment Entry only: no header Project, but every referenced
	                 invoice/order has one)
	P  partial      (some, but not all, item/account/reference rows tagged)
	U  untagged
"""

import frappe
from frappe import _
from frappe.query_builder.functions import Count, IfNull, Sum
from frappe.utils import flt
from pypika import CustomFunction, Order
from pypika.functions import Abs
from pypika.terms import Case

DateFormat = CustomFunction("DATE_FORMAT", ["date", "fmt"])

# Display order. GL Entry is the summary row and always last.
DOCUMENTS = [
	"Purchase Order",
	"Purchase Receipt",
	"Sales Order",
	"Purchase Invoice",
	"Sales Invoice",
	"Payment Entry",
	"Journal Entry",
	"GL Entry",
]
# Shown as its own row after GL Entry, only when Culinova Settings lists overhead accounts.
OVERHEAD_ROW = "GL Overhead"

VIEW_SUMMARY = "Coverage Summary"
VIEW_WORKLIST = "Untagged Worklist"
VIEW_BY_ACCOUNT = "Untagged GL by Account"

def _bucket_label(code):
	return {
		"T": _("Tagged"),
		"V": _("Tagged via Invoices"),
		"P": _("Partially Tagged"),
		"U": _("Untagged"),
	}[code]

DRILL_LIMIT = 1000


def execute(filters=None):
	filters = frappe._dict(filters or {})
	filters.view = filters.view or VIEW_SUMMARY
	_validate(filters)

	excluded = _excluded_voucher_types()
	filters.overhead = _overhead_accounts()
	currency = frappe.get_cached_value("Company", filters.company, "default_currency")
	message = _message(excluded, filters.overhead)

	if filters.view == VIEW_BY_ACCOUNT:
		return _account_columns(), _gl_by_account(filters, excluded, currency), message
	if filters.view == VIEW_WORKLIST:
		return _drill_columns(), _drill_data(filters, excluded, currency), message

	by_month = filters.group_by == "Month"
	data = []
	for doctype in DOCUMENTS + ([OVERHEAD_ROW] if filters.overhead else []):
		base = _BUILDERS[doctype](filters, excluded)
		select = [base["bucket"].as_("bucket"), Count("*").as_("cnt"), Sum(base["value"]).as_("val")]
		group_by = [base["bucket"]]
		if by_month:
			month = DateFormat(base["date"], "%Y-%m")
			select.append(month.as_("month"))
			group_by.append(month)

		result = base["q"].select(*select).groupby(*group_by).run(as_dict=True)
		data.extend(_to_rows(doctype, result, by_month, currency))

	return _summary_columns(by_month), data, message, (None if by_month else _chart(data))


# --------------------------------------------------------------------------- setup


def _validate(filters):
	if not filters.company:
		frappe.throw(_("Company is required"))
	if not (filters.from_date and filters.to_date):
		frappe.throw(_("From Date and To Date are required"))
	if filters.from_date > filters.to_date:
		frappe.throw(_("From Date cannot be after To Date"))
	if filters.view == VIEW_WORKLIST and filters.document_type not in DOCUMENTS:
		frappe.throw(_("Select a Document Type to list untagged documents"))


def _excluded_voucher_types():
	settings = frappe.get_single("Culinova Settings")
	return [d.voucher_type for d in settings.get("excluded_voucher_types") or [] if d.voucher_type]


def _overhead_accounts():
	"""Account names listed in Culinova Settings, with every descendant of any listed group."""
	settings = frappe.get_single("Culinova Settings")
	listed = [d.account for d in settings.get("overhead_accounts") or [] if d.account]
	if not listed:
		return []

	ranges = frappe.get_all("Account", filters={"name": ("in", listed)}, fields=["lft", "rgt"])
	acc = frappe.qb.DocType("Account")
	condition = None
	for r in ranges:  # one iteration per listed account, not per document
		c = (acc.lft >= r.lft) & (acc.rgt <= r.rgt)
		condition = c if condition is None else condition | c
	if condition is None:
		return []
	return frappe.qb.from_(acc).select(acc.name).where(condition).run(pluck="name")


def _message(excluded, overhead):
	msg = _(
		"Cancelled documents, Internal Transfer payments, Is Opening documents and Journal Entries "
		"of these voucher types are excluded: {0}. Edit the list in Culinova Settings."
	).format(", ".join(excluded) if excluded else _("none"))
	if overhead:
		msg += " " + _(
			"{0} overhead accounts (Culinova Settings) are left out of the GL Entry and Journal Entry "
			"coverage and shown on their own row. Invoice and order coverage is not adjusted for them."
		).format(len(overhead))
	return msg


def _set(field):
	return IfNull(field, "") != ""


def _common(q, table, date_field, filters, opening=True):
	q = (
		q.where(table.company == filters.company)
		.where(date_field >= filters.from_date)
		.where(date_field <= filters.to_date)
		.where(table.docstatus.isin([0, 1] if filters.include_drafts else [1]))
	)
	if opening:
		q = q.where(IfNull(table.is_opening, "No") != "Yes")
	return q


# --------------------------------------------------------------------------- builders
# Each builder returns {"q", "bucket", "value", "date", "name", "party", "doctype"}
# where q is an un-selected query with all joins and filters applied.


def _orders_and_invoices(doctype, item_doctype, date_field, party_field, opening):
	def build(filters, excluded):
		h = frappe.qb.DocType(doctype)
		it = frappe.qb.DocType(item_doctype)

		items = (
			frappe.qb.from_(it)
			.select(
				it.parent,
				Count("*").as_("n"),
				Sum(Case().when(_set(it.project), 1).else_(0)).as_("t"),
			)
			.where(it.parenttype == doctype)
			.groupby(it.parent)
		).as_("item_agg")

		date = getattr(h, date_field)
		q = frappe.qb.from_(h).left_join(items).on(items.parent == h.name)
		q = _common(q, h, date, filters, opening=opening)

		bucket = (
			Case()
			.when(_set(h.project), "T")
			.when((items.n > 0) & (items.t == items.n), "T")
			.when(items.t > 0, "P")
			.else_("U")
		)
		return {
			"q": q,
			"bucket": bucket,
			"value": Abs(h.base_grand_total),
			"date": date,
			"name": h.name,
			"party": getattr(h, party_field),
			"doctype": None,
		}

	return build


def _payment_entry(filters, excluded):
	pe = frappe.qb.DocType("Payment Entry")
	ref = frappe.qb.DocType("Payment Entry Reference")
	pi = frappe.qb.DocType("Purchase Invoice")
	si = frappe.qb.DocType("Sales Invoice")
	po = frappe.qb.DocType("Purchase Order")
	so = frappe.qb.DocType("Sales Order")

	ref_has_project = _set(pi.project) | _set(si.project) | _set(po.project) | _set(so.project)
	refs = (
		frappe.qb.from_(ref)
		.left_join(pi)
		.on((ref.reference_doctype == "Purchase Invoice") & (pi.name == ref.reference_name))
		.left_join(si)
		.on((ref.reference_doctype == "Sales Invoice") & (si.name == ref.reference_name))
		.left_join(po)
		.on((ref.reference_doctype == "Purchase Order") & (po.name == ref.reference_name))
		.left_join(so)
		.on((ref.reference_doctype == "Sales Order") & (so.name == ref.reference_name))
		.select(
			ref.parent,
			Count("*").as_("n"),
			Sum(Case().when(ref_has_project, 1).else_(0)).as_("t"),
		)
		.where(ref.parenttype == "Payment Entry")
		.groupby(ref.parent)
	).as_("ref_agg")

	q = frappe.qb.from_(pe).left_join(refs).on(refs.parent == pe.name)
	q = _common(q, pe, pe.posting_date, filters).where(pe.payment_type != "Internal Transfer")

	bucket = (
		Case()
		.when(_set(pe.project), "T")
		.when((refs.n > 0) & (refs.t == refs.n), "V")
		.when(refs.t > 0, "P")
		.else_("U")
	)
	value = Abs(
		Case()
		.when(pe.payment_type == "Pay", pe.base_paid_amount)
		.else_(pe.base_received_amount)
	)
	return {
		"q": q,
		"bucket": bucket,
		"value": value,
		"date": pe.posting_date,
		"name": pe.name,
		"party": pe.party,
		"doctype": None,
	}


def _journal_entry(filters, excluded):
	"""Tagged = every row on a Profit and Loss account has a Project. Journals with no P&L
	row (e.g. bank-to-bank) are not applicable and drop out via the inner join."""
	je = frappe.qb.DocType("Journal Entry")
	ja = frappe.qb.DocType("Journal Entry Account")
	acc = frappe.qb.DocType("Account")

	rows = (
		frappe.qb.from_(ja)
		.join(acc)
		.on(acc.name == ja.account)
		.select(
			ja.parent,
			Count("*").as_("n"),
			Sum(Case().when(_set(ja.project), 1).else_(0)).as_("t"),
			Sum(ja.debit + ja.credit).as_("amt"),
		)
		.where((ja.parenttype == "Journal Entry") & (acc.report_type == "Profit and Loss"))
		.groupby(ja.parent)
	)
	overhead = filters.get("overhead")
	if overhead:
		rows = rows.where(ja.account.notin(overhead))
	rows = rows.as_("row_agg")

	q = frappe.qb.from_(je).join(rows).on(rows.parent == je.name)
	q = _common(q, je, je.posting_date, filters)
	if excluded:
		q = q.where(je.voucher_type.notin(excluded))

	bucket = (
		Case()
		.when(rows.t == rows.n, "T")
		.when(rows.t > 0, "P")
		.else_("U")
	)
	return {
		"q": q,
		"bucket": bucket,
		"value": rows.amt,
		"date": je.posting_date,
		"name": je.name,
		"party": je.voucher_type,
		"doctype": None,
	}


def _gl_builder(overhead_mode):
	"""Profit and Loss GL rows, tagged vs untagged, by value (debit + credit).

	overhead_mode: "exclude" (coverage row), "only" (overhead row) or "all" (by-account view).
	"""

	def build(filters, excluded):
		gl = frappe.qb.DocType("GL Entry")
		acc = frappe.qb.DocType("Account")

		q = (
			frappe.qb.from_(gl)
			.join(acc)
			.on(acc.name == gl.account)
			.where(acc.report_type == "Profit and Loss")
			.where(gl.is_cancelled == 0)
			.where(IfNull(gl.is_opening, "No") != "Yes")
			.where(gl.voucher_type != "Period Closing Voucher")
			.where(gl.company == filters.company)
			.where(gl.posting_date >= filters.from_date)
			.where(gl.posting_date <= filters.to_date)
		)

		overhead = filters.get("overhead") or []
		if overhead_mode == "exclude" and overhead:
			q = q.where(gl.account.notin(overhead))
		elif overhead_mode == "only":
			q = q.where(gl.account.isin(overhead or [""]))

		if excluded:
			# Drop GL rows posted by Journal Entries of an excluded voucher type.
			jx = frappe.qb.DocType("Journal Entry")
			q = (
				q.left_join(jx)
				.on((gl.voucher_type == "Journal Entry") & (jx.name == gl.voucher_no) & jx.voucher_type.isin(excluded))
				.where(jx.name.isnull())
			)

		bucket = Case().when(_set(gl.project), "T").else_("U")
		return {
			"q": q,
			"bucket": bucket,
			"value": gl.debit + gl.credit,
			"date": gl.posting_date,
			"name": gl.voucher_no,
			"party": gl.account,
			"doctype": gl.voucher_type,
			"gl": gl,
			"acc": acc,
		}

	return build


_BUILDERS = {
	"Purchase Order": _orders_and_invoices("Purchase Order", "Purchase Order Item", "transaction_date", "supplier", False),
	"Purchase Receipt": _orders_and_invoices("Purchase Receipt", "Purchase Receipt Item", "posting_date", "supplier", False),
	"Sales Order": _orders_and_invoices("Sales Order", "Sales Order Item", "transaction_date", "customer", False),
	"Purchase Invoice": _orders_and_invoices("Purchase Invoice", "Purchase Invoice Item", "posting_date", "supplier", True),
	"Sales Invoice": _orders_and_invoices("Sales Invoice", "Sales Invoice Item", "posting_date", "customer", True),
	"Payment Entry": _payment_entry,
	"Journal Entry": _journal_entry,
	"GL Entry": _gl_builder("exclude"),
	OVERHEAD_ROW: _gl_builder("only"),
}


# --------------------------------------------------------------------------- summary mode


def _to_rows(doctype, result, by_month, currency):
	"""Fold the grouped SQL result (bucket[, month] -> count, value) into report rows."""
	groups = {}
	for r in result:
		key = r.get("month") if by_month else None
		g = groups.setdefault(key, {b: [0, 0.0] for b in "TVPU"})
		g[r.bucket][0] += r.cnt or 0
		g[r.bucket][1] += flt(r.val)

	label = {
		"GL Entry": _("GL Entry (P&L accounts)"),
		OVERHEAD_ROW: _("GL Entry - overhead accounts (excluded from coverage)"),
	}.get(doctype) or _(doctype)
	rows = []
	for key in sorted(groups, key=lambda k: k or ""):
		g = groups[key]
		total = sum(v[0] for v in g.values())
		total_value = sum(v[1] for v in g.values())
		tagged = g["T"][0] + g["V"][0]
		tagged_value = g["T"][1] + g["V"][1]
		rows.append(
			{
				"label": label,
				"month": key,
				"total": total,
				"tagged": g["T"][0],
				"tagged_via": g["V"][0],
				"partial": g["P"][0],
				"untagged": g["U"][0],
				"pct_count": (tagged / total * 100) if total else 0,
				"total_value": total_value,
				"tagged_value": tagged_value,
				"pct_value": (tagged_value / total_value * 100) if total_value else 0,
				"currency": currency,
				"is_overhead": doctype == OVERHEAD_ROW,
			}
		)
	if not rows:
		rows.append(_empty_row(label, currency))
	return rows


def _empty_row(label, currency):
	return {
		"label": label,
		"total": 0,
		"tagged": 0,
		"tagged_via": 0,
		"partial": 0,
		"untagged": 0,
		"pct_count": 0,
		"total_value": 0,
		"tagged_value": 0,
		"pct_value": 0,
		"currency": currency,
	}


def _summary_columns(by_month):
	columns = [{"fieldname": "label", "label": _("Document"), "fieldtype": "Data", "width": 190}]
	if by_month:
		columns.append({"fieldname": "month", "label": _("Month"), "fieldtype": "Data", "width": 90})
	columns += [
		{"fieldname": "total", "label": _("Total"), "fieldtype": "Int", "width": 80},
		{"fieldname": "tagged", "label": _("Tagged (Header / All Rows)"), "fieldtype": "Int", "width": 140},
		{"fieldname": "tagged_via", "label": _("Tagged via Invoices"), "fieldtype": "Int", "width": 130},
		{"fieldname": "partial", "label": _("Partially Tagged"), "fieldtype": "Int", "width": 120},
		{"fieldname": "untagged", "label": _("Untagged"), "fieldtype": "Int", "width": 90},
		{"fieldname": "pct_count", "label": _("% Tagged (Count)"), "fieldtype": "Percent", "width": 120},
		{"fieldname": "total_value", "label": _("Total Value"), "fieldtype": "Currency", "options": "currency", "width": 140},
		{"fieldname": "tagged_value", "label": _("Tagged Value"), "fieldtype": "Currency", "options": "currency", "width": 140},
		{"fieldname": "pct_value", "label": _("% Tagged (Value)"), "fieldtype": "Percent", "width": 120},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]
	return columns


def _chart(data):
	data = [d for d in data if not d.get("is_overhead")]
	return {
		"data": {
			"labels": [d["label"] for d in data],
			"datasets": [
				{"name": _("% Tagged (Count)"), "values": [flt(d["pct_count"], 1) for d in data]},
				{"name": _("% Tagged (Value)"), "values": [flt(d["pct_value"], 1) for d in data]},
			],
		},
		"type": "bar",
		"fieldtype": "Percent",
	}


# --------------------------------------------------------------------------- drill-down mode


def _drill_columns():
	return [
		{"fieldname": "doctype", "label": _("Document Type"), "fieldtype": "Link", "options": "DocType", "width": 150},
		{"fieldname": "name", "label": _("Document"), "fieldtype": "Dynamic Link", "options": "doctype", "width": 190},
		{"fieldname": "date", "label": _("Date"), "fieldtype": "Date", "width": 100},
		{"fieldname": "party", "label": _("Party / Voucher Type / Account"), "fieldtype": "Data", "width": 220},
		{"fieldname": "status", "label": _("Tagging Status"), "fieldtype": "Data", "width": 130},
		{"fieldname": "value", "label": _("Value"), "fieldtype": "Currency", "options": "currency", "width": 140},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


def _drill_data(filters, excluded, currency):
	doctype = filters.document_type
	base = _BUILDERS[doctype](filters, excluded)

	select = [
		base["name"].as_("name"),
		base["date"].as_("date"),
		base["party"].as_("party"),
		base["bucket"].as_("bucket"),
		base["value"].as_("value"),
	]
	if base["doctype"] is not None:
		select.append(base["doctype"].as_("doctype"))

	q = base["q"].select(*select).where(base["bucket"].isin(["P", "U"]))
	min_value = flt(filters.min_value)
	if min_value > 0:
		q = q.where(base["value"] >= min_value)

	rows = (
		q.orderby(base["value"], order=Order.desc)
		.orderby(base["date"], order=Order.desc)
		.limit(DRILL_LIMIT + 1)
		.run(as_dict=True)
	)

	if len(rows) > DRILL_LIMIT:
		rows = rows[:DRILL_LIMIT]
		frappe.msgprint(
			_("Showing the {0} largest untagged documents. Raise Minimum Value or narrow the dates to see others.").format(
				DRILL_LIMIT
			),
			indicator="orange",
			alert=True,
		)

	for r in rows:
		r.setdefault("doctype", doctype)
		r["status"] = _bucket_label(r.pop("bucket"))
		r["currency"] = currency
	return rows


# --------------------------------------------------------------------------- untagged GL by account


def _account_columns():
	return [
		{"fieldname": "account", "label": _("Account"), "fieldtype": "Link", "options": "Account", "width": 300},
		{"fieldname": "root_type", "label": _("Root Type"), "fieldtype": "Data", "width": 90},
		{"fieldname": "overhead", "label": _("Overhead"), "fieldtype": "Data", "width": 80},
		{"fieldname": "untagged_count", "label": _("Untagged Entries"), "fieldtype": "Int", "width": 120},
		{"fieldname": "untagged_value", "label": _("Untagged Value"), "fieldtype": "Currency", "options": "currency", "width": 150},
		{"fieldname": "tagged_value", "label": _("Tagged Value"), "fieldtype": "Currency", "options": "currency", "width": 150},
		{"fieldname": "pct_value", "label": _("% Tagged (Value)"), "fieldtype": "Percent", "width": 120},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


def _gl_by_account(filters, excluded, currency):
	"""Untagged P&L GL value per account, largest first. Overhead accounts are included and flagged."""
	base = _gl_builder("all")(filters, excluded)
	gl, acc = base["gl"], base["acc"]

	amount = gl.debit + gl.credit
	untagged_count = Sum(Case().when(_set(gl.project), 0).else_(1))
	untagged_value = Sum(Case().when(_set(gl.project), 0).else_(amount))
	tagged_value = Sum(Case().when(_set(gl.project), amount).else_(0))

	rows = (
		base["q"]
		.select(
			gl.account,
			acc.root_type,
			untagged_count.as_("untagged_count"),
			untagged_value.as_("untagged_value"),
			tagged_value.as_("tagged_value"),
		)
		.groupby(gl.account, acc.root_type)
		.having(untagged_count > 0)
		.orderby(untagged_value, order=Order.desc)
		.run(as_dict=True)
	)

	overhead = set(filters.get("overhead") or [])
	for r in rows:
		total = flt(r.untagged_value) + flt(r.tagged_value)
		r["overhead"] = _("Yes") if r.account in overhead else _("No")
		r["pct_value"] = (flt(r.tagged_value) / total * 100) if total else 0
		r["currency"] = currency
	return rows
