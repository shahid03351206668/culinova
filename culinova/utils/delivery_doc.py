"""Client delivery document for Project Financial Control: what was asked, what was delivered, and the formula.

ONE data structure (ITEMS, plus the intro, rules and points to confirm below) feeds two outputs:
  * the PDF: culinova.utils.delivery_doc.download (whitelisted; Accounts Manager, Projects Manager, System Manager),
    linked from the Culinova Finance workspace as "Requirements vs Delivery (PDF)";
  * docs/PROJECT_FINANCIAL_CONTROL_DELIVERY.md: build_markdown() / write_markdown() produce the same content.
    If ITEMS is edited, regenerate the file with
        bench --site <site> execute culinova.utils.delivery_doc.write_markdown

Language is plain business English on purpose: no field names, no code. Every formula below was written from the
code in utils/project_financials.py, utils/project_receivables.py, utils/project_cashflow.py, utils/project_schedule.py,
utils/ar_ap_report.py and the Project Financial Control and Funding Gap reports. If a rule changes in the code,
change it here too.

Status wording is deliberate. DELIVERED = built and available as described. CONFIRM = built, but it follows a standard
setting or assumption the client has not confirmed (the item's notes say which). Nothing here says a figure has been
verified: no number has been checked against the client's data yet.
"""

import os

import frappe
from frappe import _
from frappe.utils import escape_html, formatdate, today

ALLOWED_ROLES = ("Accounts Manager", "Projects Manager", "System Manager")

DELIVERED = "Delivered"
CONFIRM = "Delivered, to be confirmed with client"

TITLE = "Project Financial Control: Requirements and Delivery"
SUBTITLE = "What you asked for, what has been delivered, and how each figure is calculated"
FILENAME = "Project_Financial_Control_Requirements_vs_Delivery.pdf"
MARKDOWN_PATH = ("docs", "PROJECT_FINANCIAL_CONTROL_DELIVERY.md")

INTRO = [
	"This document covers the 24 items of the Project Financial Control requirement. For each item it shows what you "
	"asked for, what has been delivered, where to find it in the system, and the rule or formula behind the figure.",
	"All figures are calculated from your accounting records each time a report is opened. Nothing is copied into a "
	"separate store, so the figures follow your records as soon as they change.",
]

STATUS_KEY = [
	(DELIVERED, "Built and available in the system as described."),
	(
		CONFIRM,
		"Built and available, but it follows a standard setting or assumption that we would like you to confirm. "
		"The notes of the item say which.",
	),
]

# Rules that apply to every item (printed at the end of the document).
RULES = [
	(
		"Before tax or including tax",
		"Contract Value, Invoiced Revenue and Open PO Commitments are shown before tax. This is the standard setting "
		"because project costs in your accounts are also before tax, so profit compares like with like. The setting "
		"can be changed to 'including tax'. Cash collected, payments, unpaid invoice balances (receivables and "
		"payables) and the cash forecast always include tax, because that is the money that actually moves.",
	),
	(
		"Which project a figure belongs to",
		"A line on an order or invoice belongs to the project named on that line; if the line has no project, to the "
		"project named at the top of the document. A payment belongs to the project of the invoice or order it "
		"settles. Anything that cannot be tied to a project is shown as 'Unassigned'.",
	),
	(
		"Valid Sales Orders",
		"A Sales Order counts when it is submitted and not cancelled. When an order is amended, the original is "
		"cancelled and only the new version counts, so nothing is counted twice. A replacement order that was not "
		"cancelled can be ticked 'Exclude from Project Contract Value' and is then left out. Closed orders count as "
		"standard; this can be switched off.",
	),
	(
		"The As At date",
		"Reports have an 'As At' date, today by default. Contract Value, Invoiced Revenue, Actual Project Costs, "
		"payments and commitments are counted up to that date. Unpaid invoice balances are always today's balance; "
		"the As At date only decides which part is due, overdue or upcoming.",
	),
	(
		"Due, overdue and upcoming",
		"Due = due date on or before the As At date. Overdue = due date before the As At date (it is part of the due "
		"amount), aged 1-30, 31-60, 61-90 and over 90 days. Upcoming = due date after the As At date. Unpaid "
		"balance = Due + Upcoming. An invoice without a due date uses its invoice date.",
	),
	(
		"No double counting",
		"Three rules keep the same money from being counted twice. (1) Estimated Final Cost adds three separate "
		"things: costs already booked, orders not yet invoiced, and Cost to Complete, which by definition is only "
		"what is neither booked nor ordered. (2) A purchase order is counted as a commitment only for the part not "
		"yet invoiced; once invoiced, only the unpaid part of the invoice counts. (3) In the Cash Schedule, a line "
		"marked Invoiced gives way to the invoice, and a planned payment that names a purchase order replaces that "
		"order's own amount.",
	),
	(
		"Monthly cash flow",
		"Past months show actual payments only. The current month shows actual payments to date plus the forecast "
		"from today. Future months show the forecast only. A forecast is never placed in a past month.",
	),
	(
		"Currency",
		"All amounts are shown in the company currency.",
	),
]

