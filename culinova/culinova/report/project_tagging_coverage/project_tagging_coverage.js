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
			fieldname: "view",
			label: __("View"),
			fieldtype: "Select",
			options: "Coverage Summary\nUntagged Worklist\nUntagged GL by Account",
			default: "Coverage Summary",
		},
		{
			fieldname: "group_by",
			label: __("Group By"),
			fieldtype: "Select",
			options: "Document Type\nMonth",
			default: "Document Type",
			depends_on: "eval:doc.view=='Coverage Summary'",
		},
		{
			fieldname: "include_drafts",
			label: __("Include Drafts"),
			fieldtype: "Check",
			default: 0,
		},
		{
			fieldname: "document_type",
			label: __("Document Type"),
			fieldtype: "Select",
			options:
				"\nPurchase Order\nPurchase Receipt\nSales Order\nPurchase Invoice\nSales Invoice\nPayment Entry\nJournal Entry\nGL Entry",
			depends_on: "eval:doc.view=='Untagged Worklist'",
			mandatory_depends_on: "eval:doc.view=='Untagged Worklist'",
		},
		{
			fieldname: "min_value",
			label: __("Minimum Value"),
			fieldtype: "Currency",
			default: 0,
			depends_on: "eval:doc.view=='Untagged Worklist'",
		},
	],
};
