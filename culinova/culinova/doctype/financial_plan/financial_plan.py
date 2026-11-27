import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, get_first_day, getdate


class FinancialPlan(Document):
	def validate(self):
		self.validate_lines()
		self.validate_single_approved_budget()

	def validate_lines(self):
		for line in self.get("lines") or []:
			if line.month:
				line.month = get_first_day(getdate(line.month))
			if line.amount is None:
				line.amount = 0
			line.amount = flt(line.amount)

	def validate_single_approved_budget(self):
		if self.version != "Budget" or self.status != "Approved":
			return
		other = frappe.db.exists(
			"Financial Plan",
			{
				"company": self.company,
				"fiscal_year": self.fiscal_year,
				"version": "Budget",
				"status": "Approved",
				"name": ("!=", self.name),
			},
		)
		if other:
			frappe.throw(
				_("{0} is already the Approved Budget for {1} in {2}. Set it back to Draft first.").format(
					frappe.bold(other), self.fiscal_year, self.company
				)
			)
