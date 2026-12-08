// Copyright (c) 2026, Codes Soft and contributors
// For license information, please see license.txt

frappe.provide("culinova");

frappe.pages["project-financial-control"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Project Financial Control"),
		single_column: true,
	});
	wrapper.pfc = new culinova.ProjectFinancialControl(page);
};

frappe.pages["project-financial-control"].on_page_show = function () {
	const { pfc } = frappe.pages["project-financial-control"];
	if (pfc) pfc.refresh();
};

culinova.ProjectFinancialControl = class {
	static API = "culinova.culinova.page.project_financial_control.project_financial_control.get_data";

	// [key, label, unit of the count, tone ("danger" flags a positive value), value type]
	static SECTIONS = [
		[
			__("Revenue and receivables"),
			[
				["contract_value", __("Contract value"), __("orders")],
				["invoiced_revenue", __("Invoiced revenue"), __("invoices")],
				["cash_collected", __("Cash collected"), __("payments")],
				["receivable_outstanding", __("Customer invoiced outstanding"), __("invoices")],
				["receivable_due", __("Customer due receivables"), __("invoices")],
				["receivable_overdue", __("Customer overdue receivables"), __("invoices"), "danger"],
				["receivable_upcoming", __("Customer upcoming receivables"), __("items")],
			],
		],
		[
			__("Costs and payables"),
			[
				["actual_costs", __("Actual project costs"), __("entries")],
				["supplier_payments", __("Supplier payments"), __("payments")],
				["payable_outstanding", __("Supplier invoiced outstanding"), __("invoices")],
				["payable_due", __("Supplier payables due"), __("invoices")],
				["payable_overdue", __("Supplier overdue payables"), __("invoices"), "danger"],
				["payable_upcoming", __("Supplier upcoming payables"), __("items")],
			],
		],
		[
			__("Forecast and profitability"),
			[
				["future_payments", __("Expected future payments"), __("payments")],
				["cost_to_complete", __("Cost to complete"), __("lines")],
				["expected_profit", __("Expected final profit"), __("projects")],
				["expected_margin", __("Expected final profit margin"), __("projects"), "", "Percent"],
			],
		],
		[
			__("Cash and funding"),
			[
				["cash_flow", __("Project cash flow"), __("months")],
				["funding_gap", __("Funding gap"), __("deficit days"), "danger"],
				["cash_position", __("Company cash position"), __("accounts")],
				["cash_allocation", __("Cash allocation across projects"), __("projects")],
			],
		],
	];

	constructor(page) {
		this.page = page;
		this.meta = Object.fromEntries(
			culinova.ProjectFinancialControl.SECTIONS.flatMap(([, cards]) => cards.map((c) => [c[0], c]))
		);
		this.refresh = frappe.utils.debounce(() => this.load(), 200);
		this.make_filters();
		this.make_cards();
		this.refresh();
	}

	make_filters() {
		const field = (fieldname, label, extra = {}) =>
			this.page.add_field({
				fieldname,
				label: __(label),
				fieldtype: "Link",
				options: label,
				change: () => this.refresh(),
				...extra,
			});

		this.filters = {
			company: field("company", "Company", { default: frappe.defaults.get_user_default("Company"), reqd: 1 }),
			customer: field("customer", "Customer"),
			project: field("project", "Project", {
				change: () => this.reset_estimate(),
				get_query: () => {
					const { company, customer } = this.values();
					return { filters: { company, ...(customer && { customer }) } };
				},
			}),
			// added as-is to the selected project's cost to complete (and so to its final cost and profit)
			estimate: field("estimate", "Estimated additional cost", { fieldtype: "Currency", options: "", read_only: 1 }),
		};
		this.page.set_secondary_action(__("Refresh"), () => this.load(), "refresh");
	}

	// the estimate belongs to one project: clear it when the project changes and lock it until one is picked
	reset_estimate() {
		const { project, estimate } = this.filters;
		estimate.set_value(null);
		estimate.df.read_only = project.get_value() ? 0 : 1;
		estimate.refresh();
		this.refresh();
	}

	values() {
		return Object.fromEntries(Object.entries(this.filters).map(([key, field]) => [key, field.get_value()]));
	}

	make_cards() {
		const card = ([key, label, , tone = ""]) => `
			<button class="pfc-card" data-key="${key}" data-tone="${tone}">
				<span class="pfc-label">${label}</span>
				<span class="pfc-value">&mdash;</span>
				<span class="pfc-meta">&nbsp;</span>
			</button>`;

		this.$body = $('<div class="pfc"></div>').appendTo(this.page.main);
		this.$body.html(
			culinova.ProjectFinancialControl.SECTIONS.map(
				([title, cards]) => `
				<div class="pfc-section">
					<div class="pfc-title">${title}</div>
					<div class="pfc-grid">${cards.map(card).join("")}</div>
				</div>`
			).join("")
		);
		this.$body.on("click", ".pfc-card", (e) => this.open(e.currentTarget.dataset.key));
	}

	load() {
		if (!this.values().company) return;

		const request = (this.request = (this.request || 0) + 1);
		this.$body.addClass("pfc-loading");
		frappe
			.xcall(culinova.ProjectFinancialControl.API, { filters: this.values() })
			.then(({ currency, cards }) => {
				if (request === this.request) this.paint(currency, cards);
			})
			.finally(() => request === this.request && this.$body.removeClass("pfc-loading"));
	}

	paint(currency, cards) {
		this.currency = currency;
		Object.entries(cards).forEach(([key, { value, count }]) => {
			const [, , unit, tone, type = "Currency"] = this.meta[key];
			const flag = value < 0 || (tone === "danger" && value > 0);
			const $card = this.$body.find(`[data-key="${key}"]`).toggleClass("pfc-flag", flag);

			$card
				.find(".pfc-value")
				.text(value == null ? "—" : type === "Currency" ? this.compact(value) : this.fmt(value, type))
				.attr("title", type === "Currency" ? this.fmt(value) : "");
			$card.find(".pfc-meta").text(`${flag ? "⚠ " : ""}${count} ${unit}`);
		});
	}

	open(key) {
		const dialog = new frappe.ui.Dialog({ title: this.meta[key][1], size: "extra-large" });
		dialog.$body.html(`<div class="text-muted">${__("Loading...")}</div>`);
		dialog.show();

		frappe
			.xcall(culinova.ProjectFinancialControl.API, { filters: this.values(), card: key })
			.then((data) => {
				this.currency = data.currency;
				dialog.$body.html(this.detail_html(data));
			})
			.catch(() => dialog.hide());
	}

	detail_html({ columns, rows, summary = [] }) {
		const esc = (text) => frappe.utils.escape_html(__(text));
		const cls = (value, { fieldtype }) =>
			(["Currency", "Int", "Percent"].includes(fieldtype) ? "text-right " : "") +
			(fieldtype === "Currency" && value < 0 ? "pfc-neg" : "");

		const chips = summary
			.map(
				([label, value, type]) => `
				<div class="pfc-chip">
					<span>${esc(label)}</span>
					<b class="${cls(value, { fieldtype: type || "Currency" })}">${this.fmt(value, type) || "&mdash;"}</b>
				</div>`
			)
			.join("");
		if (!rows.length) {
			return `<div class="pfc-chips">${chips}</div><div class="pfc-empty text-muted text-center">${__("No records found")}</div>`;
		}

		const head = columns.map((c) => `<th class="${cls(0, c)}">${esc(c.label)}</th>`).join("");
		const body = rows
			.map(
				(row) =>
					`<tr>${columns
						.map((c) => `<td class="${cls(row[c.fieldname], c)}">${this.fmt(row[c.fieldname], c.fieldtype, c, row)}</td>`)
						.join("")}</tr>`
			)
			.join("");

		return `
			<div class="pfc-chips">${chips}</div>
			<div class="pfc-scroll">
				<table class="pfc-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>
			</div>`;
	}

	fmt(value, type = "Currency", col, row) {
		if (value == null || value === "") return "";
		switch (type) {
			case "Currency":
				return format_currency(value, this.currency);
			case "Percent":
				return `${flt(value, 1)}%`;
			case "Int":
				return cint(value);
			case "Date":
				return frappe.datetime.str_to_user(value);
			case "Link":
				return frappe.utils.get_form_link(col.options, value, true);
			case "Doc":
				return frappe.utils.get_form_link(row.doctype, value, true);
			default:
				return frappe.utils.escape_html(String(value));
		}
	}

	// 1.2M instead of 1,234,567.00 on the tiles; the exact figure is the tile's tooltip and the detail table
	compact(value) {
		try {
			return new Intl.NumberFormat(undefined, {
				style: "currency",
				currency: this.currency,
				notation: "compact",
				maximumFractionDigits: 2,
			}).format(value);
		} catch (e) {
			return this.fmt(value);
		}
	}
};
