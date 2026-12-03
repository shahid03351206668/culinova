import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from culinova.utils.common import is_demo_mode


def _system_run():
	"""True during migrate, patches, install and imports. The seed patch saves these settings at migrate time; the
	demo switch must not be applied from there (after_migrate does it once everything is in place)."""
	flags = frappe.flags
	return bool(flags.in_patch or flags.in_migrate or flags.in_install or flags.in_import)


class CulinovaSettings(Document):
	def validate(self):
		if _system_run():
			return
		# Compare with the stored value (a site that never stored it counts as on, like the field default).
		changed = is_demo_mode() != bool(cint(self.demo_mode))
		self.flags.culinova_demo_mode_changed = changed
		if changed and "System Manager" not in frappe.get_roles():
			frappe.throw(_("Only a System Manager can change the Phase 1 demo setting."), frappe.PermissionError)

	def on_update(self):
		"""When the demo switch changed, make the site match it and tell the user what changed.

		Never blocks the save: a failure is logged and shown as a warning.
		"""
		if _system_run() or not self.flags.culinova_demo_mode_changed:
			return
		try:
			from culinova.setup.demo_mode import apply, describe

			result = apply(rebuild_dashboards=True)
			frappe.msgprint(
				describe(result),
				title=_("Phase 1 demo setting applied"),
				indicator="orange" if result["warnings"] else "green",
			)
		except Exception:
			frappe.log_error(title="Culinova: applying the Phase 1 demo setting", message=frappe.get_traceback())
			frappe.msgprint(
				_("The setting was saved but applying it failed. See the Error Log (search 'Culinova')."),
				title=_("Phase 1 demo setting"),
				indicator="red",
			)