# What we would like the client to confirm.
CONFIRM_POINTS = [
	"Basis: should Contract Value, Invoiced Revenue and Open PO Commitments be before tax (standard) or including tax?",
	"Approved variations: today they are entered as additional Sales Orders (or through the Contract Value Override on "
	"the project). Is that how you want them handled?",
	"Retention and advances: how are they booked today? This decides how some receipts and payments are attributed "
	"to projects and which Cash Schedule lines are needed.",
	"Timing assumptions: overdue customer invoices are expected 14 days from today, an order without a payment "
	"schedule is expected to be paid 30 days after its required-by date (its order date if it has none), and a Cost "
	"to Complete estimate without dates is spread over the next 3 months. Please give us the figures that fit your "
	"business.",
	"Cost to Complete: who should be allowed to enter estimates? Today: Projects Manager, Accounts Manager, System "
	"Manager and the 'Project Cost Estimator' role.",
	"Cost Categories: we need the list of accounts that belong to each category (Materials, Subcontractors, "
	"Installation and so on) to split Actual Project Costs by category.",
	"Milestones that are not on a Sales Order payment schedule have to be typed into the project's Cash Schedule. "
	"Who will keep it up to date?",
	"Percentage-of-completion revenue is not part of this delivery. Do you want it added later?",
]

