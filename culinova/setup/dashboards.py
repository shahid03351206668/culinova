"""Number Cards, Dashboard Charts, Dashboards and the "Culinova Finance" Workspace.

Why this is code and not JSON in the app folders: frappe only syncs number_card / dashboard_chart / dashboard
folders for the frappe app itself (frappe/model/sync.py), so such files in this app would be ignored.

Demo mode (Culinova Settings > "Phase 1 demo: show only Project Financial Control", on by default):
  * only the Phase 1 cards, chart and dashboard (PHASE1_*) are created, and the workspace is built by
    culinova.setup.demo_mode.build_demo_workspace (Phase 1 content only);
  * with demo mode off everything below is created, and a workspace that still has the demo layout is rebuilt in full.
Nothing is removed from this file: the later-phase definitions stay here and come back when demo mode is turned off.
(Removing the later-phase records from a site while demo mode is on is done by culinova.setup.demo_mode.)

Rules: cards and charts are created when missing and refreshed when present. Dashboards are created when missing;
when they already exist they are only EXTENDED (missing cards and charts are added, nothing is removed or
reordered), so edits made by users are kept. The same holds for the Workspace outside demo mode. Every record is
handled in its own try/except, so one bad record never stops the rest and never breaks `bench migrate` (errors go to
the Error Log).
"""

import json

import frappe
from frappe.utils import cint

from culinova.utils.common import is_demo_mode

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
	# Project Financial Control
	("Company Cash", "company_cash"),
	("Contract Value", "contract_value"),
	("Invoiced Revenue", "invoiced_revenue"),
	("Cash Collected", "cash_collected"),
	("Receivables Due", "receivables_due"),
	("Receivables Overdue", "receivables_overdue"),
	("Payables Due", "payables_due"),
	("Payables Overdue", "payables_overdue"),
	("Open PO Commitments", "open_po_commitments"),
	("Estimated Final Profit", "estimated_final_profit"),
	("Peak Funding Need", "peak_funding_need"),
]

