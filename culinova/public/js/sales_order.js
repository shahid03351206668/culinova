// Update Payment Terms: change the payment schedule of a submitted Sales Order without cancelling or amending it.
// Who may use it, and in which statuses, is set in culinova/config/payment_terms.py (sent to the browser at boot).

frappe.provide("culinova.payment_terms");

Object.assign(culinova.payment_terms, {
	settings() {
		return (frappe.boot.culinova && frappe.boot.culinova.payment_terms) || { allowed_roles: [], blocked_statuses: [] };
	},

	can_update(frm) {
		const s = this.settings();
		return (
			frm.doc.docstatus === 1 &&
			!s.blocked_statuses.includes(frm.doc.status) &&
			s.allowed_roles.some((role) => frappe.user.has_role(role))
		);
	},

	open(frm) {
		frappe
			.call({
				method: "culinova.api.sales_order.get_payment_terms_context",
				args: { sales_order: frm.doc.name },
				freeze: true,
			})
			.then((r) => r.message && this.show(frm, r.message));
	},

	show(frm, ctx) {
		const me = this;
		const money = (v) => format_currency(v, frm.doc.currency);
		const rows = ctx.rows;
		let syncing = false;
		let dialog;

		// The grid calls onchange with a different `this` depending on the Frappe version (the field, the grid
		// row, or nothing useful), so find the row from whatever we are given, or from the cell being edited.
		const row_of = (ctx) => {
			if (ctx && ctx.grid_row) return ctx.grid_row;
			if (ctx && ctx.on_grid_fields_dict) return ctx;
			return $(document.activeElement).closest(".grid-row").data("grid_row") || null;
		};
		const get_cell = (row, fieldname) => {
			const field = row.on_grid_fields_dict && row.on_grid_fields_dict[fieldname];
			return field && field.get_value ? field.get_value() : row.doc[fieldname];
		};
		const set_cell = (row, fieldname, value) => {
			row.doc[fieldname] = value;
			const field = row.on_grid_fields_dict && row.on_grid_fields_dict[fieldname];
			if (field && field.set_input) field.set_input(value);
			if (row.refresh_field) row.refresh_field(fieldname);
		};
		const amount_of = (portion) => flt((ctx.total * flt(portion)) / 100, ctx.precision);
		const portion_of = (amount) => (ctx.total ? flt((flt(amount) / ctx.total) * 100, 9) : 0);
		// change several cells of a row without the changes triggering each other
		const update_row = (row, values) => {
			syncing = true;
			try {
				Object.entries(values).forEach(([fieldname, value]) => set_cell(row, fieldname, value));
			} finally {
				syncing = false;
			}
			refresh_summary();
		};

		const apply_portion = (row, portion) => {
			row.doc.invoice_portion = flt(portion);
			update_row(row, { payment_amount: amount_of(portion) });
		};
		const apply_amount = (row, amount) => {
			row.doc.payment_amount = flt(amount);
			update_row(row, { invoice_portion: portion_of(amount) });
		};
		const apply_term = (row, term) => {
			if (!term) return;
			row.doc.payment_term = term;
			frappe.db.get_value("Payment Term", term, ["invoice_portion", "description"]).then(({ message }) => {
				if (!message) return;
				const values = { description: message.description || "" };
				if (flt(message.invoice_portion)) {
					values.invoice_portion = flt(message.invoice_portion);
					values.payment_amount = amount_of(message.invoice_portion);
				}
				update_row(row, values);
			});
		};

		const refresh_summary = () => {
			const data = (dialog.get_value("payment_schedule") || []).filter((r) => r);
			const portion = data.reduce((a, r) => a + flt(r.invoice_portion), 0);
			const amount = data.reduce((a, r) => a + flt(r.payment_amount), 0);
			const ok = Math.abs(portion - 100) <= 0.01 && Math.abs(amount - ctx.total) <= 0.05;

			// what has been received is spread over the rows in due-date order, as the dashboard does
			let left = ctx.received;
			const allocation = data
				.map((r, i) => ({ r, i }))
				.sort((a, b) => String(a.r.due_date || "").localeCompare(String(b.r.due_date || "")) || a.i - b.i)
				.map(({ r, i }) => {
					const paid = Math.max(Math.min(left, flt(r.payment_amount)), 0);
					left -= paid;
					return `<tr><td>${i + 1}</td><td class="text-right">${money(paid)}</td>
						<td class="text-right">${money(flt(r.payment_amount) - paid)}</td></tr>`;
				})
				.join("");

			dialog.fields_dict.summary.$wrapper.html(`
				<div class="mb-3">
					<div><b>${__("Order Total")}:</b> ${money(ctx.total)} &nbsp;
						<b>${__("Received")}:</b> ${money(ctx.received)}
						(${flt((ctx.received / ctx.total) * 100, 2)}%) &nbsp;
						<b>${__("Outstanding")}:</b> ${money(ctx.total - ctx.received)}</div>
					<div class="${ok ? "text-success" : "text-danger"}">
						<b>${__("Schedule Total")}:</b> ${flt(portion, 4)}% = ${money(amount)}
						${ok ? "✓" : __("(must be 100% and equal the order total)")}
					</div>
					<div class="text-muted small mt-2">${__("Payments already received are applied to the rows in due-date order:")}</div>
					<table class="table table-bordered table-sm small mt-1" style="max-width: 420px">
						<thead><tr><th>${__("Row")}</th><th class="text-right">${__("Paid")}</th>
							<th class="text-right">${__("Outstanding")}</th></tr></thead>
						<tbody>${allocation}</tbody>
					</table>
				</div>`);
			return ok;
		};

		dialog = new frappe.ui.Dialog({
			title: __("Update Payment Terms"),
			size: "extra-large",
			fields: [
				{ fieldtype: "HTML", fieldname: "summary" },
				{
					fieldtype: "Table",
					fieldname: "payment_schedule",
					label: __("Payment Schedule"),
					cannot_add_rows: false,
					in_place_edit: false,
					reqd: 1,
					data: rows,
					get_data: () => rows,
					fields: [
						{ fieldtype: "Data", fieldname: "docname", hidden: 1 },
						{
							fieldtype: "Link",
							fieldname: "payment_term",
							label: __("Payment Term"),
							options: "Payment Term",
							in_list_view: 1,
							columns: 2,
							onchange() {
								const row = row_of(this);
								if (row && !syncing) apply_term(row, get_cell(row, "payment_term"));
							},
						},
						{
							fieldtype: "Data",
							fieldname: "description",
							label: __("Description"),
							in_list_view: 1,
							columns: 2,
						},
						{
							fieldtype: "Date",
							fieldname: "due_date",
							label: __("Due Date"),
							in_list_view: 1,
							reqd: 1,
							columns: 2,
							onchange: () => setTimeout(refresh_summary, 100),
						},
						{
							fieldtype: "Percent",
							fieldname: "invoice_portion",
							label: __("Payment %"),
							in_list_view: 1,
							reqd: 1,
							columns: 2,
							onchange() {
								const row = row_of(this);
								if (!row || syncing) return;
								apply_portion(row, get_cell(row, "invoice_portion"));
							},
						},
						{
							fieldtype: "Currency",
							fieldname: "payment_amount",
							label: __("Payment Amount"),
							options: frm.doc.currency,
							in_list_view: 1,
							reqd: 1,
							columns: 2,
							onchange() {
								const row = row_of(this);
								if (!row || syncing) return;
								apply_amount(row, get_cell(row, "payment_amount"));
							},
						},
					],
				},
				{
					fieldtype: "Small Text",
					fieldname: "reason",
					label: __("Reason for the change"),
					reqd: 1,
				},
			],
			primary_action_label: __("Update"),
			primary_action(values) {
				const data = (values.payment_schedule || []).filter((r) => r);
				if (!refresh_summary()) {
					frappe.msgprint(__("The payment % must add up to 100% and the amounts to the order total."));
					return;
				}
				frappe
					.call({
						method: "culinova.api.sales_order.update_payment_terms",
						args: {
							sales_order: frm.doc.name,
							payment_schedule: JSON.stringify(data),
							reason: values.reason,
							modified: ctx.modified,
						},
						freeze: true,
						freeze_message: __("Updating Payment Terms..."),
					})
					.then(() => {
						dialog.hide();
						frappe.show_alert({ message: __("Payment Terms updated"), indicator: "green" });
						frm.reload_doc();
					});
			},
		});

		dialog.show();
		refresh_summary();
		// Calculate while typing: listen to the inputs themselves, as the grid's own change event only fires
		// when the cell loses focus (or not at all, in some versions).
		const grid = dialog.fields_dict.payment_schedule.grid;
		const row_of_input = ($input) => {
			const $row = $input.closest(".grid-row");
			return $row.data("grid_row") || grid.grid_rows[cint($row.attr("data-idx")) - 1] || null;
		};
		const typed = ($input, fieldname) => {
			const field = row_of_input($input) && row_of_input($input).on_grid_fields_dict[fieldname];
			return field && field.parse ? field.parse($input.val()) : flt($input.val());
		};
		$(grid.wrapper).on("input keyup change", "input[data-fieldname]", function () {
			const $input = $(this);
			const fieldname = $input.attr("data-fieldname");
			const row = row_of_input($input);
			if (!row || syncing) return;
			if (fieldname === "invoice_portion") apply_portion(row, typed($input, fieldname));
			else if (fieldname === "payment_amount") apply_amount(row, typed($input, fieldname));
		});
		$(grid.wrapper).on("change awesomplete-selectcomplete", "input[data-fieldname='payment_term']", function () {
			const row = row_of_input($(this));
			if (row && !syncing) apply_term(row, $(this).val());
		});

		// Clicking anywhere outside the table commits the cell being edited and puts every row back to its
		// plain (not editing) look, with the saved values and the totals up to date.
		const close_editing = () => {
			const active = document.activeElement;
			if (active && $(active).closest(grid.wrapper).length) active.blur();
			setTimeout(() => {
				grid.grid_rows.forEach((row) => {
					if (!row.doc) return;
					["payment_term", "description", "due_date", "invoice_portion", "payment_amount"].forEach(
						(fieldname) => row.refresh_field && row.refresh_field(fieldname)
					);
					if (row.toggle_editable_row) row.toggle_editable_row(false);
				});
				refresh_summary();
			}, 60);
		};
		dialog.$wrapper.on("mousedown", (e) => {
			if (!$(e.target).closest(grid.wrapper).length) close_editing();
		});

		// the grid has no event for added or removed rows, so look at its buttons
		$(dialog.fields_dict.payment_schedule.grid.wrapper).on("click", "button, .btn, .grid-row-check", () =>
			setTimeout(refresh_summary, 150)
		);
	},
});

