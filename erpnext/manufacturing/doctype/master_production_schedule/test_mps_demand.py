import frappe
from frappe.utils import add_days, getdate, today

from erpnext.manufacturing.doctype.master_production_schedule.master_production_schedule import (
	get_mps_details,
)
from erpnext.selling.doctype.sales_order.test_sales_order import make_sales_order
from erpnext.stock.doctype.item.test_item import make_item
from erpnext.tests.utils import ERPNextTestSuite


class TestMPSDemand(ERPNextTestSuite):
	def setUp(self):
		self.item = make_item("_Test MPS Demand Item", {"is_stock_item": 1}).name

	def _make_mps(self, **kwargs):
		mps = frappe.new_doc("Master Production Schedule")
		mps.company = kwargs.get("company") or "_Test Company"
		mps.posting_date = today()
		mps.from_date = kwargs.get("from_date") or today()
		for key, value in kwargs.items():
			mps.set(key, value)
		return mps

	def test_get_actual_demand_from_sales_order(self):
		so = make_sales_order(
			item_code=self.item,
			qty=7,
			delivery_date=add_days(today(), 10),
		)

		mps = self._make_mps()
		mps.append("sales_orders", {"sales_order": so.name})
		mps.get_actual_demand()

		self.assertTrue(mps.items)
		row = next(r for r in mps.items if r.item_code == self.item)
		self.assertEqual(row.qty, 7)
		self.assertEqual(str(row.delivery_date), str(add_days(today(), 10)))
		# no lead time configured -> release date equals delivery date
		self.assertEqual(str(row.order_release_date), str(row.delivery_date))

	def test_set_to_date_from_items(self):
		so = make_sales_order(
			item_code=self.item,
			qty=1,
			delivery_date=add_days(today(), 15),
		)
		mps = self._make_mps()
		mps.append("sales_orders", {"sales_order": so.name})
		mps.get_actual_demand()
		mps.insert()
		max_delivery_date = max(getdate(row.delivery_date) for row in mps.items)
		self.assertEqual(getdate(mps.to_date), max_delivery_date)

	def test_fetch_sales_orders(self):
		so = make_sales_order(
			item_code=self.item,
			qty=2,
			delivery_date=add_days(today(), 5),
		)
		mps = self._make_mps()
		mps.fetch_sales_orders(from_date=today(), to_date=today())
		fetched = [row.sales_order for row in mps.sales_orders]
		self.assertIn(so.name, fetched)

	def test_fetch_material_requests(self):
		from erpnext.stock.doctype.material_request.test_material_request import (
			make_material_request,
		)

		mr = make_material_request(
			item_code=self.item,
			qty=3,
			material_request_type="Manufacture",
			schedule_date=add_days(today(), 5),
		)
		mps = self._make_mps()
		mps.fetch_materials_requests(material_request_type="Manufacture")
		fetched = [row.material_request for row in mps.material_requests]
		self.assertIn(mr.name, fetched)

		mps.append("material_requests", {"material_request": mr.name})
		data = mps.get_material_requests_data()
		self.assertTrue(any(d.material_request == mr.name for d in data))

	def test_validate_company_mismatch(self):
		forecast = frappe.new_doc("Sales Forecast")
		forecast.company = "_Test Company 1"
		forecast.posting_date = today()
		forecast.from_date = today()
		forecast.parent_warehouse = "All Warehouses - _TC1"
		forecast.demand_number = 1
		forecast.frequency = "Monthly"
		forecast.append("selected_items", {"item_code": self.item, "demand_qty": 1})
		forecast.insert()

		mps = self._make_mps(sales_forecast=forecast.name)
		self.assertRaises(frappe.ValidationError, mps.insert)

	def test_get_mps_details(self):
		so = make_sales_order(
			item_code=self.item,
			qty=1,
			delivery_date=add_days(today(), 3),
		)
		mps = self._make_mps()
		mps.append("sales_orders", {"sales_order": so.name})
		mps.get_actual_demand()
		mps.insert()

		details = get_mps_details(mps.name)
		self.assertEqual(details.name, mps.name)
		self.assertEqual(details.company, "_Test Company")
