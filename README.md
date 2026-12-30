## Culinova

culinova erp customizations

#### Update Payment Terms (Sales Order)

Submitted Sales Orders get an **Update Payment Terms** button that changes only the Payment Schedule (no cancel/amend).
Who can use it and in which statuses is set in `culinova/config/payment_terms.py` (`ALLOWED_ROLES`, `BLOCKED_STATUSES`).
Changes are recorded in the Sales Order's version history (Track Changes, enabled by `fixtures/property_setter.json`)
and as a timeline comment with the reason. Run `bench migrate` after deploying.

#### Final Project Handover

Testing, commissioning and the customer's sign-off for a whole Sales Order, on one document (no partial handover).
On a submitted Sales Order use **Create > Final Project Handover**.

- **Creation** does not check installation yet: how to identify installable items is still to be agreed. All
  lines start as Pending. There is one handover per Sales Order.
- **Area and POS** come from the Sales Order Item fields `custom_area` and `custom_pos`. Where the order leaves
  them blank they can be typed in; they are optional.
- **Submission** is refused while a test is Pending or Fail, T&C Qty differs from SO Qty, an issue is open,
  a checklist entry is Pending, an N/A has no reason, or a name, signature or date is missing.
- **Roles**: Projects User creates and edits, Projects Manager also submits, cancels and amends, Sales Manager
  reads. Creating a handover also needs read access to Sales Order.
- **Print format** uses the Sales Order's letter head (or the default one) on A4 landscape.

Run `bench migrate` after deploying. Tests (on a test site):
`bench --site <site> run-tests --module culinova.culinova.doctype.final_project_handover.test_final_project_handover`

#### Print page fix

`culinova/public/js/print_fix.js` stops every print page staying blank when the installed `print_designer` app
does not match the Frappe version. Remove it (and `page_js` in `hooks.py`) once the two match. After deploying,
run `bench clear-cache` and `bench restart`, then hard-refresh the browser.

#### License

mit