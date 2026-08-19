# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and Contributors
# License: GNU General Public License v3. See license.txt

import frappe
from frappe.utils import add_days, today

from erpnext.stock.doctype.item.test_item import make_item
from erpnext.stock.doctype.repost_item_valuation.repost_item_valuation import repost
from erpnext.stock.doctype.stock_entry.stock_entry_utils import make_stock_entry
from erpnext.tests.utils import ERPNextTestSuite

WAREHOUSE = "_Test Warehouse - _TC"


class TestRepostIdempotency(ERPNextTestSuite):
	"""Reposting the stock ledger must be idempotent: repeated reposts
	yield identical stock ledger state (no duplicates, same valuation)."""

	def _sle_snapshot(self, item_code):
		return frappe.get_all(
			"Stock Ledger Entry",
			filters={"item_code": item_code, "warehouse": WAREHOUSE, "is_cancelled": 0},
			fields=[
				"voucher_no",
				"actual_qty",
				"qty_after_transaction",
				"valuation_rate",
				"stock_value",
				"stock_value_difference",
			],
			order_by="posting_datetime, creation",
		)

	def _make_repost_doc(self, item_code):
		return frappe.get_doc(
			{
				"doctype": "Repost Item Valuation",
				"based_on": "Item and Warehouse",
				"item_code": item_code,
				"warehouse": WAREHOUSE,
				"posting_date": add_days(today(), -3),
				"posting_time": "00:00:00",
				"allow_negative_stock": 1,
			}
		).submit()

	def test_repost_is_idempotent(self):
		item = make_item("_Test NFR Repost Item", {"is_stock_item": 1, "valuation_method": "FIFO"})
		make_stock_entry(
			item_code=item.name,
			qty=10,
			rate=100,
			to_warehouse=WAREHOUSE,
			purpose="Material Receipt",
			posting_date=add_days(today(), -2),
		)
		make_stock_entry(
			item_code=item.name,
			qty=10,
			rate=200,
			to_warehouse=WAREHOUSE,
			purpose="Material Receipt",
			posting_date=add_days(today(), -1),
		)
		make_stock_entry(
			item_code=item.name,
			qty=5,
			from_warehouse=WAREHOUSE,
			purpose="Material Issue",
			posting_date=today(),
		)

		baseline = self._sle_snapshot(item.name)
		self.assertEqual(len(baseline), 3)

		riv = self._make_repost_doc(item.name)
		repost(riv)
		after_first = self._sle_snapshot(item.name)
		self.assertEqual(baseline, after_first)

		riv2 = self._make_repost_doc(item.name)
		repost(riv2)
		after_second = self._sle_snapshot(item.name)
		self.assertEqual(after_first, after_second)

		# bin qty/value must also be stable
		bin_qty, bin_value = frappe.db.get_value(
			"Bin", {"item_code": item.name, "warehouse": WAREHOUSE}, ["actual_qty", "stock_value"]
		)
		self.assertEqual(bin_qty, 15)
		self.assertEqual(bin_value, baseline[-1].stock_value)