# The 24 items. Keys: number, name, report (main report, for the summary), asked, delivered, where, formula,
# notes (list), status.
ITEMS = [
	{
		"number": 1,
		"name": "Contract Value",
		"report": "Project Financial Control",
		"asked": "Total of the valid Sales Orders for the project, leaving out cancelled orders, without counting "
		"amended or replacement orders twice.",
		"delivered": "The total value of the project's valid Sales Orders. An amended order is replaced by its new "
		"version, so it is counted once. A replacement order that was not cancelled can be ticked 'Exclude from "
		"Project Contract Value' and is then left out. If the contract value has to be set by hand, a 'Contract "
		"Value Override' can be typed on the project.",
		"where": "Report 'Project Financial Control', column 'Contract Value'. The view 'Contract and Invoice Detail' "
		"lists every order that is counted or excluded, with the reason.",
		"formula": "Contract Value = sum of the lines of all valid Sales Orders of the project. Valid = submitted and "
		"not cancelled; draft and cancelled orders are never counted. Each line belongs to the project named on the "
		"line or, if the line has none, the project named at the top of the order. Closed orders count (this can be "
		"switched off). Amounts are before tax unless the settings say otherwise. If a Contract Value Override is "
		"entered on the project, it is used instead.",
		"notes": [
			"Approved variations are not a separate source: enter them as additional Sales Orders, or use the "
			"override. Please confirm this approach.",
			"Percentage-of-completion revenue is not part of this item.",
		],
		"status": CONFIRM,
	},
	{
		"number": 2,
		"name": "Invoiced Revenue",
		"report": "Project Financial Control",
		"asked": "Submitted Sales Invoices, leaving out cancelled invoices.",
		"delivered": "The total invoiced to customers for the project up to the As At date. Credit notes reduce the "
		"total.",
		"where": "Report 'Project Financial Control', column 'Invoiced Revenue'. The invoices are listed in the view "
		"'Contract and Invoice Detail'.",
		"formula": "Invoiced Revenue = sum of the lines of submitted Sales Invoices dated on or before the As At date, "
		"allocated to projects in the same way as Contract Value. Draft and cancelled invoices are not counted. "
		"Credit notes are negative. Amounts are before tax unless the settings say otherwise.",
		"notes": [
			"Shown before tax as standard, so it compares with project costs, which are also before tax. Please "
			"confirm.",
		],
		"status": CONFIRM,
	},
	{
		"number": 3,
		"name": "Cash Collected",
		"report": "Project Financial Control",
		"asked": "Actual customer payments.",
		"delivered": "The money actually received from customers for each project, up to the As At date.",
		"where": "Report 'Project Financial Control', column 'Cash Collected'. By month in the report 'Project Cash "
		"Flow', column 'Cash Collected'.",
		"formula": "Cash Collected = sum of the submitted receipts (Payment Entries of type Receive) up to the As At "
		"date. The amount applied to an invoice or order goes to that document's project; a receipt that settles "
		"several invoices is split between their projects. Any part not applied to an invoice (an advance) goes to "
		"the receipt's own project, or to 'Unassigned'. Transfers between your own accounts are left out. Amounts "
		"include tax.",
		"notes": [
			"If one invoice has lines for several projects and no project at the top, its receipts are shown under "
			"'Mixed' and are not split.",
			"Money received from a supplier, for example a refund, is also counted as cash in.",
			"How retention and advances are booked today may change how some receipts should be attributed. Please "
			"confirm.",
		],
		"status": CONFIRM,
	},
	{
		"number": 4,
		"name": "Customer Invoiced Outstanding",
		"report": "Project Receivables",
		"asked": "Unpaid balances of customer invoices.",
		"delivered": "The unpaid balance of customer invoices for each project, as it stands today.",
		"where": "Report 'Project Financial Control', column 'Customer Invoiced Outstanding'. Report 'Project "
		"Receivables', column 'Customer Invoiced Outstanding'.",
		"formula": "Customer Invoiced Outstanding = unpaid balance of submitted Sales Invoices, including tax "
		"= Customer Due Receivables + Customer Upcoming Receivables. An invoice with lines for several projects is "
		"split in proportion to each line's share of the invoice net amount. Credit notes are negative.",
		"notes": [
			"The balance is today's balance, whatever As At date is chosen.",
			"An invoice whose net amount is zero cannot be split between projects and is not included.",
			"The standard Accounts Receivable report also shows unallocated payments and journal entries, so its "
			"total can differ from this one by those amounts. We will compare the two with you.",
		],
		"status": DELIVERED,
	},
	{
		"number": 5,
		"name": "Customer Due Receivables",
		"report": "Project Receivables",
		"asked": "Outstanding amounts whose due date has arrived, compared with those not yet due.",
		"delivered": "The part of the unpaid customer invoices whose due date has arrived, shown next to the part "
		"that is not yet due.",
		"where": "Report 'Project Financial Control', column 'Customer Due Receivables'. Report 'Project "
		"Receivables', columns 'Customer Due Receivables' and 'Customer Upcoming Receivables'.",
		"formula": "Customer Due Receivables = unpaid balance of invoices whose due date is on or before the As At "
		"date. Not yet due = due date after the As At date (shown as Customer Upcoming Receivables). Due + not yet "
		"due = Customer Invoiced Outstanding. An invoice without a due date uses its invoice date.",
		"notes": [
			"An invoice due on the As At date itself counts as due.",
		],
		"status": DELIVERED,
	},
	{
		"number": 6,
		"name": "Customer Overdue Receivables",
		"report": "Project Receivables",
		"asked": "Overdue invoices with the amount and the days overdue.",
		"delivered": "The overdue part of the customer invoices with ageing, and a list of each overdue invoice with "
		"its days overdue.",
		"where": "Report 'Project Financial Control', column 'Customer Overdue Receivables'. Report 'Project "
		"Receivables': the overdue columns and 'Max Days Overdue'; the view 'Detail' lists each invoice with 'Days "
		"Overdue'.",
		"formula": "Customer Overdue Receivables = unpaid balance of invoices whose due date is before the As At date "
		"(it is part of the due amount). Days Overdue = As At date minus due date. Ageing bands: 1-30, 31-60, 61-90 "
		"and over 90 days overdue. Max Days Overdue = the oldest overdue invoice of the project.",
		"notes": [
			"The bands are 30-day bands. Tell us if you use different ones.",
		],
		"status": DELIVERED,
	},
	{
		"number": 7,
		"name": "Customer Upcoming Receivables",
		"report": "Project Receivables",
		"asked": "Outstanding amounts with future due dates, and the expected collection dates.",
		"delivered": "The unpaid invoices that are not yet due, with the date on which each is expected to be "
		"collected.",
		"where": "Report 'Project Financial Control', column 'Customer Upcoming Receivables'. Report 'Project "
		"Receivables', view 'Detail', column 'Expected Collection Date'. By month in 'Project Cash Flow Forecast'.",
		"formula": "Customer Upcoming Receivables = unpaid balance of invoices whose due date is after the As At "
		"date. Expected Collection Date = the due date. For an overdue invoice the expected date is the As At date "
		"plus the overdue collection delay (14 days as standard).",
		"notes": [
			"The 14-day delay for overdue invoices is a standard assumption. Please confirm it or give us the number "
			"that fits your collections.",
		],
		"status": CONFIRM,
	},
	{
		"number": 8,
		"name": "Expected Future Collections",
		"report": "Project Financial Control",
		"asked": "The project payment schedule for milestones, including milestones not yet invoiced.",
		"delivered": "Each project has a Cash Schedule where expected collections (milestones, advances, retention) "
		"are listed with date and amount. A button 'Fetch from Orders' fills it from the payment schedules of Sales "
		"Orders that are not yet fully invoiced.",
		"where": "On the Project form, section 'Cash Schedule'. Report 'Project Financial Control', column 'Expected "
		"Future Collections'. By month in 'Project Cash Flow Forecast'.",
		"formula": "Expected Future Collections = sum of the amounts of the project's Cash Schedule lines that are "
		"Inflow and Planned. Lines marked Invoiced (the invoice takes over), Settled or Cancelled are not counted. "
		"'Fetch from Orders' creates a line for each payment schedule row of a Sales Order: schedule amount x the "
		"share of the order not yet invoiced, in company currency. Running it again does not create duplicates.",
		"notes": [
			"Milestones that are not on a Sales Order payment schedule have to be typed in by hand.",
			"When a milestone is invoiced, set its line to Invoiced and link the invoice, so that it is not counted "
			"twice.",
			"The column adds up all planned lines whatever their date; the monthly forecast places each by its date.",
			"Only Projects Manager, Accounts Manager and System Manager can change the Cash Schedule.",
		],
		"status": CONFIRM,
	},
	{
		"number": 9,
		"name": "Actual Project Costs",
		"report": "Project Financial Control",
		"asked": "Actual cost to date from purchase invoices and the ledger, by category.",
		"delivered": "The costs booked to each project in your accounts up to the As At date, with a breakdown by "
		"cost category.",
		"where": "Report 'Project Financial Control', column 'Actual Project Costs'. The view 'Cost Categories' gives "
		"the breakdown.",
		"formula": "Actual Project Costs = all postings to expense accounts that carry the project, debits minus "
		"credits, up to the As At date. Purchase invoices, expense journals and any other expense posting arrive "
		"this way. Amounts are before tax. In the view 'Cost Categories' each posting goes to the Cost Category "
		"whose list of accounts contains its account; accounts that are in no category are shown as "
		"'Uncategorised'.",
		"notes": [
			"We need from you the list of accounts that belong to each Cost Category. The categories themselves are "
			"set up.",
			"Purchases booked to stock or asset accounts appear here only when they are charged to an expense "
			"account for the project.",
			"Postings that carry no project are not included in any project.",
		],
		"status": CONFIRM,
	},
	{
		"number": 10,
		"name": "Supplier Payments",
		"report": "Project Financial Control",
		"asked": "Actual supplier payments.",
		"delivered": "The money actually paid to suppliers, including subcontractors, for each project.",
		"where": "Report 'Project Financial Control', column 'Supplier Payments'. By month in 'Project Cash Flow', "
		"columns 'Supplier Payments' and 'of which Subcontractors'.",
		"formula": "Supplier Payments = sum of the submitted payments to suppliers (Payment Entries of type Pay, to "
		"a supplier) up to the As At date, allocated to projects in the same way as Cash Collected. Subcontractors "
		"are the suppliers of the group chosen in the settings and are included. Amounts include tax. Payments to "
		"others, for example employees, are not part of this figure.",
		"notes": [
			"A payment that settles several invoices is split between their projects. If one invoice has lines for "
			"several projects and no project at the top, its payments are shown under 'Mixed'.",
			"How retention and advances are booked today may change how some payments should be attributed. Please "
			"confirm.",
		],
		"status": CONFIRM,
	},
	{
		"number": 11,
		"name": "Supplier Invoiced Outstanding",
		"report": "Project Payables",
		"asked": "Unpaid balances of supplier invoices.",
		"delivered": "The unpaid balance of supplier invoices for each project, as it stands today.",
		"where": "Report 'Project Financial Control', column 'Supplier Invoiced Outstanding'. Report 'Project "
		"Payables'. Report 'Commitments and Unpaid POs' shows it by supplier.",
		"formula": "Supplier Invoiced Outstanding = unpaid balance of submitted Purchase Invoices, including tax = "
		"Supplier Payables Due + Supplier Upcoming Payables. An invoice with lines for several projects is split in "
		"proportion to each line's share of the invoice net amount. Debit notes are negative.",
		"notes": [
			"The balance is today's balance, whatever As At date is chosen.",
			"An invoice whose net amount is zero cannot be split between projects and is not included.",
			"The standard Accounts Payable report also shows unallocated payments and journal entries, so its total "
			"can differ from this one by those amounts.",
			"'Commitments and Unpaid POs' shows an invoice that covers several projects under 'Mixed'; 'Project "
			"Payables' splits it by project.",
		],
		"status": DELIVERED,
	},
	{
		"number": 12,
		"name": "Supplier Payables Due",
		"report": "Project Payables",
		"asked": "Supplier invoices whose due date has arrived.",
		"delivered": "The part of the unpaid supplier invoices whose due date has arrived.",
		"where": "Report 'Project Financial Control', column 'Supplier Payables Due'. Report 'Project Payables', "
		"column 'Supplier Payables Due'.",
		"formula": "Supplier Payables Due = unpaid balance of supplier invoices whose due date is on or before the As "
		"At date. Due + upcoming = Supplier Invoiced Outstanding. An invoice without a due date uses its invoice "
		"date.",
		"notes": [
			"An invoice due on the As At date itself counts as due.",
		],
		"status": DELIVERED,
	},
	{
		"number": 13,
		"name": "Supplier Overdue Payables",
		"report": "Project Payables",
		"asked": "Overdue supplier invoices with balances and overdue days.",
		"delivered": "The overdue part of the supplier invoices with ageing, and a list of each overdue invoice with "
		"its days overdue.",
		"where": "Report 'Project Financial Control', column 'Supplier Overdue Payables'. Report 'Project "
		"Payables': the overdue columns and 'Max Days Overdue'; the view 'Detail' lists each invoice. Report "
		"'Commitments and Unpaid POs' ages the unpaid invoices by supplier.",
		"formula": "Supplier Overdue Payables = unpaid balance of supplier invoices whose due date is before the As "
		"At date (it is part of the due amount). Days Overdue = As At date minus due date. Ageing bands: 1-30, "
		"31-60, 61-90 and over 90 days overdue. Max Days Overdue = the oldest overdue invoice of the project.",
		"notes": [
			"The bands are 30-day bands. Tell us if you use different ones.",
		],
		"status": DELIVERED,
	},
	{
		"number": 14,
		"name": "Supplier Upcoming Payables",
		"report": "Project Payables",
		"asked": "Unpaid supplier invoices with future due dates, and the expected payment dates.",
		"delivered": "The unpaid supplier invoices that are not yet due, with the date on which each is expected to "
		"be paid.",
		"where": "Report 'Project Financial Control', column 'Supplier Upcoming Payables'. Report 'Project "
		"Payables', view 'Detail', column 'Expected Payment Date'. By month in 'Project Cash Flow Forecast'.",
		"formula": "Supplier Upcoming Payables = unpaid balance of supplier invoices whose due date is after the As "
		"At date. Expected Payment Date = the due date. An overdue invoice is expected to be paid on the As At "
		"date.",
		"notes": [
			"Assuming that overdue supplier invoices are paid on the As At date is a standard assumption. Please "
			"confirm.",
			"Payments made before an invoice exists are covered by item 16.",
		],
		"status": CONFIRM,
	},
	{
		"number": 15,
		"name": "Open PO Commitments",
		"report": "Commitments and Unpaid POs",
		"asked": "Remaining purchase order commitments: ordered against invoiced quantities and amounts.",
		"delivered": "For each project and supplier, the value of purchase orders not yet invoiced, next to the order "
		"total, the amount invoiced so far and the value received but not yet invoiced.",
		"where": "Report 'Project Financial Control', column 'Open PO Commitments'. Report 'Commitments and Unpaid "
		"POs': 'PO Total', 'Invoiced', 'Open PO Commitments' and 'Received Not Invoiced'.",
		"formula": "Open PO Commitments = for each line of each submitted Purchase Order dated up to the As At date: "
		"the line amount less the amount already invoiced on that line (never below zero), converted at the order's "
		"exchange rate, added up per project (the line's project, else the order's project). Closed, cancelled and "
		"draft orders are left out. Amounts are before tax unless the settings say otherwise. Received Not Invoiced "
		"= quantity received x rate, less the amount invoiced.",
		"notes": [
			"Commitments are worked out from amounts, not from quantities. The ordered and invoiced quantities can "
			"still be seen on the purchase orders themselves.",
			"Shown before tax as standard. Please confirm.",
		],
		"status": CONFIRM,
	},
	{
		"number": 16,
		"name": "Expected Future Payments",
		"report": "Project Financial Control",
		"asked": "Supplier payment schedules from terms, advances and milestones, including payments made before "
		"invoices.",
		"delivered": "Planned payments are listed in the same Cash Schedule as collections: advances, subcontractor "
		"and supplier payments, retention. 'Fetch from Orders' fills it from the payment schedules of Purchase "
		"Orders not yet fully invoiced. In the monthly forecast, supplier invoices and purchase orders are also "
		"timed from their payment terms.",
		"where": "On the Project form, section 'Cash Schedule'. Report 'Project Financial Control', column "
		"'Expected Future Payments'. By month in 'Project Cash Flow Forecast', column 'Forecast Cash Out'.",
		"formula": "Expected Future Payments = sum of the amounts of the project's Cash Schedule lines that are "
		"Outflow and Planned. Lines marked Invoiced, Settled or Cancelled are not counted. 'Fetch from Orders' "
		"creates a line for each payment schedule row of a Purchase Order: schedule amount x the share of the order "
		"not yet invoiced, in company currency. In the monthly forecast, a planned payment that names a purchase "
		"order replaces that order's own amount, up to the amount of the line.",
		"notes": [
			"Payments made before an invoice appear only if they are typed in or fetched as lines.",
			"A planned payment that does not name a purchase order is added on top of the order's commitment. Name "
			"the order to avoid counting the same money twice.",
		],
		"status": CONFIRM,
	},
	{
		"number": 17,
		"name": "Cost to Complete",
		"report": "Project Financial Control",
		"asked": "Authorised users enter estimates of the remaining costs not yet purchased, committed or recorded.",
		"delivered": "A 'Cost to Complete' table on each project: cost category, original budget, estimate to "
		"complete and the expected period of the spend, with who entered each line and when. Entry is limited to "
		"authorised roles and every change is recorded in the project history.",
		"where": "On the Project form, section 'Cost to Complete'. Report 'Project Financial Control', column 'Cost "
		"to Complete'; the view 'Cost Categories' shows it by category.",
		"formula": "Cost to Complete = sum of 'Estimate to Complete' on the project's lines. It is meant to be the "
		"cost still to come that is not yet in Actual Project Costs or Open PO Commitments. Each new or changed line "
		"needs a Cost Category. A project whose lines have not been updated for 35 days is marked 'Out of date'.",
		"notes": [
			"Who may enter: Projects Manager, Accounts Manager, System Manager and the 'Project Cost Estimator' "
			"role. Your administrator has to give that role its permission on Projects. Please confirm who should "
			"enter estimates.",
		],
		"status": CONFIRM,
	},
	{
		"number": 18,
		"name": "Estimated Final Cost",
		"report": "Project Financial Control",
		"asked": "Actual cost plus open commitments plus remaining estimates, without double counting.",
		"delivered": "The forecast total cost of each project.",
		"where": "Report 'Project Financial Control', column 'Estimated Final Cost'. Chart 'Contract vs Estimated "
		"Final Cost' on the dashboard.",
		"formula": "Estimated Final Cost = Actual Project Costs + Open PO Commitments + Cost to Complete.",
		"notes": [
			"The three parts do not overlap by definition: actual costs are what is already booked, open "
			"commitments are orders not yet invoiced, and Cost to Complete is only what is neither booked nor "
			"ordered. Nothing is netted automatically, so an estimate must not repeat goods already ordered or "
			"booked.",
		],
		"status": DELIVERED,
	},
	{
		"number": 19,
		"name": "Expected Final Profit",
		"report": "Project Financial Control",
		"asked": "Contract value less estimated final cost.",
		"delivered": "The expected profit of each project when it is finished.",
		"where": "Report 'Project Financial Control', column 'Expected Final Profit'. Card 'Estimated Final Profit' "
		"on the dashboard.",
		"formula": "Expected Final Profit = Contract Value - Estimated Final Cost.",
		"notes": [
			"Project costs are before tax, so the profit compares like with like only while Contract Value is shown "
			"before tax (the standard). If the settings are changed to including tax, the report shows a warning.",
		],
		"status": CONFIRM,
	},
	{
		"number": 20,
		"name": "Expected Final Profit Margin",
		"report": "Project Financial Control",
		"asked": "Profit divided by contract value, safe when the contract value is zero.",
		"delivered": "The expected margin of each project. A project with no contract value shows no margin and the "
		"note 'No contract value' instead of an error.",
		"where": "Report 'Project Financial Control', columns 'Expected Final Profit Margin' and 'Margin Note'.",
		"formula": "Expected Final Profit Margin = Expected Final Profit / Contract Value x 100. When the Contract "
		"Value is zero the margin is left empty and the note 'No contract value' is shown. A margin below the "
		"minimum margin in the settings (10% as standard) is shown in red.",
		"notes": [
			"The 10% minimum margin is a standard setting. Tell us your figure.",
		],
		"status": DELIVERED,
	},
	{
		"number": 21,
		"name": "Project Cash Flow",
		"report": "Project Cash Flow Forecast",
		"asked": "Actual and forecast inflows and outflows, by month.",
		"delivered": "A month-by-month cash flow for one project or for all projects: actual cash in and out, "
		"forecast cash in and out, net and cumulative.",
		"where": "Report 'Project Cash Flow Forecast' (leave Project empty for all projects). Report 'Project Cash "
		"Flow' shows actual payments only.",
		"formula": "For each month: Net Cash Flow = Actual Cash In - Actual Cash Out + Forecast Cash In - Forecast "
		"Cash Out. Cumulative Cash Flow = running total of Net Cash Flow. Forecast Cash In = unpaid customer "
		"invoices at their due date (overdue ones: the As At date plus the collection delay) + planned collections "
		"from the Cash Schedule. Forecast Cash Out = unpaid supplier invoices at their due date (overdue ones: this "
		"month) + purchase orders not yet invoiced (by the order's payment schedule, otherwise by the required-by "
		"date plus 30 days; reduced by planned payments that name the order) + planned payments from the Cash "
		"Schedule + Cost to Complete estimates spread evenly over their expected dates (if no dates: the next 3 "
		"months), shifted by the 30 supplier payment days. The series starts at the project's first payment (or its "
		"expected start date) and runs 24 months ahead.",
		"notes": [
			"Standard timing assumptions: 14 days for overdue collections, 30 days for supplier payments, a 3-month "
			"spread for estimates without dates, a 24-month horizon. Please confirm.",
			"Cash amounts include tax. Cost to Complete estimates are taken at the amount entered.",
		],
		"status": CONFIRM,
	},
	{
		"number": 22,
		"name": "Funding Gap",
		"report": "Funding Gap and Cash Allocation",
		"asked": "Cash deficits by date and amount, and the peak funding need.",
		"delivered": "For each project: the first month with a cash deficit, its size, the largest shortfall (peak "
		"funding need) and the month it happens, and the position at the end.",
		"where": "Report 'Funding Gap and Cash Allocation': 'First Deficit Month', 'Deficit at That Point', 'Peak "
		"Funding Need', 'Month of Peak' and 'End Position'. Card 'Peak Funding Need' on the dashboard.",
		"formula": "Based on the Cumulative Cash Flow of item 21. First Deficit Month = the first month in which it "
		"is below zero. Deficit at That Point = how far below zero it is then. Peak Funding Need = the largest "
		"shortfall, that is, minus the lowest Cumulative Cash Flow (zero if it is never below zero), and Month of "
		"Peak = when it happens. End Position = Cumulative Cash Flow in the last month (+ surplus / - need).",
		"notes": [
			"Timing is by month, not by day.",
			"Cumulative Cash Flow starts at the project's first payment; it does not include opening cash.",
			"It inherits the timing assumptions of item 21.",
		],
		"status": CONFIRM,
	},
	{
		"number": 23,
		"name": "Company Cash Position",
		"report": "Funding Gap and Cash Allocation",
		"asked": "Bank and cash balances.",
		"delivered": "The company's bank and cash balance, and the liquidity available once the credit facility is "
		"added.",
		"where": "Card 'Company Cash' on the dashboard. Report 'Funding Gap and Cash Allocation', summary tiles at the "
		"top: 'Company Cash Position', 'Credit Facility' and 'Available Liquidity'. Report 'Project Financial "
		"Control' shows the tile 'Company Cash Position' when one project is selected (its column 'Cash Position' is "
		"the project's own cash collected less payments made, not the company balance).",
		"formula": "Company Cash Position = balance (debits less credits) of all accounts of type Bank or Cash up to "
		"the report date (today on the card and in the Funding Gap report). Available Liquidity = Company Cash "
		"Position + Credit Facility Limit, which is entered in the settings.",
		"notes": [
			"The credit facility limit is zero until it is entered in the settings.",
			"Cash is held by the company, not by project.",
		],
		"status": DELIVERED,
	},
	{
		"number": 24,
		"name": "Cash Allocation Across Projects",
		"report": "Funding Gap and Cash Allocation",
		"asked": "Project funding needs and surpluses compared with the company's liquidity.",
		"delivered": "The projects ranked by funding need, with the running total of needs compared with the "
		"available liquidity, and the headroom or shortfall for the company as a whole.",
		"where": "Report 'Funding Gap and Cash Allocation': 'Rank', '% of Available Liquidity', 'Cumulative Funding "
		"Need', 'Exceeds Available Liquidity' and the tiles 'Total Peak Funding Need', 'Headroom' or 'Shortfall' and "
		"'Project Surpluses'.",
		"formula": "Projects are ranked by Peak Funding Need, largest first. % of Available Liquidity = the project's "
		"Peak Funding Need / Available Liquidity. Cumulative Funding Need = running total of the needs down the "
		"ranking; Exceeds Available Liquidity = Yes once that total is above Available Liquidity. Total Peak Funding "
		"Need = sum of all projects' needs; Headroom or Shortfall = Available Liquidity - Total Peak Funding Need. "
		"Project Surpluses = sum of the projects whose End Position is positive.",
		"notes": [
			"The peaks of different projects may fall in different months, so the total is cautious: it may "
			"overstate the cash needed at any one time.",
			"Cash that cannot be tied to a project is included as 'Unassigned' (or 'Mixed').",
			"This is information for decisions; it does not move money or stop any payment.",
		],
		"status": CONFIRM,
	},
]


