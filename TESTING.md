# Culinova: testing guide

Nothing in this app has been run by the developer assistant (no bench, python, pip, npm, pytest). Everything below
is written against the `version-15` branches of frappe and erpnext and must be tested on the test site.

"VERIFY" = could not be confirmed from the v15 source. "Verified" = field read from the version-15 doctype JSON.

> **Update (Project Financial Control, 24 requirements):** the sections "Item 1", "Item 2", "Item 7" and "Item 10"
> below describe the first version and are **superseded** by "Project Financial Control update" at the end of this
> file (new formula, new reports, new fields). Items 3-6, 8, 9 and 11 are unchanged. See also
> `REQUIREMENTS_TRACEABILITY.md`.

## Deploy

```
cd ~/frappe-bench/apps/culinova && git pull
cd ~/frappe-bench
bench --site <testsite> migrate
bench --site <testsite> clear-cache
bench build --app culinova        # only if report/doctype JS does not load
bench restart                     # production only
```

Migrate safety: the only things that run at migrate are DocType/Report JSON sync, the seed patch, and
`culinova.setup.after_migrate.run`. The latter wraps every step in try/except and logs to **Error Log**
(search "Culinova"). After migrating, open Error Log first.

## Test order

1. Culinova Settings (fill in)  2. Item 1 (project lines)  3. Items 2, 3, 4 (project reports)
4. Item 5 (adjustments)  5. Item 6, 7 (cash)  6. Item 8, 9 (plans, budget report)  7. Item 10 (dashboards)
8. Item 11 (alerts)

## Settings (Culinova Settings)

New fields: minimum_cash_threshold, credit_facility_limit, subcontractor_supplier_group,
default_supplier_payment_days (30), overdue_receipt_delay_days (14), overdue_alert_days (30),
minimum_margin_percent (10), alert_recipients, forecast_horizon_weeks (13), include_pipeline_in_forecast (0),
last_cash_alert_date (hidden). Extra tunables I added because the rules needed them:
**default_customer_payment_days (30)** and **stale_forecast_days (35)**.

Files: `culinova/culinova/doctype/culinova_settings/{json,py,js}`,
`culinova_alert_recipient/` (child, field `user`), `culinova/utils/common.py` (`get_settings()` applies defaults).

Test: open the form, fill the values, save. Check the "Send Test Alerts Now" button exists (Item 11).

## Item 1: Project forecast lines

Built: child doctype **Culinova Cost Forecast Line** (cost_category, account, original_budget, forecast_final_cost,
notes, last_updated). Custom Fields on Project, created idempotently in `after_migrate`:
`culinova_forecast_section`, `culinova_cost_forecast_lines` (Table), `contract_value_override` (Currency), inserted
after the verified Project field `users`. Project `validate` hook: stamps `last_updated` on new/changed lines and
defaults an empty forecast_final_cost to max(original_budget, actual + committed).

Files: `doctype/culinova_cost_forecast_line/`, `setup/custom_fields.py`, `setup/after_migrate.py`,
`utils/project_forecast.py`, `hooks.py` (doc_events, after_migrate).

Test: open a Project, expand "Cost Forecast", add lines (one with an account, one without, one with a forecast
typed). Save. Check last_updated is set; edit one line only, confirm only that line's timestamp changes.
Leave forecast empty on a line whose account has project costs and confirm it defaults to actual + committed.

Assumptions / VERIFY:
- "Empty" forecast = 0 or blank (Frappe stores blank currency as 0), so a deliberate 0 is replaced by the default.
- Per-line actual = GL (debit - credit) for the project on the account and its children (nested set lft/rgt).
- Per-line committed uses Purchase Order Item `expense_account` (verified to exist). It is often blank for
  non-stock items, so committed per line may be 0 even when the project has commitments.
- New projects (not yet saved) get no actual/committed default.
- Contract value = sum of submitted Sales Order `base_grand_total` (header project, else the one project shared by all
  item rows). Orders whose item rows disagree are "Mixed" and not counted for any project. Override wins if set.
- If the Project validate hook fails unexpectedly it logs to Error Log and does not block the save.

