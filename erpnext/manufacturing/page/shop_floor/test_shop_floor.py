import frappe
from frappe.utils import now

from erpnext.manufacturing.doctype.work_order.test_work_order import make_wo_order_test_record
from erpnext.manufacturing.page.shop_floor.shop_floor import (
	get_data,
	get_job_card_materials,
	get_shop_floor_context,
	get_today_sessions,
	get_work_orders,
	get_workstation_oee,
	submit_job_card,
)
from erpnext.stock.doctype.stock_entry.stock_entry_utils import make_stock_entry
from erpnext.tests.utils import ERPNextTestSuite


class TestShopFloor(ERPNextTestSuite):
	def setUp(self):
		self.load_test_records("BOM")
		bom = frappe.copy_doc(self.globalTestRecords["BOM"][2])
		bom.set_rate_of_sub_assembly_item_based_on_bom = 0
		bom.rm_cost_as_per = "Valuation Rate"
		bom.items[0].uom = "_Test UOM 1"
		bom.items[0].conversion_factor = 5
		bom.insert()
		self._work_order = None

	@property
	def work_order(self):
		if not self._work_order:
			self._work_order = make_wo_order_test_record(item="_Test FG Item 2", qty=2)
		return self._work_order

	def _get_job_card(self):
		name = frappe.get_all("Job Card", filters={"work_order": self.work_order.name}, limit=1)[0].name
		return frappe.get_doc("Job Card", name)

	def test_shop_floor_context_manager(self):
		ctx = get_shop_floor_context()
		self.assertEqual(ctx["role_view"], "manager")
		self.assertTrue(ctx["can_manage"])

	def test_get_work_orders_open_bucket(self):
		wo = self.work_order
		result = get_work_orders("open", page_length=100)
		names = [row.name for row in result["work_orders"]]
		self.assertIn(wo.name, names)
		self.assertGreaterEqual(result["total"], 1)
		row = next(r for r in result["work_orders"] if r.name == wo.name)
		self.assertIn("job_card_status", row)
		self.assertGreaterEqual(row.total_operations, 1)

	def test_get_work_orders_search_filter(self):
		wo = self.work_order
		result = get_work_orders("open", page_length=100, search=wo.name)
		names = [row.name for row in result["work_orders"]]
		self.assertEqual(names, [wo.name])

		result = get_work_orders("open", page_length=10, search="no-such-work-order-xyz")
		self.assertEqual(result["work_orders"], [])
		self.assertEqual(result["total"], 0)

	def test_get_work_orders_invalid_status_group(self):
		self.assertRaises(frappe.ValidationError, get_work_orders, "bogus")

	def test_get_work_orders_with_job_cards_only(self):
		wo = self.work_order
		result = get_work_orders("open", page_length=100, with_job_cards_only=1)
		names = [row.name for row in result["work_orders"]]
		self.assertIn(wo.name, names)

	def test_get_data_requires_scope(self):
		result = get_data()
		self.assertEqual(result["job_cards"], [])
		self.assertIsNone(result["mode"])

	def test_get_data_for_work_order(self):
		wo = self.work_order
		result = get_data(work_order=wo.name)
		self.assertEqual(result["mode"], "work_order")
		self.assertGreaterEqual(len(result["job_cards"]), 1)
		row = result["job_cards"][0]
		self.assertIn("materials", row)
		self.assertIn("qc", row)
		self.assertIn("status_colour", row)
		self.assertIn("time_logs", row)

	def test_get_data_for_workstation(self):
		wo = self.work_order
		workstation = self._get_job_card().workstation
		result = get_data(workstation=workstation)
		self.assertEqual(result["mode"], "workstation")
		self.assertGreaterEqual(result["capacity"], 1)
		names = [row.name for row in result["job_cards"]]
		jc = frappe.get_all("Job Card", filters={"work_order": wo.name}, limit=1)[0].name
		self.assertIn(jc, names)

	def test_get_job_card_materials(self):
		jc = self._get_job_card()
		materials = get_job_card_materials(jc.name)
		if jc.get("items"):
			self.assertGreaterEqual(len(materials), 1)
			for row in materials:
				self.assertIn(row["status"], ("ready", "available", "short"))
				self.assertGreaterEqual(row["required_qty"], 0)

	def test_today_sessions_requires_scope(self):
		self.assertEqual(get_today_sessions(None, None), [])

	def test_workstation_oee_no_activity(self):
		workstation = frappe.get_doc(
			{
				"doctype": "Workstation",
				"workstation_name": "_Test Shop Floor Idle WS",
			}
		)
		workstation.insert(ignore_if_duplicate=True)
		self.assertIsNone(get_workstation_oee(workstation.name))

	def test_submit_job_card_and_sessions(self):
		wo = self.work_order
		for item in wo.required_items:
			make_stock_entry(
				item_code=item.item_code,
				target="_Test Warehouse - _TC",
				qty=item.required_qty * 2,
				basic_rate=100,
			)
		jc = self._get_job_card()
		jc.append(
			"time_logs",
			{
				"from_time": now(),
				"to_time": now(),
				"time_in_mins": 0,
				"completed_qty": 2,
			},
		)
		jc.save()

		result = submit_job_card(jc.name)
		self.assertEqual(result["docstatus"], 1)

		# calling again on a submitted card is a no-op
		result = submit_job_card(jc.name)
		self.assertEqual(result["docstatus"], 1)

		sessions = get_today_sessions(None, wo.name)
		self.assertIn(jc.name, [row.name for row in sessions])

		oee = get_workstation_oee(jc.workstation)
		self.assertIsNotNone(oee)
		self.assertIn("performance", oee)
		self.assertIn("quality", oee)
