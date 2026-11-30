"""Custom Fields on Project and Sales Order. Idempotent: safe to run on every migrate (additive only)."""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

CUSTOM_FIELDS = {
	"Project": [
		{
			"fieldname": "culinova_forecast_section",
			"fieldtype": "Section Break",
			"label": "Cost to Complete",
			"insert_after": "users",
			"collapsible": 1,
		},
		{
			"fieldname": "culinova_cost_forecast_lines",
			"fieldtype": "Table",
			"label": "Cost to Complete Lines",
			"options": "Culinova Cost Forecast Line",
			"insert_after": "culinova_forecast_section",
		},
		{
			"fieldname": "contract_value_override",
			"fieldtype": "Currency",
			"label": "Contract Value Override",
			"description": "Optional. Leave empty to use the sum of valid Sales Orders for this project.",
			"insert_after": "culinova_cost_forecast_lines",
		},
		{
			"fieldname": "culinova_cash_schedule_section",
			"fieldtype": "Section Break",
			"label": "Cash Schedule (Expected Collections and Payments)",
			"insert_after": "contract_value_override",
			"collapsible": 1,
		},
		{
			"fieldname": "culinova_cash_schedule",
			"fieldtype": "Table",
			"label": "Cash Schedule",
			"options": "Culinova Project Cash Schedule Line",
			"insert_after": "culinova_cash_schedule_section",
		},
	],
	"Sales Order": [
		{
			"fieldname": "culinova_exclude_from_contract",
			"fieldtype": "Check",
			"label": "Exclude from Project Contract Value",
			"description": "Tick on a replacement or duplicate order that was NOT cancelled, so the project's contract value does not count it twice. Amended orders do not need this (the original is cancelled).",
			"insert_after": "project",
			"default": "0",
		},
	],
}


def run():
	create_custom_fields(CUSTOM_FIELDS, update=True)
