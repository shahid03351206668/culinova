frappe.query_reports["Cash Forecast 13 Week"] = {
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
		},
		{ fieldname: "project", label: __("Project"), fieldtype: "Link", options: "Project" },
		{
			fieldname: "start_date",
			label: __("Start Date"),
			fieldtype: "Date",
			// this Monday
			default: frappe.datetime.add_days(
				frappe.datetime.get_today(),
				-((new Date().getDay() + 6) % 7)
			),
			reqd: 1,
		},
		{
			fieldname: "include_pipeline",
			label: __("Include Pipeline"),
			fieldtype: "Select",
			options: "Use Settings\nYes\nNo",
			default: "Use Settings",
		},
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (data && data.flag_weeks && data.flag_weeks.includes(column.fieldname)) {
			value = `<span style="color: var(--red-600); font-weight: 600">${value}</span>`;
		}
		return value;
	},
};