// Final Project Handover: open the order's handover, or create it once installation is complete
// (the server checks that, and lists what is still missing).
frappe.provide("culinova.final_handover");

culinova.final_handover.add_button = (frm) => {
	const doctype = "Final Project Handover";
	const sales_order = frm.doc.name;
	if (frm.doc.docstatus !== 1 || !frappe.model.can_read(doctype)) return;

	frappe.db.get_value(doctype, { sales_order, docstatus: ["<", 2] }, "name").then(({ message }) => {
		if (frm.doc.name !== sales_order) return; // another order was opened meanwhile

		if (message && message.name) {
			frm.add_custom_button(__(doctype), () => frappe.set_route("Form", doctype, message.name), __("View"));
		} else if (frappe.model.can_create(doctype) && !["On Hold", "Closed", "Cancelled"].includes(frm.doc.status)) {
			frm.add_custom_button(
				__(doctype),
				() =>
					frappe.model.open_mapped_doc({
						method: "culinova.culinova.doctype.final_project_handover.final_project_handover.make_final_project_handover",
						frm,
					}),
				__("Create")
			);
		}
	});
};

frappe.ui.form.on("Sales Order", {
	refresh(frm) {
		if (culinova.payment_terms.can_update(frm)) {
			frm.add_custom_button(__("Update Payment Terms"), () => culinova.payment_terms.open(frm));
		}
		culinova.final_handover.add_button(frm);
	},
});