# --------------------------------------------------------------------------- PDF


@frappe.whitelist()
def download():
	"""Return the delivery document as a PDF (opens in the browser). Accounts Manager, Projects Manager, System Manager."""
	frappe.only_for(ALLOWED_ROLES)
	from frappe.utils.pdf import get_pdf

	options = {
		"page-size": "A4",
		"margin-top": "16mm",
		"margin-bottom": "18mm",
		"footer-center": "Page [page] of [topage]",
		"footer-font-size": "8",
	}
	try:
		pdf = get_pdf(build_html(), options=options)
	except Exception:
		frappe.log_error(title="Culinova: delivery document PDF", message=frappe.get_traceback())
		frappe.throw(
			_("The document could not be created as a PDF. Please ask your administrator to check the Error Log.")
		)

	frappe.local.response.filename = FILENAME
	frappe.local.response.filecontent = pdf
	frappe.local.response.type = "pdf"


CSS = """
body { font-family: Arial, Helvetica, sans-serif; font-size: 10pt; color: #1f2933; line-height: 1.35; }
h1 { font-size: 26pt; margin: 0 0 10px 0; color: #1f4e79; }
h2 { font-size: 15pt; margin: 0 0 8px 0; padding-bottom: 3px; border-bottom: 2px solid #1f4e79; color: #1f4e79; }
h3 { font-size: 11pt; margin: 12px 0 4px 0; }
p { margin: 0 0 7px 0; }
.cover { padding-top: 190px; text-align: center; page-break-after: always; }
.cover .subtitle { font-size: 13pt; color: #52606d; margin-bottom: 36px; }
.cover .prepared { font-size: 10pt; color: #52606d; margin-top: 40px; }
.cover table { margin: 0 auto; width: 80%; text-align: left; }
.pagebreak { page-break-before: always; }
table { border-collapse: collapse; }
thead { display: table-header-group; }
tr { page-break-inside: avoid; }
table.summary { width: 100%; font-size: 9pt; }
table.summary th { background: #1f4e79; color: #ffffff; text-align: left; padding: 5px 6px; border: 1px solid #1f4e79; }
table.summary td { padding: 4px 6px; border: 1px solid #b5bec7; vertical-align: top; }
table.summary td.num { width: 28px; text-align: right; }
table.item { width: 100%; margin: 0 0 16px 0; page-break-inside: avoid; }
table.item th { background: #1f4e79; color: #ffffff; text-align: left; padding: 6px 8px; font-size: 11pt; border: 1px solid #1f4e79; }
table.item td { padding: 5px 8px; border: 1px solid #b5bec7; vertical-align: top; }
table.item td.label { width: 21%; background: #f0f3f6; font-weight: bold; }
table.item ul { margin: 0; padding-left: 16px; }
table.plain { width: 100%; }
table.plain td { padding: 4px 6px; border: 1px solid #b5bec7; vertical-align: top; }
table.plain td.label { width: 32%; background: #f0f3f6; font-weight: bold; }
.status-ok { color: #1a6b3a; font-weight: bold; }
.status-confirm { color: #9a5b00; font-weight: bold; }
ol { margin: 0 0 0 0; padding-left: 20px; }
ol li { margin-bottom: 5px; }
"""


