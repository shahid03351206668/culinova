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

- **Creation** needs submitted Installation Notes (through Delivery Notes) covering every stock item and product
  bundle. Other lines start as N/A and need a reason. There is one handover per Sales Order.
- **Area and POS** come from the Sales Order Item fields `custom_area` and `custom_pos`. Where the order leaves
  them blank they can be typed in; they are optional.
- **Submission** is refused while a test is Pending or Fail, T&C Qty differs from SO Qty, an issue is open,
  a checklist entry is Pending, an N/A has no reason, or a name, signature or date is missing.
- **Roles**: Projects User creates and edits, Projects Manager also submits, cancels and amends, Sales Manager
  reads. Creating a handover also needs read access to Sales Order.
- **Print format** uses the Sales Order's letter head (or the default one) on A4 landscape.

Run `bench migrate` after deploying. Tests (on a test site):
`bench --site <site> run-tests --module culinova.culinova.doctype.final_project_handover.test_final_project_handover`

#### License

mit