"""after_migrate entry point.

Each step is isolated: a failure is logged to the Error Log and never raised, so it can never
break `bench migrate` or stop the other steps.

Order matters: dashboards (respects the Phase 1 demo setting) first, then demo_mode (reports on/off, removal of the
later-phase dashboard items, check for links to hidden items).
"""

import importlib

import frappe

STEPS = (
	"culinova.setup.custom_fields",
	"culinova.setup.roles",
	"culinova.setup.dashboards",
	"culinova.setup.demo_mode",
)


def run():
	for module_path in STEPS:
		try:
			importlib.import_module(module_path).run()
		except Exception:
			frappe.log_error(title=f"Culinova after_migrate: {module_path}", message=frappe.get_traceback())