## Item 2: Project Financial Control (report)

Files: `report/project_financial_control/`, `utils/project_financials.py` (`get_project_summary`).
Roles: Accounts Manager, System Manager, Projects Manager.

Filters: Company, Cash From, As At / Cash To, Project, Status (default Open), Show Cost Forecast Lines.

Semantics (also in the report message): contract, billed, collected, actual cost and commitments are cumulative to
"As At". Cash in/out/net use Cash From..As At. Receivables/payables are current outstanding balances.
EAC = sum of forecast lines, else actual + open commitments. Profit = contract - EAC. Margin % = profit / contract.
Red = margin below minimum_margin_percent; orange = forecast stale (> stale_forecast_days) or never updated.

Test: compare one project's Contract/Billed/Collected/Actual with the Project doctype, Sales Invoice list, Payment
Entry list and General Ledger (filter by project). Tick "Show Cost Forecast Lines" with a Project filter.

Assumptions / VERIFY:
- Actual cost = GL on accounts whose root_type is Expense, with a Project set, excluding Period Closing Vouchers.
- Billed = Sales Invoice base_grand_total (credit notes reduce it), not net of tax.
- Collected = Payment Entry receipts attributed through references (see Item 4), lifetime to As At.
- Open commitments = PO item amount - billed_amt, x PO conversion_rate, excluding Closed/Cancelled POs.
- Cost-line view runs 2 queries per project that has lines, so use the Project filter on large sites.

## Item 3: Commitments and Unpaid POs

Files: `report/commitments_and_unpaid_pos/`, `utils/project_financials.py` (`get_po_commitments`,
`get_payables_ageing`). Filter Supplier Group (use the subcontractor group to isolate subcontractors).
Columns: PO total, billed, open commitment, received-not-billed, billed-not-paid, ageing 0-30/31-60/61-90/90+.

Test: pick one PO, compare amount/billed; pick one unpaid Purchase Invoice, check it lands in the right bucket.

Assumptions / VERIFY:
- Amounts are PO **item** amounts (before taxes), converted with the PO `conversion_rate`.
- Received-not-billed = max(received_qty x rate - billed_amt, 0): assumes rate and received_qty are in the same UOM.
- Ageing is by days past due date as at "As Of" using the invoice's *current* outstanding (not a historical
  as-at-date outstanding). Not-yet-due falls in 0-30.
- PO rows with no project show as "Unassigned"; project resolution for invoices can show "Mixed".

## Item 4: Project Cash Flow

Files: `report/project_cash_flow/`, `utils/project_financials.py` (`get_payment_flows`).
Filters: Company, dates, Project, Period (Month/Week), Summarise By (Project and Period / Period Only).

Attribution: each Payment Entry Reference row -> referenced Purchase/Sales Invoice or Order project (header, else the
shared item project, else "Mixed"); if none, the payment's own header project; else "Unassigned". Payment's
`unallocated_amount` -> payment header project, else "Unassigned". Internal Transfers excluded.
Outflows split: supplier, subcontractor (settings group), other (non-supplier parties).

Test: pick a payment covering invoices of two projects and check it splits; pick an advance and check it goes to its
header project or Unassigned. Totals vs Bank GL for the period should reconcile apart from Internal Transfers,
Journal-based payments and deductions.

Assumptions / VERIFY:
- allocated_amount and unallocated_amount are taken as company currency. Multi-currency payments will be off.
- References to Journal Entries / Expense Claims have no project and fall back to the payment header project.
- Payment deductions / write-offs are ignored.

## Item 5: Cash Forecast Adjustment

Files: `doctype/cash_forecast_adjustment/{json,py}`. Normal (non-submittable) doctype, auto-named CFA-#####.
Fields: company, week_start (moved to Monday on save), project, direction, amount, probability (default 100),
description, recurring, repeat_every_weeks, repeat_until.

Test: add a weekly outflow "Payroll" with recurring, repeat every 4 weeks, no end date; check it appears in weeks
1, 5, 9, 13 of the forecast. Add a one-off tax payment with 50% probability.

