# Project Financial Control: Requirements and Delivery

What you asked for, what has been delivered, and how each figure is calculated.

## About this document

This document covers the 24 items of the Project Financial Control requirement. For each item it shows what you asked for, what has been delivered, where to find it in the system, and the rule or formula behind the figure.

All figures are calculated from your accounting records each time a report is opened. Nothing is copied into a separate store, so the figures follow your records as soon as they change.

**Status key**

- **Delivered**: Built and available in the system as described.
- **Delivered, to be confirmed with client**: Built and available, but it follows a standard setting or assumption that we would like you to confirm. The notes of the item say which.

## Summary of the 24 items

9 items are delivered; 15 are delivered and have a standard rule or assumption for you to confirm.

| # | Section | Main report | Status |
|---|---|---|---|
| 1 | Contract Value | Project Financial Control | Delivered, to be confirmed with client |
| 2 | Invoiced Revenue | Project Financial Control | Delivered, to be confirmed with client |
| 3 | Cash Collected | Project Financial Control | Delivered, to be confirmed with client |
| 4 | Customer Invoiced Outstanding | Project Receivables | Delivered |
| 5 | Customer Due Receivables | Project Receivables | Delivered |
| 6 | Customer Overdue Receivables | Project Receivables | Delivered |
| 7 | Customer Upcoming Receivables | Project Receivables | Delivered, to be confirmed with client |
| 8 | Expected Future Collections | Project Financial Control | Delivered, to be confirmed with client |
| 9 | Actual Project Costs | Project Financial Control | Delivered, to be confirmed with client |
| 10 | Supplier Payments | Project Financial Control | Delivered, to be confirmed with client |
| 11 | Supplier Invoiced Outstanding | Project Payables | Delivered |
| 12 | Supplier Payables Due | Project Payables | Delivered |
| 13 | Supplier Overdue Payables | Project Payables | Delivered |
| 14 | Supplier Upcoming Payables | Project Payables | Delivered, to be confirmed with client |
| 15 | Open PO Commitments | Commitments and Unpaid POs | Delivered, to be confirmed with client |
| 16 | Expected Future Payments | Project Financial Control | Delivered, to be confirmed with client |
| 17 | Cost to Complete | Project Financial Control | Delivered, to be confirmed with client |
| 18 | Estimated Final Cost | Project Financial Control | Delivered |
| 19 | Expected Final Profit | Project Financial Control | Delivered, to be confirmed with client |
| 20 | Expected Final Profit Margin | Project Financial Control | Delivered |
| 21 | Project Cash Flow | Project Cash Flow Forecast | Delivered, to be confirmed with client |
| 22 | Funding Gap | Funding Gap and Cash Allocation | Delivered, to be confirmed with client |
| 23 | Company Cash Position | Funding Gap and Cash Allocation | Delivered |
| 24 | Cash Allocation Across Projects | Funding Gap and Cash Allocation | Delivered, to be confirmed with client |

## The 24 items

### 1. Contract Value

**Status:** Delivered, to be confirmed with client

**What you asked.** Total of the valid Sales Orders for the project, leaving out cancelled orders, without counting amended or replacement orders twice.

**What we delivered.** The total value of the project's valid Sales Orders. An amended order is replaced by its new version, so it is counted once. A replacement order that was not cancelled can be ticked 'Exclude from Project Contract Value' and is then left out. If the contract value has to be set by hand, a 'Contract Value Override' can be typed on the project.

**Where to find it.** Report 'Project Financial Control', column 'Contract Value'. The view 'Contract and Invoice Detail' lists every order that is counted or excluded, with the reason.

**Formula or rule.** Contract Value = sum of the lines of all valid Sales Orders of the project. Valid = submitted and not cancelled; draft and cancelled orders are never counted. Each line belongs to the project named on the line or, if the line has none, the project named at the top of the order. Closed orders count (this can be switched off). Amounts are before tax unless the settings say otherwise. If a Contract Value Override is entered on the project, it is used instead.

**Notes and assumptions.**

- Approved variations are not a separate source: enter them as additional Sales Orders, or use the override. Please confirm this approach.
- Percentage-of-completion revenue is not part of this item.

### 2. Invoiced Revenue

**Status:** Delivered, to be confirmed with client

**What you asked.** Submitted Sales Invoices, leaving out cancelled invoices.

