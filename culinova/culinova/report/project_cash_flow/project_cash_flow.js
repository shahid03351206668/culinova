frappe.query_reports["Project Cash Flow"] = {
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
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.year_start(),
			reqd: 1,
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
			reqd: 1,
		},
		{ fieldname: "project", label: __("Project"), fieldtype: "Link", options: "Project" },
		{
			fieldname: "period",
			label: __("Period"),
			fieldtype: "Select",
			options: "Month\nWeek",
			default: "Month",
		},
		{
			fieldname: "summarise",
			label: __("Summarise By"),
			fieldtype: "Select",
			options: "Project and Period\nPeriod Only",
			default: "Project and Period",
		},
	],
};
