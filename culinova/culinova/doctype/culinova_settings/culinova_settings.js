frappe.ui.form.on("Culinova Settings", {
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
