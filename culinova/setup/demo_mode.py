"""Phase 1 demo mode: show only Project Financial Control, hide everything else without deleting any code.

One switch: Culinova Settings > "Phase 1 demo: show only Project Financial Control" (demo_mode, on by default).

While it is ON, apply():
  * enables the Phase 1 reports and disables the later-phase reports (Report.disabled; a disabled report cannot be
    opened: frappe.desk.query_report.get_report_doc throws "Report ... is disabled");
  * rebuilds the "Culinova Finance" workspace with Phase 1 content only (build_demo_workspace);
  * removes the later-phase Number Cards, Dashboard Charts and Dashboards that setup/dashboards.py created, and
    keeps the single "Project Financial Control" dashboard.
While it is OFF, apply() re-enables every report and setup/dashboards.py recreates everything (the later-phase
definitions stay in that file; nothing is deleted from code).

apply() is idempotent and every step is isolated in its own try/except with frappe.log_error, so it can never break
`bench migrate` or a save of Culinova Settings. It runs from after_migrate (culinova.setup.demo_mode.run) and from
Culinova Settings on_update when the setting changed.
"""

import frappe
from frappe import _
from frappe.utils import cint, escape_html

from culinova.setup import dashboards as dash
from culinova.utils.common import is_demo_mode

SETTINGS = "Culinova Settings"

# Reports of the 24 Project Financial Control sections. Always enabled.
PHASE1_REPORTS = [
	"Project Financial Control",
	"Project Receivables",
	"Project Payables",
	"Commitments and Unpaid POs",
	"Project Cash Flow",
	"Project Cash Flow Forecast",
	"Funding Gap and Cash Allocation",
]

# Later phases. Report.disabled = 1 while demo mode is on, 0 when it is off.
LATER_REPORTS = [
	"Budget vs Actual vs Forecast",
	"Cash Forecast 13 Week",
	"Weekly Cash Position",
	"Project Tagging Coverage",
]

# Demo workspace: link cards, in order. Together these are exactly PHASE1_REPORTS.
REPORT_GROUPS = [
	("Overview", ["Project Financial Control"]),
	("Receivables and Payables", ["Project Receivables", "Project Payables"]),
	("Costs and Commitments", ["Commitments and Unpaid POs"]),
	("Cash Flow and Funding", ["Project Cash Flow", "Project Cash Flow Forecast", "Funding Gap and Cash Allocation"]),
]

# Doctypes of this app that must not be linked from any workspace in demo mode.
HIDDEN_DOCTYPES = ("Financial Plan", "Cash Forecast Adjustment", "Culinova Settings")


@frappe.whitelist()
def demo_mode_enabled():
	"""For report scripts (Funding Gap hides its 13-week basis while demo mode is on). Any logged-in user."""
	return is_demo_mode()


def run():
	"""after_migrate step. The dashboards step has already run (it respects demo mode), so only the rest is done."""
	apply(rebuild_dashboards=False)


def apply(rebuild_dashboards=False):
	"""Make the site match the demo setting. Idempotent. Returns a dict, see describe().

	rebuild_dashboards: also run setup/dashboards.py (needed when called from the settings form after a switch;
	after_migrate has already run it as its own step).
	"""
	demo = is_demo_mode()
	result = {
		"demo": demo,
		"reports": [],
		"removed": {"dashboards": [], "charts": [], "cards": []},
		"warnings": [],
	}

	def step(name, fn):
		try:
			fn()
		except Exception:
			frappe.log_error(title=f"Culinova demo mode: {name}", message=frappe.get_traceback())
			result["warnings"].append(_("Step '{0}' failed. See the Error Log (search 'Culinova').").format(name))

	step("settings defaults", ensure_defaults)
	step("reports", lambda: set_report_state(demo))
	if rebuild_dashboards:
		step("dashboards", dash.run)
	if demo:
		step("remove later-phase dashboard items", lambda: _remove_later_items(result))
		step("check for links to hidden items", lambda: result["warnings"].extend(find_hidden_references()))
	result["reports"] = [r for r in LATER_REPORTS if frappe.db.exists("Report", r)]
	step("clear cache", frappe.clear_cache)
	return result


