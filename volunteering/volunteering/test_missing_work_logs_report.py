from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate

from volunteering.volunteering import missing_work_logs_report as report
from volunteering.volunteering.accounting_test_utils import get_or_create_department, get_or_create_employee, get_or_create_user
from volunteering.volunteering.home_service import _people_links
from volunteering.volunteering.work_log_portal import get_work_log_calendar

HOLIDAYS = "volunteering.volunteering.attendance_service.get_holiday_info"


class IntegrationTestMissingWorkLogs(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		department = get_or_create_department("Missing Work Logs Test")
		cls.staff = get_or_create_user("missinglogs.staff@example.com", ["Employee"])
		cls.hr = get_or_create_user("missinglogs.hr@example.com", ["HR User"])
		cls.employee = get_or_create_employee(cls.staff, department, "Missing Logs Staff")

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		frappe.db.savepoint("missing_work_logs")
		self.addCleanup(self.rollback)
		self.end = report._latest_closed_day()
		self.days = [self.end - timedelta(days=offset) for offset in range(6, -1, -1)]
		frappe.db.set_value("Employee", self.employee, {"company": report.SEVAMRITA_COMPANY, "status": "Active",
			"date_of_joining": self.days[0] - timedelta(days=100), "relieving_date": None})
		frappe.db.delete("Daily Work Log", {"employee": self.employee})
		frappe.db.delete("Leave Application", {"employee": self.employee})
		frappe.db.delete("Employee Work Leave Requirement", {"employee": self.employee})

	def rollback(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="missing_work_logs")

	def insert(self, doctype, **values):
		doc = frappe.get_doc({"doctype": doctype, "employee": self.employee, **values})
		doc.name = frappe.generate_hash(length=12)
		doc.db_insert()
		return doc.name

	def run_report(self, holidays=(), start=None, end=None):
		frappe.set_user(self.hr)
		with patch(HOLIDAYS, side_effect=lambda employee, day: {"description": "Off"} if getdate(day) in holidays else None):
			result = report.get_missing_work_logs((start or self.days[0]).isoformat(), (end or self.end).isoformat())
			calendar = {day["date"]: day["status"] for month in {str(day)[:7] for day in self.days}
				for day in get_work_log_calendar(month=month, employee=self.employee)["days"]}
		row = next((row for row in result["employees"] if row["employee"] == self.employee), {"missing": [], "drafts": []})
		# Work log review must agree with the report on every day.
		self.assertEqual({day["date"] for day in row["missing"]},
			{str(day) for day in self.days if (start or self.days[0]) <= day <= (end or self.end) and calendar[str(day)] == "Not filled"})
		return row

	def test_only_required_unsubmitted_days_are_missing(self):
		joined, holiday, submitted, draft, leave, half, open_day = self.days
		frappe.db.set_value("Employee", self.employee, "date_of_joining", holiday)
		self.insert("Daily Work Log", date=submitted, status="Submitted", docstatus=1)
		draft_name = self.insert("Daily Work Log", date=draft, status="Draft", docstatus=0)
		self.insert("Daily Work Log", date=open_day, status="Cancelled", docstatus=2)
		for day, is_half in ((leave, 0), (half, 1)):
			self.insert("Leave Application", leave_type="Privilege Leave", status="Approved", docstatus=1,
				from_date=day, to_date=day, half_day=is_half, half_day_date=day if is_half else None)
		row = self.run_report(holidays={holiday})
		self.assertEqual(row["missing"], [{"date": str(half), "half_day": True}, {"date": str(open_day), "half_day": False}])
		self.assertEqual(row["drafts"], [{"date": str(draft), "name": draft_name}])

	def test_days_with_work_logging_off_and_former_employees_are_left_out(self):
		self.insert("Employee Work Leave Requirement", effective_from=self.days[3], work_logs="Disabled", personal_leave="Applicable")
		self.assertEqual([day["date"] for day in self.run_report()["missing"]], [str(day) for day in self.days[:3]])
		frappe.set_user("Administrator")
		frappe.db.set_value("Employee", self.employee, "status", "Left")
		frappe.set_user(self.hr)
		self.assertNotIn(self.employee, [row["employee"] for row in report.get_missing_work_logs()["employees"]])

	def test_days_still_open_for_logging_cannot_be_reported(self):
		frappe.set_user(self.hr)
		self.assertEqual(report.get_missing_work_logs()["to_date"], str(self.end))
		for start, end in ((self.end, self.end + timedelta(days=1)), (self.end, self.days[0]), (self.end - timedelta(days=report.MAX_DAYS), self.end)):
			with self.assertRaises(frappe.ValidationError):
				report.get_missing_work_logs(str(start), str(end))
		with self.assertRaises(frappe.ValidationError):
			report.get_missing_work_logs("yesterday", str(self.end))

	def test_only_hr_can_view_and_the_menu_opens_home(self):
		frappe.set_user(self.staff)
		with self.assertRaises(frappe.PermissionError):
			report.get_missing_work_logs()
		link = next(row for row in _people_links() if row["id"] == "missing_logs")
		self.assertEqual(link["route"], "/volunteering/hr-management/missing-work-logs")
