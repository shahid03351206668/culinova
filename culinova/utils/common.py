"""Shared helpers: settings, query-builder functions, project resolution, week buckets."""

import frappe
from frappe.query_builder.functions import IfNull, Sum
from pypika import CustomFunction
from pypika.functions import Max, Min
from pypika.terms import Case

DateDiff = CustomFunction("DATEDIFF", ["a", "b"])
Floor = CustomFunction("FLOOR", ["x"])
Greatest = CustomFunction("GREATEST", ["a", "b"])
DateFormat = CustomFunction("DATE_FORMAT", ["d", "f"])

SETTINGS_DEFAULTS = {
	"minimum_cash_threshold": 0,
	"credit_facility_limit": 0,
	"subcontractor_supplier_group": None,
	"default_supplier_payment_days": 30,
	"default_customer_payment_days": 30,
	"overdue_receipt_delay_days": 14,
	"overdue_alert_days": 30,
	"minimum_margin_percent": 10,
	"stale_forecast_days": 35,
	"forecast_horizon_weeks": 13,
	"include_pipeline_in_forecast": 0,
}


def get_settings():
	"""Culinova Settings as a dict with defaults applied, plus alert_recipients (list of users)."""
	doc = frappe.get_single("Culinova Settings")
	out = frappe._dict()
	for key, default in SETTINGS_DEFAULTS.items():
		value = doc.get(key)
		out[key] = default if value is None or value == "" else value
	out["alert_recipients"] = [r.user for r in (doc.get("alert_recipients") or []) if r.user]
	out["overhead_accounts_listed"] = [r.account for r in (doc.get("overhead_accounts") or []) if r.account]
	out["excluded_voucher_types"] = [r.voucher_type for r in (doc.get("excluded_voucher_types") or []) if r.voucher_type]
	if out["forecast_horizon_weeks"] < 1:
		out["forecast_horizon_weeks"] = 13
	return out


def default_company():
	return frappe.defaults.get_user_default("Company") or frappe.db.get_single_value(
		"Global Defaults", "default_company"
	)


def company_currency(company):
	return frappe.get_cached_value("Company", company, "default_currency")


def is_set(field):
	"""Criterion: the Link/Data field has a non-empty value."""
	return IfNull(field, "") != ""


def descendant_accounts(listed):
	"""Names of the listed accounts plus every descendant (Account is a nested-set tree)."""
	if not listed:
		return []
	ranges = frappe.get_all("Account", filters={"name": ("in", list(listed))}, fields=["lft", "rgt"])
	acc = frappe.qb.DocType("Account")
	condition = None
	for r in ranges:  # one iteration per listed account, not per document
		c = (acc.lft >= r.lft) & (acc.rgt <= r.rgt)
		condition = c if condition is None else condition | c
	if condition is None:
		return []
	return frappe.qb.from_(acc).select(acc.name).where(condition).run(pluck="name")


def project_resolver(header, item_doctype, parenttype, alias):
	"""Resolve the project of a document that may carry it on the header or only on item rows.

	Returns (items_subquery, term). The caller must `.left_join(items_subquery).on(items_subquery.parent == header.name)`.
	term = header project; else the single project shared by all item rows; else "Mixed"
	(item rows disagree or only some rows tagged); else "" (untagged).
	"""
	it = frappe.qb.DocType(item_doctype)
	items = (
		frappe.qb.from_(it)
		.select(it.parent, Min(IfNull(it.project, "")).as_("mn"), Max(IfNull(it.project, "")).as_("mx"))
		.where(it.parenttype == parenttype)
		.groupby(it.parent)
	).as_(alias)
	term = (
		Case()
		.when(is_set(header.project), header.project)
		.when((items.mn == items.mx) & (items.mn != ""), items.mn)
		.when(items.mx != "", "Mixed")
		.else_("")
	)
	return items, term


def week_index(offset_days):
	"""SQL term: zero-based week number from a day offset; anything in the past lands in week 0."""
	return Greatest(Floor(offset_days / 7), 0)


def bank_cash_balance(company, as_on):
	"""GL balance (debit - credit) of Bank and Cash accounts up to and including as_on."""
	gl = frappe.qb.DocType("GL Entry")
	acc = frappe.qb.DocType("Account")
	result = (
		frappe.qb.from_(gl)
		.join(acc)
		.on(acc.name == gl.account)
		.select(Sum(gl.debit - gl.credit))
		.where(gl.company == company)
		.where(gl.is_cancelled == 0)
		.where(gl.posting_date <= as_on)
		.where(acc.account_type.isin(["Bank", "Cash"]))
		.run()
	)
	return float(result[0][0] or 0) if result else 0.0