**What we delivered.** The total invoiced to customers for the project up to the As At date. Credit notes reduce the total.

**Where to find it.** Report 'Project Financial Control', column 'Invoiced Revenue'. The invoices are listed in the view 'Contract and Invoice Detail'.

**Formula or rule.** Invoiced Revenue = sum of the lines of submitted Sales Invoices dated on or before the As At date, allocated to projects in the same way as Contract Value. Draft and cancelled invoices are not counted. Credit notes are negative. Amounts are before tax unless the settings say otherwise.

**Notes and assumptions.**

- Shown before tax as standard, so it compares with project costs, which are also before tax. Please confirm.

### 3. Cash Collected

**Status:** Delivered, to be confirmed with client

**What you asked.** Actual customer payments.

**What we delivered.** The money actually received from customers for each project, up to the As At date.

**Where to find it.** Report 'Project Financial Control', column 'Cash Collected'. By month in the report 'Project Cash Flow', column 'Cash Collected'.

**Formula or rule.** Cash Collected = sum of the submitted receipts (Payment Entries of type Receive) up to the As At date. The amount applied to an invoice or order goes to that document's project; a receipt that settles several invoices is split between their projects. Any part not applied to an invoice (an advance) goes to the receipt's own project, or to 'Unassigned'. Transfers between your own accounts are left out. Amounts include tax.

**Notes and assumptions.**

- If one invoice has lines for several projects and no project at the top, its receipts are shown under 'Mixed' and are not split.
- Money received from a supplier, for example a refund, is also counted as cash in.
- How retention and advances are booked today may change how some receipts should be attributed. Please confirm.

### 4. Customer Invoiced Outstanding

**Status:** Delivered

**What you asked.** Unpaid balances of customer invoices.

**What we delivered.** The unpaid balance of customer invoices for each project, as it stands today.

**Where to find it.** Report 'Project Financial Control', column 'Customer Invoiced Outstanding'. Report 'Project Receivables', column 'Customer Invoiced Outstanding'.

**Formula or rule.** Customer Invoiced Outstanding = unpaid balance of submitted Sales Invoices, including tax = Customer Due Receivables + Customer Upcoming Receivables. An invoice with lines for several projects is split in proportion to each line's share of the invoice net amount. Credit notes are negative.

**Notes and assumptions.**

- The balance is today's balance, whatever As At date is chosen.
- An invoice whose net amount is zero cannot be split between projects and is not included.
- The standard Accounts Receivable report also shows unallocated payments and journal entries, so its total can differ from this one by those amounts. We will compare the two with you.

### 5. Customer Due Receivables

**Status:** Delivered

**What you asked.** Outstanding amounts whose due date has arrived, compared with those not yet due.

**What we delivered.** The part of the unpaid customer invoices whose due date has arrived, shown next to the part that is not yet due.

**Where to find it.** Report 'Project Financial Control', column 'Customer Due Receivables'. Report 'Project Receivables', columns 'Customer Due Receivables' and 'Customer Upcoming Receivables'.

**Formula or rule.** Customer Due Receivables = unpaid balance of invoices whose due date is on or before the As At date. Not yet due = due date after the As At date (shown as Customer Upcoming Receivables). Due + not yet due = Customer Invoiced Outstanding. An invoice without a due date uses its invoice date.

**Notes and assumptions.**

- An invoice due on the As At date itself counts as due.

### 6. Customer Overdue Receivables

**Status:** Delivered

**What you asked.** Overdue invoices with the amount and the days overdue.

**What we delivered.** The overdue part of the customer invoices with ageing, and a list of each overdue invoice with its days overdue.

**Where to find it.** Report 'Project Financial Control', column 'Customer Overdue Receivables'. Report 'Project Receivables': the overdue columns and 'Max Days Overdue'; the view 'Detail' lists each invoice with 'Days Overdue'.

**Formula or rule.** Customer Overdue Receivables = unpaid balance of invoices whose due date is before the As At date (it is part of the due amount). Days Overdue = As At date minus due date. Ageing bands: 1-30, 31-60, 61-90 and over 90 days overdue. Max Days Overdue = the oldest overdue invoice of the project.

**Notes and assumptions.**

- The bands are 30-day bands. Tell us if you use different ones.

