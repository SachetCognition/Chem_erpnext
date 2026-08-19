# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and Contributors
# License: GNU General Public License v3. See license.txt

import frappe
from frappe.tests import change_settings

from erpnext.stock.doctype.item.test_item import make_item
from erpnext.stock.doctype.stock_entry.stock_entry_utils import make_stock_entry
from erpnext.tests.utils import ERPNextTestSuite


class TestStockEntryValidation(ERPNextTestSuite):
	"""Boundary and input-validation tests for Stock Entry."""

	def setUp(self):
		make_item("_Test NFR Validation Item", {"is_stock_item": 1})

	def test_negative_qty_is_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			make_stock_entry(
				item_code="_Test NFR Validation Item",
				qty=-5,
				rate=10,
				to_warehouse="_Test Warehouse - _TC",
				purpose="Material Receipt",
			)

	def test_zero_qty_is_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			make_stock_entry(
				item_code="_Test NFR Validation Item",
				qty=0,
				rate=10,
				to_warehouse="_Test Warehouse - _TC",
				purpose="Material Receipt",
			)

	def test_zero_rate_receipt_creates_zero_value_sle(self):
		se = make_stock_entry(
			item_code="_Test NFR Validation Item",
			qty=1,
			rate=0,
			to_warehouse="_Test Warehouse - _TC",
			purpose="Material Receipt",
		)
		sle_value = frappe.db.get_value(
			"Stock Ledger Entry",
			{"voucher_no": se.name, "is_cancelled": 0},
			"stock_value_difference",
		)
		self.assertEqual(sle_value, 0)

	def test_missing_item_code_is_rejected(self):
		se = make_stock_entry(
			item_code="_Test NFR Validation Item",
			qty=1,
			rate=10,
			to_warehouse="_Test Warehouse - _TC",
			purpose="Material Receipt",
			do_not_save=True,
		)
		se.items[0].item_code = None
		self.assertRaises(frappe.ValidationError, se.save)

	def test_unknown_item_code_is_rejected(self):
		se = make_stock_entry(
			item_code="_Test NFR Validation Item",
			qty=1,
			rate=10,
			to_warehouse="_Test Warehouse - _TC",
			purpose="Material Receipt",
			do_not_save=True,
		)
		se.items[0].item_code = "_Test Item That Does Not Exist XYZ"
		self.assertRaises(frappe.ValidationError, se.save)

	def test_oversized_data_field_is_rejected(self):
		item = frappe.new_doc("Item")
		item.item_code = "_Test NFR Huge " + "x" * 300
		item.item_group = "_Test Item Group"
		item.stock_uom = "Nos"
		self.assertRaises(frappe.CharacterLengthExceededError, item.insert)

	def test_invalid_posting_date_is_rejected(self):
		se = make_stock_entry(
			item_code="_Test NFR Validation Item",
			qty=1,
			rate=10,
			to_warehouse="_Test Warehouse - _TC",
			purpose="Material Receipt",
			do_not_save=True,
		)
		se.posting_date = "not-a-date"
		self.assertRaises(Exception, se.save)

	@change_settings("Stock Settings", {"allow_negative_stock": 0})
	def test_issue_more_than_available_is_rejected(self):
		item = make_item("_Test NFR Overdraw Item", {"is_stock_item": 1})
		make_stock_entry(
			item_code=item.name,
			qty=2,
			rate=10,
			to_warehouse="_Test Warehouse - _TC",
			purpose="Material Receipt",
		)
		from erpnext.stock.stock_ledger import NegativeStockError

		with self.assertRaises((frappe.ValidationError, NegativeStockError)):
			make_stock_entry(
				item_code=item.name,
				qty=1000,
				from_warehouse="_Test Warehouse - _TC",
				purpose="Material Issue",
			)
