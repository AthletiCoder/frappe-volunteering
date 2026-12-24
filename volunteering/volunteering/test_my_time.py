from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate, nowdate

from volunteering.volunteering.hr_leave_balances import leave_type_label
from volunteering.volunteering import my_time
from volunteering.volunteering.accounting_test_utils import get_or_create_department, get_or_create_employee, get_or_create_user
from volunteering.volunteering.people_management import SEVAMRITA_COMPANY
from volunteering.volunteering.work_log_portal import get_work_log_calendar


class IntegrationTestMyTime(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		department = get_or_create_department("My Time Test")
		cls.staff = get_or_create_user("mytime.staff@example.com", ["Employee"])
		cls.outsider = get_or_create_user("mytime.outsider@example.com", ["Employee"])
		cls.employee = get_or_create_employee(cls.staff, department, "My Time Staff")

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		frappe.db.savepoint("my_time")
		self.addCleanup(self.rollback)
		self.today = getdate(nowdate())
		frappe.db.set_value("Employee", self.employee, {"company": SEVAMRITA_COMPANY, "status": "Active",
			"date_of_joining": self.today - timedelta(days=200), "relieving_date": None})
		for doctype in ("Daily Work Log", "Leave Application", "Attendance", "Employee Work Leave Requirement"):
			frappe.db.delete(doctype, {"employee": self.employee})

	def rollback(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="my_time")

	def insert(self, doctype, **values):
		doc = frappe.get_doc({"doctype": doctype, "employee": self.employee, **values})
		doc.name = frappe.generate_hash(length=12)
		doc.db_insert()
		return doc.name

	def day(self, date, holidays=()):
		"""One of the person's days, which must agree with their work log calendar."""
		frappe.set_user(self.staff)
		off = lambda employee, day: {"description": "Off"} if getdate(day) in holidays else None
		with patch("volunteering.volunteering.attendance_service.get_holiday_info", side_effect=off), \
			patch("volunteering.volunteering.team_time.get_holiday_info", side_effect=off):
			days = my_time.get_my_month(str(date)[:7])["days"]
			calendar = get_work_log_calendar(month=str(date)[:7])["days"]
		self.assertEqual([(row["date"], row["status"]) for row in days], [(row["date"], row["status"]) for row in calendar])
		self.assertEqual([row["date"] for row in days if row["can_log"] or row["log"]], [row["date"] for row in calendar if row["can_open"]])
		frappe.set_user("Administrator")
		return next(row for row in days if row["date"] == str(date))

	def test_own_day_shows_attendance_log_and_what_can_still_be_logged(self):
		self.insert("Attendance", attendance_date=self.today, status="Present", docstatus=1, company=SEVAMRITA_COMPANY)
		today = self.day(self.today)
		self.assertEqual((today["attendance"], today["status"], today["can_log"], today["missing"]), ("Present", "Not filled", True, False))
		log = self.insert("Daily Work Log", date=self.today, status="Submitted", docstatus=1, total_hours=6)
		today = self.day(self.today)
		self.assertEqual((today["log"], today["hours"], today["can_log"]), (log, 6, False))
		self.assertFalse(self.day(self.today - timedelta(days=60))["can_log"])

	def test_coming_days_show_leave_and_days_off(self):
		leave, off = self.today + timedelta(days=40), self.today + timedelta(days=41)
		self.insert("Leave Application", leave_type="Privilege Leave", status="Approved", docstatus=1, from_date=leave, to_date=leave)
		row = self.day(leave)
		self.assertEqual((row["status"], row["leave"], row["holiday"], row["can_log"]), ("Future", leave_type_label("Privilege Leave", leave), "", False))
		self.assertEqual(self.day(off, holidays={off})["holiday"], "Off")

	def test_logging_off_days_stay_open_so_the_screen_can_explain(self):
		self.insert("Employee Work Leave Requirement", effective_from=self.today - timedelta(days=100), work_logs="Disabled", personal_leave="Applicable")
		row = self.day(self.today)
		self.assertEqual((row["can_log"], row["logging_off"], row["missing"]), (True, True, False))

	def test_an_account_without_an_employee_is_refused(self):
		for user in (self.outsider, "Guest"):
			frappe.set_user(user)
			with self.assertRaises(frappe.PermissionError):
				my_time.get_my_month()

	def test_the_android_app_still_gets_the_links_it_can_open(self):
		"""The apps match these exact links. The web menu combines them; the server must not."""
		from volunteering.volunteering.home_service import _team_actions, _time_actions

		self.assertEqual([(row["id"], row["route"]) for row in _time_actions()], [
			("log_work", "/volunteering/work-logs"),
			("wfh", "/volunteering/time-leave?type=WFH"),
			("leave", "/volunteering/time-leave?type=Privilege%20Leave"),
			("fix_attendance", "/volunteering/time-leave?type=Attendance%20Correction"),
		])
		team = {row["id"]: row["route"] for row in _team_actions()}
		self.assertEqual((team["time_leave_review"], team["work_log_review"]),
			("/volunteering/time-leave?view=team", "/volunteering/work-logs?view=team"))
