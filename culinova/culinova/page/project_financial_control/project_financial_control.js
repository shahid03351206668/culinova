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

	// [key, label, unit of the count, tone ("danger" flags a positive value)]
	static SECTIONS = [
		[
			__("Revenue and receivables"),
			[
				["contract_value", __("Contract value"), __("orders")],
				["invoiced_revenue", __("Invoiced revenue"), __("invoices")],
				["cash_collected", __("Cash collected"), __("payments")],
				["receivable_outstanding", __("Customer invoiced outstanding"), __("invoices")],
				["receivable_due", __("Customer due receivables"), __("items")],
				["receivable_overdue", __("Customer overdue receivables"), __("items"), "danger"],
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
			__("Cash and funding"),
			[
				["cash_flow", __("Project cash flow"), __("months")],
				["funding_gap", __("Funding gap"), __("deficit days"), "danger"],
				["cash_position", __("Company cash position"), __("accounts")],
				["cash_allocation", __("Cash allocation across projects"), __("projects")],
			],
		],
		[
			__("Forecast and profitability"),
			[
				["future_payments", __("Expected future payments"), __("payments")],
				["cost_to_complete", __("Open PO commitments"), __("lines")],
				["expected_profit", __("Expected final profit and margin"), __("projects")],
			],
		],
	];

	constructor(page) {
		this.page = page;
		this.ids = {};
		this.meta = Object.fromEntries(
			culinova.ProjectFinancialControl.SECTIONS.flatMap(([, cards]) => cards.map((c) => [c[0], c]))
		);
		this.refresh = frappe.utils.debounce(() => this.load(), 200);

		this.$body = $('<div class="pfc"></div>').appendTo(this.page.main);
		this.make_filters();
		this.make_sections();
		this.make_panel();
		this.page.set_secondary_action(__("Refresh"), () => this.load(), "refresh");
		this.refresh();
	}

	make_filters() {
		const $bar = $('<div class="pfc-filters"></div>').appendTo(this.$body);
		const field = (df) =>
			frappe.ui.form.make_control({
				df: { fieldtype: "Link", change: () => this.refresh(), ...df },
				parent: $('<div class="pfc-filter"></div>').appendTo($bar),
				render_input: true,
			});

		this.filters = {
			company: field({ fieldname: "company", label: __("Company"), options: "Company", reqd: 1 }),
			customer: field({ fieldname: "customer", label: __("Customer"), options: "Customer" }),
			project: field({
				fieldname: "project",
				label: __("Project"),
				options: "Project",
				change: () => this.reset_estimate(),
				get_query: () => {
					const { company, customer } = this.values();
					return { filters: { company, ...(customer && { customer }) } };
				},
			}),
			// added as-is to the selected project's open PO commitments (and so to its final cost and profit)
			estimate: field({
				fieldname: "estimate",
				label: __("Estimated additional cost"),
				fieldtype: "Currency",
				description: __("Added to the selected project's open PO commitments"),
				read_only: 1,
			}),
		};
		this.filters.company.set_value(frappe.defaults.get_user_default("Company"));
	}

	values() {
		return Object.fromEntries(Object.entries(this.filters).map(([key, field]) => [key, field.get_value()]));
	}

	// the estimate belongs to one project: clear it when the project changes and lock it until one is picked
	reset_estimate() {
		const { project, estimate } = this.filters;
		estimate.set_value(null);
		estimate.df.read_only = project.get_value() ? 0 : 1;
		estimate.refresh();
		this.refresh();
	}

	make_sections() {
		const card = ([key, label, , tone = ""]) => `
			<button class="pfc-card" data-key="${key}" data-tone="${tone}">
				<span class="pfc-label">${label}</span>
				<span class="pfc-value">&mdash;</span>
				<span class="pfc-meta">&nbsp;</span>
			</button>`;

		this.$body.append(
			culinova.ProjectFinancialControl.SECTIONS.map(
				([title, cards]) => `
				<section class="pfc-section">
					<button class="pfc-section-head" aria-expanded="true">
						<span class="pfc-chevron"></span>
						<span class="pfc-title">${title}</span>
						<span class="pfc-badge" title="${__("Needs attention")}"></span>
					</button>
					<div class="pfc-collapse"><div class="pfc-grid">${cards.map(card).join("")}</div></div>
				</section>`
			).join("")
		);

		this.$body.on("click", ".pfc-section-head", (e) => {
			const $head = $(e.currentTarget);
			const collapsed = $head.closest(".pfc-section").toggleClass("pfc-collapsed").hasClass("pfc-collapsed");
			$head.attr("aria-expanded", !collapsed);
		});
		this.$body.on("click", ".pfc-card", (e) => this.select(e.currentTarget.dataset.key));
	}

	make_panel() {
		this.$panel = $(`
			<div class="pfc-panel">
				<div class="pfc-panel-head">
					<div class="pfc-panel-title">${__("Details")}</div>
					<div class="pfc-panel-sub text-muted"></div>
				</div>
				<div class="pfc-panel-body">
					<div class="pfc-empty text-muted text-center">${__("Select a card above to see its records here")}</div>
				</div>
			</div>`).appendTo(this.$body);
		this.$panel.on("click", ".pfc-toggle-btn", (e) => this.toggle_children(e));
	}

	// ignores answers that a newer request of the same kind has overtaken
	fetch(kind, args = {}) {
		const id = (this.ids[kind] = (this.ids[kind] || 0) + 1);
		return frappe
			.xcall(culinova.ProjectFinancialControl.API, { filters: this.values(), ...args })
			.then((data) => (id === this.ids[kind] ? data : new Promise(() => {})));
	}

	load() {
		if (!this.filters.company.get_value()) return;

		this.$body.addClass("pfc-loading");
		this.show_detail();
		this.fetch("cards")
			.then(({ currency, cards }) => this.paint(currency, cards))
			.finally(() => this.$body.removeClass("pfc-loading"));
	}

	paint(currency, cards) {
		this.currency = currency;
		Object.entries(cards).forEach(([key, card]) => this.paint_card(key, card));
		this.paint_badges();
	}

	paint_card(key, { value, count, margin }) {
		const [, , unit, tone] = this.meta[key];
		const flag = value < 0 || (tone === "danger" && value > 0);
		const $card = this.$body.find(`[data-key="${key}"]`).toggleClass("pfc-flag", flag);
		// the profit card also carries its margin; null means there is no contract value to divide by
		const note = margin === undefined ? "" : ` · ${this.fmt(margin, "Percent") || "—"} ${__("margin")}`;

		$card.find(".pfc-value").text(this.compact(value)).attr("title", this.fmt(value));
		$card.find(".pfc-meta").text(`${flag ? "⚠ " : ""}${count} ${unit}${note}`);
	}

	// keep warnings visible when a section is collapsed
	paint_badges() {
		this.$body.find(".pfc-section").each((_, section) => {
			const flagged = $(section).find(".pfc-flag").length;
			$(section).find(".pfc-badge").text(flagged ? `⚠ ${flagged}` : "");
		});
	}

	select(key) {
		this.active = key;
		this.$body.find(".pfc-card").removeClass("pfc-active").filter(`[data-key="${key}"]`).addClass("pfc-active");
		this.$panel[0].scrollIntoView({ behavior: "smooth", block: "start" });
		this.show_detail();
	}

	show_detail() {
		const key = this.active;
		if (!key) return;

		const [, label, unit] = this.meta[key];
		const $body = this.$panel.find(".pfc-panel-body").addClass("pfc-loading");
		this.$panel.find(".pfc-panel-title").text(label);
		this.$panel.find(".pfc-panel-sub").text(__("Loading..."));

		this.fetch("detail", { card: key })
			.then((data) => {
				this.currency = data.currency;
				// the records may be newer than the tile: keep the two saying the same thing
				this.paint_card(key, data);
				this.paint_badges();
				// the amount is isolated so a right-to-left currency symbol (ر.س) can't reorder the count after it
				this.$panel
					.find(".pfc-panel-sub")
					.empty()
					.append($("<bdi>").text(this.fmt(data.value)), document.createTextNode(` · ${data.count} ${unit}`));
				$body.html(this.detail_html(data));
			})
			.finally(() => $body.removeClass("pfc-loading"));
	}

	detail_html({ columns, rows, summary = [] }) {
		const chips = summary
			.map(
				([label, value, type]) => `
				<div class="pfc-chip">
					<span>${this.esc(label)}</span>
					<b class="${value < 0 ? "pfc-neg" : ""}">${this.fmt(value, type) || "&mdash;"}</b>
				</div>`
			)
			.join("");

		return `<div class="pfc-chips">${chips}</div>${this.table_html(columns, rows)}`;
	}

	// rows may carry `children`: small nested tables ({ title, columns, rows }) shown under the row, with a collapse toggle
	table_html(columns, rows) {
		if (!rows.length) return `<div class="pfc-empty text-muted text-center">${__("No records found")}</div>`;

		const nested = rows.some((r) => r.children);
		const toggle = `<button class="pfc-toggle-btn" title="${__("Expand / collapse")}"><span class="pfc-chevron"></span></button>`;
		const block = ({ title, columns: cols, rows: list }) =>
			list.length
				? `<div class="pfc-sub-title">${this.esc(title)}</div>
					<table class="pfc-sub"><thead>${this.head(cols)}</thead>
					<tbody>${list.map((child, j) => `<tr class="${child.muted ? "pfc-muted" : ""}">${this.cells(cols, child, j)}</tr>`).join("")}</tbody></table>`
				: "";
		const body = rows
			.map(
				(row, i) =>
					`<tr class="${row.children ? "pfc-parent" : ""}">${nested ? `<td class="pfc-toggle">${row.children ? toggle : ""}</td>` : ""}${this.cells(columns, row, i)}</tr>` +
					(row.children
						? `<tr class="pfc-children"><td></td><td colspan="${columns.length + 1}">${row.children.map(block).join("")}</td></tr>`
						: "")
			)
			.join("");

		return `
			<div class="pfc-scroll">
				<table class="pfc-table">
					<thead>${this.head(columns, nested ? `<th class="pfc-toggle">${toggle}</th>` : "")}</thead>
					<tbody>${body}</tbody>
				</table>
			</div>`;
	}

	head(columns, lead = "") {
		const th = columns.map((c) => `<th class="${this.cls(0, c)}">${this.esc(c.label)}</th>`).join("");
		return `<tr>${lead}<th class="pfc-idx">#</th>${th}</tr>`;
	}

	cells(columns, row, i) {
		const td = columns
			.map((c) => `<td class="${this.cls(row[c.fieldname], c)}">${this.fmt(row[c.fieldname], c.fieldtype, c, row)}</td>`)
			.join("");
		return `<td class="pfc-idx">${i + 1}</td>${td}`;
	}

	cls(value, { fieldtype }) {
		return (["Currency", "Int", "Percent"].includes(fieldtype) ? "text-right " : "") + (fieldtype === "Currency" && value < 0 ? "pfc-neg" : "");
	}

	esc(text) {
		return frappe.utils.escape_html(__(text));
	}

	// one row's toggle opens/closes that row; the one in the header opens/closes them all
	toggle_children(e) {
		const $head = $(e.currentTarget).closest("th");
		const $rows = $head.length ? $head.closest("table").find("tr.pfc-parent") : $(e.currentTarget).closest("tr");
		$rows.add($head).toggleClass("pfc-collapsed", $head.length ? !$head.hasClass("pfc-collapsed") : !$rows.hasClass("pfc-collapsed"));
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