### 7. Customer Upcoming Receivables

**Status:** Delivered, to be confirmed with client

**What you asked.** Outstanding amounts with future due dates, and the expected collection dates.

**What we delivered.** The unpaid invoices that are not yet due, with the date on which each is expected to be collected.

**Where to find it.** Report 'Project Financial Control', column 'Customer Upcoming Receivables'. Report 'Project Receivables', view 'Detail', column 'Expected Collection Date'. By month in 'Project Cash Flow Forecast'.

**Formula or rule.** Customer Upcoming Receivables = unpaid balance of invoices whose due date is after the As At date. Expected Collection Date = the due date. For an overdue invoice the expected date is the As At date plus the overdue collection delay (14 days as standard).

**Notes and assumptions.**

- The 14-day delay for overdue invoices is a standard assumption. Please confirm it or give us the number that fits your collections.

### 8. Expected Future Collections

**Status:** Delivered, to be confirmed with client

**What you asked.** The project payment schedule for milestones, including milestones not yet invoiced.

**What we delivered.** Each project has a Cash Schedule where expected collections (milestones, advances, retention) are listed with date and amount. A button 'Fetch from Orders' fills it from the payment schedules of Sales Orders that are not yet fully invoiced.

**Where to find it.** On the Project form, section 'Cash Schedule'. Report 'Project Financial Control', column 'Expected Future Collections'. By month in 'Project Cash Flow Forecast'.

**Formula or rule.** Expected Future Collections = sum of the amounts of the project's Cash Schedule lines that are Inflow and Planned. Lines marked Invoiced (the invoice takes over), Settled or Cancelled are not counted. 'Fetch from Orders' creates a line for each payment schedule row of a Sales Order: schedule amount x the share of the order not yet invoiced, in company currency. Running it again does not create duplicates.

**Notes and assumptions.**

- Milestones that are not on a Sales Order payment schedule have to be typed in by hand.
- When a milestone is invoiced, set its line to Invoiced and link the invoice, so that it is not counted twice.
- The column adds up all planned lines whatever their date; the monthly forecast places each by its date.
- Only Projects Manager, Accounts Manager and System Manager can change the Cash Schedule.

### 9. Actual Project Costs

**Status:** Delivered, to be confirmed with client

**What you asked.** Actual cost to date from purchase invoices and the ledger, by category.

**What we delivered.** The costs booked to each project in your accounts up to the As At date, with a breakdown by cost category.

**Where to find it.** Report 'Project Financial Control', column 'Actual Project Costs'. The view 'Cost Categories' gives the breakdown.

**Formula or rule.** Actual Project Costs = all postings to expense accounts that carry the project, debits minus credits, up to the As At date. Purchase invoices, expense journals and any other expense posting arrive this way. Amounts are before tax. In the view 'Cost Categories' each posting goes to the Cost Category whose list of accounts contains its account; accounts that are in no category are shown as 'Uncategorised'.

**Notes and assumptions.**

- We need from you the list of accounts that belong to each Cost Category. The categories themselves are set up.
- Purchases booked to stock or asset accounts appear here only when they are charged to an expense account for the project.
- Postings that carry no project are not included in any project.

### 10. Supplier Payments

**Status:** Delivered, to be confirmed with client

**What you asked.** Actual supplier payments.

**What we delivered.** The money actually paid to suppliers, including subcontractors, for each project.

**Where to find it.** Report 'Project Financial Control', column 'Supplier Payments'. By month in 'Project Cash Flow', columns 'Supplier Payments' and 'of which Subcontractors'.

**Formula or rule.** Supplier Payments = sum of the submitted payments to suppliers (Payment Entries of type Pay, to a supplier) up to the As At date, allocated to projects in the same way as Cash Collected. Subcontractors are the suppliers of the group chosen in the settings and are included. Amounts include tax. Payments to others, for example employees, are not part of this figure.

**Notes and assumptions.**

- A payment that settles several invoices is split between their projects. If one invoice has lines for several projects and no project at the top, its payments are shown under 'Mixed'.
- How retention and advances are booked today may change how some payments should be attributed. Please confirm.

### 11. Supplier Invoiced Outstanding

**Status:** Delivered

**What you asked.** Unpaid balances of supplier invoices.

**What we delivered.** The unpaid balance of supplier invoices for each project, as it stands today.