COMPANY = json.dumps({"company": 'frappe.defaults.get_user_default("Company")'})
COMPANY_DATES = json.dumps(
	{
		"company": 'frappe.defaults.get_user_default("Company")',
		"from_date": "frappe.datetime.year_start()",
		"to_date": "frappe.datetime.get_today()",
	}
)
COMPANY_AS_AT = json.dumps(
	{
		"company": 'frappe.defaults.get_user_default("Company")',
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
	(
		"Project Cash Flow Cumulative",
		"Project Cash Flow Forecast",
		"month",
		["cumulative"],
		"Line",
		{},
		COMPANY,
	),
	(
		"Peak Funding Need by Project",
		"Funding Gap and Cash Allocation",
		"project",
		["peak_need"],
		"Bar",
		{"basis": "Project Life"},
		COMPANY,
	),
	# Phase 1 demo chart: contract value against estimated final cost, one bar pair per open project
	(
		"Contract vs Estimated Final Cost",
		"Project Financial Control",
		"project",
		["contract_value", "estimated_final_cost"],
		"Bar",
		{"status": "Open"},
		COMPANY_AS_AT,
	),
]

# Phase 1 (Project Financial Control) dashboard content: the only items kept while demo mode is on.
PHASE1_CARDS = [
	"Contract Value",
	"Invoiced Revenue",
	"Cash Collected",
	"Receivables Due",
	"Receivables Overdue",
	"Payables Due",
	"Payables Overdue",
	"Open PO Commitments",
	"Estimated Final Profit",
	"Peak Funding Need",
	"Company Cash",
]
PHASE1_CHARTS = ["Contract vs Estimated Final Cost"]
PHASE1_DASHBOARDS = ["Project Financial Control"]

PROJECT_CARDS = [
	"Contract Value",
	"Invoiced Revenue",
	"Cash Collected",
	"Receivables Due",
	"Receivables Overdue",
	"Payables Due",
	"Payables Overdue",
	"Open PO Commitments",
	"Estimated Final Profit",
	"Projects Below Margin",
	"Untagged GL Value",
]

DASHBOARDS = {
	"Project Financial Control": {
		"cards": PHASE1_CARDS,
		"charts": PHASE1_CHARTS,
	},
	"Executive Financial": {
		"cards": [c[0] for c in NUMBER_CARDS],
		"charts": [
			"Cash Forecast Closing Balance",
			"Project Expected Profit",
			"Budget vs Actual vs Forecast Chart",
			"Project Cash Flow Cumulative",
		],
	},
	"Project Financial Performance": {
		"cards": PROJECT_CARDS,
		"charts": ["Project Expected Profit", "Project Expected Margin %", "Project Cash Flow Cumulative"],
	},
	"Company Cash Flow": {
		"cards": [
			"Company Cash",
			"Total Cash",
			"Minimum 13-week Balance",
			"Peak Funding Need",
			"Overdue Receivables",
			"Overdue Payables",
		],
		"charts": [
			"Cash Forecast Closing Balance",
			"Cash In vs Out by Month",
			"Project Cash Flow Cumulative",
			"Peak Funding Need by Project",
		],
	},
}

REPORTS = [
	("Project Financial Control", "Project"),
	("Project Receivables", "Project"),
	("Project Payables", "Project"),
	("Commitments and Unpaid POs", "Purchase Order"),
	("Project Cash Flow", "Project"),
	("Project Cash Flow Forecast", "Project"),
	("Cash Forecast 13 Week", "GL Entry"),
	("Weekly Cash Position", "GL Entry"),
	("Funding Gap and Cash Allocation", "Project"),
	("Budget vs Actual vs Forecast", "GL Entry"),
	("Project Tagging Coverage", "GL Entry"),
]

SETUP_DOCTYPES = ("Culinova Settings", "Cash Forecast Adjustment", "Financial Plan", "Culinova Cost Category")

WORKSPACE = "Culinova Finance"

# Link to the client delivery document (see culinova.utils.delivery_doc.download).
DELIVERY_LABEL = "Requirements vs Delivery (PDF)"
DELIVERY_URL = "/api/method/culinova.utils.delivery_doc.download"

DEMO_BLOCK_PREFIX = "dm"  # block ids of the demo layout start with this, so it can be recognised later


def run():
	demo = is_demo_mode()
	for name, fn in (
		("number cards", lambda: _number_cards(demo)),
		("dashboard charts", lambda: _charts(demo)),
		("dashboards", lambda: _dashboards(demo)),
		("workspace", lambda: _workspace(demo)),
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


def _number_cards(demo=False):
	for label, method in NUMBER_CARDS:
		if demo and label not in PHASE1_CARDS:
			continue
		_guard(f"Number Card {label}", lambda label=label, method=method: _upsert_card(label, method))


def _upsert_card(label, method):
	values = {
		"label": label,
		"type": "Custom",
		"method": CARD_METHOD + method,
		# Verified (number_card.py, version-15): for a Custom card, users other than System Manager see it only if
		# they can read this DocType. GL Entry suits Accounts Managers.
		"document_type": "GL Entry",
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


def _card_rows(labels):
	"""[(name, label)] of the Number Cards that exist for the given labels.

	The name equals the label unless a duplicate forced a suffix, so the real name is looked up.
	"""
	rows = []
	for label in labels:
		name = frappe.db.get_value("Number Card", {"label": label}, "name")
		if name:
			rows.append((name, label))
	return rows


# --------------------------------------------------------------------------- charts


def _charts(demo=False):
	for chart in CHARTS:
		if demo and chart[0] not in PHASE1_CHARTS:
			continue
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


def _dashboards(demo=False):
	for name, spec in DASHBOARDS.items():
		if demo and name not in PHASE1_DASHBOARDS:
			continue
		_guard(f"Dashboard {name}", lambda name=name, spec=spec: _ensure_dashboard(name, spec))


def _ensure_dashboard(name, spec):
	cards = [row[0] for row in _card_rows(spec["cards"])]
	charts = [c for c in spec["charts"] if frappe.db.exists("Dashboard Chart", c)]

	if not frappe.db.exists("Dashboard", name):
		if not charts:
			return  # Dashboard requires at least one chart
		frappe.get_doc(
			{
				"doctype": "Dashboard",
				"dashboard_name": name,
				"charts": [{"chart": c, "width": "Half"} for c in charts],
				"cards": [{"card": c} for c in cards],
			}
		).insert(ignore_permissions=True)
		return

	# Existing dashboard: add what is missing, never remove or reorder.
	doc = frappe.get_doc("Dashboard", name)
	have_cards = {r.card for r in doc.get("cards") or []}
	have_charts = {r.chart for r in doc.get("charts") or []}
	changed = False
	for c in cards:
		if c not in have_cards:
			doc.append("cards", {"card": c})
			changed = True
	for c in charts:
		if c not in have_charts:
			doc.append("charts", {"chart": c, "width": "Half"})
			changed = True
	if changed:
		doc.save(ignore_permissions=True)


# --------------------------------------------------------------------------- workspace


class Blocks:
	"""Builds the Workspace `content` block list (header / chart / number_card / shortcut / card / spacer)."""

	def __init__(self, existing=None, prefix="cv"):
		self.blocks = list(existing or [])
		self.prefix = prefix
		self.n = len(self.blocks)

	def add(self, kind, data):
		self.n += 1
		self.blocks.append({"id": f"{self.prefix}{kind[:2]}{self.n:05d}", "type": kind, "data": data})

	def header(self, text):
		self.add("header", {"text": f'<span class="h4"><b>{text}</b></span>', "col": 12})


_Blocks = Blocks  # old name, kept for anything that still imports it


def workspace_roles():
	return [{"role": "Accounts Manager"}, {"role": "System Manager"}, {"role": "Projects Manager"}]


def save_workspace(layout):
	"""Create the Culinova Finance workspace, or replace its content and widgets in place.

	An existing workspace keeps its name, position and owner; only the content and the widget tables are replaced.
	layout = {blocks, hide_custom, charts, number_cards, shortcuts, links, roles}.

	validate() is skipped on purpose (flags.ignore_validate): Workspace.validate (frappe, version-15) refuses a
	public workspace to anyone without the Workspace Manager role unless the site is migrating, and this runs when a
	System Manager saves the demo setting. It also only fills report_ref_doctype, which is set below.
	"""
	if frappe.db.exists("Workspace", WORKSPACE):
		doc = frappe.get_doc("Workspace", WORKSPACE)
	else:
		doc = frappe.new_doc("Workspace")
		doc.update({"label": WORKSPACE, "title": WORKSPACE, "public": 1, "is_hidden": 0})

	doc.content = json.dumps(layout["blocks"])
	doc.hide_custom = cint(layout.get("hide_custom"))
	for table in ("charts", "number_cards", "shortcuts", "links", "roles"):
		doc.set(table, [])
		for row in layout.get(table) or []:
			doc.append(table, row)

	doc.flags.ignore_permissions = True
	doc.flags.ignore_validate = True
	if doc.is_new():
		doc.insert()
	else:
		doc.save()


def is_demo_layout(doc):
	"""True if the workspace content was built by the demo layout (block ids start with DEMO_BLOCK_PREFIX)."""
	try:
		blocks = json.loads(doc.content or "[]")
	except Exception:
		return False
	return any(str(b.get("id", "")).startswith(DEMO_BLOCK_PREFIX) for b in blocks if isinstance(b, dict))


def _workspace(demo=False):
	if demo:
		from culinova.setup.demo_mode import build_demo_workspace

		build_demo_workspace()
		return

	card_rows = _card_rows([label for label, _m in NUMBER_CARDS])
	chart_names = [c[0] for c in CHARTS if frappe.db.exists("Dashboard Chart", c[0])]
	dashboards = [d for d in DASHBOARDS if frappe.db.exists("Dashboard", d)]
	reports = [(r, ref) for r, ref in REPORTS if frappe.db.exists("Report", r)]
	setup = [d for d in SETUP_DOCTYPES if frappe.db.exists("DocType", d)]

	if frappe.db.exists("Workspace", WORKSPACE) and not is_demo_layout(frappe.get_doc("Workspace", WORKSPACE)):
		_extend_workspace(card_rows, chart_names, _shortcut_rows(dashboards, reports, setup))
	else:
		# New workspace, or one that still has the demo layout (demo mode was just turned off): build in full.
		save_workspace(_full_layout(card_rows, chart_names, dashboards, reports, setup))


def _shortcut_rows(dashboards, reports, setup):
	"""Workspace Shortcut rows: dashboards, reports, setup doctypes and the delivery document link."""
	shortcuts = []
	for d in dashboards:
		shortcuts.append({"type": "Dashboard", "label": d, "link_to": d, "doc_view": ""})
	for r, ref in reports:
		shortcuts.append({"type": "Report", "label": r, "link_to": r, "doc_view": "", "report_ref_doctype": ref})
	for d in setup:
		shortcuts.append({"type": "DocType", "label": d, "link_to": d, "doc_view": "" if d == "Culinova Settings" else "List"})
	shortcuts.append({"type": "URL", "label": DELIVERY_LABEL, "url": DELIVERY_URL})
	return shortcuts


def _full_layout(card_rows, chart_names, dashboards, reports, setup):
	"""Layout follows erpnext/accounts/workspace/accounting/accounting.json (v15): content is a JSON string of
	blocks, with matching charts, number_cards and shortcuts child rows."""
	b = Blocks()
	if card_rows:
		b.header("Key Figures")
		for name, _label in card_rows:
			b.add("number_card", {"number_card_name": name, "col": 3})
		b.add("spacer", {"col": 12})
	if chart_names:
		b.header("Charts")
		for c in chart_names:
			b.add("chart", {"chart_name": c, "col": 6})
		b.add("spacer", {"col": 12})
	if dashboards:
		b.header("Dashboards")
		for d in dashboards:
			b.add("shortcut", {"shortcut_name": d, "col": 3})
	b.header("Reports")
	for r, _ref in reports:
		b.add("shortcut", {"shortcut_name": r, "col": 3})
	b.header("Setup")
	for d in setup:
		b.add("shortcut", {"shortcut_name": d, "col": 3})
	b.header("Documents")
	b.add("shortcut", {"shortcut_name": DELIVERY_LABEL, "col": 3})

	return {
		"blocks": b.blocks,
		"hide_custom": 0,
		"charts": [{"chart_name": c, "label": c} for c in chart_names],
		"number_cards": [{"number_card_name": name, "label": label} for name, label in card_rows],
		"shortcuts": _shortcut_rows(dashboards, reports, setup),
		"links": [],
		"roles": workspace_roles(),
	}


def _extend_workspace(card_rows, chart_names, shortcuts):
	"""Add the cards, charts and shortcuts that are not yet on the existing workspace."""
	doc = frappe.get_doc("Workspace", WORKSPACE)
	have_cards = {r.number_card_name for r in doc.get("number_cards") or []}
	have_charts = {r.chart_name for r in doc.get("charts") or []}
	have_shortcuts = {(r.type, r.link_to or r.url) for r in doc.get("shortcuts") or []}

	new_cards = [(n, label) for n, label in card_rows if n not in have_cards]
	new_charts = [c for c in chart_names if c not in have_charts]
	new_shortcuts = [s for s in shortcuts if (s["type"], s.get("link_to") or s.get("url")) not in have_shortcuts]
	if not (new_cards or new_charts or new_shortcuts):
		return

	for name, label in new_cards:
		doc.append("number_cards", {"number_card_name": name, "label": label})
	for c in new_charts:
		doc.append("charts", {"chart_name": c, "label": c})
	for s in new_shortcuts:
		doc.append("shortcuts", dict(s))

	try:
		existing = json.loads(doc.content or "[]")
	except Exception:
		existing = None
	if existing is not None:
		b = Blocks(existing, prefix="cx")
		if new_cards:
			b.header("New Key Figures")
			for name, _label in new_cards:
				b.add("number_card", {"number_card_name": name, "col": 3})
		if new_charts:
			b.header("New Charts")
			for c in new_charts:
				b.add("chart", {"chart_name": c, "col": 6})
		if new_shortcuts:
			b.header("New Reports and Setup")
			for s in new_shortcuts:
				b.add("shortcut", {"shortcut_name": s["label"], "col": 3})
		doc.content = json.dumps(b.blocks)
	doc.flags.ignore_permissions = True
	doc.flags.ignore_validate = True  # see save_workspace
	doc.save()
