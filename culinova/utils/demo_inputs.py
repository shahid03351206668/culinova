"""OPTIONAL demo helper: a few clearly marked sample lines on ONE project, and the call that removes exactly those.

Why: sections 8 (Expected Future Collections), 16 (Expected Future Payments) and 17 (Cost to Complete) of the
Project Financial Control report show 0 until someone has entered Cash Schedule and Cost to Complete lines. If the
demo projects have none yet, these samples let the numbers appear.

Rules:
  * Never run automatically (not from migrate, hooks or the scheduler). System Manager only.
  * Touches only the Project you pass: adds lines to its Cost to Complete and Cash Schedule tables, or removes them.
  * Every sample line is marked: the Notes (Cost to Complete) or Description (Cash Schedule) starts with "DEMO".
    remove_demo_inputs deletes exactly the lines whose text starts with "DEMO", nothing else.
  * The sample amounts are made-up round numbers, not derived from the project. They change Cost to Complete,
    Estimated Final Cost, Expected Final Profit and the forecast for that project, so remove them after the demo.

Use (from the bench folder):
	bench --site <site> execute culinova.utils.demo_inputs.add_demo_inputs --kwargs "{'project': 'PROJ-0001'}"
	bench --site <site> execute culinova.utils.demo_inputs.remove_demo_inputs --kwargs "{'project': 'PROJ-0001'}"
"""

import frappe
from frappe import _
from frappe.utils import add_days, today

MARK = "DEMO"
COST_TABLE = "culinova_cost_forecast_lines"
SCHEDULE_TABLE = "culinova_cash_schedule"

# category (a Culinova Cost Category), original budget, remaining estimate, days from today for Expected From / To, note
SAMPLE_COST_LINES = [
	("Materials", 120000, 40000, 0, 60, "DEMO sample: materials still to be ordered"),
	("Labour", 80000, 30000, 0, 90, "DEMO sample: remaining labour"),
	("Other", 20000, 10000, 15, 75, "DEMO sample: other remaining site costs"),
]

# direction, category, days from today (Expected Date), amount, description
SAMPLE_SCHEDULE_LINES = [
	("Inflow", "Milestone", 30, 150000, "DEMO sample: completion milestone"),
	("Inflow", "Retention", 90, 20000, "DEMO sample: retention release"),
	("Outflow", "Subcontractor", 21, 60000, "DEMO sample: subcontractor payment"),
	("Outflow", "Advance", 10, 25000, "DEMO sample: supplier advance before invoice"),
]


@frappe.whitelist()
def add_demo_inputs(project):
	"""Add the sample lines to the project. A table that already has DEMO lines is left alone (safe to repeat)."""
	doc = _load(project)
	categories = _categories()
	added = {"cost_to_complete": 0, "cash_schedule": 0}

	if not _marked(doc, COST_TABLE, "notes"):
		for category, budget, estimate, from_days, to_days, note in SAMPLE_COST_LINES:
			doc.append(
				COST_TABLE,
				{
					"category": category if category in categories else categories[0],
					"original_budget": budget,
					"estimate_to_complete": estimate,
					"expected_from": add_days(today(), from_days),
					"expected_to": add_days(today(), to_days),
					"notes": note,
				},
			)
			added["cost_to_complete"] += 1

	if not _marked(doc, SCHEDULE_TABLE, "description"):
		for direction, category, days, amount, description in SAMPLE_SCHEDULE_LINES:
			doc.append(
				SCHEDULE_TABLE,
				{
					"direction": direction,
					"category": category,
					"expected_date": add_days(today(), days),
					"amount": amount,
					"status": "Planned",
					"description": description,
				},
			)
			added["cash_schedule"] += 1

	if any(added.values()):
		doc.save()
	return {"project": project, "added": added}


@frappe.whitelist()
def remove_demo_inputs(project):
	"""Remove exactly the lines whose Notes / Description start with "DEMO" from the project. Nothing else is touched."""
	doc = _load(project)
	removed = {
		"cost_to_complete": _remove_marked(doc, COST_TABLE, "notes"),
		"cash_schedule": _remove_marked(doc, SCHEDULE_TABLE, "description"),
	}
	if any(removed.values()):
		doc.save()
	return {"project": project, "removed": removed}


# --------------------------------------------------------------------------- helpers


def _load(project):
	frappe.only_for("System Manager")
	if not project or not frappe.db.exists("Project", project):
		frappe.throw(_("Project {0} does not exist").format(project))
	frappe.has_permission("Project", "write", doc=project, throw=True)
	return frappe.get_doc("Project", project)


def _categories():
	"""Names of the existing Cost Categories (the patch seeds Materials, Labour, Other ... ). At least one is needed."""
	names = frappe.get_all("Culinova Cost Category", pluck="name", order_by="name")
	if not names:
		frappe.throw(_("There is no Cost Category yet. Run bench migrate first (it creates the standard categories)."))
	return names


def _is_marked(row, field):
	return (row.get(field) or "").strip().startswith(MARK)


def _marked(doc, table, field):
	return any(_is_marked(row, field) for row in doc.get(table) or [])


def _remove_marked(doc, table, field):
	rows = list(doc.get(table) or [])
	doomed = [row for row in rows if _is_marked(row, field)]
	for row in doomed:
		doc.remove(row)
	for index, row in enumerate(doc.get(table) or [], start=1):
		row.idx = index
	return len(doomed)