**Where to find it.** Report 'Project Financial Control', column 'Supplier Invoiced Outstanding'. Report 'Project Payables'. Report 'Commitments and Unpaid POs' shows it by supplier.

**Formula or rule.** Supplier Invoiced Outstanding = unpaid balance of submitted Purchase Invoices, including tax = Supplier Payables Due + Supplier Upcoming Payables. An invoice with lines for several projects is split in proportion to each line's share of the invoice net amount. Debit notes are negative.

**Notes and assumptions.**

- The balance is today's balance, whatever As At date is chosen.
- An invoice whose net amount is zero cannot be split between projects and is not included.
- The standard Accounts Payable report also shows unallocated payments and journal entries, so its total can differ from this one by those amounts.
- 'Commitments and Unpaid POs' shows an invoice that covers several projects under 'Mixed'; 'Project Payables' splits it by project.

### 12. Supplier Payables Due

**Status:** Delivered

**What you asked.** Supplier invoices whose due date has arrived.

**What we delivered.** The part of the unpaid supplier invoices whose due date has arrived.

**Where to find it.** Report 'Project Financial Control', column 'Supplier Payables Due'. Report 'Project Payables', column 'Supplier Payables Due'.

**Formula or rule.** Supplier Payables Due = unpaid balance of supplier invoices whose due date is on or before the As At date. Due + upcoming = Supplier Invoiced Outstanding. An invoice without a due date uses its invoice date.

**Notes and assumptions.**

- An invoice due on the As At date itself counts as due.

### 13. Supplier Overdue Payables

**Status:** Delivered

**What you asked.** Overdue supplier invoices with balances and overdue days.

**What we delivered.** The overdue part of the supplier invoices with ageing, and a list of each overdue invoice with its days overdue.

**Where to find it.** Report 'Project Financial Control', column 'Supplier Overdue Payables'. Report 'Project Payables': the overdue columns and 'Max Days Overdue'; the view 'Detail' lists each invoice. Report 'Commitments and Unpaid POs' ages the unpaid invoices by supplier.

**Formula or rule.** Supplier Overdue Payables = unpaid balance of supplier invoices whose due date is before the As At date (it is part of the due amount). Days Overdue = As At date minus due date. Ageing bands: 1-30, 31-60, 61-90 and over 90 days overdue. Max Days Overdue = the oldest overdue invoice of the project.

**Notes and assumptions.**

- The bands are 30-day bands. Tell us if you use different ones.

### 14. Supplier Upcoming Payables

**Status:** Delivered, to be confirmed with client

**What you asked.** Unpaid supplier invoices with future due dates, and the expected payment dates.

**What we delivered.** The unpaid supplier invoices that are not yet due, with the date on which each is expected to be paid.

**Where to find it.** Report 'Project Financial Control', column 'Supplier Upcoming Payables'. Report 'Project Payables', view 'Detail', column 'Expected Payment Date'. By month in 'Project Cash Flow Forecast'.

**Formula or rule.** Supplier Upcoming Payables = unpaid balance of supplier invoices whose due date is after the As At date. Expected Payment Date = the due date. An overdue invoice is expected to be paid on the As At date.

**Notes and assumptions.**

- Assuming that overdue supplier invoices are paid on the As At date is a standard assumption. Please confirm.
- Payments made before an invoice exists are covered by item 16.

### 15. Open PO Commitments

**Status:** Delivered, to be confirmed with client

**What you asked.** Remaining purchase order commitments: ordered against invoiced quantities and amounts.

**What we delivered.** For each project and supplier, the value of purchase orders not yet invoiced, next to the order total, the amount invoiced so far and the value received but not yet invoiced.

**Where to find it.** Report 'Project Financial Control', column 'Open PO Commitments'. Report 'Commitments and Unpaid POs': 'PO Total', 'Invoiced', 'Open PO Commitments' and 'Received Not Invoiced'.

**Formula or rule.** Open PO Commitments = for each line of each submitted Purchase Order dated up to the As At date: the line amount less the amount already invoiced on that line (never below zero), converted at the order's exchange rate, added up per project (the line's project, else the order's project). Closed, cancelled and draft orders are left out. Amounts are before tax unless the settings say otherwise. Received Not Invoiced = quantity received x rate, less the amount invoiced.