def _status_class(status):
	return "status-ok" if status == DELIVERED else "status-confirm"


def build_html(prepared=None):
	"""The delivery document as HTML for the PDF: title page, one-page summary, one block per item, rules, points."""
	e = escape_html
	prepared = prepared or formatdate(today())
	delivered_count = sum(1 for i in ITEMS if i["status"] == DELIVERED)
	confirm_count = len(ITEMS) - delivered_count

	html = ["<html><head><meta charset='utf-8'><style>", CSS, "</style></head><body>"]

	# Title page
	html.append(f"<div class='cover'><h1>{e(TITLE)}</h1><div class='subtitle'>{e(SUBTITLE)}</div>")
	html.append("<table class='plain'>")
	for status, meaning in STATUS_KEY:
		html.append(f"<tr><td class='label'>{e(status)}</td><td>{e(meaning)}</td></tr>")
	html.append("</table>")
	html.append(f"<div class='prepared'>Prepared {e(prepared)}</div></div>")

	# One-page summary
	html.append("<h2>Summary of the 24 items</h2>")
	for text in INTRO:
		html.append(f"<p>{e(text)}</p>")
	html.append(
		f"<p>{delivered_count} items are delivered; {confirm_count} are delivered and have a standard rule or "
		"assumption for you to confirm.</p>"
	)
	html.append(
		"<table class='summary'><thead><tr><th>#</th><th>Section</th><th>Main report</th><th>Status</th></tr></thead><tbody>"
	)
	for item in ITEMS:
		html.append(
			f"<tr><td class='num'>{item['number']}</td><td>{e(item['name'])}</td><td>{e(item['report'])}</td>"
			f"<td class='{_status_class(item['status'])}'>{e(item['status'])}</td></tr>"
		)
	html.append("</tbody></table>")

	# One block per item
	html.append("<div class='pagebreak'></div><h2>The 24 items</h2>")
	for item in ITEMS:
		notes = "".join(f"<li>{e(n)}</li>" for n in item["notes"])
		html.append(
			f"<table class='item'><thead><tr><th colspan='2'>{item['number']}. {e(item['name'])}</th></tr></thead><tbody>"
			f"<tr><td class='label'>Status</td><td class='{_status_class(item['status'])}'>{e(item['status'])}</td></tr>"
			f"<tr><td class='label'>What you asked</td><td>{e(item['asked'])}</td></tr>"
			f"<tr><td class='label'>What we delivered</td><td>{e(item['delivered'])}</td></tr>"
			f"<tr><td class='label'>Where to find it</td><td>{e(item['where'])}</td></tr>"
			f"<tr><td class='label'>Formula or rule</td><td>{e(item['formula'])}</td></tr>"
			f"<tr><td class='label'>Notes and assumptions</td><td><ul>{notes}</ul></td></tr>"
			"</tbody></table>"
		)

	# Assumptions
	html.append("<div class='pagebreak'></div><h2>Rules and assumptions that apply to every item</h2>")
	html.append("<table class='plain'>")
	for title, text in RULES:
		html.append(f"<tr><td class='label'>{e(title)}</td><td>{e(text)}</td></tr>")
	html.append("</table>")
	html.append("<h3>Points we would like you to confirm</h3><ol>")
	for point in CONFIRM_POINTS:
		html.append(f"<li>{e(point)}</li>")
	html.append("</ol></body></html>")
	return "".join(html)