## Item 6: Cash Forecast 13 Week (report) and Weekly Cash Position

Files: `report/cash_forecast_13_week/`, `report/weekly_cash_position/`, `utils/cash.py` (`get_cash_forecast`, returns
a plain dict; reused by alerts, cards, funding gap).
The report is named **Cash Forecast 13 Week** (a name starting with a digit would be a bad Python module name).
Horizon = forecast_horizon_weeks.

Rules are documented at the top of `utils/cash.py`. Rows: opening, each inflow line, total inflows, each outflow
line, total outflows, net, closing, headroom vs minimum, available liquidity (closing + facility). Weeks below
minimum are red. Line chart of closing vs minimum.

Test: set minimum threshold and facility; compare opening to Bank+Cash in the Trial Balance; check one overdue
Sales Invoice lands today + overdue_receipt_delay_days; one overdue Purchase Invoice in week 1; one open PO in
schedule_date + supplier days; tick Include Pipeline.

Assumptions / VERIFY:
- Opening = GL balance of accounts with account_type Bank or Cash up to today (or the day before a future start).
  With a Project filter opening is 0 and closing = cumulative net.
- Unbilled Sales Orders: base_grand_total x (100 - per_billed)%, spread over the order's Payment Schedule rows
  (verified fields due_date, payment_amount) if it has any, else delivery_date (or order date) +
  default_customer_payment_days. Customer advances already received (`advance_paid`) are NOT netted.
- Amounts include taxes (grand totals); outstanding_amount x conversion_rate for invoices.
- Pipeline: Opportunity status Open/Quotation/Replied, base_opportunity_amount x probability, expected_closing +
  customer days. Opportunities have no project, so pipeline is excluded when a Project filter is used.
- Open PO commitments are not netted against received-but-unbilled stock: they remain commitments until billed.
- Anything dated before the start lands in week 1.

## Item 7: Funding Gap and Cash Allocation

Files: `report/funding_gap_and_cash_allocation/`. Uses the per-project part of `get_cash_forecast`.
Per project: peak funding need (most negative cumulative net), week of peak, cumulative net at horizon, receivables
due, unbilled orders, payables due, PO commitments, % of company liquidity, running cumulative need, "exceeds
liquidity" flag. Company liquidity = Bank+Cash today + credit_facility_limit.

Test: the sum of per-project nets plus "Unassigned" should equal the Item 6 total net. Check ranking and the first
"Yes" in "Exceeds Liquidity".

Assumption: peaks of different projects may fall in different weeks, so the running total is conservative.

## Item 8: Financial Plan

Files: `doctype/financial_plan/{json,py,js}`, `doctype/culinova_financial_plan_line/`.
Parent: plan_name (is the document name), company, fiscal_year, version (Budget/Forecast), status
(Draft/Approved), Lines table (month, account, project, cost_center, amount, remarks). Validation: one Approved
Budget per company per fiscal year; line months are moved to the first of the month.

Excel import: **Actions > Import from Excel** opens a new Data Import for "Financial Plan". Download the template,
fill it (one parent row, then child rows for Lines), upload. To add lines to an existing plan use
"Update Existing Records" with the plan name in the ID column.

NOT built: "Create native Budgets". Building ERPNext Budget documents (monthly distribution, account tables,
actions) without running them is too risky. Use native Budget + Data Import as in CLAUDE.md for overrun control.

Test: create a Budget plan with 3 months of lines for one fiscal year, set Approved; try to approve a second one
for the same company/year (must be refused). Try the Excel import.

## Item 9: Budget vs Actual vs Forecast

Files: `report/budget_vs_actual_vs_forecast/`, `utils/plan.py`.
Budget = Approved Budget plan. Actual = GL (Income credit-debit, Expense debit-credit). Forecast = latest Approved
Forecast plan, open months only (current month onward). Rolling forecast = actual (closed months) + forecast
(open months). Variance = rolling - budget. Full-year outlook = actual YTD + remaining forecast (cumulative in the
Month view). Account type "Both" signs Expense negative. Revenue forecast columns: unbilled Sales Orders by
delivery month and weighted pipeline by expected close month.