**Notes and assumptions.**

- Commitments are worked out from amounts, not from quantities. The ordered and invoiced quantities can still be seen on the purchase orders themselves.
- Shown before tax as standard. Please confirm.

### 16. Expected Future Payments

**Status:** Delivered, to be confirmed with client

**What you asked.** Supplier payment schedules from terms, advances and milestones, including payments made before invoices.

**What we delivered.** Planned payments are listed in the same Cash Schedule as collections: advances, subcontractor and supplier payments, retention. 'Fetch from Orders' fills it from the payment schedules of Purchase Orders not yet fully invoiced. In the monthly forecast, supplier invoices and purchase orders are also timed from their payment terms.

**Where to find it.** On the Project form, section 'Cash Schedule'. Report 'Project Financial Control', column 'Expected Future Payments'. By month in 'Project Cash Flow Forecast', column 'Forecast Cash Out'.

**Formula or rule.** Expected Future Payments = sum of the amounts of the project's Cash Schedule lines that are Outflow and Planned. Lines marked Invoiced, Settled or Cancelled are not counted. 'Fetch from Orders' creates a line for each payment schedule row of a Purchase Order: schedule amount x the share of the order not yet invoiced, in company currency. In the monthly forecast, a planned payment that names a purchase order replaces that order's own amount, up to the amount of the line.

**Notes and assumptions.**

- Payments made before an invoice appear only if they are typed in or fetched as lines.
- A planned payment that does not name a purchase order is added on top of the order's commitment. Name the order to avoid counting the same money twice.

### 17. Cost to Complete

**Status:** Delivered, to be confirmed with client

**What you asked.** Authorised users enter estimates of the remaining costs not yet purchased, committed or recorded.

**What we delivered.** A 'Cost to Complete' table on each project: cost category, original budget, estimate to complete and the expected period of the spend, with who entered each line and when. Entry is limited to authorised roles and every change is recorded in the project history.

**Where to find it.** On the Project form, section 'Cost to Complete'. Report 'Project Financial Control', column 'Cost to Complete'; the view 'Cost Categories' shows it by category.

**Formula or rule.** Cost to Complete = sum of 'Estimate to Complete' on the project's lines. It is meant to be the cost still to come that is not yet in Actual Project Costs or Open PO Commitments. Each new or changed line needs a Cost Category. A project whose lines have not been updated for 35 days is marked 'Out of date'.

**Notes and assumptions.**

- Who may enter: Projects Manager, Accounts Manager, System Manager and the 'Project Cost Estimator' role. Your administrator has to give that role its permission on Projects. Please confirm who should enter estimates.

### 18. Estimated Final Cost

**Status:** Delivered

**What you asked.** Actual cost plus open commitments plus remaining estimates, without double counting.

**What we delivered.** The forecast total cost of each project.

**Where to find it.** Report 'Project Financial Control', column 'Estimated Final Cost'. Chart 'Contract vs Estimated Final Cost' on the dashboard.

**Formula or rule.** Estimated Final Cost = Actual Project Costs + Open PO Commitments + Cost to Complete.

**Notes and assumptions.**

- The three parts do not overlap by definition: actual costs are what is already booked, open commitments are orders not yet invoiced, and Cost to Complete is only what is neither booked nor ordered. Nothing is netted automatically, so an estimate must not repeat goods already ordered or booked.

### 19. Expected Final Profit

**Status:** Delivered, to be confirmed with client

**What you asked.** Contract value less estimated final cost.

**What we delivered.** The expected profit of each project when it is finished.

**Where to find it.** Report 'Project Financial Control', column 'Expected Final Profit'. Card 'Estimated Final Profit' on the dashboard.

**Formula or rule.** Expected Final Profit = Contract Value - Estimated Final Cost.

**Notes and assumptions.**

- Project costs are before tax, so the profit compares like with like only while Contract Value is shown before tax (the standard). If the settings are changed to including tax, the report shows a warning.

### 20. Expected Final Profit Margin

**Status:** Delivered

**What you asked.** Profit divided by contract value, safe when the contract value is zero.

**What we delivered.** The expected margin of each project. A project with no contract value shows no margin and the note 'No contract value' instead of an error.

**Where to find it.** Report 'Project Financial Control', columns 'Expected Final Profit Margin' and 'Margin Note'.

