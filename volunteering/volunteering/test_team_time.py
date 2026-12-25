from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate

from volunteering.volunteering import team_time
from volunteering.volunteering.accounting_test_utils import get_or_create_department, get_or_create_employee, get_or_create_user
from volunteering.volunteering.people_management import SEVAMRITA_COMPANY
from volunteering.volunteering.work_log_portal import get_work_log_calendar, get_work_log_team

HOLIDAYS = "volunteering.volunteering.attendance_service.get_holiday_info"


class IntegrationTestTeamTime(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		department = get_or_create_department("Team Time Test")
		cls.staff = get_or_create_user("teamtime.staff@example.com", ["Employee"])
		cls.hr = get_or_create_user("teamtime.hr@example.com", ["HR User"])
		cls.manager = get_or_create_user("teamtime.manager@example.com", ["Employee"])
		cls.lead = get_or_create_employee(cls.manager, department, "Team Time Manager")
		cls.employee = get_or_create_employee(cls.staff, department, "Team Time Staff")

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		frappe.db.savepoint("team_time")
		self.addCleanup(self.rollback)
		self.end = team_time.latest_closed_day()
		self.days = [self.end - timedelta(days=offset) for offset in range(6, -1, -1)]
		frappe.db.set_value("Employee", self.employee, {"company": SEVAMRITA_COMPANY, "status": "Active",
			"date_of_joining": self.days[0] - timedelta(days=100), "relieving_date": None, "reports_to": self.lead})
		frappe.db.delete("Daily Work Log", {"employee": self.employee})
		frappe.db.delete("Leave Application", {"employee": self.employee})
		frappe.db.delete("Employee Work Leave Requirement", {"employee": self.employee})

	def rollback(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="team_time")

	def insert(self, doctype, **values):
		doc = frappe.get_doc({"doctype": doctype, "employee": self.employee, **values})
		doc.name = frappe.generate_hash(length=12)
		doc.db_insert()
		return doc.name

	def days_seen(self, user=None, holidays=(), scope=""):
		"""The employee's test days in the team month, checked against their own work log calendar."""
		frappe.set_user(user or self.hr)
		seen = {}
		with patch(HOLIDAYS, side_effect=lambda employee, day: {"description": "Off"} if getdate(day) in holidays else None), \
			patch("volunteering.volunteering.team_time.get_holiday_info", side_effect=lambda employee, day: {"description": "Off"} if getdate(day) in holidays else None):
			for month in {str(day)[:7] for day in self.days}:
				row = next((row for row in team_time.get_team_month(month, scope)["people"] if row["employee"] == self.employee), None)
				if not row:
					return None
				calendar = {day["date"]: day["status"] for day in get_work_log_calendar(month=month, employee=self.employee)["days"]}
				self.assertEqual({day["date"]: day["status"] for day in row["days"]}, calendar)
				seen.update({day["date"]: day for day in row["days"]})
		return [seen[str(day)] for day in self.days]

	def test_only_required_unsubmitted_days_are_missing(self):
		joined, holiday, submitted, draft, leave, half, open_day = self.days
		frappe.db.set_value("Employee", self.employee, "date_of_joining", holiday)
		self.insert("Daily Work Log", date=submitted, status="Submitted", docstatus=1)
		draft_name = self.insert("Daily Work Log", date=draft, status="Draft", docstatus=0)
		self.insert("Daily Work Log", date=open_day, status="Cancelled", docstatus=2)
		for day, is_half in ((leave, 0), (half, 1)):
			self.insert("Leave Application", leave_type="Privilege Leave", status="Approved", docstatus=1,
				from_date=day, to_date=day, half_day=is_half, half_day_date=day if is_half else None)
		days = self.days_seen(holidays={holiday})
		self.assertEqual([day["missing"] for day in days], [False, False, False, False, False, True, True])
		self.assertEqual([day["half_day"] for day in days], [False, False, False, False, False, True, False])
		self.assertEqual((days[1]["holiday"], days[3]["log"], days[4]["leave"], days[6]["log"]), ("Off", draft_name, "Privilege Leave", ""))

	def test_logging_off_and_open_days_are_not_missing_and_former_staff_leave_the_list(self):
		self.insert("Employee Work Leave Requirement", effective_from=self.days[3], work_logs="Disabled", personal_leave="Applicable")
		self.assertEqual([day["missing"] for day in self.days_seen()], [True] * 3 + [False] * 4)
		frappe.set_user("Administrator")
		frappe.db.delete("Employee Work Leave Requirement", {"employee": self.employee})
		open_day = self.end + timedelta(days=1)
		row = next(row for row in self.month(self.hr, str(open_day)[:7])["people"] if row["employee"] == self.employee)
		self.assertFalse(any(day["missing"] for day in row["days"] if day["date"] >= str(open_day)))
		frappe.set_user("Administrator")
		frappe.db.set_value("Employee", self.employee, {"status": "Left", "relieving_date": self.days[0] - timedelta(days=60)})
		self.assertIsNone(self.days_seen())

	def month(self, user, month="", scope=""):
		frappe.set_user(user)
		return team_time.get_team_month(month, scope)

	def test_each_role_sees_only_its_people(self):
		self.insert("Attendance", attendance_date=self.end, status="Present", docstatus=1, company=SEVAMRITA_COMPANY)
		month = str(self.end)[:7]
		mark = lambda result: next(day["attendance"] for row in result["people"] if row["employee"] == self.employee for day in row["days"] if day["date"] == str(self.end))
		team = self.month(self.manager, month)
		self.assertEqual((team["scopes"], [row["employee"] for row in team["people"]], team["can_correct"]), (["reports"], [self.employee], False))
		self.assertEqual(mark(team), "Present")
		# HR Users could already open everyone's work logs, but not their attendance.
		everyone = self.month(self.hr, month)
		self.assertEqual((everyone["scopes"], everyone["shows_attendance"], mark(everyone)), (["everyone"], False, ""))
		with self.assertRaises(frappe.PermissionError):
			self.month(self.manager, month, "everyone")
		for read in (team_time.get_team_month, team_time.get_logs_to_review):
			frappe.set_user(self.staff)
			with self.assertRaises(frappe.PermissionError):
				read()

	def test_only_submitted_logs_wait_for_review(self):
		waiting = self.insert("Daily Work Log", date=self.days[0], status="Submitted", docstatus=1, employee_name="Team Time Staff")
		self.insert("Daily Work Log", date=self.days[1], status="Reviewed", docstatus=1)
		self.insert("Daily Work Log", date=self.days[2], status="Draft", docstatus=0)
		frappe.set_user(self.manager)
		queue = team_time.get_logs_to_review()
		self.assertEqual(([row["name"] for row in queue["rows"]], queue["total"], queue["employees"]), ([waiting], 1, [self.employee]))
		self.assertTrue(queue["can_review_requests"])

	def test_logs_before_december_are_settled_not_waiting(self):
		old, first = getdate("2026-11-30"), getdate("2026-12-01")
		self.insert("Daily Work Log", date=old, status="Submitted", docstatus=1, total_hours=2)
		waiting = self.insert("Daily Work Log", date=first, status="Submitted", docstatus=1, total_hours=3)
		frappe.db.set_value("Employee", self.employee, "date_of_joining", "2026-10-01")
		frappe.set_user(self.manager)
		queue = team_time.get_logs_to_review()
		self.assertEqual(([row["name"] for row in queue["rows"]], queue["total"]), ([waiting], 1))
		for month, day, expected, hours in (("2026-11", old, 0, 2), ("2026-12", first, 1, 3)):
			row = next(row for row in team_time.get_team_month(month)["people"] if row["employee"] == self.employee)
			entry = next(entry for entry in row["days"] if entry["date"] == str(day))
			self.assertEqual((entry["status"], entry["to_review"]), ("Submitted", bool(expected)))
			summary = get_work_log_calendar(month=month, employee=self.employee)["summary"]
			self.assertEqual((summary["submitted_total"], summary["awaiting_review"]), (1, expected))
			person = next(person for person in get_work_log_team(month=month)["people"] if person.name == self.employee)
			self.assertEqual((person.submitted, person.total_hours), (expected, hours))

	def test_an_approver_without_a_team_still_gets_requests(self):
		access = {"can_review_team": False, "can_open_time_leave": True, "employee": None, "is_hr": False}
		with patch.object(team_time, "work_logging_access", return_value=access), \
			patch("volunteering.volunteering.time_leave_portal.access", return_value={"can_review": True}):
			queue = team_time.get_logs_to_review()
		self.assertEqual((queue["scopes"], queue["can_review_requests"], queue["rows"]), ([], True, []))
