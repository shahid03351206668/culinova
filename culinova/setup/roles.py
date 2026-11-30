"""Role "Project Cost Estimator" and the Project track_changes property. Idempotent, each part isolated.

NOT done here: giving the role permissions on Project. frappe.permissions.add_permission first copies every standard
permission rule of the doctype into Custom DocPerm, which would silently freeze the client's Project permission
setup. Grant it once in Role Permissions Manager (see TESTING.md).
"""

import frappe

ROLE = "Project Cost Estimator"


def run():
	for fn in (_role, _track_changes):
		try:
			fn()
		except Exception:
			frappe.log_error(title=f"Culinova setup: roles.{fn.__name__}", message=frappe.get_traceback())


def _role():
	if not frappe.db.exists("Role", ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 1}).insert(ignore_permissions=True)


def _track_changes():
	"""Turn on track_changes for Project through a Property Setter so edits are audited (Version log)."""
	if frappe.db.get_value("Property Setter", {"doc_type": "Project", "property": "track_changes"}, "name"):
		return
	frappe.make_property_setter(
		{
			"doctype": "Project",
			"doctype_or_field": "DocType",
			"property": "track_changes",
			"value": "1",
			"property_type": "Check",
		}
	)
