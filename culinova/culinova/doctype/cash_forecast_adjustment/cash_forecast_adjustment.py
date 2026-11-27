from datetime import timedelta

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, getdate


class CashForecastAdjustment(Document):
	def validate(self):
		if flt(self.amount) <= 0:
			frappe.throw(_("Amount must be greater than zero"))
		if self.probability is not None and not (0 <= flt(self.probability) <= 100):
			frappe.throw(_("Probability must be between 0 and 100"))

		week_start = getdate(self.week_start)
		self.week_start = week_start - timedelta(days=week_start.weekday())

		if cint(self.recurring):
			if cint(self.repeat_every_weeks) < 1:
				self.repeat_every_weeks = 1
			if self.repeat_until and getdate(self.repeat_until) < getdate(self.week_start):
				frappe.throw(_("Repeat Until cannot be before Week Start"))
		else:
			self.repeat_every_weeks = None
			self.repeat_until = None