def describe(result):
	"""HTML for frappe.msgprint after a switch."""
	if result["demo"]:
		removed = result["removed"]
		parts = [
			"<p><b>" + escape_html(_("Phase 1 demo is ON: only Project Financial Control is shown.")) + "</b></p><ul>",
			"<li>"
			+ escape_html(
				_("Reports hidden: {0}").format(", ".join(result["reports"]) or _("none found"))
			)
			+ "</li>",
			"<li>"
			+ escape_html(
				_("The {0} workspace lists the {1} Project Financial Control reports, the key figures, the chart and the delivery document.").format(
					dash.WORKSPACE, len(PHASE1_REPORTS)
				)
			)
			+ "</li>",
			"<li>"
			+ escape_html(
				_("Removed from the dashboard screens: {0} number cards, {1} charts, {2} dashboards (they come back when demo mode is turned off).").format(
					len(removed["cards"]), len(removed["charts"]), len(removed["dashboards"])
				)
			)
			+ "</li>",
			"<li>" + escape_html(_("No alert emails are sent while demo mode is on.")) + "</li></ul>",
		]
	else:
		parts = [
			"<p><b>" + escape_html(_("Phase 1 demo is OFF: everything is shown again.")) + "</b></p><ul>",
			"<li>"
			+ escape_html(_("Reports enabled again: {0}").format(", ".join(result["reports"]) or _("none found")))
			+ "</li>",
			"<li>"
			+ escape_html(_("Dashboards, number cards, charts and the {0} workspace were rebuilt in full.").format(dash.WORKSPACE))
			+ "</li>",
			"<li>"
			+ escape_html(_("Alert emails are sent only if 'Send alert emails' is ticked."))
			+ "</li></ul>",
		]
	if result["warnings"]:
		parts.append("<p><b>" + escape_html(_("Please check:")) + "</b></p><ul>")
		parts.extend("<li>" + escape_html(w) + "</li>" for w in result["warnings"])
		parts.append("</ul>")
	parts.append("<p>" + escape_html(_("Reload the browser page to refresh the menus.")) + "</p>")
	return "".join(parts)


# --------------------------------------------------------------------------- steps


def ensure_defaults():
	"""Store the defaults of the two new switches on a site whose settings were saved before they existed.

	A Single stores only the fields that were saved. On such a site the form would show an empty "demo mode" box
	(and frappe.db.get_single_value would return 0) although the field default is on. If the Single has no rows at
	all (never saved) nothing is written: the form then fills every default itself, and is_demo_mode() treats the
	missing row as on.
	"""
	stored = frappe.db.get_singles_dict(SETTINGS)
	if not stored:
		return
	for fieldname, default in (("demo_mode", 1), ("enable_alerts", 0)):
		if fieldname not in stored:
			frappe.db.set_single_value(SETTINGS, fieldname, default)


def set_report_state(demo):
	"""Phase 1 reports enabled; later-phase reports disabled in demo mode and enabled otherwise.

	Written with db.set_value(update_modified=False): the standard report sync re-imports a report only when the
	JSON file's `modified` is newer than the database's (frappe/modules/import_file.py), so leaving `modified`
	alone keeps the flag across migrates; if a report JSON is ever updated, this step runs again right after sync.
	"""
	for name in PHASE1_REPORTS:
		_set_disabled(name, 0)
	for name in LATER_REPORTS:
		_set_disabled(name, 1 if demo else 0)


def _set_disabled(report, value):
	if not frappe.db.exists("Report", report):
		return
	if cint(frappe.db.get_value("Report", report, "disabled")) == value:
		return
	frappe.db.set_value("Report", report, "disabled", value, update_modified=False)


def build_demo_workspace():
	"""Create or rebuild the Culinova Finance workspace with Phase 1 content only (called by setup/dashboards.py)."""
	cards = dash._card_rows(dash.PHASE1_CARDS)
	charts = [c for c in dash.PHASE1_CHARTS if frappe.db.exists("Dashboard Chart", c)]
	dashboards = [d for d in dash.PHASE1_DASHBOARDS if frappe.db.exists("Dashboard", d)]
	groups = []
	for title, names in REPORT_GROUPS:
		present = [r for r in names if frappe.db.exists("Report", r)]
		if present:
			groups.append((title, present))

	b = dash.Blocks(prefix=dash.DEMO_BLOCK_PREFIX)
	if cards:
		b.header("Key Figures")
		for name, _label in cards:
			b.add("number_card", {"number_card_name": name, "col": 3})
		b.add("spacer", {"col": 12})
	if charts:
		b.header("Contract vs Estimated Final Cost")
		for c in charts:
			b.add("chart", {"chart_name": c, "col": 12})
		b.add("spacer", {"col": 12})
	b.header("Reports")
	for title, _reports in groups:
		b.add("card", {"card_name": title, "col": 4})
	b.add("spacer", {"col": 12})
	b.header("Dashboard and Documents")
	for d in dashboards:
		b.add("shortcut", {"shortcut_name": d, "col": 3})
	b.add("shortcut", {"shortcut_name": dash.DELIVERY_LABEL, "col": 3})

	links = []
	for title, reports in groups:
		links.append({"type": "Card Break", "label": title, "link_count": len(reports), "hidden": 0})
		for r in reports:
			links.append(
				{
					"type": "Link",
					"label": r,
					"link_type": "Report",
					"link_to": r,
					"is_query_report": 1,
					"onboard": 0,
					"hidden": 0,
				}
			)

	shortcuts = [{"type": "Dashboard", "label": d, "link_to": d, "doc_view": ""} for d in dashboards]
	shortcuts.append({"type": "URL", "label": dash.DELIVERY_LABEL, "url": dash.DELIVERY_URL})

	dash.save_workspace(
		{
			"blocks": b.blocks,
			"hide_custom": 1,  # no automatic "Custom Documents" / "Custom Reports" cards
			"charts": [{"chart_name": c, "label": c} for c in charts],
			"number_cards": [{"number_card_name": name, "label": label} for name, label in cards],
			"shortcuts": shortcuts,
			"links": links,
			"roles": dash.workspace_roles(),
		}
	)


