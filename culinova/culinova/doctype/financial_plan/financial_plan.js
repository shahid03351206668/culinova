frappe.ui.form.on("Financial Plan", {
	refresh(frm) {
		frm.add_custom_button(
			__("Import from Excel"),
			() => {
				// Standard Data Import. Download the template for "Financial Plan" (it includes the
				// Lines child table columns), fill it in, then upload it there.
				frappe.new_doc("Data Import", { reference_doctype: "Financial Plan" });
			},
			__("Actions")
		);
	},
});
