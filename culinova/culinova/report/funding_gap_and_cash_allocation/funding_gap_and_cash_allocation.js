frappe.query_reports["Funding Gap and Cash Allocation"] = {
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
			fieldname: "basis",
			label: __("Basis"),
			fieldtype: "Select",
			options: "Project Life\n13 Weeks",
			default: "Project Life",
		},
		{
			fieldname: "start_date",
			label: __("Start Date (13 Weeks)"),
			fieldtype: "Date",
			default: frappe.datetime.add_days(
				frappe.datetime.get_today(),
				-((new Date().getDay() + 6) % 7)
			),
			depends_on: "eval:doc.basis=='13 Weeks'",
		},
		{
			fieldname: "include_pipeline",
			label: __("Include Pipeline (13 Weeks)"),
			fieldtype: "Select",
			options: "Use Settings\nYes\nNo",
			default: "Use Settings",
			depends_on: "eval:doc.basis=='13 Weeks'",
		},
	],
	onload(report) {
		// Phase 1 demo: the 13-week basis belongs to a later phase, so only "Project Life" is offered. The server also
		// ignores "13 Weeks" while the demo setting is on, so this only tidies the filter bar.
		frappe.call({
			method: "culinova.setup.demo_mode.demo_mode_enabled",
			callback(r) {
				if (!r.message) return;
				const basis = report.get_filter("basis", false);
				if (!basis) return;
				basis.df.options = "Project Life";
				basis.refresh();
				basis.set_value("Project Life");
				report.toggle_filter_display("basis", true);
			},
		});
	},
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (
			data &&
			data.exceeds_liquidity === __("Yes") &&
			["project", "cumulative_need", "exceeds_liquidity"].includes(column.fieldname)
		) {
			value = `<span style="color: var(--red-600); font-weight: 600">${value}</span>`;
		}
		return value;
	},
};
