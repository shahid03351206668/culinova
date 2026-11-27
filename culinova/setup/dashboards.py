"""Number Cards, Dashboard Charts, Dashboards and the "Culinova Finance" Workspace.

Why this is code and not JSON in the app folders: frappe only syncs number_card / dashboard_chart / dashboard
folders for the frappe app itself (frappe/model/sync.py), so such files in this app would be ignored.

Rules: create when missing, refresh the definition of cards/charts when present, never overwrite a Dashboard or
Workspace someone may have edited. Every record is created in its own try/except, so one bad record never stops
the rest and never breaks `bench migrate` (errors go to the Error Log).
"""

import json

import frappe

CARD_METHOD = "culinova.utils.cards."

# (label, method name)
NUMBER_CARDS = [
	("Total Cash", "total_cash"),
	("Receivables", "receivables"),
	("Payables", "payables"),
	("Overdue Receivables", "overdue_receivables"),
	("Overdue Payables", "overdue_payables"),
	("Minimum 13-week Balance", "minimum_forecast_balance"),
	("Projects Below Margin", "projects_below_margin"),
	("Untagged GL Value", "untagged_gl_value"),
]

COMPANY = json.dumps({"company": 'frappe.defaults.get_user_default("Company")'})
COMPANY_DATES = json.dumps(
	{
		"company": 'frappe.defaults.get_user_default("Company")',
		"from_date": "frappe.datetime.year_start()",
		"to_date": "frappe.datetime.get_today()",
	}
)

# chart_name, report, x_field, [y_fields], type, static filters, dynamic filters
CHARTS = [
	("Cash Forecast Closing Balance", "Weekly Cash Position", "week", ["closing", "minimum"], "Line", {}, COMPANY),
	(
		"Project Expected Profit",
		"Project Financial Control",
		"project",
		["expected_profit"],
		"Bar",
		{"status": "Open"},
		COMPANY_DATES,
	),
	(
		"Project Expected Margin %",
		"Project Financial Control",
		"project",
		["margin_pct"],
		"Bar",
		{"status": "Open"},
		COMPANY_DATES,
	),
	(
		"Cash In vs Out by Month",
		"Project Cash Flow",
		"period",
		["inflow", "outflow"],
		"Bar",
		{"summarise": "Period Only", "period": "Month"},
		COMPANY_DATES,
	),
	(
		"Budget vs Actual vs Forecast Chart",
		"Budget vs Actual vs Forecast",
		"label",
		["budget", "actual", "rolling"],
		"Bar",
		{"view_by": "Month", "account_type": "Expense"},
		COMPANY,
	),
]

DASHBOARDS = {
	"Executive Financial": {
		"cards": [c[0] for c in NUMBER_CARDS],
		"charts": ["Cash Forecast Closing Balance", "Project Expected Profit", "Budget vs Actual vs Forecast Chart"],
	},
	"Project Financial Performance": {
		"cards": ["Projects Below Margin", "Untagged GL Value"],
		"charts": ["Project Expected Profit", "Project Expected Margin %"],
	},
	"Company Cash Flow": {
		"cards": ["Total Cash", "Minimum 13-week Balance", "Overdue Receivables", "Overdue Payables"],
		"charts": ["Cash Forecast Closing Balance", "Cash In vs Out by Month"],
	},
}

REPORTS = [
	("Project Financial Control", "Project"),
	("Commitments and Unpaid POs", "Purchase Order"),
	("Project Cash Flow", "Project"),
	("Cash Forecast 13 Week", "GL Entry"),
	("Weekly Cash Position", "GL Entry"),
	("Funding Gap and Cash Allocation", "Project"),
	("Budget vs Actual vs Forecast", "GL Entry"),
	("Project Tagging Coverage", "GL Entry"),
]

WORKSPACE = "Culinova Finance"


def run():
	for name, fn in (
		("number cards", _number_cards),
		("dashboard charts", _charts),
		("dashboards", _dashboards),
		("workspace", _workspace),
	):
		try:
			fn()
		except Exception:
			frappe.log_error(title=f"Culinova setup: {name}", message=frappe.get_traceback())


def _guard(title, fn):
	try:
		fn()
	except Exception:
		frappe.log_error(title=f"Culinova setup: {title}", message=frappe.get_traceback())


# --------------------------------------------------------------------------- number cards


def _number_cards():
	for label, method in NUMBER_CARDS:
		_guard(f"Number Card {label}", lambda label=label, method=method: _upsert_card(label, method))


def _upsert_card(label, method):
	values = {
		"label": label,
		"type": "Custom",
		"method": CARD_METHOD + method,
		"document_type": "GL Entry",  # VERIFY: shown for Custom cards; used for permission/route context
		"is_public": 1,
		"show_percentage_stats": 0,
	}
	name = frappe.db.get_value("Number Card", {"label": label}, "name")
	if name:
		doc = frappe.get_doc("Number Card", name)
		doc.update(values)
		doc.save(ignore_permissions=True)
	else:
		frappe.get_doc({"doctype": "Number Card", **values}).insert(ignore_permissions=True)


# --------------------------------------------------------------------------- charts


def _charts():
	for chart in CHARTS:
		_guard(f"Dashboard Chart {chart[0]}", lambda chart=chart: _upsert_chart(*chart))