Test: with an approved Budget and Forecast plan, check each view (Month/Account/Project) against the GL for a closed
month. Compare "Actual" with the Profit and Loss Statement.

Assumptions / VERIFY:
- Closed month = before the current calendar month.
- The fiscal year default uses `erpnext.accounts.utils.get_fiscal_year(date, company=...)` returning a tuple whose
  first element is the name (VERIFY on the site); the filter default also fills from user defaults.
- Account/Project views append a "Revenue Forecast" row because those totals have no month dimension.
- Revenue figures are grand totals including tax.
- If no Approved plan exists the Budget/Forecast columns are zero and the message says "none Approved".

## Item 10: Dashboards

Files: `utils/cards.py` (8 whitelisted methods), `setup/dashboards.py`.
Created at migrate by code (not JSON folders): frappe only syncs number_card / dashboard_chart / dashboard
folders for the frappe app itself (read from `frappe/model/sync.py`), so folders in this app would be ignored.
- Number Cards (type Custom): Total Cash, Receivables, Payables, Overdue Receivables, Overdue Payables,
  Minimum 13-week Balance, Projects Below Margin, Untagged GL Value.
- Dashboard Charts (Report type): Cash Forecast Closing Balance, Project Expected Profit, Project Expected Margin %,
  Cash In vs Out by Month, Budget vs Actual vs Forecast Chart.
- Dashboards: Executive Financial, Project Financial Performance, Company Cash Flow.
- Workspace "Culinova Finance" with shortcuts to the dashboards, all reports and setup doctypes.
Existing Dashboards and the Workspace are never overwritten; cards and charts are refreshed each migrate.
Error Log entries "Culinova setup: ..." show anything that failed.

If the Workspace did not appear: create it manually (Workspace > New), add the cards/charts above and shortcuts to the
reports listed in Item 2 to 9.

Assumptions / VERIFY (I could not confirm these from source):
- Custom Number Card method contract: returns `{"value","fieldtype","route"}` (from the field description in
  number_card.json); the arguments the client passes are unknown, so methods accept `*args, **kwargs`.
  Cards use the user's default Company. `document_type` is set to GL Entry on custom cards: VERIFY it is harmless.
- Report-type Dashboard Chart: chart data comes from client code I did not read. I set `chart_type=Report`,
  `report_name`, `x_field`, `y_axis` rows and `filters_json` / `dynamic_filters_json` (dict of filter -> JS
  expression, copied from erpnext's Profit and Loss chart). If a chart is empty, open it and re-select the fields.
- Workspace: structure copied from erpnext/accounts/workspace/accounting/accounting.json; child field names for
  report shortcuts (`report_ref_doctype`) are not verified.
- No standard ERPNext Dashboard JSON example could be fetched (404), so Dashboard field names come from
  dashboard.json only (verified).

## Item 11: Alerts

Files: `utils/alerts.py`, `hooks.py` (`scheduler_events` daily), Settings button (`culinova_settings.js`).
- Cash shortage: any week with closing below minimum_cash_threshold -> email to alert_recipients plus Notification
  Log; once a day via last_cash_alert_date.
- Overdue payments: one summary email: receivables overdue more than overdue_alert_days and payables due within 7
  days (including already overdue), as HTML tables.
- Project margin / stale forecast: Open projects below minimum margin or with stale forecast lines.
- Each job is wrapped in try/except with `frappe.log_error`. "Send Test Alerts Now" (System Manager only) runs all
  three, ignoring the once-a-day guard, and shows what happened.

Test: add yourself to Alert Recipients, click the button; set threshold above the forecast closing to force the
cash alert; check Email Queue and Notification Log. Confirm the scheduler is enabled for the site.

Assumptions / VERIFY:
- Notification Log is created without a `type` (the field is a Link to Notification Type in v15); if it fails it is
  logged and the email still goes.
- Emails go through `frappe.sendmail` (queued): the site needs a working outgoing Email Account.
- Alerts run for every Company; the daily guard is global, not per company.

### Budget overrun alerts (native, not coded)

Create Budgets (Accounts > Budget) for Cost Center or Project with a monthly distribution; set "Action if Annual Budget
Exceeded" and "... Monthly Budget Exceeded" to Stop or Warn (per transaction type: Purchase Order, Material Request,
Actual Expenses). VERIFY on the test site whether a native e-mail is sent on Warn in your v15 minor version; if not,
ask for a small Notification/alert on top.

