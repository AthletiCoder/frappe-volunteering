"""Work log ownership, manager review, safe retries and Home access."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from volunteering.volunteering.accounting_test_utils import (
	get_or_create_cost_center, get_or_create_department, get_or_create_employee, get_or_create_user, save_test_project,
)
from volunteering.volunteering import daily_work_log_permissions as permissions
from volunteering.volunteering.work_log_portal import (
	get_tasks_app_access, get_work_log, get_work_log_workspace, review_work_log, save_work_log, work_logging_access,
	get_work_log_access, get_work_log_calendar, get_work_log_team,
)


class IntegrationTestWorkLogPortal(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		department = get_or_create_department("Work Log Portal Test")
		cls.staff = get_or_create_user("worklog.staff@example.com", ["Employee"])
		cls.manager = get_or_create_user("worklog.manager@example.com", ["Employee"])
		cls.other = get_or_create_user("worklog.other@example.com", ["Employee"])
		cls.hr = get_or_create_user("worklog.hr@example.com", ["HR User"])
		cls.unlinked = get_or_create_user("worklog.unlinked@example.com", ["App chat access"])
		cls.manager_employee = get_or_create_employee(cls.manager, department, "Work Log Manager")
		cls.employee = get_or_create_employee(cls.staff, department, "Work Log Staff")
		cls.other_employee = get_or_create_employee(cls.other, department, "Other Staff")
		frappe.db.set_value("Employee", cls.employee, "reports_to", cls.manager_employee)

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		names = frappe.get_all("Daily Work Log", filters={"employee": ["in", [self.employee, self.manager_employee, self.other_employee]]}, pluck="name")
		if names:
			frappe.db.delete("Daily Work Log Item", {"parent": ["in", names], "parenttype": "Daily Work Log"})
			frappe.db.delete("Daily Work Log", {"name": ["in", names]})
		frappe.db.delete("Attendance", {"employee": ["in", [self.employee, self.manager_employee, self.other_employee]]})
		frappe.db.set_value("Employee", self.employee, "reports_to", self.manager_employee)
		frappe.db.set_value("Employee", self.other_employee, "reports_to", None)
		frappe.set_user(self.staff)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def details(self, **updates):
		data = {
			"date": nowdate(), "notes": "Portal regression sample",
			"items": [{"task_title": "Prepare learning session", "project": "",
				"description": "Prepared exercises and checked the learning materials.", "time_spent_hours": 6, "output_link": ""}],
		}
		data.update(updates)
		return data

	def details_for(self, log, **updates):
		data = {key: log[key] for key in ("name", "modified", "date", "notes", "items")}
		data.update(updates)
		return data

	def test_guest_and_unlinked_users_cannot_access_work_logs(self):
		for user in ("Guest", self.unlinked):
			frappe.set_user(user)
			for call in (get_work_log_workspace, get_work_log):
				with self.subTest(user=user, method=call.__name__), self.assertRaises(frappe.PermissionError):
					call()

	def test_employee_can_use_app_work_logs_without_chat_role(self):
		access = get_tasks_app_access()
		self.assertFalse(access["chat_access"])
		self.assertTrue(access["work_logging"]["can_create"])
		frappe.set_user(self.unlinked)
		access = get_tasks_app_access()
		self.assertTrue(access["chat_access"])
		self.assertFalse(access["work_logging"]["can_create"])

	def test_own_draft_is_visible_and_editable_and_team_scope_is_denied(self):
		result = save_work_log(self.details())
		log = result["log"]
		self.assertTrue(log["can_edit"])
		self.assertTrue(log["is_own"])
		self.assertEqual(log["total_hours"], 6)
		self.assertEqual(len(get_work_log_workspace()["rows"]), 1)
		self.assertEqual(get_work_log(date=nowdate())["log"]["name"], log["name"])
		saved = save_work_log(self.details_for(log, notes="Updated daily summary"))
		self.assertEqual(saved["log"]["notes"], "Updated daily summary")
		self.assertNotIn("manager_remarks", saved["log"])
		with self.assertRaises(frappe.PermissionError):
			get_work_log_workspace(view="team")

	def test_hr_attendance_calendar_records_a_correction_without_changing_the_work_log(self):
		from volunteering.volunteering.attendance_service import get_attendance_record, process_employee_attendance
		from volunteering.volunteering.hr_attendance import correct_attendance, get_attendance_calendar, get_attendance_employees

		day = nowdate()
		log = save_work_log(self.details())["log"]
		with self.assertRaises(frappe.PermissionError):
			get_attendance_employees()
		with self.assertRaises(frappe.PermissionError):
			get_attendance_calendar(self.employee)
		with self.assertRaises(frappe.PermissionError):
			correct_attendance(self.employee, day, "Present", "Confirmed the work with their manager.", "")

		frappe.set_user("Administrator")
		frappe.get_doc("User", self.hr).add_roles("HR Manager")
		frappe.set_user(self.hr)
		self.assertIn(self.employee, [row.name for row in get_attendance_employees()["employees"]])
		before = next(row for row in get_attendance_calendar(self.employee)["days"] if row["date"] == day)
		self.assertEqual((before["status"], before["total_hours"]), ("Draft", 6))
		self.assertTrue(before["can_correct"])
		self.assertIsNone(before["attendance"])

		saved = correct_attendance(self.employee, day, "Present", "Confirmed the work with their manager.", "")
		self.assertEqual(saved["status"], "Present")
		self.assertTrue(saved["regularized"])
		with self.assertRaises(frappe.TimestampMismatchError):
			correct_attendance(self.employee, day, "Absent", "This was an outdated attendance form.", "")
		with self.assertRaises(frappe.ValidationError):
			correct_attendance(self.employee, str(add_days(day, 1)), "Present", "Future attendance must be rejected.", "")

		att = get_attendance_record(self.employee, day)
		self.assertEqual(process_employee_attendance(self.employee, day), "skipped")
		self.assertTrue(frappe.db.exists("Comment", {
			"reference_doctype": "Attendance", "reference_name": att.name, "content": ["like", "%Confirmed the work%"],
		}))
		after = next(row for row in get_attendance_calendar(self.employee)["days"] if row["date"] == day)
		self.assertEqual(after["attendance"], saved)
		self.assertEqual((after["name"], after["status"], after["total_hours"]), (log["name"], "Draft", 6))
		revised = correct_attendance(self.employee, day, "Half Day", "Confirmed the employee worked the morning.", saved["version"])
		self.assertEqual((revised["status"], revised["half_day_status"]), ("Half Day", "Absent"))
		self.assertEqual(get_attendance_record(self.employee, day).name, att.name)

	def test_disabled_work_logging_keeps_screens_but_blocks_new_logs(self):
		from volunteering.volunteering.api.work_log_reminder import _skip_reason, get_notification_preferences
		from volunteering.volunteering.attendance_service import process_employee_attendance
		from volunteering.volunteering.employee_requirements import save_requirements, work_logs_disabled
		from volunteering.volunteering.home_service import get_home_payload

		frappe.db.savepoint("disabled_work_logs")
		self.addCleanup(frappe.db.rollback, save_point="disabled_work_logs")
		log = save_work_log(self.details())["log"]
		frappe.set_user("Administrator")
		save_requirements(self.employee, {"work_logs": "Disabled"})
		self.assertFalse(work_logs_disabled(self.employee, add_days(nowdate(), -1)))
		self.assertEqual(_skip_reason(self.employee, nowdate()), "work logging disabled")
		with patch("volunteering.volunteering.attendance_service.get_holiday_info", return_value=None):
			self.assertEqual(process_employee_attendance(self.employee, nowdate()), "skipped")
		self.assertFalse(frappe.db.exists("Attendance", {"employee": self.employee, "attendance_date": nowdate()}))
		frappe.set_user(self.staff)
		access = get_tasks_app_access()["work_logging"]
		self.assertTrue(access["can_create"])
		self.assertTrue(access["work_logs_disabled"])
		self.assertTrue(access["can_open_time_leave"])
		self.assertTrue(get_notification_preferences()["work_logs_disabled"])
		self.assertIn("log_work", {action["id"] for action in get_home_payload()["actions"]["time"]})
		old = get_work_log(name=log["name"])["log"]
		self.assertEqual(old["name"], log["name"])
		self.assertFalse(old["can_edit"])
		self.assertEqual(get_work_log(date=nowdate())["log"]["name"], log["name"])
		today = next(day for day in get_work_log_calendar()["days"] if day["date"] == nowdate())
		self.assertTrue(today["can_open"])
		with self.assertRaises(frappe.PermissionError):
			save_work_log(self.details())
		frappe.set_user(self.manager)
		self.assertEqual(get_work_log(name=log["name"])["log"]["name"], log["name"])

	def test_manager_without_own_work_logging_still_reviews_team(self):
		from volunteering.volunteering.employee_requirements import save_requirements
		from volunteering.volunteering.home_service import get_home_payload

		frappe.db.savepoint("manager_logging_off")
		self.addCleanup(frappe.db.rollback, save_point="manager_logging_off")
		log = save_work_log(self.details(), submit=1)["log"]
		frappe.set_user("Administrator")
		save_requirements(self.manager_employee, {"work_logs": "Disabled"})
		frappe.set_user(self.manager)

		access = work_logging_access()
		self.assertTrue(access["work_logs_disabled"])
		self.assertTrue(access["can_review_team"])
		self.assertIn("work_log_review", {action["id"] for action in get_home_payload()["actions"]["team"]})
		self.assertIn(log["name"], [row.name for row in get_work_log_workspace(view="team")["rows"]])
		self.assertEqual(get_work_log_calendar(employee=self.employee)["calendar_employee"]["name"], self.employee)
		doc = frappe.get_doc("Daily Work Log", log["name"])
		self.assertTrue(permissions.has_permission(doc, "read", self.manager))
		self.assertFalse(permissions.has_permission(doc, "write", self.manager))
		self.assertIn("reports_to", permissions.get_permission_query_conditions(self.manager))
		review_work_log(log["name"], log["modified"], "Reviewed with own logging off")
		self.assertEqual(frappe.db.get_value("Daily Work Log", log["name"], "status"), "Reviewed")

		self.assertEqual(get_work_log_workspace(view="mine")["view"], "mine")
		blocked = get_work_log(date=nowdate())
		self.assertTrue(blocked["logging_off"])
		self.assertIsNone(blocked["log"])
		self.assertIn("Contact HR", blocked["message"])
		today = next(day for day in get_work_log_calendar()["days"] if day["date"] == nowdate())
		self.assertTrue(today["can_open"] and today["logging_off"])
		with self.assertRaises(frappe.PermissionError):
			save_work_log(self.details())

	def test_hr_without_own_work_logging_still_sees_all_logs(self):
		from volunteering.volunteering.employee_requirements import save_requirements
		from volunteering.volunteering.report.missing_daily_logs_report.missing_daily_logs_report import execute

		frappe.db.savepoint("hr_logging_off")
		self.addCleanup(frappe.db.rollback, save_point="hr_logging_off")
		log = save_work_log(self.details(), submit=1)["log"]
		frappe.set_user("Administrator")
		hr_employee = get_or_create_employee(self.hr, get_or_create_department("Work Log Portal Test"), "Work Log HR")
		save_requirements(hr_employee, {"work_logs": "Disabled"})
		frappe.set_user(self.hr)

		self.assertTrue(work_logging_access()["can_review_team"])
		self.assertEqual(permissions.get_permission_query_conditions(self.hr), "")
		self.assertTrue(permissions.has_permission(frappe.get_doc("Daily Work Log", log["name"]), "read", self.hr))
		self.assertIn(log["name"], [row.name for row in get_work_log_workspace(view="team")["rows"]])
		execute({"from_date": nowdate(), "to_date": nowdate()})

	def test_desk_entry_checks_the_log_employee(self):
		from volunteering.volunteering.employee_requirements import save_requirements

		frappe.db.savepoint("desk_logging_off")
		self.addCleanup(frappe.db.rollback, save_point="desk_logging_off")
		frappe.set_user("Administrator")
		save_requirements(self.employee, {"work_logs": "Disabled"})
		doc = frappe.get_doc({
			"doctype": "Daily Work Log", "employee": self.employee, "date": nowdate(),
			"items": [{"task_title": "Desk entry", "description": "Desk entry for an employee with logging off.", "time_spent_hours": 6}],
		})
		with self.assertRaises(frappe.PermissionError):
			doc.insert(ignore_permissions=True)

	def test_work_logs_offer_home_projects_and_preserve_existing_desk_links(self):
		frappe.set_user("Administrator")
		get_or_create_user(self.staff, ["Projects User"])
		project_fields = {
			"doctype": "Project",
			"company": frappe.db.get_value("Employee", self.employee, "company"),
			"cost_center": get_or_create_cost_center(),
		}
		suffix = frappe.generate_hash(length=8)
		desk = frappe.get_doc({**project_fields, "project_name": f"Work log Desk {suffix}"}).insert()
		frappe.db.set_value("Project", desk.name, "owner", self.staff)
		home = frappe.get_doc({
			**project_fields,
			"project_name": f"Work log Home {suffix}",
			"project_setup_version": 1,
			"project_owner": self.staff,
			"project_purpose": "Work log project fixture",
			"operational_status": "Active",
			"project_participants": [{"user": self.staff, "access_level": "Basic"}],
		})
		save_test_project(home)

		frappe.set_user(self.staff)
		self.assertTrue(frappe.has_permission("Project", "read", doc=desk.name))
		projects = {item.name for item in get_work_log_access()["projects"]}
		self.assertIn(home.name, projects)
		self.assertNotIn(desk.name, projects)
		details = self.details()
		details["items"][0]["project"] = desk.name
		with self.assertRaisesRegex(frappe.ValidationError, "approved Home project"):
			save_work_log(details)
		details["items"][0]["project"] = home.name
		log = save_work_log(details)["log"]
		self.assertEqual(log["items"][0]["project"], home.name)

		# Simulate a draft saved before Home started filtering out Desk projects.
		frappe.db.set_value("Daily Work Log Item", {"parent": log["name"]}, "project", desk.name)
		log = get_work_log(name=log["name"])["log"]
		with self.assertRaisesRegex(frappe.ValidationError, "approved Home project"):
			save_work_log(self.details_for(log, items=log["items"] * 2))
		saved = save_work_log(self.details_for(log, notes="Updated an existing log"))["log"]
		self.assertEqual(saved["items"][0]["project"], desk.name)

	def test_submit_retries_do_not_create_extra_logs_or_attendance_updates(self):
		from volunteering.volunteering import attendance_service
		payload = self.details()
		with patch.object(attendance_service, "refresh_attendance_for_work_log", wraps=attendance_service.refresh_attendance_for_work_log) as refresh:
			submitted = save_work_log(payload, submit=1)
			retried = save_work_log(payload, submit=1)
			self.assertEqual(submitted["log"]["name"], retried["log"]["name"])
			self.assertEqual(retried["log"]["status"], "Submitted")
			self.assertFalse(retried["log"]["can_edit"])
			self.assertEqual(frappe.db.count("Daily Work Log", {"employee": self.employee, "date": nowdate()}), 1)
			refresh.assert_called_once()
		with self.assertRaises(frappe.ValidationError):
			save_work_log(self.details_for(submitted["log"], notes="Change after submission"))

	def test_manager_can_review_direct_reports_and_private_notes_stay_private(self):
		log = save_work_log(self.details(), submit=1)["log"]
		frappe.set_user(self.manager)
		workspace = get_work_log_workspace(view="team")
		self.assertIn(log["name"], [row.name for row in workspace["rows"]])
		detail = get_work_log(name=log["name"])["log"]
		self.assertTrue(detail["can_review"])
		self.assertFalse(detail["is_own"])
		self.assertFalse(detail["can_edit"])
		with self.assertRaises(frappe.PermissionError):
			save_work_log(self.details_for(detail, notes="Manager must not edit staff hours"))
		reviewed = review_work_log(log["name"], detail["modified"], "Checked with project lead.")["log"]
		self.assertEqual(reviewed["status"], "Reviewed")
		self.assertEqual(reviewed["manager_remarks"], "Checked with project lead.")
		frappe.set_user(self.staff)
		self.assertNotIn("manager_remarks", get_work_log(name=log["name"])["log"])

	def test_other_employee_cannot_access_or_review_another_log(self):
		log = save_work_log(self.details(), submit=1)["log"]
		frappe.set_user(self.other)
		self.assertEqual(get_work_log_workspace()["rows"], [])
		with self.assertRaises(frappe.PermissionError):
			get_work_log(name=log["name"])
		with self.assertRaises(frappe.PermissionError):
			review_work_log(log["name"], log["modified"])

	def test_hr_cannot_review_own_submitted_log(self):
		log = save_work_log(self.details(), submit=1)["log"]
		frappe.set_user("Administrator")
		staff_user = frappe.get_doc("User", self.staff)
		staff_user.add_roles("HR User")
		try:
			frappe.set_user(self.staff)
			self.assertFalse(get_work_log(name=log["name"])["log"]["can_review"])
			with self.assertRaises(frappe.PermissionError):
				review_work_log(log["name"], log["modified"])
			doc = frappe.get_doc("Daily Work Log", log["name"])
			doc.onload()
			self.assertFalse(doc.get_onload("can_review"))
			with self.assertRaises(frappe.PermissionError):
				doc.mark_as_reviewed()
			self.assertEqual(doc.reload().status, "Submitted")
		finally:
			frappe.set_user("Administrator")
			staff_user.reload().remove_roles("HR User")

	def test_hr_without_employee_can_review_but_cannot_create(self):
		log = save_work_log(self.details(), submit=1)["log"]
		frappe.set_user(self.hr)
		self.assertTrue(work_logging_access()["can_review_team"])
		self.assertFalse(work_logging_access()["can_create"])
		self.assertIn(log["name"], [row.name for row in get_work_log_workspace(view="team")["rows"]])
		review_work_log(log["name"], log["modified"], "HR review")
		with self.assertRaises(frappe.PermissionError):
			save_work_log(self.details())

	def test_stale_edit_cannot_overwrite_newer_changes(self):
		old = save_work_log(self.details())["log"]
		save_work_log(self.details_for(old, notes="Changed in another session"))
		with self.assertRaises(frappe.TimestampMismatchError):
			save_work_log(self.details_for(old, notes="Stale edit"))

	def test_draft_and_submission_validation(self):
		invalid = [
			self.details(date=add_days(nowdate(), 1)),
			self.details(date=add_days(nowdate(), -90)),
			self.details(items=[]),
			self.details(items=[{"task_title": "Invalid", "description": "Description is long enough", "time_spent_hours": "NaN"}]),
			self.details(items=[{"task_title": "Invalid", "description": "Description is long enough", "time_spent_hours": -1}]),
			self.details(items=[{"task_title": "Invalid", "description": "Description is long enough", "time_spent_hours": 25}]),
			self.details(items=[{"task_title": "Invalid", "description": "Too short", "time_spent_hours": 6}]),
			self.details(items=[{"task_title": "Invalid link", "description": "Description is long enough", "time_spent_hours": 6, "output_link": "javascript:alert(1)"}]),
		]
		for details in invalid:
			with self.subTest(details=details), self.assertRaises(frappe.ValidationError):
				save_work_log(details)
		self.assertFalse(frappe.db.exists("Daily Work Log", {"employee": self.employee}))

	def test_filters_and_unknown_status_are_enforced(self):
		save_work_log(self.details())
		self.assertEqual(get_work_log_workspace(status="Submitted")["rows"], [])
		self.assertEqual(len(get_work_log_workspace(status="Draft", from_date=nowdate(), to_date=nowdate())["rows"]), 1)
		with self.assertRaises(frappe.ValidationError):
			get_work_log_workspace(status="anything")
		with self.assertRaises(frappe.ValidationError):
			get_work_log_workspace(from_date=nowdate(), to_date=add_days(nowdate(), -1))

	def test_calendar_shows_hours_status_and_future_days_are_blocked(self):
		log = save_work_log(self.details())["log"]
		calendar = get_work_log_calendar()
		day = next(day for day in calendar["days"] if day["date"] == nowdate())
		self.assertEqual(day["status"], "Draft")
		self.assertEqual(day["total_hours"], 6)
		self.assertEqual(day["name"], log["name"])
		self.assertTrue(day["can_open"])
		self.assertEqual(calendar["summary"]["Draft"], 1)
		for day in calendar["days"]:
			if day["date"] > nowdate():
				self.assertEqual(day["status"], "Future")
				self.assertFalse(day["can_open"])
		with self.assertRaises(frappe.ValidationError):
			get_work_log(date=add_days(nowdate(), 1))

	def test_calendar_returns_every_day_in_month_and_not_only_first_page(self):
		from datetime import timedelta
		from calendar import monthrange
		from frappe.utils import getdate
		last = getdate(nowdate()).replace(day=1) - timedelta(days=1)
		month = last.strftime("%Y-%m")
		frappe.set_user("Administrator")
		for number in range(1, last.day + 1):
			doc = frappe.get_doc({"doctype": "Daily Work Log", "employee": self.employee,
				"date": last.replace(day=number), "items": self.details()["items"]})
			doc.flags.hr_exception_reason = "Verified previous month regression fixture"
			doc.insert(ignore_permissions=True)
		frappe.set_user(self.staff)
		calendar = get_work_log_calendar(month)
		self.assertEqual(len(calendar["days"]), monthrange(last.year, last.month)[1])
		self.assertEqual(calendar["summary"]["Draft"], last.day)
		self.assertEqual(calendar["summary"]["total_hours"], last.day * 6)

	def test_team_lists_people_even_when_they_have_no_logs(self):
		frappe.set_user(self.manager)
		people = get_work_log_team()["people"]
		self.assertIn(self.employee, [person.name for person in people])
		self.assertNotIn(self.other_employee, [person.name for person in people])
		person = next(person for person in people if person.name == self.employee)
		self.assertEqual(person.submitted, 0)
		self.assertEqual(person.total_hours, 0)
		self.assertEqual(get_work_log_team(query="no-such-person") ["people"], [])
		self.assertEqual(get_work_log_team(query="Other Staff")["people"], [])

	def test_calendar_cannot_be_used_to_read_other_employees(self):
		with self.assertRaises(frappe.PermissionError):
			get_work_log_calendar(employee=self.other_employee)
		with self.assertRaises(frappe.PermissionError):
			get_work_log_team()
		frappe.set_user(self.manager)
		self.assertFalse(get_work_log_calendar(employee=self.employee)["is_own"])
		with self.assertRaises(frappe.PermissionError):
			get_work_log_calendar(employee=self.other_employee)
		# Being higher in the hierarchy alone grants no access to an indirect report.
		frappe.set_user("Administrator")
		frappe.db.set_value("Employee", self.other_employee, "reports_to", self.employee)
		frappe.set_user(self.manager)
		with self.assertRaises(frappe.PermissionError):
			get_work_log_calendar(employee=self.other_employee)

	def test_team_calendar_cannot_create_logs_for_another_employee(self):
		frappe.set_user(self.manager)
		calendar = get_work_log_calendar(employee=self.employee)
		self.assertTrue(all(not day["can_open"] for day in calendar["days"]))
		self.assertEqual(calendar["summary"]["total_hours"], 0)

	def test_reviewed_status_updates_calendar_and_pending_review_count(self):
		log = save_work_log(self.details(), submit=1)["log"]
		frappe.set_user(self.manager)
		person = next(person for person in get_work_log_team()["people"] if person.name == self.employee)
		self.assertEqual(person.submitted, 1)
		before = get_work_log_calendar(employee=self.employee)["summary"]
		self.assertEqual(before["submitted_total"], 1)
		self.assertEqual(before["awaiting_review"], 1)
		review_work_log(log["name"], log["modified"], "Private calendar test note")
		calendar = get_work_log_calendar(employee=self.employee)
		day = next(day for day in calendar["days"] if day["date"] == nowdate())
		self.assertEqual(day["status"], "Reviewed")
		self.assertEqual(calendar["summary"]["submitted_total"], 1)
		self.assertEqual(calendar["summary"]["awaiting_review"], 0)
		self.assertEqual(calendar["summary"]["Reviewed"], 1)
		self.assertNotIn("manager_remarks", day)
		person = next(person for person in get_work_log_team()["people"] if person.name == self.employee)
		self.assertEqual(person.submitted, 0)
		self.assertEqual(person.reviewed, 1)

	def test_hr_without_employee_can_select_any_employee_calendar(self):
		frappe.set_user(self.hr)
		self.assertFalse(get_work_log_access()["can_create"])
		people = get_work_log_team(query="Other Staff")["people"]
		self.assertIn(self.other_employee, [person.name for person in people])
		self.assertEqual(get_work_log_calendar(employee=self.other_employee)["calendar_employee"].name, self.other_employee)

	def test_invalid_months_and_old_unfilled_days_are_not_editable(self):
		for month in ("2026-13", "2026-00", "2026-1", "junk", "0000-01"):
			with self.subTest(month=month), self.assertRaises(frappe.ValidationError):
				get_work_log_calendar(month)
		calendar = get_work_log_calendar()
		for day in calendar["days"]:
			if day["date"] < calendar["earliest_date"]:
				self.assertFalse(day["can_open"])

	def test_minute_durations_survive_reload_and_submission_at_hour_boundaries(self):
		for offset, total in enumerate((6, 24)):
			with self.subTest(total=total):
				items = [{"task_title": "Minute duration", "description": "Recorded precise work time in minutes.", "time_spent_hours": hours}
					for hours in ("0.016666667", str(round(total - 1 / 60, 9)))]
				draft = save_work_log(self.details(date=add_days(nowdate(), -offset), items=items))["log"]
				self.assertEqual(draft["total_hours"], total)
				loaded = get_work_log(name=draft["name"])["log"]
				submitted = save_work_log(self.details_for(loaded), submit=1)["log"]
				self.assertEqual(submitted["total_hours"], total)
				self.assertEqual(submitted["status"], "Submitted")
