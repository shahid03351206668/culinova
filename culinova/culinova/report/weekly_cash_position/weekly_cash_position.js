frappe.query_reports["Weekly Cash Position"] = {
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
			fieldname: "include_pipeline",
			label: __("Include Pipeline"),
			fieldtype: "Select",
			options: "Use Settings\nYes\nNo",
			default: "Use Settings",
		},
	],
};
