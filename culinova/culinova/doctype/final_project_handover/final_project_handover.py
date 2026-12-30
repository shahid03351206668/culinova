"""Final Project Handover: testing, commissioning and the customer's final sign-off for one Sales Order.

It is created from a submitted Sales Order once submitted Installation Notes cover every item that needs
installing. What comes from the order is read from the order again on every save, and submission is refused
until the handover is complete (see get_submission_errors).
"""

from collections import Counter
from html import escape as escape_html

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, get_fullname, today

DOCTYPE = "Final Project Handover"

# A handover cannot be created or submitted while the Sales Order is in one of these statuses
BLOCKED_ORDER_STATUSES = ("On Hold", "Closed", "Cancelled")

QTY_TOLERANCE = 0.001
ACCEPTED = ("Pass", "N/A")
# what the user records on an item row, kept when the rows are refreshed from the order
RECORDED = ("testing", "commissioning", "tc_qty", "remarks", "na_reason")


class FinalProjectHandover(Document):
	def before_insert(self):
		self.clear_signatures_carried_by_amendment()
		# the Sales Order button checks this already; a handover created by hand must pass it too
		_check_order_status(_get_order(self.sales_order))
		_check_installed(get_order_lines(_get_order(self.sales_order)))

	def validate(self):
		# lock the order, so two people cannot create a handover for it at the same time
		frappe.db.get_value("Sales Order", self.sales_order, "name", for_update=True)
		order = _get_order(self.sales_order)
		_check_no_other_handover(order.name, self.name)
		self.set_order_values(order, get_order_lines(order))
		self.validate_quantities()
		self.set_closed_dates()
		self.set_totals()

	def before_submit(self):
		order = _get_order(self.sales_order)
		_check_order_status(order)
		errors = self.get_submission_errors(get_order_lines(order))
		if errors:
			frappe.throw("<br>".join(errors), title=_("The handover cannot be submitted yet"))

	@frappe.whitelist()
	def refresh_from_sales_order(self):
		"""Bring the item rows up to date with the Sales Order, keeping what was recorded on them."""
		if self.docstatus != 0:
			frappe.throw(_("Only a draft can be refreshed from the Sales Order."))
		self.check_permission("write")
		frappe.has_permission("Sales Order", "read", self.sales_order, throw=True)

		order = _get_order(self.sales_order)
		lines = get_order_lines(order)
		old_rows = {row.so_detail: row for row in self.get("items")}
		self.set("items", [])
		for line in lines:
			values = _new_row(line)
			old = old_rows.get(line.so_detail)
			if old:
				values.update({field: old.get(field) for field in RECORDED})
				values.update(name=old.name, area=line.area or old.area, pos=line.pos or old.pos)
			row = self.append("items", values)
			row.set("__islocal", old.get("__islocal") if old else 1)

		self.letter_head = self.letter_head or _get_letter_head(order)
		self.set_order_values(order, lines)
		self.set_totals()

	def set_order_values(self, order, lines):
		"""Take everything that belongs to the order from the order, whatever the browser sent."""
		self.customer, self.customer_name = order.customer, order.customer_name
		self.project, self.company = order.project, order.company

		by_line = {line.so_detail: line for line in lines}
		for row in self.get("items"):
			line = by_line.get(row.so_detail)
			if not line:
				continue  # reported on submit
			for field in (
				"item_code",
				"item_name",
				"so_qty",
				"installed_qty",
				"requires_installation",
				"area_from_so",
				"pos_from_so",
			):
				row.set(field, line[field])
			# Area and POS can be typed in only where the order leaves them blank
			if line.area:
				row.area = line.area
			if line.pos:
				row.pos = line.pos
			if not is_applicable(row):
				row.tc_qty = 0

	def validate_quantities(self):
		for row in self.get("items"):
			if flt(row.tc_qty) < 0 or flt(row.tc_qty) > flt(row.so_qty) + QTY_TOLERANCE:
				frappe.throw(_("{0}: T&C Qty must be between 0 and the SO Qty.").format(_row_label(row)))

	def set_closed_dates(self):
		for issue in self.get("issues"):
			issue.closed_date = (issue.closed_date or today()) if issue.status == "Closed" else None

	def set_totals(self):
		rows = self.get("items")
		self.total_so_qty = sum(flt(row.so_qty) for row in rows)
		self.total_passed_qty = sum(flt(row.tc_qty) for row in rows if is_passed(row))
		# items that are not applicable are handed over too
		self.total_handed_over_qty = self.total_passed_qty + sum(
			flt(row.so_qty) for row in rows if not is_applicable(row)
		)
		self.open_issues = len([issue for issue in self.get("issues") if issue.status != "Closed"])

	def get_submission_errors(self, lines):
		"""Everything that still stops this handover from being submitted, as a list of messages."""
		errors = []
		rows = self.get("items")

		if not rows or Counter(row.so_detail for row in rows) != Counter(line.so_detail for line in lines):
			errors.append(_("The items no longer match the Sales Order. Use Refresh from Sales Order."))
		errors.extend(_not_installed_message(line) for line in _get_uninstalled(lines))

		for row in rows:
			label = _row_label(row)
			if "N/A" in (row.testing, row.commissioning) and not _text(row.na_reason):
				errors.append(_("{0}: give the reason for N/A.").format(label))
			if not is_applicable(row):
				continue
			for name, value in ((_("Testing"), row.testing), (_("Commissioning"), row.commissioning)):
				if value not in ACCEPTED:
					errors.append(_("{0}: {1} is {2}.").format(label, name, _(value or "Pending")))
			if abs(flt(row.tc_qty) - flt(row.so_qty)) > QTY_TOLERANCE:
				errors.append(
					_("{0}: T&C Qty is {1}, it must be {2}.").format(label, _qty(row.tc_qty), _qty(row.so_qty))
				)

		open_issues = [issue for issue in self.get("issues") if issue.status != "Closed"]
		if open_issues:
			errors.append(_("{0} open issue(s) must be closed.").format(len(open_issues)))

		for key, name in (
			("manuals", _("Manuals Delivered")),
			("training", _("Training Completed")),
			("warranty", _("Warranty Documents")),
		):
			status = self.get(f"{key}_status")
			if status not in ("Confirmed", "N/A"):
				errors.append(_("{0} is not confirmed.").format(name))
			elif status == "N/A" and not _text(self.get(f"{key}_na_reason")):
				errors.append(_("{0}: give the reason for N/A.").format(name))

		for field in (
			"culinova_representative_name",
			"culinova_signature",
			"culinova_sign_date",
			"customer_representative_name",
			"customer_signature",
			"customer_sign_date",
		):
			if not _text(self.get(field)):
				errors.append(_("{0} is missing.").format(_(self.meta.get_label(field))))

		return errors

	def clear_signatures_carried_by_amendment(self):
		"""An amended handover has to be signed again: Frappe copies the signatures onto the amendment."""
		if not self.amended_from:
			return
		old = (
			frappe.db.get_value(
				DOCTYPE, self.amended_from, ["culinova_signature", "customer_signature"], as_dict=True
			)
			or {}
		)
		for who in ("culinova", "customer"):
			signature = self.get(f"{who}_signature")
			if signature and signature == old.get(f"{who}_signature"):
				self.set(f"{who}_signature", None)
				self.set(f"{who}_sign_date", None)