## Cross-cutting assumptions to confirm

- Query builder: `Count/Sum/IfNull` from `frappe.query_builder.functions`; `Case`, `CustomFunction`, `Order`, `Min`,
  `Max`, `Abs` from pypika. Phase 1 already exercised most of these on the test site.
- Used from memory (not read from source): `frappe.utils` helpers `fmt_money`, `escape_html`, `get_first_day`,
  `add_months`; `frappe.get_all(..., pluck=, limit_page_length=)`; query `.run(pluck="name")`;
  `Company.default_currency`; `Global Defaults.default_company`; `frappe.only_for`.
- MariaDB functions `DATEDIFF`, `FLOOR`, `GREATEST`, `DATE_FORMAT` (not Postgres compatible).
- Phase 1 note: Purchase/Sales Invoice tagging coverage still ignores overhead accounts (item expense/income account
  fields were not verified).

---

# Project Financial Control update (24 client requirements)

Nothing below has been run. "VERIFY" = not confirmed in the v15 source. Fields marked verified were read from the
version-15 doctype JSON (Sales/Purchase Order, Invoice and Item doctypes: `base_net_total`, `base_grand_total`,
`base_net_amount`, `net_amount`, `net_rate`, `conversion_rate`, `per_billed`, `outstanding_amount`; Payment Schedule
`due_date`, `payment_amount`; Account `lft`/`rgt`; Sales Order `project`).

## Deploy and order of testing

```
cd ~/frappe-bench/apps/culinova && git pull
cd ~/frappe-bench
bench --site <testsite> migrate        # adds doctypes/fields, runs the seed patch, after_migrate steps
bench --site <testsite> clear-cache
bench build --app culinova             # needed: new Project form script public/js/project.js
bench restart                          # production only
```
After migrate open **Error Log** and search "Culinova" (after_migrate steps and the patch only log, never raise).
Test order: 1) Settings (WP0) 2) Custom fields visible on Project and Sales Order 3) WP1 contract/invoiced
(Detail view) 4) WP2 Project Receivables/Payables 5) WP4 Cost Categories + Cost to Complete 6) WP3 Cash Schedule
7) WP5 Project Financial Control 8) WP6 Project Cash Flow Forecast 9) WP7 Funding Gap 10) WP8 dashboards.

Manual step (deliberate): grant role **Project Cost Estimator** its Project permission in Role Permissions Manager
(Project: read, write at permission level 0) and read on *Culinova Cost Category*. The app does not do this because
`frappe.permissions.add_permission` first copies every standard Project permission into Custom DocPerm, which would
silently freeze the client's Project permission setup. Note: once an estimator has write on Project they can edit other
Project fields too; the hook restricts only the two line tables.

## WP0 Settings (additive)

`revenue_basis` (Net of Tax / Including Tax, default Net of Tax), `closed_orders_count_in_contract` (default ticked),
`project_cashflow_horizon_months` (default 24), plus `default_estimate_spread_months` (default 3, extra: spreads an
estimate that has no dates). Rules (also in report messages): contract value, invoiced revenue and open PO
commitments follow the basis; GL costs are already net of VAT, so profit is like-for-like only on Net of Tax (the report
warns otherwise). Cash, receivables, payables and all cash-flow figures are always gross.

## WP1 Contract value and invoiced revenue

