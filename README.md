## Culinova

culinova erp customizations

#### Update Payment Terms (Sales Order)

Submitted Sales Orders get an **Update Payment Terms** button that changes only the Payment Schedule (no cancel/amend).
Who can use it and in which statuses is set in `culinova/config/payment_terms.py` (`ALLOWED_ROLES`, `BLOCKED_STATUSES`).
Changes are recorded in the Sales Order's version history (Track Changes, enabled by `fixtures/property_setter.json`)
and as a timeline comment with the reason. Run `bench migrate` after deploying.

#### License

mit