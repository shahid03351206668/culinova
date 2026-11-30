"""Project validate hook for the Cost to Complete lines and the Cash Schedule lines.

Controlled entry (raises a clear error, by design):
  * Cost to Complete lines may be changed only by Projects Manager, Accounts Manager, System Manager or
    Project Cost Estimator.
  * Cash Schedule lines may be changed only by Projects Manager, Accounts Manager or System Manager.
Everything else here (stamping, defaults) never blocks a save because of its own bug: unexpected errors are logged.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, now_datetime

COST_TABLE = "culinova_cost_forecast_lines"
SCHEDULE_TABLE = "culinova_cash_schedule"

COST_ROLES = {"Projects Manager", "Accounts Manager", "System Manager", "Project Cost Estimator"}
SCHEDULE_ROLES = {"Projects Manager", "Accounts Manager", "System Manager"}

COST_TEXT = ("category", "cost_category", "account", "notes")
COST_NUMBER = ("original_budget", "estimate_to_complete", "forecast_final_cost")
COST_DATES = ("expected_from", "expected_to")

SCHEDULE_TEXT = (
	"direction",
	"category",
	"description",
	"party_type",
	"party",
	"sales_order",
	"purchase_order",
	"status",
	"linked_invoice_type",
	"linked_invoice",
)
SCHEDULE_NUMBER = ("amount",)
SCHEDULE_DATES = ("expected_date",)


def validate_project(doc, method=None):
	if frappe.flags.in_patch or frappe.flags.in_install or frappe.flags.in_migrate:
		return

	# Permission checks are deliberate errors: they must reach the user.
	_enforce_roles(doc, COST_TABLE, COST_TEXT, COST_NUMBER, COST_DATES, COST_ROLES, _("Cost to Complete lines"))
	_enforce_roles(
		doc,
		SCHEDULE_TABLE,
		SCHEDULE_TEXT,
		SCHEDULE_NUMBER,
		SCHEDULE_DATES,
		SCHEDULE_ROLES,
		_("Cash Schedule lines"),
	)

	try:
		_stamp_cost_lines(doc)
		_validate_schedule_lines(doc)
	except frappe.ValidationError:
		raise
	except Exception:
		frappe.log_error(title="Culinova: project forecast lines", message=frappe.get_traceback())


# --------------------------------------------------------------------------- helpers


def _signature(rows, text, numbers, dates):
	"""Comparable tuple per row of the tracked fields, ignoring system-managed ones."""
	out = []
	for r in rows or []:
		out.append(
			(
				tuple(str(r.get(f) or "") for f in text),
				tuple(round(flt(r.get(f)), 6) for f in numbers),
				tuple(str(getdate(r.get(f))) if r.get(f) else "" for f in dates),
			)
		)
	return out


def _enforce_roles(doc, table, text, numbers, dates, allowed, label):
	before = doc.get_doc_before_save()
	old = _signature(before.get(table) if before else [], text, numbers, dates)
	new = _signature(doc.get(table), text, numbers, dates)
	if old == new:
		return
	if set(frappe.get_roles()) & allowed:
		return
	frappe.throw(
		_("You are not allowed to change the {0}. Allowed roles: {1}.").format(label, ", ".join(sorted(allowed))),
		frappe.PermissionError,
	)


def _stamp_cost_lines(doc):
	lines = doc.get(COST_TABLE)
	if not lines:
		return
	before = doc.get_doc_before_save()
	previous = {}
	if before:
		previous = {ln.name: ln for ln in (before.get(COST_TABLE) or []) if ln.name}

	now = now_datetime()
	for ln in lines:
		old = previous.get(ln.name) if ln.name else None
		if old is None or _row_changed(ln, old, COST_TEXT, COST_NUMBER, COST_DATES):
			if not (ln.get("category") or "").strip():
				frappe.throw(_("Row {0}: Cost Category is required for a new or changed line").format(ln.idx))
			ln.last_updated = now
			ln.estimated_by = frappe.session.user


def _row_changed(new, old, text, numbers, dates):
	return _signature([new], text, numbers, dates) != _signature([old], text, numbers, dates)


def _validate_schedule_lines(doc):
	for ln in doc.get(SCHEDULE_TABLE) or []:
		if flt(ln.amount) <= 0:
			frappe.throw(_("Cash Schedule row {0}: Amount must be greater than zero").format(ln.idx))
		if ln.status == "Planned" and not ln.expected_date:
			frappe.throw(_("Cash Schedule row {0}: Expected Date is required").format(ln.idx))
		if ln.status == "Invoiced" and not ln.linked_invoice:
			frappe.throw(_("Cash Schedule row {0}: link the invoice before setting the status to Invoiced").format(ln.idx))
		if ln.direction == "Inflow" and cint(bool(ln.purchase_order)):
			frappe.throw(_("Cash Schedule row {0}: an inflow line cannot reference a Purchase Order").format(ln.idx))
		if ln.direction == "Outflow" and cint(bool(ln.sales_order)):
			frappe.throw(_("Cash Schedule row {0}: an outflow line cannot reference a Sales Order").format(ln.idx))