`utils/project_financials.py`: `get_contract_values`, `get_invoiced_revenue`, `get_contract_invoice_detail`.
Allocation is by item row: each row's amount goes to the row's project, else the header project, else it is untagged
(not counted for any project). This replaces the earlier "skip mixed orders" rule.
Valid order: docstatus 1 and status not Cancelled; Closed counts unless the setting is off; orders with
`culinova_exclude_from_contract` ticked (Custom Field on Sales Order, after `project`) are left out. Amended orders are
safe because the original is cancelled (docstatus 2). Invoices: submitted only; credit notes are negative and reduce it.
PFC view **Contract and Invoice Detail** lists every order/invoice (any docstatus) per project with an Excluded marker
(Cancelled, Draft, replacement flag, Closed per setting).
VERIFY: Including Tax basis grosses item amounts up by the document's grand/net total ratio (taxes spread pro rata).
Documents with `base_net_total` 0 are handled as factor 1.

## WP2 Project Receivables / Project Payables

Reports share `utils/ar_ap_report.py` and `utils/project_receivables.py`. Summary per project: Total Outstanding, Due
(due_date <= As At), Overdue (due_date < As At, a subset of Due) with 1-30/31-60/61-90/90+ buckets and max days overdue,
Upcoming (due_date > As At). Invariant Outstanding = Due + Upcoming holds by construction. Detail view: invoice,
party, project, due date, outstanding, days overdue, expected collection/payment date
(receivables: due date, overdue = As At + `overdue_receipt_delay_days`; payables: due date, overdue = As At).
The outstanding amount is split over invoice item rows by each row's share of the net total and allocated to the row's
project (else header project, else Unassigned); credit notes/returns are negative. Filters: Company, As At, Project,
Customer or Supplier, Supplier Group (payables).
Test: totals must equal Accounts Receivable / Accounts Payable (gross).
VERIFY: return invoices carry negative `outstanding_amount`; MariaDB `DATEDIFF`/`ADDDATE`; invoices with net total 0
cannot be split and are skipped.

## WP3 Project cash schedule

Child doctype **Culinova Project Cash Schedule Line** (Custom Field table `culinova_cash_schedule` on Project):
direction, category (Milestone/Advance/Subcontractor/Supplier/Retention/Other), description, party_type/party,
sales_order, purchase_order, expected_date, amount (gross cash, company currency), status
(Planned/Invoiced/Settled/Cancelled), linked_invoice_type + linked_invoice (extra type field because a Dynamic Link
needs one). Counting rules: only Planned counts; an Invoiced line (invoice linked) is not counted because the invoice's
outstanding takes over; Settled/Cancelled ignored; a Planned outflow referencing a PO replaces that PO's default-timed
commitment up to the line amount (proportional netting in `utils/project_cashflow.py`).
Button **Project > Cash Schedule > Fetch from Orders** (`culinova.utils.project_schedule.fetch_from_orders`): creates
Planned lines from unbilled Sales Order and unpaid Purchase Order payment schedule rows (amount = schedule amount x
unbilled % x conversion_rate; header project or single item project must equal the project). Idempotent: skips rows with
the same direction, order and date.
Editing: Projects Manager, Accounts Manager, System Manager (enforced in the Project validate hook with a clear error).
VERIFY: `frappe.has_permission(..., throw=True)` argument name; PO payment schedule amounts include taxes and are not
reduced by advances already paid (`advance_paid`).

## WP4 Cost to Complete

New master **Culinova Cost Category** (category name + mapped accounts or groups); seeded by the post-migrate patch
(Materials, Subcontractors, Installation, Labour, Transport, Site Expenses, Equipment, Other; never overwrites; copies
legacy text categories that match a name). The accounts mapping is empty after seeding: the client must fill it for
categorised actuals (otherwise everything shows as Uncategorised).
**Culinova Cost Forecast Line** (additive): new `category` (Link), `estimate_to_complete`, `expected_from`,
`expected_to`, `estimated_by` (set to the saving user), existing `original_budget`, `last_updated` kept; old
`cost_category` text kept read-only; `forecast_final_cost` kept but hidden and deprecated.
New formula everywhere: **Estimated Final Cost = actual cost (GL) + open PO commitments + sum(estimate_to_complete)**.
Controlled entry: only Projects Manager, Accounts Manager, System Manager, Project Cost Estimator (role created
idempotently) may change the lines. Project `track_changes` is switched on by a Property Setter (setup/roles.py).
A new or changed line must have a Cost Category. PFC view **Cost Categories**: per project and category original budget,
actual (GL by account mapping), committed (PO items by `expense_account`; blank = Uncategorised), remaining estimate,
estimated final.
VERIFY: `frappe.make_property_setter` call shape (def line read; body not read); committed per category depends on PO
item `expense_account` being filled.

