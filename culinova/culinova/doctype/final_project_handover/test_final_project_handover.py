"""Tests of the handover rules, on documents that are never saved (no Sales Order or stock data needed).

bench --site <site> run-tests --module culinova.culinova.doctype.final_project_handover.test_final_project_handover
"""

import frappe
from frappe.tests.utils import FrappeTestCase

# no test records are needed for the linked DocTypes
test_ignore = ["Sales Order", "Customer", "Project", "Company", "Item", "User", "Letter Head"]

SIGNATURE = "data:image/png;base64,iVBORw0KGgo="


def order_line(so_detail="a", so_qty=2, installed_qty=2, requires_installation=1):
	return frappe._dict(
		so_detail=so_detail,
		item_code="ITEM-" + so_detail,
		so_qty=so_qty,
		installed_qty=installed_qty,
		requires_installation=requires_installation,
	)


def handover(row=None, **values):
	"""A complete handover with one passed item, changed by `row` and `values`."""
	item = {"so_detail": "a", "item_code": "ITEM-a", "so_qty": 2, "tc_qty": 2}
	item.update(testing="Pass", commissioning="Pass")
	item.update(row or {})
	data = {
		"doctype": "Final Project Handover",
		"items": [item],
		"manuals_status": "Confirmed",
		"training_status": "Confirmed",
		"warranty_status": "Confirmed",
		"culinova_representative_name": "Engineer",
		"culinova_signature": SIGNATURE,
		"culinova_sign_date": "2026-12-30",
		"customer_representative_name": "Customer",
		"customer_signature": SIGNATURE,
		"customer_sign_date": "2026-12-30",
	}
	data.update(values)
	return frappe.get_doc(data)


class TestFinalProjectHandover(FrappeTestCase):
	def errors(self, doc, lines=None):
		return doc.get_submission_errors(lines or [order_line()])

	def assert_blocked(self, doc, text, lines=None):
		errors = self.errors(doc, lines)
		self.assertTrue(any(text in error for error in errors), errors)

	def test_complete_handover_can_be_submitted(self):
		self.assertEqual(self.errors(handover()), [])

	def test_failed_or_pending_result_blocks(self):
		self.assert_blocked(handover({"testing": "Fail"}), "Testing is Fail")
		self.assert_blocked(handover({"commissioning": "Pending"}), "Commissioning is Pending")

	def test_incomplete_quantity_blocks(self):
		self.assert_blocked(handover({"tc_qty": 1}), "T&C Qty is 1")

	def test_not_applicable_needs_a_reason(self):
		row = {"testing": "N/A", "commissioning": "N/A", "tc_qty": 0}
		self.assert_blocked(handover(row), "reason for N/A")
		self.assertEqual(self.errors(handover(dict(row, na_reason="Loose item"))), [])

	def test_area_and_pos_are_optional(self):
		self.assertEqual(self.errors(handover({"area": None, "pos": None})), [])

	def test_open_issue_blocks(self):
		self.assert_blocked(handover(issues=[{"description": "Door", "status": "Open"}]), "open issue")
		self.assertEqual(self.errors(handover(issues=[{"description": "Door", "status": "Closed"}])), [])

	def test_checklist_and_signatures_are_required(self):
		self.assert_blocked(handover(manuals_status="Pending"), "Manuals Delivered")
		self.assert_blocked(handover(training_status="N/A"), "Training Completed")
		self.assert_blocked(handover(customer_signature=None), "Customer Signature")

	def test_rows_must_match_the_order(self):
		self.assert_blocked(handover(), "no longer match", [order_line(), order_line("b")])

	def test_installation_must_be_complete(self):
		self.assert_blocked(handover(), "installed 1 of 2", [order_line(installed_qty=1)])

	def test_totals_count_not_applicable_items_as_handed_over(self):
		doc = handover()
		doc.append("items", {"so_qty": 3, "tc_qty": 0, "testing": "N/A", "commissioning": "N/A"})
		doc.set_totals()
		self.assertEqual(
			(doc.total_so_qty, doc.total_passed_qty, doc.total_handed_over_qty), (5, 2, 5)
		)
