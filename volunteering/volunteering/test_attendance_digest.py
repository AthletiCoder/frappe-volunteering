# Copyright (c) 2026, Vadiraj Tirtha Das and contributors
# For license information, please see license.txt

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, nowdate

from volunteering.volunteering.accounting_test_utils import (
	get_or_create_employee,
	get_or_create_user,
	set_employee_grade,
)
from volunteering.volunteering.api.attendance_digest import (
	_build_rows,
	_digest_recipients,
	_is_due,
	_period_rows,
	_render_html,
	_row_for_employee,
	send_work_log_digest,
)
from volunteering.volunteering.employee_requirements import work_logs_required_during
from volunteering.volunteering.employment_type import UNPAID_EMPLOYMENT_TYPE, ensure_employment_type
from volunteering.volunteering.attendance_service import get_holiday_info
from volunteering.volunteering.leave_setup import WEEKLY_OFF_DAY
from volunteering.volunteering.test_utils import (
	get_or_create_test_employee,
	get_or_create_test_project,
)


class IntegrationTestAttendanceDigest(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		self.employee = get_or_create_test_employee()
		self.project = get_or_create_test_project(self.employee)
		# Allow enough backdate room for picking a non-holiday day past grace.
		frappe.db.set_single_value("Daily Work Log Settings", "backdate_limit_days", 14)
		self.attendance_date = self._pick_working_day()
		self._cleanup()

	def tearDown(self):
		self._cleanup()
		super().tearDown()

	def _pick_working_day(self):
		candidate = add_days(nowdate(), -2)
		for _ in range(21):
			candidate = add_days(candidate, -1)
			if getdate(candidate).weekday() in (2, 5, 6):
				continue
			if get_holiday_info(self.employee, candidate):
				continue
			return candidate
		return add_days(nowdate(), -10)

	def _cleanup(self):
		ensure_employment_type("Full-time")
		frappe.db.set_value("Employee", self.employee, "employment_type", "Full-time")
		frappe.db.delete("Employee Work Leave Requirement", {"employee": self.employee})
		frappe.db.delete(
			"Daily Work Log", {"employee": self.employee, "date": self.attendance_date}
		)
		frappe.db.delete(
			"Attendance", {"employee": self.employee, "attendance_date": self.attendance_date}
		)

	def _emp_dict(self):
		return frappe._dict(
			frappe.db.get_value(
				"Employee",
				self.employee,
				["name", "employee_name", "department", "relieving_date"],
				as_dict=True,
			)
		)

	def _set_work_logs(self, value, effective_from):
		frappe.get_doc({
			"doctype": "Employee Work Leave Requirement",
			"employee": self.employee,
			"effective_from": effective_from,
			"work_logs": value,
			"personal_leave": "Applicable",
		}).insert(ignore_permissions=True)

	def _employee_name(self):
		return frappe.db.get_value("Employee", self.employee, "employee_name") or self.employee

	def _submit_log(self, hours=7):
		doc = frappe.get_doc({
			"doctype": "Daily Work Log",
			"employee": self.employee,
			"date": self.attendance_date,
			"items": [{
				"task_title": "Digest fixture",
				"project": self.project,
				"description": "Campaign coordination for the digest test.",
				"time_spent_hours": hours,
			}],
		})
		doc.flags.hr_exception_reason = "Verified historical attendance digest fixture beyond the logging window"
		doc.insert(ignore_permissions=True)
		doc.submit()
		return doc

	def test_unpaid_employee_who_needs_work_logs_is_in_daily_digest(self):
		ensure_employment_type()
		frappe.db.set_value("Employee", self.employee, "employment_type", UNPAID_EMPLOYMENT_TYPE)
		rows = [row for row in _build_rows(self.attendance_date) if row["employee_name"] == self._employee_name()]
		self.assertEqual(len(rows), 1)
		self.assertTrue(rows[0]["missing_log"])

	def test_employee_without_work_logging_is_left_out_of_daily_digest(self):
		self._set_work_logs("Disabled", self.attendance_date)
		names = {row["employee_name"] for row in _build_rows(self.attendance_date)}
		self.assertNotIn(self._employee_name(), names)

	def test_unpaid_employee_who_needs_work_logs_is_in_period_digest(self):
		ensure_employment_type()
		frappe.db.set_value("Employee", self.employee, "employment_type", UNPAID_EMPLOYMENT_TYPE)
		rows = [row for row in _period_rows(self.attendance_date, self.attendance_date) if row["employee_name"] == self._employee_name()]
		self.assertEqual(len(rows), 1)
		self.assertTrue(rows[0]["no_log"])

	def test_period_digest_skips_employee_without_work_logging_or_logs(self):
		self._set_work_logs("Disabled", self.attendance_date)
		names = {row["employee_name"] for row in _period_rows(self.attendance_date, self.attendance_date)}
		self.assertNotIn(self._employee_name(), names)

	def test_period_digest_keeps_logged_work_after_logging_is_disabled(self):
		self._submit_log()
		self._set_work_logs("Disabled", self.attendance_date)
		rows = [row for row in _period_rows(self.attendance_date, self.attendance_date) if row["employee_name"] == self._employee_name()]
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0]["days_logged"], 1)

	def test_work_logs_required_during_sees_mid_period_change(self):
		start = add_days(self.attendance_date, -3)
		self._set_work_logs("Disabled", start)
		self._set_work_logs("Default", add_days(start, 2))
		self.assertTrue(work_logs_required_during(self.employee, start, self.attendance_date))
		self.assertFalse(work_logs_required_during(self.employee, start, add_days(start, 1)))

	def test_missing_log_is_flagged(self):
		row = _row_for_employee(self._emp_dict(), self.attendance_date)
		self.assertTrue(row["missing_log"])
		self.assertEqual(row["hours"], 0)

	def test_low_hours_is_flagged(self):
		doc = frappe.get_doc(
			{
				"doctype": "Daily Work Log",
				"employee": self.employee,
				"date": self.attendance_date,
				"items": [
					{
						"task_title": "Partial Day",
						"project": self.project,
						"description": "Half day of campaign coordination.",
						"time_spent_hours": 3,
					}
				],
			}
		)
		doc.flags.hr_exception_reason = "Verified historical attendance digest fixture beyond the logging window"
		doc.insert(ignore_permissions=True)
		doc.submit()

		row = _row_for_employee(self._emp_dict(), self.attendance_date)
		self.assertFalse(row["missing_log"])
		self.assertTrue(row["low_hours"])
		self.assertEqual(row["hours"], 3)
		self.assertIn(self.project, row["project_breakdown"])
		self.assertIn("Partial Day", row["task_summary"])

	def test_full_day_is_not_flagged(self):
		doc = frappe.get_doc(
			{
				"doctype": "Daily Work Log",
				"employee": self.employee,
				"date": self.attendance_date,
				"notes": "Completed all planned campaign tasks.",
				"items": [
					{
						"task_title": "Full Day",
						"project": self.project,
						"description": "Full day of campaign coordination.",
						"time_spent_hours": 7,
					}
				],
			}
		)
		doc.flags.hr_exception_reason = "Verified historical attendance digest fixture beyond the logging window"
		doc.insert(ignore_permissions=True)
		doc.submit()

		row = _row_for_employee(self._emp_dict(), self.attendance_date)
		self.assertFalse(row["missing_log"])
		self.assertFalse(row["low_hours"])
		self.assertIn("Completed all planned", row["comments"])

	def test_html_renders_all_rows(self):
		rows = _build_rows(self.attendance_date)
		html = _render_html(self.attendance_date, rows)
		self.assertIn("<table", html)
		for row in rows:
			self.assertIn(frappe.utils.escape_html(row["employee_name"]), html)

	def test_recipients_include_extra_addresses(self):
		settings = frappe._dict({"board_digest_extra_recipients": "extra@example.org"})
		recipients = _digest_recipients(settings)
		self.assertIn("extra@example.org", recipients)

	def test_recipients_from_board_grades(self):
		board_email = get_or_create_user("digest-board@example.com", ["Employee"], "Digest Board")
		board_employee = get_or_create_employee(board_email, None, "Digest Board Employee")
		set_employee_grade(board_employee, "Executive Board")

		settings = frappe._dict({"digest_recipient_roles": ""})
		self.assertIn(board_email, _digest_recipients(settings))

	def test_daily_digest_skips_wednesday_weekly_off(self):
		# Find a Wednesday and a non-Wednesday relative to today.
		day = getdate(nowdate())
		wednesday = add_days(day, (WEEKLY_OFF_DAY - day.weekday()) % 7)
		thursday = add_days(wednesday, 1)
		self.assertEqual(wednesday.weekday(), WEEKLY_OFF_DAY)
		self.assertFalse(_is_due("Daily", wednesday))
		self.assertTrue(_is_due("Daily", thursday))

		result = send_work_log_digest(reference_date=wednesday, force=False)
		self.assertTrue(result.get("skipped"))
		self.assertEqual(result.get("reason"), "weekly off")
