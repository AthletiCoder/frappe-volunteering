"""Attendance decides how a day is paid, HR can change that, and only the pay shown is submitted."""

from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.utils import flt, getdate

from volunteering.volunteering import hr_attendance as hr
from volunteering.volunteering import hr_policy as policy
from volunteering.volunteering import payroll_attendance as pay
from volunteering.volunteering import salary_slips_portal as slips
from volunteering.volunteering.attendance_service import ensure_attendance
from volunteering.volunteering.test_salary_accounting import SalaryCase

REASON = "Checked with the project lead"


class TestPayrollAttendance(SalaryCase):
	def setUp(self):
		super().setUp()
		rules = {**policy.DEFAULTS, "charter_enabled": 1, "attendance_based_payroll": 1, "calendar_day_payroll": 1, "half_day_hours": 3,
			"_revision": frappe.db.get_value("HR Policy Revision", {}, "name")}
		for target in ("overrides.salary_slip", "employee_calendars", "hr_policy", "hr_resources"):
			mocked = patch(f"volunteering.volunteering.{target}.policy_on", return_value=rules)
			mocked.start()
			self.addCleanup(mocked.stop)
		for doctype in ("Attendance", "Leave Application", "Daily Work Log", "Staff Time Request", pay.DOCTYPE):
			frappe.db.delete(doctype, {"employee": self.employee})
		self.first = self.end.replace(day=1)
		self.days = [row["date"] for row in self.month_review().values() if not row["day_off"]]
		for day in self.days:
			ensure_attendance(self.employee, day, "Present")
			frappe.db.set_value("Attendance", {"employee": self.employee, "attendance_date": day}, "custom_regularized", 1)

	def month_review(self):
		return pay.pay_by_day(self.employee, self.first, self.end)

	def mark(self, day, status):
		frappe.set_user(self.hr)
		row = next(row for row in hr.get_attendance_calendar(self.employee, self.month)["days"] if row["date"] == str(day))
		hr.correct_attendance(self.employee, str(day), status, REASON, (row["attendance"] or {}).get("version", ""))

	def set_pay(self, day, decision, unpaid=None):
		frappe.set_user(self.hr)
		return hr.set_day_pay(self.employee, str(day), decision, REASON, unpaid)

	def status(self, day):
		return frappe.db.get_value("Attendance", {"employee": self.employee, "attendance_date": day, "docstatus": 1}, "status")

	def recalculate(self, slip):
		current = slips.get_salary_slip(self.employee, slip["name"])
		return slips.recalculate_salary_slip(self.employee, slip["name"], current["modified"])

	def leave(self, day, leave_type="Leave Without Pay", half=0):
		doc = frappe.new_doc("Leave Application")
		doc.update({"name": frappe.generate_hash(length=10), "employee": self.employee, "leave_type": leave_type, "from_date": day,
			"to_date": day, "half_day": half, "half_day_date": day if half else None, "status": "Approved", "docstatus": 1, "company": slips.COMPANY})
		doc.db_insert()

	def test_present_is_paid_and_absent_is_unpaid(self):
		absent, half, home = self.days[:3]
		self.mark(absent, "Absent")
		self.mark(half, "Half Day")
		self.mark(home, "Work From Home")
		slip = self.draft()
		self.assertEqual((slip["calculation"]["absent_days"], slip["payment_days"]), (1.5, self.end.day - 1.5))
		self.assertEqual(slip["net_pay"], flt(20000 * (self.end.day - 1.5) / self.end.day, 2))
		self.assertFalse([row for row in slip["attendance_review"] if row["pending"]])
		self.mark(absent, "Present")
		self.assertEqual(self.recalculate(slip)["payment_days"], self.end.day - 0.5)

	def test_hr_changes_pay_without_changing_attendance(self):
		absent, present = self.days[:2]
		self.mark(absent, "Absent")
		self.assertEqual(self.month_review()[absent]["automatic_unpaid"], 1)
		row = self.set_pay(absent, "Exempt")
		self.assertEqual((row["day_unpaid"], row["changed_by_hr"], self.status(absent)), (0, True, "Absent"))
		row = self.set_pay(present, "Unpaid", 0.25)
		self.assertEqual((row["day_unpaid"], row["automatic_unpaid"], self.status(present)), (0.25, 0, "Present"))
		self.assertEqual(self.draft()["payment_days"], self.end.day - 0.25)
		self.assertFalse(self.set_pay(absent, "Unpaid", 1)["changed_by_hr"])
		for unpaid in (0, -1, 1.5, "nan", None):
			with self.assertRaises(frappe.ValidationError):
				self.set_pay(present, "Unpaid", unpaid)

	def test_a_day_follows_the_rules_of_its_month_end(self):
		day = self.days[0]
		self.mark(day, "Absent")
		before = {**policy.DEFAULTS, "attendance_based_payroll": 0}
		after = {**before, "attendance_based_payroll": 1}
		with patch("volunteering.volunteering.hr_policy.policy_on", side_effect=lambda on=None, revision=None: after if on and getdate(on) >= self.end else before):
			self.assertEqual(self.set_pay(day, "Exempt")["day_unpaid"], 0)

	def test_under_three_hours_is_paid_in_proportion(self):
		day, marked = self.days[:2]
		for work_day in (day, marked):
			frappe.db.delete("Attendance", {"employee": self.employee, "attendance_date": work_day})
			frappe.get_doc({"doctype": "Daily Work Log", "name": frappe.generate_hash(length=10), "employee": self.employee,
				"date": work_day, "total_hours": 2, "docstatus": 1}).db_insert()
		self.assertTrue(self.month_review()[day]["pending"], "Undecided until attendance is recorded.")
		ensure_attendance(self.employee, day, "Absent", working_hours=2)
		self.mark(marked, "Absent")
		rows = self.month_review()
		self.assertEqual((rows[day]["day_unpaid"], rows[day]["unpaid_by_hours"]), (0.666667, 0.666667))
		self.assertEqual((rows[marked]["day_unpaid"], rows[marked]["unpaid_by_hours"]), (1, 0.666667), "HR marked this day absent.")
		self.assertEqual(self.set_pay(marked, "Unpaid", 0.666667)["day_unpaid"], 0.666667)
		self.assertEqual(self.set_pay(day, "Exempt")["day_unpaid"], 0)
		frappe.db.set_value("Daily Work Log", {"employee": self.employee, "date": day}, "total_hours", 1.5)
		self.assertEqual(self.month_review()[day]["day_unpaid"], 0.75, "New hours decide pay again.")
		self.assertEqual(self.draft()["payment_days"], flt(self.end.day - 0.75 - 0.666667, 6))

	def test_marking_attendance_again_replaces_an_earlier_pay_change(self):
		day = self.days[0]
		self.mark(day, "Absent")
		self.set_pay(day, "Exempt")
		self.mark(day, "Absent")
		self.assertEqual(self.month_review()[day]["day_unpaid"], 1)
		self.set_pay(day, "Unpaid", 1)
		self.mark(day, "Present")
		row = self.month_review()[day]
		self.assertEqual((row["day_unpaid"], row["decided"]), (0, False))

	def test_a_decision_made_before_anything_was_recorded_survives_the_daily_job(self):
		day = self.days[0]
		frappe.db.delete("Attendance", {"employee": self.employee, "attendance_date": day})
		self.assertTrue(self.month_review()[day]["pending"])
		row = self.set_pay(day, "Exempt")
		self.assertEqual((row["decided"], row["changed_by_hr"]), (True, False))
		ensure_attendance(self.employee, day, "Absent")
		self.assertEqual(self.month_review()[day]["day_unpaid"], 0)
		ensure_attendance(self.employee, day, "Half Day", half_day_status="Absent")
		self.assertEqual(self.month_review()[day]["day_unpaid"], 0.5, "Other changes to attendance decide pay again.")

	def test_older_decisions_give_way_only_to_later_attendance(self):
		day = self.days[0]
		self.mark(day, "Absent")
		self.set_pay(day, "Exempt")
		frappe.db.set_value(pay.DOCTYPE, {"employee": self.employee, "attendance_date": day}, "attendance_basis", None, update_modified=False)
		self.assertEqual(self.month_review()[day]["day_unpaid"], 0)
		frappe.db.set_value(pay.DOCTYPE, {"employee": self.employee, "attendance_date": day}, "modified", "2020-01-01", update_modified=False)
		self.assertEqual(self.month_review()[day]["day_unpaid"], 1)

	def test_leave_without_pay_is_counted_once_and_can_be_paid(self):
		full, half = self.days[:2]
		off = next(day for day, row in self.month_review().items() if row["day_off"])
		self.leave(full)
		self.leave(half, half=1)
		frappe.db.set_value("Attendance", {"employee": self.employee, "attendance_date": half}, {"status": "Half Day", "half_day_status": "Absent"})
		rows = self.month_review()
		self.assertEqual([(rows[day]["day_unpaid"], rows[day]["unpaid_days"]) for day in (full, half)], [(1, 0), (1, 0.5)])
		with patch("volunteering.volunteering.attendance_service.process_employee_attendance"):
			slip = self.draft()
			self.assertEqual((slip["calculation"]["unpaid_leave"], slip["payment_days"]), (1.5, self.end.day - 2))
			self.set_pay(full, "Exempt")
			self.set_pay(off, "Unpaid", 1)
			self.assertTrue(slips.get_salary_slip(self.employee, slip["name"])["needs_recalculation"])
			slip = self.recalculate(slip)
		self.assertEqual((slip["calculation"]["unpaid_leave"], slip["calculation"]["absent_days"]), (0.5, 1.5))
		self.assertEqual((slip["payment_days"], slip["needs_recalculation"]), (self.end.day - 2, False))

	def test_only_the_pay_that_was_shown_is_submitted(self):
		slip = self.draft()
		self.assertFalse(slip["needs_recalculation"])
		self.mark(self.days[0], "Absent")
		opened = slips.get_salary_slip(self.employee, slip["name"])
		self.assertTrue(opened["needs_recalculation"])
		with self.assertRaisesRegex(frappe.ValidationError, "out of date.*20,000.00.*is now"):
			self.submit(opened)
		self.assertEqual(frappe.db.get_value("Salary Slip", slip["name"], "docstatus"), 0)
		self.assertFalse(frappe.db.get_value("Salary Slip", slip["name"], "journal_entry"))
		fresh = self.recalculate(slip)
		done = self.submit(fresh)
		self.assertEqual((done["docstatus"], done["net_pay"]), (1, fresh["net_pay"]))
		with self.assertRaisesRegex(frappe.ValidationError, "already submitted"):
			self.set_pay(self.days[1], "Unpaid", 1)

	def test_a_salary_changed_after_the_draft_is_not_submitted_unseen(self):
		slip = self.draft()
		frappe.db.set_value("HR Payroll Profile Revision", {"employee": self.employee}, "settings", frappe.as_json({
			**frappe.parse_json(frappe.db.get_value("HR Payroll Profile Revision", {"employee": self.employee}, "settings")),
			"monthly_basic": 25000, "monthly_gross": 25000,
		}))
		with self.assertRaisesRegex(frappe.ValidationError, "out of date.*25,000.00"):
			self.submit(slip)

	def test_only_payroll_managers_change_pay_and_not_their_own(self):
		day = str(self.days[0])
		for user in (self.clerk, self.accounts):
			frappe.set_user(user)
			with self.assertRaises(frappe.PermissionError):
				hr.set_day_pay(self.employee, day, "Unpaid", REASON, 1)
		frappe.db.set_value("Employee", self.employee, "user_id", self.hr)
		with self.assertRaises(frappe.PermissionError):
			self.set_pay(day, "Unpaid", 1)
