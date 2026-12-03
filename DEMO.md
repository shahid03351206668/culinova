# Phase 1 demo: Project Financial Control

Internal notes for the person running the demo. Not for the client.

**Status of this build:** all of it was written without being run. The first time any of it executes is on the demo site, so do the checklist and the 10-minute test in `TESTING.md` the day before, not an hour before.

The demo shows the 24 sections of Project Financial Control only. Everything from later phases is hidden, not deleted, by ONE switch (see "Switching demo mode off and on" at the end).

---

## 1. Before the demo (checklist)

On the server, in the bench folder:

```
git -C apps/culinova pull
bench --site <site> migrate
bench --site <site> clear-cache
bench build --app culinova
bench restart            # production sites only
```

Then, in the browser:

- [ ] Hard refresh (Ctrl+Shift+R) so the new menus and scripts load.
- [ ] Search the **Error Log** list for "Culinova". Migrate-time steps log their own failures there instead of stopping, so an empty list is what you want. Read anything you find before going further.
- [ ] Open the workspace **Culinova Finance**. It should show four groups (Overview; Receivables and Payables; Costs and Commitments; Cash Flow and Funding) and nothing about Financial Plan, Budget, 13 weeks or settings.
- [ ] **Role Permissions Manager** → Project → add the role **Project Cost Estimator** with Read and Write at level 0, and give it Read on **Culinova Cost Category**. The role is created by the app, but it has no permission on Project until someone does this (the app does not do it on purpose: doing so would freeze the client's existing Project permissions). Without it, a Cost Estimator cannot open a project to enter estimates. Skip this step if no one but Projects Managers will enter estimates in the demo. Note that once an estimator can write on Project, they can edit other Project fields too; only the two line tables are restricted.
- [ ] **Cost Categories**: open each category (type "Culinova Cost Category" in the search bar) and add the client's expense accounts to it. Accounts in no category show as "Uncategorised" in the Cost Categories view. This is the one piece of client knowledge the demo cannot guess.
- [ ] **Credit facility**: type "Culinova Settings" in the search bar and enter the Credit Facility Limit if the client has one. It is zero otherwise, and Available Liquidity is then just bank and cash.
- [ ] **Pick 2 or 3 projects with real activity**: at least one with Sales Orders, invoices, payments and Purchase Orders, and ideally one with an overdue customer invoice and one with an overdue supplier invoice. The summary view shows Open projects by default, so check the status.
- [ ] For those projects, check that the cost-to-complete and cash-schedule tables have something in them (section 3 below), or the demo shows 0 for sections 8, 16 and 17.
- [ ] Open every report once with its default filters (list in section 2). None should show an error.

---

## 2. Demo order

Defaults on every report: Company = your default company, As At = today, From = start of the fiscal year, Project blank.

| # | Open | Project | What to say | Cross-check |
|---|---|---|---|---|
| 1 | Workspace **Culinova Finance**, then dashboard **Project Financial Control** | - | "One screen for the whole of Project Financial Control. Every figure is worked out from your accounting records when you open it. Nothing is copied or typed in, except the estimates for the cost still to come." | Company Cash card against the Bank and Cash accounts in the Balance Sheet or Trial Balance. |
| 2 | **Project Financial Control**, view Summary | Blank first (all Open projects), then your best project | "One row per project, left to right: revenue and receivables, costs and payables, forecast, cash. The message above the table gives each formula in plain words." Select the project: the tiles at the top show the headline figures. | Contract Value against the project's valid Sales Orders (Sales Order list, filter Project, submitted, add up Net Total). Invoiced Revenue against its submitted Sales Invoices. |
| 3 | Same report, view **Contract and Invoice Detail** | Best project | "Every order and invoice that was counted, and every one that was left out, with the reason. A cancelled or replaced order never counts twice." | The list against the Sales Order list for the project. |
| 4 | Same report, view **Cost Categories** | Best project | "Actual cost, open commitments and the estimate still to come, by category." | Actual Project Costs against the General Ledger report, filtered by the project, expense accounts only (debits minus credits). Anything on an account that is not in a category shows as Uncategorised: say so, it is the open question about the account list. |
| 5 | **Project Receivables**, Summary then Detail | Project with an overdue invoice | "Unpaid customer invoices: due, overdue with ageing, and not yet due. The detail lists each invoice with its days overdue and the date we expect the money." | Total of Customer Invoiced Outstanding over all rows, including 'Unassigned', against the standard **Accounts Receivable** report total outstanding for the same company today. Expect small differences from unallocated payments and journal entries (the standard report includes them). |
| 6 | **Project Payables**, Summary then Detail | Project with an overdue supplier invoice | "Same for suppliers." | Total against the standard **Accounts Payable** report. |
| 7 | **Commitments and Unpaid POs** | Best project | "What has been ordered but not yet invoiced, by supplier, plus goods received but not invoiced, plus unpaid supplier invoices aged." | Open PO Commitments against the open Purchase Orders of the project (amount less amount billed). |
| 8 | **Project** form → Cost to Complete and Cash Schedule | Best project | "This is the only place where people type anything. The project manager enters what is still to be spent; the cash schedule holds milestones and payments that are not in an invoice yet." Add a line, save, then go back to Project Financial Control and refresh: Cost to Complete, Estimated Final Cost, Expected Final Profit and Margin move. | Estimated Final Cost = Actual + Open PO Commitments + Cost to Complete, on a calculator. |
| 9 | **Project Cash Flow** | Best project | "What actually came in and went out each month: customers' payments, supplier payments, of which subcontractors." | Cash Collected against the Payment Entry list (Receive) for the customer. A receipt that covered several projects is split, so the project total can be lower than the receipt. |
| 10 | **Project Cash Flow Forecast** | Best project, then blank | "Actual for the past, forecast for the future, month by month, with the running total. Overdue customers are assumed to pay 14 days from today; suppliers 30 days after the required date." | Net = actual in - actual out + forecast in - forecast out. Cumulative = running total of Net. |
| 11 | **Funding Gap and Cash Allocation** | - | "From the running total we find the first month a project goes negative and the lowest point: the peak funding need. Then we line the projects up against the company's cash plus the credit facility." | Company Cash Position against the Balance Sheet. Headroom = Available Liquidity - Total Peak Funding Need. |
| 12 | Workspace shortcut **Requirements vs Delivery (PDF)** | - | "This is your original list of 24 items, what we built for each, where to find it and the formula." | - |

Say once, early: "Amounts are shown before tax for revenue and costs, and including tax for cash and unpaid balances. That is the standard setting, and we would like you to confirm it."

If a figure looks wrong in front of the client, do not argue with it: open the detail view or the standard report and show where the difference comes from (section 5 lists the usual causes).

---

## 3. Inputs needed for sections 8, 16 and 17

Sections 8 (Expected Future Collections), 16 (Expected Future Payments) and 17 (Cost to Complete) are entered by people. They show 0 until someone has done so.

**Cash Schedule** (Project form, section Cash Schedule). Who: Projects Manager, Accounts Manager, System Manager.

- Button **Fetch from Orders** fills it from the payment schedules of Sales Orders (inflows) and Purchase Orders (outflows) that are not yet fully invoiced. Safe to press again: lines that already exist are skipped.
- Manual line: Direction (Inflow or Outflow), Category (Milestone, Advance, Subcontractor, Supplier, Retention, Other), Expected Date, Amount, Status Planned, optional Sales Order or Purchase Order. Name the Purchase Order on an outflow to avoid counting the same money twice.
- When the milestone is invoiced: set the line to Invoiced and link the invoice, so the invoice takes over.

**Cost to Complete** (Project form, section Cost to Complete). Who: Projects Manager, Accounts Manager, System Manager, Project Cost Estimator.

- Category (required), Original Budget, Estimate to Complete, Expected From and To, Notes. The estimate is only what is neither booked nor ordered yet.
- Who entered each line and when is recorded automatically. A project not updated for 35 days is marked out of date.

**If the demo projects have no lines and there is no time to enter real ones**, there is an optional helper that adds clearly marked sample lines to ONE project. It is System Manager only, never runs by itself, and the lines are made-up round numbers:

```
bench --site <site> execute culinova.utils.demo_inputs.add_demo_inputs --kwargs "{'project': 'PROJ-0001'}"
bench --site <site> execute culinova.utils.demo_inputs.remove_demo_inputs --kwargs "{'project': 'PROJ-0001'}"
```

Every sample line starts with "DEMO" in its Notes or Description. Remove deletes exactly the lines that start with "DEMO". Tell the client when you use samples: they change that project's Estimated Final Cost, profit and forecast.

---

## 4. Switching demo mode off and on

Type "Culinova Settings" in the search bar. The first checkbox is **Phase 1 demo: show only Project Financial Control**. Only a System Manager can change it.

- **On (the default):** only the seven Phase 1 reports are enabled; later reports, dashboards, number cards and charts are hidden or removed; the workspace shows only Phase 1; alert emails are off; the later-phase sections of the settings form are hidden.
- **Off:** the hidden reports are enabled again, the other dashboards, number cards and charts are recreated, the full workspace is rebuilt, and the later-phase settings reappear. Alert emails stay off until **Send alert emails** is ticked.

On save a message lists what changed. Reload the page afterwards so the menus refresh. `bench migrate` re-applies whichever setting is saved, so a migrate does not undo the choice.

Hidden in demo mode, all still in the code:

- Reports: Budget vs Actual vs Forecast, Cash Forecast 13 Week, Weekly Cash Position, Project Tagging Coverage (disabled, not deleted).
- Dashboards Executive Financial, Project Financial Performance and Company Cash Flow, with their number cards and charts (removed, recreated when demo mode is off).
- The workspace links to Financial Plan, Cash Forecast Adjustment, Budget, the 13-week forecast and the settings.
- The 13-week basis in the Funding Gap report, and the alert emails.

---

## 5. Known limitations (say them before the client finds them)

- **Nothing has been run yet.** Every number in this demo is calculated by code that has not been tested on the client's data. That is why the cross-checks in section 2 matter.
- **Unpaid balances are today's balance.** The As At date only decides what counts as due, overdue or upcoming. A past As At date does not rebuild the past balance.
- **Totals will not tie exactly to the standard Accounts Receivable and Accounts Payable reports.** The standard reports also include unallocated payments and journal entries; ours work from invoices and split them by project. An invoice whose net amount is zero cannot be split and is left out.
- **Mixed and Unassigned.** A payment that settles an invoice with lines for several projects (and no project on top) is shown under "Mixed". Anything with no project shows as "Unassigned". If many documents carry no project, project figures will look low. Project Tagging Coverage (hidden in demo mode) measures that.
- **Supplier refunds count as cash in**, because the payment direction decides, not the party.
- **Open PO Commitments are worked out from amounts, not quantities.** Quantities are on the purchase orders.
- **Cost categories depend on the account mapping**, which has to come from the client. Unmapped accounts are "Uncategorised".
- **Estimates must not repeat what is already ordered or booked.** Nothing nets them automatically.
- **The forecast uses standard timing assumptions** (14 days for overdue customers, 30 days for suppliers, a 3-month spread for estimates without dates). They are in the delivery document as points to confirm.
- **Contract value is Sales Orders.** Variations are additional Sales Orders or the Contract Value Override. Percentage-of-completion revenue is not built.
- **Retention and advances** are not modelled as such: they are Cash Schedule lines. How the client books them may change the logic.
- **Funding gap is by month, not by day**, and the sum of project peaks is cautious because peaks fall in different months.
- **The dashboard chart covers all Open projects**, so it is crowded when there are many.
- **Cost Categories and the settings are reachable through the search bar only**, not from the workspace, on purpose.
- **Dashboard cards need read permission on General Ledger Entries** for users who are not System Managers.
- **The PDF** needs the server's PDF tool (wkhtmltopdf). If the PDF does not open, the Markdown copy is in `docs/PROJECT_FINANCIAL_CONTROL_DELIVERY.md`, and the Error Log has an entry titled "Culinova: delivery document PDF".