**Formula or rule.** Expected Final Profit Margin = Expected Final Profit / Contract Value x 100. When the Contract Value is zero the margin is left empty and the note 'No contract value' is shown. A margin below the minimum margin in the settings (10% as standard) is shown in red.

**Notes and assumptions.**

- The 10% minimum margin is a standard setting. Tell us your figure.

### 21. Project Cash Flow

**Status:** Delivered, to be confirmed with client

**What you asked.** Actual and forecast inflows and outflows, by month.

**What we delivered.** A month-by-month cash flow for one project or for all projects: actual cash in and out, forecast cash in and out, net and cumulative.

**Where to find it.** Report 'Project Cash Flow Forecast' (leave Project empty for all projects). Report 'Project Cash Flow' shows actual payments only.

**Formula or rule.** For each month: Net Cash Flow = Actual Cash In - Actual Cash Out + Forecast Cash In - Forecast Cash Out. Cumulative Cash Flow = running total of Net Cash Flow. Forecast Cash In = unpaid customer invoices at their due date (overdue ones: the As At date plus the collection delay) + planned collections from the Cash Schedule. Forecast Cash Out = unpaid supplier invoices at their due date (overdue ones: this month) + purchase orders not yet invoiced (by the order's payment schedule, otherwise by the required-by date plus 30 days; reduced by planned payments that name the order) + planned payments from the Cash Schedule + Cost to Complete estimates spread evenly over their expected dates (if no dates: the next 3 months), shifted by the 30 supplier payment days. The series starts at the project's first payment (or its expected start date) and runs 24 months ahead.

**Notes and assumptions.**

- Standard timing assumptions: 14 days for overdue collections, 30 days for supplier payments, a 3-month spread for estimates without dates, a 24-month horizon. Please confirm.
- Cash amounts include tax. Cost to Complete estimates are taken at the amount entered.

### 22. Funding Gap

**Status:** Delivered, to be confirmed with client

**What you asked.** Cash deficits by date and amount, and the peak funding need.

**What we delivered.** For each project: the first month with a cash deficit, its size, the largest shortfall (peak funding need) and the month it happens, and the position at the end.

**Where to find it.** Report 'Funding Gap and Cash Allocation': 'First Deficit Month', 'Deficit at That Point', 'Peak Funding Need', 'Month of Peak' and 'End Position'. Card 'Peak Funding Need' on the dashboard.

**Formula or rule.** Based on the Cumulative Cash Flow of item 21. First Deficit Month = the first month in which it is below zero. Deficit at That Point = how far below zero it is then. Peak Funding Need = the largest shortfall, that is, minus the lowest Cumulative Cash Flow (zero if it is never below zero), and Month of Peak = when it happens. End Position = Cumulative Cash Flow in the last month (+ surplus / - need).

**Notes and assumptions.**

- Timing is by month, not by day.
- Cumulative Cash Flow starts at the project's first payment; it does not include opening cash.
- It inherits the timing assumptions of item 21.

### 23. Company Cash Position

**Status:** Delivered

**What you asked.** Bank and cash balances.

**What we delivered.** The company's bank and cash balance, and the liquidity available once the credit facility is added.

**Where to find it.** Card 'Company Cash' on the dashboard. Report 'Funding Gap and Cash Allocation', summary tiles at the top: 'Company Cash Position', 'Credit Facility' and 'Available Liquidity'. Report 'Project Financial Control' shows the tile 'Company Cash Position' when one project is selected (its column 'Cash Position' is the project's own cash collected less payments made, not the company balance).

**Formula or rule.** Company Cash Position = balance (debits less credits) of all accounts of type Bank or Cash up to the report date (today on the card and in the Funding Gap report). Available Liquidity = Company Cash Position + Credit Facility Limit, which is entered in the settings.

**Notes and assumptions.**

- The credit facility limit is zero until it is entered in the settings.
- Cash is held by the company, not by project.

### 24. Cash Allocation Across Projects

**Status:** Delivered, to be confirmed with client

**What you asked.** Project funding needs and surpluses compared with the company's liquidity.

**What we delivered.** The projects ranked by funding need, with the running total of needs compared with the available liquidity, and the headroom or shortfall for the company as a whole.

**Where to find it.** Report 'Funding Gap and Cash Allocation': 'Rank', '% of Available Liquidity', 'Cumulative Funding Need', 'Exceeds Available Liquidity' and the tiles 'Total Peak Funding Need', 'Headroom' or 'Shortfall' and 'Project Surpluses'.

**Formula or rule.** Projects are ranked by Peak Funding Need, largest first. % of Available Liquidity = the project's Peak Funding Need / Available Liquidity. Cumulative Funding Need = running total of the needs down the ranking; Exceeds Available Liquidity = Yes once that total is above Available Liquidity. Total Peak Funding Need = sum of all projects' needs; Headroom or Shortfall = Available Liquidity - Total Peak Funding Need. Project Surpluses = sum of the projects whose End Position is positive.

**Notes and assumptions.**

- The peaks of different projects may fall in different months, so the total is cautious: it may overstate the cash needed at any one time.
- Cash that cannot be tied to a project is included as 'Unassigned' (or 'Mixed').
- This is information for decisions; it does not move money or stop any payment.

## Rules and assumptions that apply to every item

**Before tax or including tax.** Contract Value, Invoiced Revenue and Open PO Commitments are shown before tax. This is the standard setting because project costs in your accounts are also before tax, so profit compares like with like. The setting can be changed to 'including tax'. Cash collected, payments, unpaid invoice balances (receivables and payables) and the cash forecast always include tax, because that is the money that actually moves.

**Which project a figure belongs to.** A line on an order or invoice belongs to the project named on that line; if the line has no project, to the project named at the top of the document. A payment belongs to the project of the invoice or order it settles. Anything that cannot be tied to a project is shown as 'Unassigned'.

**Valid Sales Orders.** A Sales Order counts when it is submitted and not cancelled. When an order is amended, the original is cancelled and only the new version counts, so nothing is counted twice. A replacement order that was not cancelled can be ticked 'Exclude from Project Contract Value' and is then left out. Closed orders count as standard; this can be switched off.

**The As At date.** Reports have an 'As At' date, today by default. Contract Value, Invoiced Revenue, Actual Project Costs, payments and commitments are counted up to that date. Unpaid invoice balances are always today's balance; the As At date only decides which part is due, overdue or upcoming.

**Due, overdue and upcoming.** Due = due date on or before the As At date. Overdue = due date before the As At date (it is part of the due amount), aged 1-30, 31-60, 61-90 and over 90 days. Upcoming = due date after the As At date. Unpaid balance = Due + Upcoming. An invoice without a due date uses its invoice date.

**No double counting.** Three rules keep the same money from being counted twice. (1) Estimated Final Cost adds three separate things: costs already booked, orders not yet invoiced, and Cost to Complete, which by definition is only what is neither booked nor ordered. (2) A purchase order is counted as a commitment only for the part not yet invoiced; once invoiced, only the unpaid part of the invoice counts. (3) In the Cash Schedule, a line marked Invoiced gives way to the invoice, and a planned payment that names a purchase order replaces that order's own amount.

**Monthly cash flow.** Past months show actual payments only. The current month shows actual payments to date plus the forecast from today. Future months show the forecast only. A forecast is never placed in a past month.

**Currency.** All amounts are shown in the company currency.

## Points we would like you to confirm

1. Basis: should Contract Value, Invoiced Revenue and Open PO Commitments be before tax (standard) or including tax?
2. Approved variations: today they are entered as additional Sales Orders (or through the Contract Value Override on the project). Is that how you want them handled?
3. Retention and advances: how are they booked today? This decides how some receipts and payments are attributed to projects and which Cash Schedule lines are needed.
4. Timing assumptions: overdue customer invoices are expected 14 days from today, an order without a payment schedule is expected to be paid 30 days after its required-by date (its order date if it has none), and a Cost to Complete estimate without dates is spread over the next 3 months. Please give us the figures that fit your business.
5. Cost to Complete: who should be allowed to enter estimates? Today: Projects Manager, Accounts Manager, System Manager and the 'Project Cost Estimator' role.
6. Cost Categories: we need the list of accounts that belong to each category (Materials, Subcontractors, Installation and so on) to split Actual Project Costs by category.
7. Milestones that are not on a Sales Order payment schedule have to be typed into the project's Cash Schedule. Who will keep it up to date?
8. Percentage-of-completion revenue is not part of this delivery. Do you want it added later?
