"""Project Receivables: outstanding customer invoices by project, split Due / Overdue / Upcoming."""

from culinova.utils.ar_ap_report import build


def execute(filters=None):
	return build("Sales Invoice", filters)