# --------------------------------------------------------------------------- Markdown


def build_markdown():
	"""The same content as docs/PROJECT_FINANCIAL_CONTROL_DELIVERY.md (no date, so the file stays stable)."""
	delivered_count = sum(1 for i in ITEMS if i["status"] == DELIVERED)
	confirm_count = len(ITEMS) - delivered_count

	out = [f"# {TITLE}", "", SUBTITLE + ".", ""]
	out += ["## About this document", ""]
	for text in INTRO:
		out += [text, ""]
	out += ["**Status key**", ""]
	for status, meaning in STATUS_KEY:
		out.append(f"- **{status}**: {meaning}")
	out.append("")

	out += ["## Summary of the 24 items", ""]
	out.append(
		f"{delivered_count} items are delivered; {confirm_count} are delivered and have a standard rule or assumption "
		"for you to confirm."
	)
	out += ["", "| # | Section | Main report | Status |", "|---|---|---|---|"]
	for item in ITEMS:
		out.append(f"| {item['number']} | {item['name']} | {item['report']} | {item['status']} |")
	out.append("")

	out += ["## The 24 items", ""]
	for item in ITEMS:
		out += [f"### {item['number']}. {item['name']}", ""]
		out += [f"**Status:** {item['status']}", ""]
		out += [f"**What you asked.** {item['asked']}", ""]
		out += [f"**What we delivered.** {item['delivered']}", ""]
		out += [f"**Where to find it.** {item['where']}", ""]
		out += [f"**Formula or rule.** {item['formula']}", ""]
		out += ["**Notes and assumptions.**", ""]
		out += [f"- {n}" for n in item["notes"]]
		out.append("")

	out += ["## Rules and assumptions that apply to every item", ""]
	for title, text in RULES:
		out += [f"**{title}.** {text}", ""]
	out += ["## Points we would like you to confirm", ""]
	out += [f"{n}. {point}" for n, point in enumerate(CONFIRM_POINTS, start=1)]
	out.append("")
	return "\n".join(out)


def write_markdown():
	"""Regenerate docs/PROJECT_FINANCIAL_CONTROL_DELIVERY.md in the app's repository folder (run with bench execute)."""
	app_root = os.path.dirname(frappe.get_app_path("culinova"))
	path = os.path.join(app_root, *MARKDOWN_PATH)
	os.makedirs(os.path.dirname(path), exist_ok=True)
	with open(path, "w", encoding="utf-8", newline="\n") as f:
		f.write(build_markdown())
	return path
