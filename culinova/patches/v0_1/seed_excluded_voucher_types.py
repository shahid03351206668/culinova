import frappe

DEFAULT_EXCLUDED = [
	"Opening Entry",
	"Depreciation Entry",
	"Exchange Rate Revaluation",
	"Exchange Gain Or Loss",
	"Deferred Revenue",
	"Deferred Expense",
]


def execute():
	"""Seed the editable exclusion list once. Never overwrites a list someone already saved."""
	settings = frappe.get_single("Culinova Settings")
	if settings.get("excluded_voucher_types"):
		return
	for voucher_type in DEFAULT_EXCLUDED:
		settings.append("excluded_voucher_types", {"voucher_type": voucher_type})
	settings.flags.ignore_permissions = True
	settings.save()