def _upsert_chart(name, report, x_field, y_fields, chart_type, filters, dynamic_filters):
	if not frappe.db.exists("Report", report):
		frappe.log_error(title=f"Culinova setup: report '{report}' missing for chart '{name}'", message="")
		return
	values = {
		"chart_name": name,
		"chart_type": "Report",
		"report_name": report,
		"use_report_chart": 0,
		"x_field": x_field,
		"type": chart_type,
		"is_public": 1,
		"timeseries": 0,
		"filters_json": json.dumps(filters or {}),
		"dynamic_filters_json": dynamic_filters,
	}
	if frappe.db.exists("Dashboard Chart", name):
		doc = frappe.get_doc("Dashboard Chart", name)
		doc.update(values)
		doc.set("y_axis", [])
	else:
		doc = frappe.get_doc({"doctype": "Dashboard Chart", **values})
	for y in y_fields:
		doc.append("y_axis", {"y_field": y})
	if doc.is_new():
		doc.insert(ignore_permissions=True)
	else:
		doc.save(ignore_permissions=True)


# --------------------------------------------------------------------------- dashboards


def _dashboards():
	for name, spec in DASHBOARDS.items():
		_guard(f"Dashboard {name}", lambda name=name, spec=spec: _create_dashboard(name, spec))


def _create_dashboard(name, spec):
	if frappe.db.exists("Dashboard", name):
		return  # never overwrite an edited dashboard
	cards = [
		frappe.db.get_value("Number Card", {"label": label}, "name") for label in spec["cards"]
	]
	charts = [c for c in spec["charts"] if frappe.db.exists("Dashboard Chart", c)]
	if not charts:
		return  # Dashboard requires at least one chart
	doc = frappe.get_doc(
		{
			"doctype": "Dashboard",
			"dashboard_name": name,
			"charts": [{"chart": c, "width": "Half"} for c in charts],
			"cards": [{"card": c} for c in cards if c],
		}
	)
	doc.insert(ignore_permissions=True)


# --------------------------------------------------------------------------- workspace


def _workspace():
	if frappe.db.exists("Workspace", WORKSPACE):
		return  # never overwrite an edited workspace
	_create_workspace()


def _block(kind, data, index):
	return {"id": f"cv{kind[:2]}{index:05d}", "type": kind, "data": data}


def _create_workspace():
	"""Layout copied from the structure of erpnext/accounts/workspace/accounting/accounting.json (v15):
	content = JSON string of blocks (header / chart / number_card / shortcut / spacer), plus the matching
	charts, number_cards and shortcuts child rows."""
	blocks, n = [], 0

	def add(kind, data):
		nonlocal n
		n += 1
		blocks.append(_block(kind, data, n))

	def header(text):
		add("header", {"text": f'<span class="h4"><b>{text}</b></span>', "col": 12})

	card_labels = [
		label for label, _m in NUMBER_CARDS if frappe.db.exists("Number Card", {"label": label})
	]
	chart_names = [c[0] for c in CHARTS if frappe.db.exists("Dashboard Chart", c[0])]
	dashboards = [d for d in DASHBOARDS if frappe.db.exists("Dashboard", d)]
	reports = [(r, ref) for r, ref in REPORTS if frappe.db.exists("Report", r)]
	setup = [d for d in ("Culinova Settings", "Cash Forecast Adjustment", "Financial Plan") if frappe.db.exists("DocType", d)]

	shortcuts = []
	for d in dashboards:
		shortcuts.append({"type": "Dashboard", "label": d, "link_to": d, "doc_view": ""})
	for r, ref in reports:
		shortcuts.append({"type": "Report", "label": r, "link_to": r, "doc_view": "", "report_ref_doctype": ref})
	for d in setup:
		shortcuts.append({"type": "DocType", "label": d, "link_to": d, "doc_view": "List" if d != "Culinova Settings" else ""})

	if card_labels:
		header("Key Figures")
		for label in card_labels:
			add("number_card", {"number_card_name": label, "col": 3})
		add("spacer", {"col": 12})
	if chart_names:
		header("Charts")
		for c in chart_names:
			add("chart", {"chart_name": c, "col": 6})
		add("spacer", {"col": 12})
	if dashboards:
		header("Dashboards")
		for d in dashboards:
			add("shortcut", {"shortcut_name": d, "col": 3})
	header("Reports")
	for r, _ref in reports:
		add("shortcut", {"shortcut_name": r, "col": 3})
	header("Setup")
	for d in setup:
		add("shortcut", {"shortcut_name": d, "col": 3})

	doc = frappe.get_doc(
		{
			"doctype": "Workspace",
			"label": WORKSPACE,
			"title": WORKSPACE,
			"public": 1,
			"is_hidden": 0,
			"content": json.dumps(blocks),
			"charts": [{"chart_name": c, "label": c} for c in chart_names],
			"number_cards": [{"number_card_name": label, "label": label} for label in card_labels],
			"shortcuts": shortcuts,
			"roles": [{"role": "Accounts Manager"}, {"role": "System Manager"}, {"role": "Projects Manager"}],
		}
	)
	doc.insert(ignore_permissions=True)
