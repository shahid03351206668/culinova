from culinova.config import payment_terms


def boot_session(bootinfo):
	"""Hand the Update Payment Terms settings to the browser, so the button follows the same rules as the server."""
	bootinfo.culinova = {
		"payment_terms": {
			"allowed_roles": list(payment_terms.ALLOWED_ROLES),
			"blocked_statuses": list(payment_terms.BLOCKED_STATUSES),
		}
	}