def is_applicable(row):
	"""A row drops out of testing and commissioning only when both are N/A."""
	return not (row.testing == "N/A" and row.commissioning == "N/A")


def is_passed(row):
	return is_applicable(row) and row.testing in ACCEPTED and row.commissioning in ACCEPTED


@frappe.whitelist()
def make_final_project_handover(source_name, target_doc=None):
	"""A new, unsaved handover for a Sales Order (the button on the Sales Order)."""
	frappe.has_permission(DOCTYPE, "create", throw=True)
	frappe.has_permission("Sales Order", "read", source_name, throw=True)

	order = _get_order(source_name)
	_check_order_status(order)
	_check_no_other_handover(order.name)
	lines = get_order_lines(order)
	_check_installed(lines)

	doc = frappe.new_doc(DOCTYPE)
	doc.update(
		{
			"sales_order": order.name,
			"customer": order.customer,
			"customer_name": order.customer_name,
			"project": order.project,
			"company": order.company,
			"letter_head": _get_letter_head(order),
			"visit_date": today(),
			"culinova_representative": frappe.session.user,
			"culinova_representative_name": get_fullname(frappe.session.user),
		}
	)
	for line in lines:
		doc.append("items", _new_row(line)).set("__islocal", 1)
	doc.set_totals()
	return doc