def _remove_later_items(result):
	"""Delete the later-phase Dashboards, Dashboard Charts and Number Cards that setup/dashboards.py created.

	Only records named in setup/dashboards.py are touched. The workspace was rebuilt first, so nothing links to them.
	Order: dashboards (they reference charts and cards), then charts, then cards. Deleted with force=1: the link
	check is skipped because the only references were the dashboards and workspace entries removed above.
	setup/dashboards.py recreates them when demo mode is turned off.
	"""
	later_dashboards = [n for n in dash.DASHBOARDS if n not in dash.PHASE1_DASHBOARDS]
	later_charts = [c[0] for c in dash.CHARTS if c[0] not in dash.PHASE1_CHARTS]
	later_cards = [label for label, _method in dash.NUMBER_CARDS if label not in dash.PHASE1_CARDS]

	for name in later_dashboards:
		if frappe.db.exists("Dashboard", name):
			_delete("Dashboard", name, result, "dashboards")
	for name in later_charts:
		if frappe.db.exists("Dashboard Chart", name):
			_delete("Dashboard Chart", name, result, "charts")
	for label in later_cards:
		for name in frappe.get_all("Number Card", filters={"label": label}, pluck="name"):
			_delete("Number Card", name, result, "cards")


def _delete(doctype, name, result, key):
	try:
		frappe.delete_doc(doctype, name, force=1, ignore_permissions=True)
		result["removed"][key].append(name)
	except Exception:
		frappe.log_error(title=f"Culinova demo mode: remove {doctype} {name}", message=frappe.get_traceback())
		result["warnings"].append(_("Could not remove {0} '{1}'. See the Error Log (search 'Culinova').").format(doctype, name))


def find_hidden_references():
	"""Warnings for anything in ANY workspace that still points at a hidden report, dashboard item or doctype.

	Reads only: other workspaces are not ours to edit. Covers shortcuts, link cards, charts and number cards, and
	reports any other workspace that belongs to the Culinova module.
	"""
	hidden_charts = [c[0] for c in dash.CHARTS if c[0] not in dash.PHASE1_CHARTS]
	hidden_cards = [label for label, _method in dash.NUMBER_CARDS if label not in dash.PHASE1_CARDS]
	hidden_dashboards = [n for n in dash.DASHBOARDS if n not in dash.PHASE1_DASHBOARDS]
	hidden_reports = set(LATER_REPORTS)
	hidden_doctypes = set(HIDDEN_DOCTYPES)
	found = []

	sc = frappe.qb.DocType("Workspace Shortcut")
	for r in frappe.qb.from_(sc).select(sc.parent, sc.type, sc.link_to).where(sc.parenttype == "Workspace").run(as_dict=True):
		if (
			(r.type == "Report" and r.link_to in hidden_reports)
			or (r.type == "DocType" and r.link_to in hidden_doctypes)
			or (r.type == "Dashboard" and r.link_to in hidden_dashboards)
		):
			found.append(_("Workspace '{0}' has a shortcut to the hidden item '{1}'.").format(r.parent, r.link_to))

	ln = frappe.qb.DocType("Workspace Link")
	for r in frappe.qb.from_(ln).select(ln.parent, ln.link_type, ln.link_to).where(ln.parenttype == "Workspace").run(as_dict=True):
		if (r.link_type == "Report" and r.link_to in hidden_reports) or (
			r.link_type == "DocType" and r.link_to in hidden_doctypes
		):
			found.append(_("Workspace '{0}' has a link to the hidden item '{1}'.").format(r.parent, r.link_to))

	ch = frappe.qb.DocType("Workspace Chart")
	for r in frappe.qb.from_(ch).select(ch.parent, ch.chart_name).where(ch.parenttype == "Workspace").run(as_dict=True):
		if r.chart_name in hidden_charts:
			found.append(_("Workspace '{0}' shows the hidden chart '{1}'.").format(r.parent, r.chart_name))

	nc = frappe.qb.DocType("Workspace Number Card")
	for r in frappe.qb.from_(nc).select(nc.parent, nc.number_card_name).where(nc.parenttype == "Workspace").run(as_dict=True):
		if r.number_card_name in hidden_cards:
			found.append(_("Workspace '{0}' shows the hidden number card '{1}'.").format(r.parent, r.number_card_name))

	for name in frappe.get_all("Workspace", filters={"module": "Culinova"}, pluck="name"):
		if name != dash.WORKSPACE:
			found.append(_("Workspace '{0}' belongs to the Culinova module and may list hidden items.").format(name))
	return found
