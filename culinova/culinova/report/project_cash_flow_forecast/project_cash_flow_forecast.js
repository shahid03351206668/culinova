frappe.query_reports["Project Cash Flow Forecast"] = {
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
			fieldname: "project",
			label: __("Project (blank = All Projects)"),
			fieldtype: "Link",
			options: "Project",
		},
		{
			fieldname: "from_date",
			label: __("From"),
			fieldtype: "Date",
			// Start of the fiscal year (ERPNext helper, as in the standard accounts reports); calendar year if unknown.
			// Only the display starts here: the cumulative figures keep the earlier history.
			default: (() => {
				const fy =
					typeof erpnext !== "undefined" && erpnext.utils.get_fiscal_year(frappe.datetime.get_today(), true);
				return (fy && fy[1]) || frappe.datetime.year_start();
			})(),
		},
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (data && column.fieldname === "cumulative" && data.cumulative < 0) {
			value = `<span style="color: var(--red-600); font-weight: 600">${value}</span>`;
		}
		return value;
	},
};