## WP5 Project Financial Control report

Columns with the client's exact labels, in four groups left to right: Revenue and Receivables | Costs and Payables |
Forecast | Cash (script reports have no native column-group headers, so the grouping is by column order and the
message says so). Views: Summary, Contract and Invoice Detail, Cost Categories. With one project selected the report
returns KPI tiles (report_summary). Margin is None with a "No contract value" flag when contract value is 0. Red =
below `minimum_margin_percent`, orange = stale cost-to-complete lines (> `stale_forecast_days`), grey margin = no contract.
Filters: Company, As At, Project, Status (default Open), View. All figures are as at "As At" (lifetime).
Cash Position (project) = cash in - cash out lifetime (attributed payments).

## WP6 Project Cash Flow Forecast (new report; the actual-only Project Cash Flow is kept)

Rules at the top of `utils/project_cashflow.py`. Rows per month: Actual In/Out (to today), Forecast In/Out, Net,
Cumulative. Forecast in = outstanding customer invoices by due date (overdue -> today + overdue_receipt_delay_days) +
Planned inflow lines. Forecast out = outstanding supplier invoices by due date (overdue -> current month) + open PO
commitments (uninvoiced share of the PO payment schedule rows if any, else item schedule date +
default_supplier_payment_days, reduced by Planned outflow lines that reference the PO) + Planned outflow lines +
cost-to-complete estimates spread evenly from Expected From to Expected To (default: next
default_estimate_spread_months months) and shifted by default_supplier_payment_days. Forecast never lands in a past month.
Series start at the first actual cash movement (or the project's expected start date) and end at current month +
`project_cashflow_horizon_months` - 1. Leave Project empty for All Projects. From/To filter the display only; the
cumulative keeps the earlier history.
VERIFY: unbilled share uses the PO's `per_billed` (header level), not item billed amounts; advances (`advance_paid`)
are not netted; the 13-week company forecast does not yet include schedule lines or estimates.

## WP7 Funding Gap and Cash Allocation

Basis **Project Life** (default, from WP6) or **13 Weeks** (the previous logic, unchanged). Project Life columns: first
deficit month, deficit at that point, peak funding need and its month, end position (+ surplus / - need), receivables
due, payables due, % of liquidity, cumulative need, Exceeds Liquidity. Tiles: Company Cash Position, Credit Facility,
Available Liquidity, Total Peak Funding Need, Headroom or Shortfall, Project Surpluses.

## WP8 Dashboards

New Number Cards (Custom method, `utils/cards.py`): Company Cash, Contract Value, Invoiced Revenue, Cash Collected,
Receivables Due, Receivables Overdue, Payables Due, Payables Overdue, Open PO Commitments, Estimated Final Profit
(Open projects), Peak Funding Need. New charts: Project Cash Flow Cumulative, Peak Funding Need by Project.
Existing dashboards and the workspace are **extended** (missing cards, charts, shortcuts added; nothing removed or
reordered); new ones are created if missing. Cards use the user's default Company and Open projects.
VERIFY (unchanged from before): custom card `document_type`; Report-chart filter parsing (dynamic_filters_json is read by
code I did not fetch); workspace shortcut child field names (`report_ref_doctype` is a read-only Link in v15).
Verified this round: the card widget calls the method with `{"filters": ...}`; a chart of type Report calls
`frappe.desk.query_report.run` and maps `x_field` and `y_axis` rows to the report's data.

## Open questions for the client

- Approved variations: modelled only through extra Sales Orders or the contract override. Confirm.
- Retention and advances: how are they booked today? (affects cash attribution and Planned lines).
- Cost-to-complete entry: who may enter it (roles above) and should estimators see other Project fields?
- Should the 13-week company forecast include Planned schedule lines and estimates?
- Is Net of Tax the intended basis for contract value and commitments?
