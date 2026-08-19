# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and Contributors
# License: GNU General Public License v3. See license.txt

import time

import frappe

from erpnext.stock.doctype.item.test_item import make_item
from erpnext.stock.doctype.stock_entry.stock_entry_utils import make_stock_entry
from erpnext.tests.utils import ERPNextTestSuite

# Generous wall-clock bounds; these are smoke tests to catch pathological
# regressions (e.g. accidental O(n^2) queries), not micro-benchmarks.
BOM_EXPLOSION_BOUND_SECONDS = 10
STOCK_ENTRY_BOUND_SECONDS = 15
ITEM_DETAILS_BOUND_SECONDS = 10


class TestPerformanceSmoke(ERPNextTestSuite):
	def setUp(self):
		self.load_test_records("BOM")

	def _timed(self, fn):
		start = time.monotonic()
		result = fn()
		return result, time.monotonic() - start

	def test_bom_explosion_within_bound(self):
		from erpnext.manufacturing.doctype.bom.bom import get_bom_items_as_dict
		from erpnext.manufacturing.doctype.bom.test_bom import get_default_bom

		bom = get_default_bom()
		self.assertTrue(bom)

		items, elapsed = self._timed(
			lambda: get_bom_items_as_dict(bom=bom, company="_Test Company", qty=1, fetch_exploded=1)
		)
		self.assertTrue(items)
		self.assertLess(elapsed, BOM_EXPLOSION_BOUND_SECONDS)

	def test_stock_entry_submission_within_bound(self):
		item = make_item("_Test NFR Perf Item", {"is_stock_item": 1})

		def make():
			return make_stock_entry(
				item_code=item.name,
				qty=10,
				rate=50,
				to_warehouse="_Test Warehouse - _TC",
				purpose="Material Receipt",
			)

		se, elapsed = self._timed(make)
		self.assertTrue(
			frappe.db.exists("Stock Ledger Entry", {"voucher_no": se.name, "is_cancelled": 0})
		)
		self.assertLess(elapsed, STOCK_ENTRY_BOUND_SECONDS)

	def test_get_item_details_within_bound(self):
		from erpnext.stock.get_item_details import get_item_details

		item = make_item("_Test NFR Perf Item 2", {"is_stock_item": 1})

		def fetch():
			return get_item_details(
				{
					"item_code": item.name,
					"company": "_Test Company",
					"doctype": "Sales Order",
					"conversion_rate": 1,
					"price_list": "_Test Price List",
					"plc_conversion_rate": 1,
					"currency": "INR",
					"price_list_currency": "INR",
					"qty": 1,
					"transaction_date": frappe.utils.today(),
					"customer": "_Test Customer",
					"selling_price_list": "_Test Price List",
				}
			)

		details, elapsed = self._timed(fetch)
		self.assertEqual(details.item_code, item.name)
		self.assertLess(elapsed, ITEM_DETAILS_BOUND_SECONDS)
