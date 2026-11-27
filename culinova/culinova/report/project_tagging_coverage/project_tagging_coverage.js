frappe.query_reports["Project Tagging Coverage"] = {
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
		{
			fieldname: "group_by",
			label: __("Group By"),
			fieldtype: "Select",
			options: "Document Type\nMonth",
			default: "Document Type",
		},
		{
			fieldname: "include_drafts",
			label: __("Include Drafts"),
			fieldtype: "Check",
			default: 0,
		},
		{
			fieldname: "show_untagged",
			label: __("Show Untagged Documents"),
			fieldtype: "Check",
			default: 0,
		},
		{
			fieldname: "document_type",
			label: __("Document Type"),
			fieldtype: "Select",
			options:
				"\nPurchase Order\nSales Order\nPurchase Invoice\nSales Invoice\nPayment Entry\nJournal Entry\nGL Entry",
			depends_on: "eval:doc.show_untagged",
			mandatory_depends_on: "eval:doc.show_untagged",
		},
	],
};
