frappe.query_reports["Budget vs Actual vs Forecast"] = {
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
			fieldname: "fiscal_year",
			label: __("Fiscal Year"),
			fieldtype: "Link",
			options: "Fiscal Year",
			default: frappe.defaults.get_user_default("fiscal_year"),
		},
		{ fieldname: "project", label: __("Project"), fieldtype: "Link", options: "Project" },
		{ fieldname: "cost_center", label: __("Cost Center"), fieldtype: "Link", options: "Cost Center" },
		{
			fieldname: "account_type",
			label: __("Account Type"),
			fieldtype: "Select",
			options: "Expense\nIncome\nBoth",
			default: "Expense",
		},
		{
			fieldname: "view_by",
			label: __("View By"),
			fieldtype: "Select",
			options: "Month\nAccount\nProject",
			default: "Month",
		},
	],
};
