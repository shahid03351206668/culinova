// Culinova: "Fetch from Orders" on Project (fills the Cash Schedule from unbilled Sales Order and unpaid Purchase
// Order payment schedule rows). Server side: culinova.utils.project_schedule.fetch_from_orders
frappe.ui.form.on("Project", {
	refresh(frm) {
		if (frm.is_new()) return;
		if (!frappe.user.has_role(["Projects Manager", "Accounts Manager", "System Manager"])) return;

		frm.add_custom_button(
			__("Fetch from Orders"),
			() => {
				if (frm.is_dirty()) {
					frappe.msgprint(__("Please save the project first."));
					return;
				}
				frappe.call({
					method: "culinova.utils.project_schedule.fetch_from_orders",
					args: { project: frm.doc.name },
					freeze: true,
					freeze_message: __("Reading order payment schedules..."),
					callback(r) {
						if (!r.message) return;
						frappe.show_alert({
							message: __("{0} schedule line(s) added", [r.message.added]),
							indicator: r.message.added ? "green" : "blue",
						});
						frm.reload_doc();
					},
				});
			},
			__("Cash Schedule")
		);
	},
});
