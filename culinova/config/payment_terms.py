"""Settings for "Update Payment Terms" on submitted Sales Orders. Edit here to change who can use it and when."""

# Only users with one of these roles can update the payment terms of a submitted Sales Order.
ALLOWED_ROLES = ("Sales Manager",)

# The payment terms of a Sales Order in one of these statuses can no longer be changed.
BLOCKED_STATUSES = ("Completed", "Closed", "Cancelled")

# Rounding tolerance (in percent / in the order's currency) when checking the totals.
PORTION_TOLERANCE = 0.01
AMOUNT_TOLERANCE = 0.05
