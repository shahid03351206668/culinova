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

		const set_row = (control, fieldname, value) => {
			const field = control.grid_row && control.grid_row.on_grid_fields_dict[fieldname];
			control.doc[fieldname] = value;
			if (field) field.set_value(value);
			else if (control.grid_row) control.grid_row.refresh_field(fieldname);
		};
		const amount_of = (portion) => flt((ctx.total * flt(portion)) / 100, ctx.precision);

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
								const control = this;
								if (!control.get_value()) return;
								frappe.db
									.get_value("Payment Term", control.get_value(), ["invoice_portion", "description"])
									.then(({ message }) => {
										if (!message) return;
										if (!control.doc.description && message.description) {
											set_row(control, "description", message.description);
										}
										if (!flt(control.doc.invoice_portion) && message.invoice_portion) {
											set_row(control, "invoice_portion", message.invoice_portion);
										}
									});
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
							onchange: refresh_summary,
						},
						{
							fieldtype: "Percent",
							fieldname: "invoice_portion",
							label: __("Payment %"),
							in_list_view: 1,
							reqd: 1,
							columns: 2,
							onchange() {
								if (syncing) return;
								syncing = true;
								set_row(this, "payment_amount", amount_of(this.get_value()));
								syncing = false;
								refresh_summary();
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
								if (syncing) return;
								syncing = true;
								const pct = ctx.total ? (flt(this.get_value()) / ctx.total) * 100 : 0;
								set_row(this, "invoice_portion", flt(pct, 9));
								syncing = false;
								refresh_summary();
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
		// the grid has no event for added or removed rows, so look at its buttons
		$(dialog.fields_dict.payment_schedule.grid.wrapper).on("click", "button, .btn, .grid-row-check", () =>
			setTimeout(refresh_summary, 150)
		);
	},
});

frappe.ui.form.on("Sales Order", {
	refresh(frm) {
		if (culinova.payment_terms.can_update(frm)) {
			frm.add_custom_button(__("Update Payment Terms"), () => culinova.payment_terms.open(frm));
		}
	},
});
