"""One January 2027 salary with everything in it: absences, leave, work on days off, a leave payout and its payment."""

from unittest.mock import patch

import frappe
from frappe.utils import get_datetime

from volunteering.volunteering import day_off_pay as extra
from volunteering.volunteering import hr_policy as policy
from volunteering.volunteering import leave_payouts as payouts
from volunteering.volunteering import salary_payments_portal as payments
from volunteering.volunteering import salary_slips_portal as slips
from volunteering.volunteering import test_payroll_attendance as attendance_tests
from volunteering.volunteering import work_log_portal as logs
from volunteering.volunteering.accounting_test_utils import get_or_create_department, get_or_create_employee, get_or_create_user
from volunteering.volunteering.attendance_service import process_employee_attendance
from volunteering.volunteering.employee_calendars import clear_calendar_cache
from volunteering.volunteering.hr_leave_balances import PAID as EARNED
from volunteering.volunteering.test_day_off_pay import HOLIDAY, SUNDAY, add_holiday, on_date


class TestJanuaryPayroll(attendance_tests.TestPayrollAttendance):
	def setUp(self):
		today = on_date("2027-02-02 10:00:00")
		today.start()
		self.addCleanup(today.stop)
		super().setUp()
		self.rules = rules = {**policy.DEFAULTS, "charter_enabled": 1, "attendance_based_payroll": 1, "calendar_day_payroll": 1, "half_day_hours": 3,
			"full_day_hours": 6, "work_log_days": 40, "_revision": frappe.db.get_value("HR Policy Revision", {}, "name")}
		for target in ("overrides.salary_slip", "employee_calendars", "hr_policy", "hr_resources", "day_off_pay", "payroll_attendance"):
			mocked = patch(f"volunteering.volunteering.{target}.policy_on", return_value=rules)
			mocked.start()
			self.addCleanup(mocked.stop)
		self.staff = frappe.db.get_value("Employee", self.employee, "user_id")
		self.manager = get_or_create_user("salary.accounting.manager@example.com", ["Employee"])
		boss = get_or_create_employee(self.manager, get_or_create_department("Salary accounting"), "Salary Manager")
		frappe.db.set_value("Employee", self.employee, "reports_to", boss)
		frappe.db.delete("HR Holiday", {"holiday_date": ["between", [self.first, self.end]]})
		frappe.db.delete(payouts.DOCTYPE, {"employee": self.employee})
		frappe.db.delete("Employee Work Leave Requirement", {"employee": self.employee})
		clear_calendar_cache()
		self.addCleanup(clear_calendar_cache)

	def forget(self, day):
		frappe.db.delete("Attendance", {"employee": self.employee, "attendance_date": day})

	def work(self, day, hours):
		self.forget(day)
		frappe.set_user(self.staff)
		row = logs.save_work_log({"date": str(day), "items": [
			{"task_title": "Event day", "description": "Ran the food distribution stall.", "time_spent_hours": hours}]}, 1)["log"]
		frappe.set_user(self.manager)
		return logs.review_work_log(row["name"], row["modified"])["log"]

	def test_everything_in_one_month(self):
		add_holiday(HOLIDAY)
		absent, half, short, earned, unpaid = [day for day in self.days if day != HOLIDAY][:5]
		self.mark(absent, "Absent")
		self.mark(half, "Half Day")
		self.work(short, 2)
		for day, leave_type in ((earned, EARNED), (unpaid, "Leave Without Pay")):
			self.forget(day)
			self.leave(day, leave_type)
		for row in (self.work(SUNDAY, 3), self.work(HOLIDAY, 2)):
			frappe.set_user(self.hr)
			extra.decide_day_off_pay(row["name"], row["modified"], "Approved")
		frappe.set_user("Administrator")
		self.assertTrue(self.month_review()[short]["pending"], "A short day waits until its logging days are over.")
		self.rules["work_log_days"] = 4
		# This module keeps its own reference to the clock.
		with patch("volunteering.volunteering.attendance_service.now_datetime", return_value=get_datetime("2027-02-02 10:00:00")):
			process_employee_attendance(self.employee, short)
		payout = payouts._new(self.employee, "Requested", "2027-01-20", 2.5, frappe.generate_hash(length=10), rate=900).name

		review = self.month_review()
		self.assertEqual([review[day]["day_unpaid"] for day in (absent, half, short, earned, unpaid, SUNDAY, HOLIDAY)], [1, 0.5, 0.666667, 0, 1, 0, 0])
		self.assertEqual(sum(row["day_unpaid"] or 0 for row in review.values()), 3.166667)

		slip = self.draft()
		earnings = {row["component"]: row["amount"] for row in slip["earnings"]}
		# 20,000 for 31 days, without 3 1/6 unpaid days.
		self.assertEqual(slip["calculation"]["absent_days"] + 1, 3.166667)
		self.assertAlmostEqual(slip["payment_days"], 27.833333, places=3)
		basic = round(20000 * 27.833333 / 31, 2)
		sunday, holiday = round(20000 / 26 / 6 * 2 * 3, 2), round(20000 / 26 * 2, 2)
		self.assertEqual((sunday, holiday), (769.23, 1538.46))
		self.assertAlmostEqual(earnings[extra.COMPONENT], sunday + holiday, places=2)
		self.assertEqual(earnings[payouts.COMPONENT], 2250)
		self.assertAlmostEqual(slip["net_pay"], basic + sunday + holiday + 2250, delta=0.02)
		self.assertFalse(slip["needs_recalculation"])

		done = self.submit(slip)
		net = done["net_pay"]
		ledger = self.ledger(done["accounting"]["journal_entry"])
		self.assertEqual((ledger[self.expense].debit, ledger[self.payable].credit), (net, net))
		with self.assertRaises(frappe.ValidationError):
			self.set_pay(absent, "Exempt")

		cash, state = self.account("Asset", "Cash"), lambda: next(row["status"] for row in payouts._rows(self.employee) if row["name"] == payout)
		for owed, amount, expected in ((net, 10000, "In salary slip"), (round(net - 10000, 2), round(net - 10000, 2), "Paid")):
			frappe.set_user(self.accounts)
			payments.pay_salary(slip["name"], owed, {"amount": amount, "paid_from": cash, "posting_date": "2027-02-02"})
			self.assertEqual(state(), expected)
		frappe.set_user("Administrator")
		with self.assertRaisesRegex(frappe.ValidationError, "has been paid|linked"):
			frappe.get_doc("Salary Slip", slip["name"]).cancel()


# The inherited attendance tests already run in their own module.
for name in dir(attendance_tests.TestPayrollAttendance):
	if name.startswith("test_"):
		setattr(TestJanuaryPayroll, name, None)
