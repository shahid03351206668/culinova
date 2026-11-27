# Culinova: testing guide

Nothing in this app has been run by the developer assistant (no bench, python, pip, npm, pytest). Everything below
is written against the `version-15` branches of frappe and erpnext and must be tested on the test site.

"VERIFY" = could not be confirmed from the v15 source. "Verified" = field read from the version-15 doctype JSON.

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
