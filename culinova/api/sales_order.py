"""Update the payment terms (Payment Schedule) of a submitted Sales Order, without cancelling or amending it.

Only the Payment Schedule rows are written. The order's value, its items, accounting entries and stock entries
are never touched, and payments, invoices and delivery notes stay linked as they were. Every change is recorded
in the Sales Order's version history (Track Changes) and in a timeline comment with the reason.
"""

import json
from html import escape as escape_html

import frappe
from frappe import _
from frappe.utils import flt, fmt_money, formatdate, get_datetime, getdate, now

from culinova.config import payment_terms as settings

# Sales Order fields that this feature must leave exactly as they are
GUARDED = ("grand_total", "rounded_total", "base_grand_total", "net_total", "total_taxes_and_charges", "advance_paid")


def _check_access(sales_order):
	if not set(frappe.get_roles()) & set(settings.ALLOWED_ROLES):
		frappe.throw(
			_("Only users with the role {0} can update payment terms.").format(
				frappe.bold(", ".join(settings.ALLOWED_ROLES))
			),
			frappe.PermissionError,
		)
	frappe.has_permission("Sales Order", "write", sales_order, throw=True)


def _load_order(sales_order, for_update=False):
	if not frappe.db.exists("Sales Order", sales_order):
		frappe.throw(_("Sales Order {0} does not exist.").format(sales_order), frappe.DoesNotExistError)
	if for_update:  # lock the row so two people cannot change the schedule at the same time
		frappe.db.get_value("Sales Order", sales_order, "modified", for_update=True)
	doc = frappe.get_doc("Sales Order", sales_order)
	if doc.docstatus != 1:
		frappe.throw(_("Payment terms can only be updated on a submitted Sales Order."))
	if doc.status in settings.BLOCKED_STATUSES:
		frappe.throw(_("Payment terms cannot be updated on a {0} Sales Order.").format(_(doc.status)))
	return doc


def _received(sales_order):
	"""Everything received for the order: payments against the order itself and against its invoices.

	Same rule as the Project Financial Control page, so both always agree.
	"""
	return flt(
		frappe.db.sql(
			"""
			select coalesce(sum(ref.allocated_amount), 0)
			from `tabPayment Entry Reference` ref
			join `tabPayment Entry` pe on pe.name = ref.parent and pe.docstatus = 1 and pe.payment_type = 'Receive'
			where (ref.reference_doctype = 'Sales Order' and ref.reference_name = %(so)s)
				or (ref.reference_doctype = 'Sales Invoice' and ref.reference_name in (
					select distinct parent from `tabSales Invoice Item` where docstatus = 1 and sales_order = %(so)s
				))""",
			{"so": sales_order},
		)[0][0]
	)


def _basis(doc, precision):
	"""The amount the schedule has to add up to: the rounded total if the order uses it, else the grand total.

	An order whose current schedule adds up to its grand total keeps using that.
	"""
	candidates = [flt(doc.grand_total, precision)]
	if doc.rounded_total:
		candidates.insert(0, flt(doc.rounded_total, precision))
	current = sum(flt(r.payment_amount) for r in doc.payment_schedule)
	return next((c for c in candidates if abs(current - c) <= settings.AMOUNT_TOLERANCE), candidates[0])


def _allocate(rows, received, precision):
	"""Spread what was received over the rows in due-date order (earliest first), as the dashboard does."""
	left = flt(received)
	for row in sorted(rows, key=lambda r: (getdate(r.due_date), r.idx)):
		paid = max(min(left, flt(row.payment_amount)), 0)
		row.paid_amount = flt(paid, precision)
		row.outstanding = flt(flt(row.payment_amount) - paid, precision)
		left -= paid


def _validate(doc, rows, basis, precision):
	if not rows:
		frappe.throw(_("Add at least one payment term row."))
	for i, row in enumerate(rows, 1):
		portion, amount = flt(row.get("invoice_portion")), flt(row.get("payment_amount"))
		if not row.get("due_date"):
			frappe.throw(_("Row {0}: Due Date is required.").format(i))
		if getdate(row["due_date"]) < getdate(doc.transaction_date):
			frappe.throw(_("Row {0}: Due Date cannot be before the Sales Order date.").format(i))
		if row.get("payment_term") and not frappe.db.exists("Payment Term", row["payment_term"]):
			frappe.throw(_("Row {0}: Payment Term {1} does not exist.").format(i, row["payment_term"]))
		if not 0 < portion <= 100:
			frappe.throw(_("Row {0}: Payment % must be greater than 0 and at most 100.").format(i))
		if amount <= 0:
			frappe.throw(_("Row {0}: Payment Amount must be greater than 0.").format(i))
		if abs(flt(basis * portion / 100, precision) - amount) > settings.AMOUNT_TOLERANCE:
			frappe.throw(
				_("Row {0}: Payment Amount {1} does not match {2}% of the order total.").format(
					i, fmt_money(amount, currency=doc.currency), flt(portion, 4)
				)
			)

	total_portion = sum(flt(r.get("invoice_portion")) for r in rows)
	if abs(total_portion - 100) > settings.PORTION_TOLERANCE:
		frappe.throw(_("Payment % of all rows must add up to 100%, it is {0}%.").format(flt(total_portion, 4)))
	total_amount = sum(flt(r.get("payment_amount")) for r in rows)
	if abs(total_amount - basis) > settings.AMOUNT_TOLERANCE:
		frappe.throw(
			_("Payment amounts must add up to the order total {0}, they add up to {1}.").format(
				fmt_money(basis, currency=doc.currency), fmt_money(total_amount, currency=doc.currency)
			)
		)


