"""Custom Fields on Project. Idempotent: safe to run on every migrate."""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

CUSTOM_FIELDS = {
	"Project": [
		{
			"fieldname": "culinova_forecast_section",
			"fieldtype": "Section Break",
			"label": "Cost Forecast",
			"insert_after": "users",
			"collapsible": 1,
		},
		{
			"fieldname": "culinova_cost_forecast_lines",
			"fieldtype": "Table",
			"label": "Cost Forecast Lines",
			"options": "Culinova Cost Forecast Line",
			"insert_after": "culinova_forecast_section",
		},
		{
			"fieldname": "contract_value_override",
			"fieldtype": "Currency",
			"label": "Contract Value Override",
			"description": "Optional. Leave empty to use the sum of submitted Sales Orders for this project.",
			"insert_after": "culinova_cost_forecast_lines",
		},
	]
}


def run():
	create_custom_fields(CUSTOM_FIELDS, update=True)
