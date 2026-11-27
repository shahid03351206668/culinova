frappe.query_reports["Project Financial Control"] = {
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
		},
		{
			fieldname: "from_date",
			label: __("Cash From"),
			fieldtype: "Date",
			default: frappe.datetime.year_start(),
			reqd: 1,
		},
		{
			fieldname: "to_date",
			label: __("As At / Cash To"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
			reqd: 1,
		},
		{ fieldname: "project", label: __("Project"), fieldtype: "Link", options: "Project" },
		{
			fieldname: "status",
			label: __("Status"),
			fieldtype: "Select",
			options: "\nOpen\nCompleted\nOn hold\nCancelled",
			default: "Open",
		},
		{
			fieldname: "show_cost_lines",
			label: __("Show Cost Forecast Lines"),
			fieldtype: "Check",
			default: 0,
		},
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (!data) return value;
		const red = (v) => `<span style="color: var(--red-600); font-weight: 600">${v}</span>`;
		const orange = (v) => `<span style="color: var(--orange-600); font-weight: 600">${v}</span>`;
		if (["project", "margin_pct", "expected_profit"].includes(column.fieldname) && data.below_margin) {
			value = red(value);
		}
		if (["forecast_status", "forecast_updated"].includes(column.fieldname) && data.stale) {
			value = orange(value);
		}
		return value;
	},
};