def get_order_lines(order):
	"""One entry per Sales Order line, with the quantity installed so far."""
	installed = _get_installed_stock_qty(order.name)
	lines = []
	for item in order.items:
		# Area and POS are custom fields of the Sales Order Item
		area, pos = item.get("custom_area"), item.get("custom_pos")
		lines.append(
			frappe._dict(
				so_detail=item.name,
				item_code=item.item_code,
				item_name=item.item_name,
				so_qty=flt(item.qty),
				installed_qty=flt(flt(installed.get(item.name)) / (flt(item.conversion_factor) or 1), 6),
				requires_installation=int(_requires_installation(item.item_code)),
				area=area,
				pos=pos,
				area_from_so=int(bool(area)),
				pos_from_so=int(bool(pos)),
			)
		)
	return lines


def _get_order(sales_order):
	order = frappe.get_doc("Sales Order", sales_order)
	if order.docstatus != 1:
		frappe.throw(_("Sales Order {0} is not submitted.").format(sales_order))
	return order


def _check_order_status(order):
	if order.status in BLOCKED_ORDER_STATUSES:
		frappe.throw(
			_("Sales Order {0} is {1}, so it cannot be handed over.").format(order.name, _(order.status))
		)


def _check_no_other_handover(sales_order, name=None):
	other = frappe.db.get_value(
		DOCTYPE, {"sales_order": sales_order, "docstatus": ("<", 2), "name": ("!=", name or "")}, "name"
	)
	if other:
		frappe.throw(_("Sales Order {0} already has the handover {1}.").format(sales_order, other))


def _requires_installation(item_code):
	"""Stock items and product bundles are installed; services, delivery charges and the like are not."""
	return bool(
		frappe.db.get_value("Item", item_code, "is_stock_item")
		or frappe.db.exists("Product Bundle", {"new_item_code": item_code})
	)


def _get_installed_stock_qty(sales_order):
	"""Installed quantity (in stock UOM) per Sales Order line, from submitted Installation Notes.

	An Installation Note refers to Delivery Note rows, which refer to the Sales Order lines.
	"""
	return dict(
		frappe.db.sql(
			"""
			select dni.so_detail, sum(ini.qty * coalesce(nullif(dni.conversion_factor, 0), 1))
			from `tabInstallation Note Item` ini
			join `tabInstallation Note` note on note.name = ini.parent and note.docstatus = 1
			join `tabDelivery Note Item` dni on dni.name = ini.prevdoc_detail_docname and dni.docstatus = 1
			where dni.against_sales_order = %s
			group by dni.so_detail""",
			sales_order,
		)
	)


def _get_uninstalled(lines):
	return [
		line
		for line in lines
		if line.requires_installation and line.installed_qty < line.so_qty - QTY_TOLERANCE
	]


def _not_installed_message(line):
	return _("{0}: installed {1} of {2}.").format(
		escape_html(line.item_code), _qty(line.installed_qty), _qty(line.so_qty)
	)


def _check_installed(lines):
	pending = _get_uninstalled(lines)
	if pending:
		frappe.throw(
			"<br>".join(_not_installed_message(line) for line in pending),
			title=_("Installation is not complete (submitted Installation Notes)"),
		)


def _new_row(line):
	row = dict(line)
	# what is not installed (services and the like) starts as N/A and needs a reason
	status = "Pending" if line.requires_installation else "N/A"
	row.update(testing=status, commissioning=status, tc_qty=0)
	return row


def _get_letter_head(order):
	return order.letter_head or frappe.db.get_value("Letter Head", {"is_default": 1}, "name")


def _row_label(row):
	position = f", {row.pos}" if row.pos else ""
	return escape_html(f"Row {row.idx} ({row.item_code}{position})")


def _qty(value):
	return f"{flt(value):g}"


def _text(value):
	return str(value or "").strip()
