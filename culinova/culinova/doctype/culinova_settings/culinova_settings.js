frappe.ui.form.on("Culinova Settings", {
	refresh(frm) {
		// Remember the saved value of the demo switch so after_save can tell whether it changed.
		if (frm._culinova_demo_mode === undefined) {
			frm._culinova_demo_mode = cint(frm.doc.demo_mode);
		}
	},

	after_save(frm) {
		const now = cint(frm.doc.demo_mode);
		if (frm._culinova_demo_mode !== undefined && frm._culinova_demo_mode !== now) {
			frappe.show_alert(
				{
					message: __("Demo mode changed. Reload the page to refresh the menus."),
					indicator: "orange",
				},
				10
			);
		}
		frm._culinova_demo_mode = now;
	},

	send_test_alerts(frm) {
		frappe.call({
			method: "culinova.utils.alerts.send_test_alerts",
			freeze: true,
			freeze_message: __("Sending test alerts..."),
			callback(r) {
				if (r.message) {
					frappe.msgprint({
						title: __("Test Alerts"),
						message: r.message,
						indicator: "blue",
					});
				}
			},
		});
	},
});
