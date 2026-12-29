import uuid
from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate, nowdate

from volunteering.volunteering import my_time, time_leave_portal as portal, work_log_portal
from volunteering.volunteering.accounting_test_utils import get_or_create_department, get_or_create_employee, get_or_create_user
from volunteering.volunteering.late_work_logs import LATE_LOG
from volunteering.volunteering.people_management import SEVAMRITA_COMPANY

HOLIDAYS = "volunteering.volunteering.attendance_service.get_holiday_info"


class IntegrationTestLateWorkLogs(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		department = get_or_create_department("Late Log Test")
		cls.staff = get_or_create_user("latelog.staff@example.com", ["Employee"])
		cls.manager = get_or_create_user("latelog.manager@example.com", ["Employee"])
		cls.other = get_or_create_user("latelog.other@example.com", ["Employee"])
		cls.hr = get_or_create_user("latelog.hr@example.com", ["HR Manager"])
		cls.hr_two = get_or_create_user("latelog.hrtwo@example.com", ["HR Manager"])
		cls.boss = get_or_create_employee(cls.manager, department, "Late Log Manager")
		cls.employee = get_or_create_employee(cls.staff, department, "Late Log Staff")
		get_or_create_employee(cls.other, department, "Late Log Other")

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		frappe.db.savepoint("late_logs")
		self.addCleanup(self.rollback)
		self.today = getdate(nowdate())
		self.day = self.today - timedelta(days=9)
		for employee in (self.employee, self.boss):
			frappe.db.set_value("Employee", employee, {"company": SEVAMRITA_COMPANY, "status": "Active",
				"date_of_joining": self.today - timedelta(days=200), "relieving_date": None})
		frappe.db.set_value("Employee", self.employee, "reports_to", self.boss)
		for doctype in ("Daily Work Log", "Leave Application", "Attendance", "Employee Work Leave Requirement", "Staff Time Request", "Salary Slip"):
			frappe.db.delete(doctype, {"employee": self.employee})
		for target in (HOLIDAYS, "volunteering.volunteering.team_time.get_holiday_info"):
			working = patch(target, return_value=None)
			working.start()
			self.addCleanup(working.stop)

	def rollback(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="late_logs")

	def ask(self, user=None, **updates):
		frappe.set_user(user or self.staff)
		return portal.submit_time_request({"type": LATE_LOG, "from_date": str(self.day),
			"reason": "I was travelling for an event that day.", **updates}, uuid.uuid4().hex)

	def decide(self, row, action="approve", user=None, reason=""):
		frappe.set_user(user or self.manager)
		return portal.decide_time_request(row["doctype"], row["name"], action, row["modified"], reason)

	def log(self, day=None, user=None, submit=1):
		frappe.set_user(user or self.staff)
		return work_log_portal.save_work_log({"date": str(day or self.day), "items": [
			{"task_title": "Event travel", "description": "Travelled and set up the event stall.", "time_spent_hours": 6}]}, submit)["log"]

	def own_day(self, day=None):
		day = str(day or self.day)
		frappe.set_user(self.staff)
		mine = next(row for row in my_time.get_my_month(day[:7])["days"] if row["date"] == day)
		app = next(row for row in work_log_portal.get_work_log_calendar(month=day[:7])["days"] if row["date"] == day)
		return mine["can_log"], mine["can_ask_log"], app["can_open"]

	def attendance(self):
		return frappe.db.get_value("Attendance", {"employee": self.employee, "attendance_date": self.day, "docstatus": 1}, "status")

	def notices(self, user):
		return frappe.get_all("Notification Log", filters={"for_user": user, "document_type": "Staff Time Request"}, fields=["subject", "document_name", "link"], order_by="creation desc")

	def test_approval_reopens_the_day_for_the_employee_to_log(self):
		self.assertEqual(self.own_day(), (False, True, False))
		with self.assertRaises(frappe.ValidationError):
			self.log()
		row = self.ask()
		self.assertEqual((row["status"], row["approver"]), ("Open", self.manager))
		with self.assertRaises(frappe.ValidationError):
			self.log()
		before = self.attendance()
		self.assertEqual(self.decide(row)["status"], "Approved")
		self.assertEqual(self.attendance(), before)
		self.assertFalse(frappe.db.exists("Daily Work Log", {"employee": self.employee, "date": self.day}))
		self.assertEqual(self.own_day(), (True, False, True))
		# Only that day is reopened.
		with self.assertRaises(frappe.ValidationError):
			self.log(self.day - timedelta(days=1))
		self.assertEqual(self.log()["status"], "Submitted")
		self.assertEqual(self.attendance(), "Present")

	def test_manager_decides_and_every_hr_manager_is_told(self):
		row = self.ask()
		for user in (self.manager, self.hr, self.hr_two):
			notice = [item for item in self.notices(user) if item.document_name == row["name"]]
			self.assertEqual(len(notice), 1, user)
			self.assertIn("Late Log Staff asks to fill in the work log", notice[0].subject)
			self.assertTrue(notice[0].link.endswith("/volunteering/team-time"))
		self.assertIn("Sent to", self.notices(self.hr)[0].subject)
		self.assertFalse([item for item in self.notices(self.other) if item.document_name == row["name"]])
		for user in (self.staff, self.other):
			with self.assertRaises(frappe.PermissionError):
				self.decide(row, user=user)
		self.decide(row)
		self.assertIn("You can now fill in your work log", self.notices(self.staff)[0].subject)
		self.assertIn(f"date={self.day}", self.notices(self.staff)[0].link)

	def test_a_rejected_or_reversed_request_keeps_the_day_closed(self):
		row = self.ask()
		self.decide(row, "reject", reason="The work was not done that day.")
		self.assertEqual(self.own_day(), (False, True, False))
		with self.assertRaises(frappe.ValidationError):
			self.log()
		row = self.decide(self.ask())
		self.decide(row, "reverse", self.hr, "Approved for the wrong day by mistake.")
		self.assertEqual(self.own_day(), (False, True, False))

	def test_requests_that_make_no_sense_are_refused(self):
		for day in (self.today, self.today - timedelta(days=1), self.today + timedelta(days=1), self.today - timedelta(days=400)):
			with self.assertRaises(frappe.ValidationError):
				self.ask(from_date=str(day))
		with self.assertRaises(frappe.ValidationError):
			self.ask(to_date=str(self.day + timedelta(days=1)))
		self.ask()
		with self.assertRaises(frappe.ValidationError):
			self.ask()

	def test_logging_off_and_submitted_salary_stop_requests(self):
		with patch("volunteering.volunteering.hr_leave_balances.salary_processed", return_value=True), self.assertRaises(frappe.ValidationError):
			self.ask()
		frappe.set_user("Administrator")
		rule = frappe.get_doc({"doctype": "Employee Work Leave Requirement", "employee": self.employee,
			"effective_from": self.today - timedelta(days=100), "work_logs": "Disabled", "personal_leave": "Applicable"})
		rule.name = frappe.generate_hash(length=12)
		rule.db_insert()
		with self.assertRaises(frappe.PermissionError):
			self.ask()
		self.assertFalse(self.own_day()[1])

	def test_a_late_draft_can_be_submitted_after_approval(self):
		with patch("volunteering.volunteering.late_work_logs.is_approved", return_value=True):
			draft = self.log(submit=0)
		self.assertEqual(draft["status"], "Draft")
		self.assertTrue(self.own_day()[1])
		self.decide(self.ask())
		frappe.set_user(self.staff)
		saved = work_log_portal.save_work_log({"name": draft["name"], "modified": draft["modified"], "date": str(self.day), "items": draft["items"]}, 1)["log"]
		self.assertEqual(saved["status"], "Submitted")

	def test_the_installed_app_keeps_its_own_request_list(self):
		frappe.set_user(self.staff)
		workspace = portal.get_time_workspace()
		self.assertNotIn(LATE_LOG, workspace["request_types"])
		self.assertEqual(workspace["late_log_type"], LATE_LOG)

	def test_an_open_request_holds_the_salary_slip(self):
		from volunteering.volunteering.employee_calendars import validate_salary_policy
		self.ask()
		frappe.set_user("Administrator")
		slip = frappe._dict(employee=self.employee, start_date=self.day, end_date=self.day, company=SEVAMRITA_COMPANY)
		with self.assertRaisesRegex(frappe.ValidationError, "open leave or attendance requests"):
			validate_salary_policy(slip)
