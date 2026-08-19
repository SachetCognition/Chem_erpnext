# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and Contributors
# License: GNU General Public License v3. See license.txt

import frappe
from frappe.permissions import add_user_permission, remove_user_permission

from erpnext.stock.doctype.item.test_item import make_item
from erpnext.stock.doctype.stock_entry.stock_entry_utils import make_stock_entry
from erpnext.tests.utils import ERPNextTestSuite


class TestMultiCompanyIsolation(ERPNextTestSuite):
	"""Company restriction / multi-company data isolation tests."""

	USER = "test2@example.com"

	def setUp(self):
		user = frappe.get_doc("User", self.USER)
		user.add_roles("Sales User", "Sales Manager", "Stock User", "Stock Manager")
		user.remove_roles("System Manager", "Administrator")
		# drop any pre-existing company permissions so only the ones each test adds apply
		for name in frappe.get_all(
			"User Permission", filters={"user": self.USER, "allow": "Company"}, pluck="name"
		):
			frappe.delete_doc("User Permission", name, ignore_permissions=True)
		frappe.cache.delete_value("user_permissions")

	def tearDown(self):
		remove_user_permission("Company", "_Test Company 1", self.USER)
		super().tearDown()

	def test_company_user_permission_filters_list_queries(self):
		add_user_permission("Company", "_Test Company 1", self.USER)
		with self.set_user(self.USER):
			companies = frappe.get_list("Company", pluck="name")
			self.assertIn("_Test Company 1", companies)
			self.assertNotIn("_Test Company", companies)

	def test_restricted_user_cannot_read_other_company_stock_entries(self):
		item = make_item("_Test NFR Isolation Item", {"is_stock_item": 1})
		se = make_stock_entry(
			item_code=item.name,
			qty=1,
			rate=10,
			to_warehouse="_Test Warehouse - _TC",
			purpose="Material Receipt",
			company="_Test Company",
		)
		add_user_permission("Company", "_Test Company 1", self.USER)
		with self.set_user(self.USER):
			names = frappe.get_list("Stock Entry", pluck="name")
			self.assertNotIn(se.name, names)

	def test_restricted_user_cannot_create_doc_in_other_company(self):
		item = make_item("_Test NFR Isolation Item 2", {"is_stock_item": 1})
		add_user_permission("Company", "_Test Company 1", self.USER)
		with self.set_user(self.USER):
			se = make_stock_entry(
				item_code=item.name,
				qty=1,
				rate=10,
				to_warehouse="_Test Warehouse - _TC",
				purpose="Material Receipt",
				company="_Test Company",
				do_not_save=True,
			)
			self.assertRaises(frappe.PermissionError, se.insert)

	def test_warehouse_of_other_company_is_rejected(self):
		from erpnext.stock.utils import InvalidWarehouseCompany

		item = make_item("_Test NFR Isolation Item 3", {"is_stock_item": 1})
		se = make_stock_entry(
			item_code=item.name,
			qty=1,
			rate=10,
			to_warehouse="_Test Warehouse - _TC",
			purpose="Material Receipt",
			company="_Test Company",
			do_not_submit=True,
		)
		se.items[0].t_warehouse = "_Test Warehouse 2 - _TC1"
		se.save()
		self.assertRaises(InvalidWarehouseCompany, se.submit)
