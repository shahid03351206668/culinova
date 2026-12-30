frappe.provide("culinova.final_handover");

culinova.final_handover.load_rows = (frm) =>
	frm.call({ doc: frm.doc, method: "refresh_from_sales_order", freeze: true }).then((r) => {
		if (r.exc) return;
		frm.refresh_fields();
		frm.dirty();
	});

frappe.ui.form.on("Final Project Handover", {
	setup(frm) {
		frm.set_query("sales_order", () => ({
			filters: { docstatus: 1, status: ["not in", ["On Hold", "Closed", "Cancelled"]] },
		}));
	},

	refresh(frm) {
		// the rows are the lines of the Sales Order, they are not added or removed by hand
		frm.set_df_property("items", "cannot_add_rows", true);
		frm.set_df_property("items", "cannot_delete_rows", true);

		if (frm.doc.docstatus === 0 && frm.doc.sales_order) {
			frm.add_custom_button(__("Refresh from Sales Order"), () => culinova.final_handover.load_rows(frm));
		}
	},

	sales_order(frm) {
		if (frm.doc.sales_order) culinova.final_handover.load_rows(frm);
	},
});
