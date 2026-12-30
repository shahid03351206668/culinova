frappe.provide("culinova.final_handover");

Object.assign(culinova.final_handover, {
	load_rows(frm) {
		return frm.call({ doc: frm.doc, method: "refresh_from_sales_order", freeze: true }).then((r) => {
			if (r.exc) return;
			frm.refresh_fields();
			frm.dirty();
		});
	},

	// show Pass, Fail and Pending in colour in the items table
	color_results() {
		const colors = { Pass: "text-success", Fail: "text-danger", Pending: "text-warning", "N/A": "text-muted" };
		["testing", "commissioning"].forEach((fieldname) => {
			const df = frappe.meta.get_docfield("Final Project Handover Item", fieldname);
			if (!df) return;
			df.formatter = (value) =>
				value ? `<span class="bold ${colors[value] || ""}">${frappe.utils.escape_html(__(value))}</span>` : "";
		});
	},

	// fill in T&C Qty when a row passes, and clear it when the row is not applicable
	set_quantity(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const results = [row.testing, row.commissioning];
		if (results.every((result) => result === "N/A")) {
			frappe.model.set_value(cdt, cdn, "tc_qty", 0);
		} else if (results.every((result) => result === "Pass" || result === "N/A") && !flt(row.tc_qty)) {
			frappe.model.set_value(cdt, cdn, "tc_qty", row.so_qty);
		}
	},

	// pass the ticked rows in one go; a test already marked N/A stays N/A
	mark_selected_passed(frm) {
		const rows = frm.fields_dict.items.grid.get_selected_children();
		if (!rows.length) {
			frappe.msgprint(__("First tick the rows in the Items table."));
			return;
		}
		rows.forEach((row) => {
			if (row.testing === "N/A" && row.commissioning === "N/A") return;
			frappe.model.set_value(row.doctype, row.name, {
				testing: row.testing === "N/A" ? "N/A" : "Pass",
				commissioning: row.commissioning === "N/A" ? "N/A" : "Pass",
				tc_qty: row.so_qty,
			});
		});
	},

	// date a signature as soon as it is drawn
	date_signature(frm, who) {
		if (frm.doc[`${who}_signature`] && !frm.doc[`${who}_sign_date`]) {
			frm.set_value(`${who}_sign_date`, frappe.datetime.get_today());
		}
	},
});

frappe.ui.form.on("Final Project Handover", {
	setup(frm) {
		culinova.final_handover.color_results();
		frm.set_query("sales_order", () => ({
			filters: { docstatus: 1, status: ["not in", ["On Hold", "Closed", "Cancelled"]] },
		}));
	},

	refresh(frm) {
		// the rows are the lines of the Sales Order, they are not added or removed by hand
		frm.set_df_property("items", "cannot_add_rows", true);
		frm.set_df_property("items", "cannot_delete_rows", true);

		if (frm.doc.docstatus === 0 && frm.doc.sales_order) {
			frm.add_custom_button(__("Mark Selected as Passed"), () =>
				culinova.final_handover.mark_selected_passed(frm)
			);
			frm.add_custom_button(__("Refresh from Sales Order"), () => culinova.final_handover.load_rows(frm));
		}
	},

	sales_order(frm) {
		if (frm.doc.sales_order) culinova.final_handover.load_rows(frm);
	},

	// the name follows the chosen user (it can still be edited)
	culinova_representative(frm) {
		const user = frm.doc.culinova_representative;
		frm.set_value("culinova_representative_name", user ? frappe.user_info(user).fullname : "");
	},

	culinova_signature(frm) {
		culinova.final_handover.date_signature(frm, "culinova");
	},

	customer_signature(frm) {
		culinova.final_handover.date_signature(frm, "customer");
	},
});

frappe.ui.form.on("Final Project Handover Item", {
	testing: (frm, cdt, cdn) => culinova.final_handover.set_quantity(frm, cdt, cdn),
	commissioning: (frm, cdt, cdn) => culinova.final_handover.set_quantity(frm, cdt, cdn),
});