def _describe(doc, rows):
	lines = []
	for r in rows:
		lines.append(
			"{0}: {1}% = {2}, due {3}".format(
				escape_html(r.payment_term or _("(no term)")),
				flt(r.invoice_portion, 4),
				fmt_money(r.payment_amount, currency=doc.currency),
				formatdate(r.due_date),
			)
			+ (f" ({escape_html(r.description)})" if r.description else "")
		)
	return "<br>".join(lines) or "-"


def _row_view(doc, row):
	return {
		"docname": row.name,
		"payment_term": row.payment_term,
		"description": row.description,
		"due_date": str(row.due_date) if row.due_date else None,
		"invoice_portion": flt(row.invoice_portion),
		"payment_amount": flt(row.payment_amount),
		"paid_amount": flt(row.paid_amount),
	}


@frappe.whitelist()
def get_payment_terms_context(sales_order):
	"""What the Update Payment Terms dialog needs: the current rows, the total to match and what was received."""
	_check_access(sales_order)
	doc = _load_order(sales_order)
	precision = doc.precision("grand_total")
	return {
		"rows": [_row_view(doc, r) for r in doc.payment_schedule],
		"total": _basis(doc, precision),
		"received": flt(_received(sales_order), precision),
		"precision": precision,
		"modified": str(doc.modified),
		"transaction_date": str(doc.transaction_date),
	}


@frappe.whitelist()
def update_payment_terms(sales_order, payment_schedule, reason, modified=None):
	"""Replace the payment schedule of a submitted Sales Order with `payment_schedule` (a list of rows).

	A row that carries the `docname` of an existing row updates it; a row without one is added; existing rows
	that are not sent are removed. What has been received is spread over the new rows in due-date order.
	"""
	_check_access(sales_order)
	rows = json.loads(payment_schedule) if isinstance(payment_schedule, str) else payment_schedule
	reason = (reason or "").strip()
	if not reason:
		frappe.throw(_("Please give a reason for the change."))

	doc = _load_order(sales_order, for_update=True)
	if not doc.meta.track_changes:
		frappe.throw(_("Track Changes is not enabled on Sales Order. Run bench migrate and try again."))
	if modified and get_datetime(modified) != get_datetime(doc.modified):
		frappe.throw(_("This Sales Order was changed by someone else. Reload it and try again."))

	precision = doc.precision("grand_total")
	before = {f: flt(doc.get(f), precision) for f in GUARDED}
	basis = _basis(doc, precision)
	_validate(doc, rows, basis, precision)

	# absorb a rounding difference of a few cents in the last row, so the amounts add up exactly
	diff = flt(basis - sum(flt(r["payment_amount"]) for r in rows), precision)
	if diff:
		rows[-1]["payment_amount"] = flt(flt(rows[-1]["payment_amount"]) + diff, precision)

	old = frappe.get_doc("Sales Order", sales_order)  # untouched copy, to record what changed
	previous = _describe(doc, old.payment_schedule)
	existing = {r.name: r for r in doc.payment_schedule}
	kept = {r.get("docname") for r in rows if r.get("docname") in existing}
	removed = [name for name in existing if name not in kept]

	doc.set("payment_schedule", [])
	for idx, row in enumerate(rows, 1):
		child = existing.get(row.get("docname"))
		child = doc.append("payment_schedule", child or {})
		if not child.name:
			child.name = frappe.generate_hash(length=10)
		child.idx = idx
		child.update(
			{
				"payment_term": row.get("payment_term") or None,
				"description": row.get("description") or None,
				"due_date": getdate(row["due_date"]),
				"invoice_portion": flt(row["invoice_portion"]),
				"payment_amount": flt(row["payment_amount"], precision),
			}
		)
		if child.meta.has_field("base_payment_amount"):
			child.base_payment_amount = flt(child.payment_amount * flt(doc.conversion_rate or 1), precision)

	_allocate(doc.payment_schedule, _received(sales_order), precision)

	timestamp, user = now(), frappe.session.user
	for child in doc.payment_schedule:
		child.modified, child.modified_by = timestamp, user
		child.owner = child.owner or user
		child.creation = child.creation or timestamp

	# record the change in the version history (Track Changes)
	version = frappe.new_doc("Version")
	if version.set_diff(old, doc):
		version.insert(ignore_permissions=True)

	# only the payment schedule rows are written
	if removed:
		frappe.db.delete("Payment Schedule", {"name": ("in", removed), "parent": sales_order})
	for child in doc.payment_schedule:
		child.db_update() if child.name in existing else child.db_insert()
	frappe.db.set_value("Sales Order", sales_order, {"modified": timestamp, "modified_by": user}, update_modified=False)

	# nothing but the payment terms may have changed
	after = frappe.db.get_value("Sales Order", sales_order, list(GUARDED), as_dict=True)
	if before != {f: flt(after[f], precision) for f in GUARDED}:
		frappe.throw(_("The order value changed unexpectedly. Nothing was saved."))

	doc.add_comment(
		"Info",
		"<b>{0}</b><br>{1}<br><br><b>{2}</b><br>{3}<br><br><b>{4}</b><br>{5}".format(
			_("Payment Terms Updated"),
			escape_html(reason),
			_("Previous"),
			previous,
			_("Updated"),
			_describe(doc, doc.payment_schedule),
		),
	)
	frappe.clear_document_cache("Sales Order", sales_order)
	return {"rows": [_row_view(doc, r) for r in doc.payment_schedule], "received": _received(sales_order)}
