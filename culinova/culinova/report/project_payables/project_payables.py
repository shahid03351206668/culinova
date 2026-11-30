"""Project Payables: outstanding supplier invoices by project, split Due / Overdue / Upcoming."""

from culinova.utils.ar_ap_report import build


def execute(filters=None):
	return build("Purchase Invoice", filters)
