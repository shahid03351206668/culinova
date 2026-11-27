"""Project validate hook for the Cost Forecast Lines table.

Never blocks saving a Project because of its own bug: any unexpected error is logged and ignored.
"""

import frappe
from frappe.utils import flt, now_datetime

TABLE = "culinova_cost_forecast_lines"
TEXT_FIELDS = ("cost_category", "account", "notes")
NUMBER_FIELDS = ("original_budget", "forecast_final_cost")


def validate_project(doc, method=None):
	try:
		_stamp_and_default(doc)
	except Exception:
		frappe.log_error(title="Culinova: project forecast lines", message=frappe.get_traceback())


def _stamp_and_default(doc):
	lines = doc.get(TABLE)
	if not lines:
		return

	# 1. Default forecast_final_cost = max(original_budget, actual + committed), only when left empty.
	empty = [ln for ln in lines if not flt(ln.forecast_final_cost)]
	if empty:
		metrics = [(0.0, 0.0)] * len(empty)
		if doc.company and not doc.is_new():
			from culinova.utils.project_financials import get_line_metrics

			metrics = get_line_metrics(doc.company, doc.name, [ln.account for ln in empty])
		for ln, (actual, committed) in zip(empty, metrics):
			ln.forecast_final_cost = max(flt(ln.original_budget), flt(actual) + flt(committed))

	# 2. Stamp last_updated on new or changed lines.
	before = doc.get_doc_before_save()
	previous = {}
	if before:
		previous = {ln.name: ln for ln in (before.get(TABLE) or []) if ln.name}

	now = now_datetime()
	for ln in lines:
		old = previous.get(ln.name) if ln.name else None
		if old is None or _changed(ln, old):
			ln.last_updated = now


def _changed(new, old):
	for f in TEXT_FIELDS:
		if (new.get(f) or "") != (old.get(f) or ""):
			return True
	for f in NUMBER_FIELDS:
		if flt(new.get(f)) != flt(old.get(f)):
			return True
	return False
