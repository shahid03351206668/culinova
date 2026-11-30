import frappe

DEFAULT_CATEGORIES = [
	"Materials",
	"Subcontractors",
	"Installation",
	"Labour",
	"Transport",
	"Site Expenses",
	"Equipment",
	"Other",
]


def execute():
	"""Seed the cost categories (never overwrites) and map legacy free-text categories.

	Wrapped so a failure is logged and can never break bench migrate.
	"""
	try:
		for name in DEFAULT_CATEGORIES:
			if not frappe.db.exists("Culinova Cost Category", name):
				frappe.get_doc({"doctype": "Culinova Cost Category", "category_name": name}).insert(
					ignore_permissions=True
				)

		# Legacy rows: copy the old text into the new Link field when it matches a category name exactly.
		frappe.db.sql(
			"""
			UPDATE `tabCulinova Cost Forecast Line` AS ln
			JOIN `tabCulinova Cost Category` AS cat ON cat.name = ln.cost_category
			SET ln.category = cat.name
			WHERE IFNULL(ln.category, '') = ''
			"""
		)
	except Exception:
		frappe.log_error(title="Culinova patch: seed_cost_categories", message=frappe.get_traceback())
