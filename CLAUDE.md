# culinova (ERPNext v15 custom app)

App name: `culinova`. Put all doctypes, reports, hooks and scheduled jobs in this Frappe app.

Context: client is a contracting business, already running base Frappe/ERPNext v15 for 1+ year (live data). This app adds the customizations below. It is NOT a full implementation; only these items.

## Principles
- No separate data store. Compute everything at run time from GL Entry, Purchase Order, Sales Order, invoices, Payment Entry, so it recalculates automatically.
- Use native Budget, Notification, Number Cards, Dashboard Charts, Workspace wherever they fit.
- Verify field names and behavior on the client's exact v15 minor version before coding (e.g. whether native Budget supports income accounts).
- First check how many existing POs, invoices, payments, journals carry a Project. If poor, add clean-up plus mandatory-project validation.

## 1. Project Financial Control
- Project cash in/out, supplier and subcontractor payments: script report from Payment Entry References joined to each invoice's project (one payment can cover several projects). Split by supplier group.
- Commitments / unpaid POs: PO amount less billed amount, by project and supplier (exclude closed/cancelled).
- Cost to complete and final profit: child table on Project (cost category, budget, forecast final cost entered by PM). Actual and committed are computed, not stored. Default forecast = max(budget, actual + committed). Expected profit = contract value + approved variations - sum(forecast final cost).
- Funding gap: cumulative forecast cash per project (peak negative = funding need) vs company liquidity.
- Company cash and liquidity: bank and cash from GL, less near-term committed outflows, plus facility limit (small settings doctype: min cash threshold, facility limit, alert recipients).

## 2. Budgeting and Forecasting
- Budget 2027 and overrun control: native Budget (Cost Center/Project, monthly distribution, Stop/Warn), loaded by Data Import.
- New doctype Financial Plan (+ child lines): version (Budget 2027 / Forecast / Revenue Pipeline), month, account, project, cost center, amount. Excel import.
- Report Budget vs Actual vs Forecast: actuals for closed months, forecast for open months, budget and variance.
- Revenue forecast: unbilled Sales Order value by scheduled month; pipeline = Opportunity amount x probability by expected close date.
- New doctype Cash Forecast Adjustment: week, project (optional), direction, amount, probability, note (payroll, tax, loans, one-offs).

### 13-week cash forecast (script report, live)
- Opening: bank + cash from GL today.
- Inflows: unpaid Sales Invoices by due date; unbilled SO milestones by scheduled date; optional weighted pipeline; manual lines.
- Outflows: unpaid Purchase Invoices by due date; PO commitments not yet invoiced by required-by date + payment terms; manual lines.
- Output: weekly closing balance, flag below minimum threshold, project filter. Optional weekly snapshot to compare forecast vs actual.

## 3. Dashboards, Reports, Alerts
- Dashboards (Executive, Project Performance, Company Cash Flow): Number Cards + report-based Dashboard Charts on Workspaces.
- Budget Variance: the Budget vs Actual vs Forecast report with a chart.
- Alerts: budget overrun via native Budget actions/email; overdue payments via Notification on due date + Auto Email Report of ageing; cash shortage via daily scheduled job checking 13-week minimum balance vs threshold.

## Phases (rough, 1 developer, ~5-6 weeks)
1. Project tagging check/clean-up, Budget 2027 import (~1 wk)
2. Project forecast lines, Project Financial Control and commitments reports (1-1.5 wk)
3. 13-week forecast, funding gap, liquidity (1-1.5 wk)
4. Financial Plan, Budget vs Actual vs Forecast, revenue forecast (~1 wk)
5. Dashboards, alerts, UAT (~1 wk)

## Open points (pending client answers)
- One Financial Plan doctype vs native Budget + separate forecast table.
- Where PMs enter forecast final cost; flag stale entries (last-updated date).
- Weekly snapshot of the 13-week forecast from day one?
- Retention, advances, variation orders: how booked today decides cash report logic.
- Percentage-of-completion revenue in the books is not native: defer or include?
