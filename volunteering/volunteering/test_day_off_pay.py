"""Work on a weekly off or paid holiday: manager, then HR, then double pay and a rest day."""

import uuid
from datetime import date, timedelta
from itertools import count
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import flt, get_datetime, getdate

from volunteering.volunteering import day_off_pay as extra
from volunteering.volunteering import hr_leave_balances as balances
from volunteering.volunteering import hr_policy as policy
from volunteering.volunteering import hr_resources as resources
from volunteering.volunteering import my_time, salary_slips_portal as slips, team_time, time_leave_portal as portal, work_log_portal as logs
from volunteering.volunteering.accounting_test_utils import get_or_create_department, get_or_create_employee, get_or_create_user
from volunteering.volunteering.employee_calendars import clear_calendar_cache
from volunteering.volunteering.payroll_rows import COMPANY
from volunteering.volunteering.test_salary_accounting import SalaryCase

SUNDAY, HOLIDAY = date(2027, 1, 10), date(2027, 1, 26)
REASON = "Checked with the project lead"


def on_date(value):
	"""Run as if today were this date. Every Frappe date helper reads the clock through now_datetime."""
	start, ticks = get_datetime(value), count(1)
	return patch("frappe.utils.data.now_datetime", side_effect=lambda: start + timedelta(microseconds=1001 * next(ticks)))


def add_holiday(day):
	doc = frappe.get_doc({"doctype": "HR Holiday", "company": COMPANY, "holiday_date": day, "holiday_name": "Test holiday", "kind": "Fixed", "enabled": 1})
	doc.name = frappe.generate_hash(length=10)
	doc.db_insert()
	clear_calendar_cache()


def swap(employee, work, off):
	doc = frappe.get_doc({"doctype": "Staff Time Request", "employee": employee, "company": COMPANY, "request_type": "Weekly Off Swap",
		"from_date": work, "to_date": off, "status": "Approved", "reason": REASON})
	doc.name = frappe.generate_hash(length=10)
	doc.db_insert()
	clear_calendar_cache()


class TestDayOffPay(SalaryCase):
	def setUp(self):
		today = on_date("2027-02-02 10:00:00")
		today.start()
		self.addCleanup(today.stop)
		super().setUp()
		self.assertEqual(self.month, "2027-01")
		rules = {**policy.DEFAULTS, "charter_enabled": 1, "attendance_based_payroll": 1, "calendar_day_payroll": 1, "half_day_hours": 3,
			"work_log_days": 40, "comp_hours": 0, "comp_valid_months": 2, "_revision": frappe.db.get_value("HR Policy Revision", {}, "name")}
		for target in ("overrides.salary_slip", "employee_calendars", "hr_policy", "hr_resources", "day_off_pay"):
			mocked = patch(f"volunteering.volunteering.{target}.policy_on", return_value=rules)
			mocked.start()
			self.addCleanup(mocked.stop)
		self.staff = frappe.db.get_value("Employee", self.employee, "user_id")
		self.manager = get_or_create_user("salary.accounting.manager@example.com", ["Employee"])
		boss = get_or_create_employee(self.manager, get_or_create_department("Salary accounting"), "Salary Manager")
		frappe.db.set_value("Employee", self.employee, "reports_to", boss)
		for doctype in ("Attendance", "Leave Application", "Daily Work Log", "Staff Time Request", "Payroll Attendance Decision", "Employee Work Leave Requirement"):
			frappe.db.delete(doctype, {"employee": self.employee})
		frappe.db.delete("HR Holiday", {"holiday_date": ["between", [date(2027, 1, 1), date(2027, 1, 31)]]})
		clear_calendar_cache()
		self.addCleanup(clear_calendar_cache)
		# Every working day of the month is present, so only the days off matter here.
		present = patch("volunteering.volunteering.payroll_attendance._automatic_unpaid", return_value=0)
		present.start()
		self.addCleanup(present.stop)

	def log(self, day, hours):
		frappe.set_user(self.staff)
		return logs.save_work_log({"date": str(day), "items": [
			{"task_title": "Event day", "description": "Ran the food distribution stall.", "time_spent_hours": hours}]}, 1)["log"]

	def review(self, row, user=None):
		frappe.set_user(user or self.manager)
		return logs.review_work_log(row["name"], row["modified"])["log"]

	def decide(self, row, decision="Approved", reason="", user=None):
		frappe.set_user(user or self.hr)
		return extra.decide_day_off_pay(row["name"], row["modified"], decision, reason)["log"]

	def approved(self, day, hours):
		return self.decide(self.review(self.log(day, hours)))

	def double_pay(self, slip):
		return [row["amount"] for row in slip["earnings"] if row["component"] == extra.COMPONENT]

	def recalculate(self, slip):
		current = slips.get_salary_slip(self.employee, slip["name"])
		return slips.recalculate_salary_slip(self.employee, slip["name"], current["modified"])

	def queue(self, user):
		frappe.set_user(user)
		return [row for row in team_time.get_logs_to_review()["rows"] if row["employee"] == self.employee]

	def test_manager_then_hr_then_salary(self):
		slip = self.draft()
		row = self.log(SUNDAY, 3)
		self.assertEqual((row["day_off"]["kind"], row["day_off"]["state"], row["day_off"]["amount"]), ("Weekly off", "With manager", None))
		with self.assertRaisesRegex(frappe.ValidationError, "manager must review"):
			self.decide(row)
		self.assertEqual([(item["to_pay"], item["day_off"]) for item in self.queue(self.manager)], [(False, "Weekly off")])
		row = self.review(row)
		self.assertEqual((row["status"], row["day_off"]["state"], row["day_off"]["amount"], row["day_off"]["can_decide"]), ("Reviewed", "With HR", None, False))
		self.assertEqual(self.queue(self.manager), [])
		self.assertEqual([item["to_pay"] for item in self.queue(self.hr)], [True])
		self.assertIn("decide the double pay", frappe.get_all("Notification Log", filters={"for_user": self.hr, "document_name": row["name"]}, pluck="subject")[0])
		with self.assertRaises(frappe.PermissionError):
			self.decide(row, user=self.manager)
		with self.assertRaises(frappe.PermissionError):
			self.decide(row, user=self.staff)
		row = self.decide(row)
		pay = flt(20000 / 26 / 6 * 2 * 3, 2)
		self.assertEqual((row["day_off"]["state"], row["day_off"]["amount"], row["status"]), ("Approved", pay, "Reviewed"))
		self.assertEqual(self.queue(self.hr), [])
		current = slips.get_salary_slip(self.employee, slip["name"])
		self.assertTrue(current["needs_recalculation"])
		for _again in range(2):
			slip = self.recalculate(slip)
			self.assertEqual((self.double_pay(slip), slip["needs_recalculation"], slip["net_pay"]), ([pay], False, 20000 + pay))
		self.assertEqual(slip["accounting"]["problems"], [])
		done = self.submit(slip)
		self.assertEqual(self.ledger(done["accounting"]["journal_entry"])[self.expense].debit, 20000 + pay)
		with self.assertRaises(frappe.ValidationError):
			self.decide(row, "Declined", REASON)

	def test_a_paid_holiday_pays_double_for_a_full_day_whatever_the_hours(self):
		add_holiday(HOLIDAY)
		self.approved(HOLIDAY, 1)
		self.approved(SUNDAY, 8)
		slip = self.draft()
		self.assertEqual([(row["kind"], row["amount"]) for row in slip["day_off_work"]],
			[("Weekly off", flt(20000 / 26 / 6 * 16, 2)), ("Paid holiday", flt(20000 / 26 * 2, 2))])
		self.assertEqual(self.double_pay(slip), [flt(flt(20000 / 26 / 6 * 16, 2) + flt(20000 / 26 * 2, 2), 2)])

	def test_undecided_work_holds_the_salary_and_declined_work_is_not_paid(self):
		row = self.log(SUNDAY, 6)
		slip = self.draft()
		self.assertEqual(self.double_pay(slip), [])
		with self.assertRaisesRegex(frappe.ValidationError, "waiting for approval"):
			self.submit(slip)
		row = self.review(row)
		with self.assertRaisesRegex(frappe.ValidationError, "waiting for approval"):
			frappe.set_user(self.hr)
			self.submit(slips.get_salary_slip(self.employee, slip["name"]))
		with self.assertRaises(frappe.ValidationError):
			self.decide(row, "Declined")
		row = self.decide(row, "Declined", REASON)
		self.assertEqual((row["day_off"]["state"], row["day_off"]["reason"]), ("Declined", REASON))
		done = self.submit(slips.get_salary_slip(self.employee, slip["name"]))
		self.assertEqual((done["docstatus"], done["net_pay"]), (1, 20000))

	def test_a_swap_moves_the_day_that_earns_double_pay(self):
		saturday = SUNDAY - timedelta(days=1)
		swap(self.employee, SUNDAY, saturday)
		self.assertIsNone(self.log(SUNDAY, 6)["day_off"])
		self.assertEqual(self.log(saturday, 6)["day_off"]["kind"], "Weekly off")

	def test_gross_pay_includes_regular_monthly_earnings_only(self):
		frappe.set_user(self.hr)
		earning = resources.create_payroll_component(f"Allowance {uuid.uuid4().hex[:8]}", "Earning", self.expense)["name"]
		self.approved(SUNDAY, 6)
		slip = self.draft(rows=[{"component": earning, "schedule": "Monthly", "amount": 6000},
			{"component": earning, "schedule": "One-time", "amount": 5000, "month": self.month}])
		self.assertEqual(self.double_pay(slip), [2000])

	def hourly_draft(self, basic, hours):
		frappe.set_user(self.hr)
		earning = resources.create_payroll_component(f"Hourly {uuid.uuid4().hex[:8]}", "Earning", self.expense)["name"]
		slips.save_home_payroll_ledgers(self.expense, self.payable, "Set ledgers for the hourly pay test")
		resources.save_payroll_profile({"employee": self.employee, "effective_from": "2027-01-01", "monthly_basic": basic, "payroll_state": "Maharashtra",
			"basic_component": "Basic", "payroll_rows": [{"component": earning, "schedule": "Hourly", "amount": 150, "hours": hours, "month": self.month}]},
			"Enter hourly pay for the test")
		return slips.generate_salary_slip(self.employee, self.month)["slip"]

	def test_hourly_staff_get_their_usual_rate_on_any_day(self):
		add_holiday(HOLIDAY)
		slip = self.hourly_draft(0, 20)
		off, holiday = self.log(SUNDAY, 3), self.log(HOLIDAY, 2)
		self.assertEqual((off["day_off"]["kind"], off["day_off"]["state"]), ("Weekly off", extra.HOURLY))
		self.assertTrue(self.queue(self.manager), "The manager still reviews the log.")
		for row in (off, holiday):
			row = self.review(row)
			self.assertFalse(frappe.db.exists("Notification Log", {"for_user": self.hr, "document_name": row["name"]}))
		self.assertEqual(self.queue(self.hr), [])
		with self.assertRaisesRegex(frappe.ValidationError, "usual rate on any day"):
			self.decide(row)
		frappe.set_user(self.staff)
		self.assertEqual(next(day for day in my_time.get_my_month("2027-01")["days"] if day["date"] == str(SUNDAY))["extra_pay"], extra.HOURLY)
		frappe.set_user(self.hr)
		slip = slips.get_salary_slip(self.employee, slip["name"])
		self.assertEqual([(row["state"], row["amount"]) for row in slip["day_off_work"]], [(extra.HOURLY, None)] * 2)
		self.assertEqual((self.double_pay(slip), slip["needs_recalculation"]), ([], False))
		self.assertEqual(self.submit(slip)["net_pay"], 3000, "150 an hour for the 20 hours HR entered, on any day.")

	def test_a_monthly_salary_with_hourly_pay_doubles_only_the_salary(self):
		self.hourly_draft(20000, 10)
		self.assertEqual(self.approved(SUNDAY, 3)["day_off"]["amount"], flt(20000 / 26 / 6 * 2 * 3, 2))

	def test_ordinary_days_and_earlier_days_off_earn_nothing(self):
		self.assertIsNone(self.log(SUNDAY + timedelta(days=1), 6)["day_off"])
		self.assertEqual(extra.day_off(self.employee, date(2026, 12, 27)), "")
		self.assertEqual(extra.day_off(self.employee, date(2027, 1, 3)), "Weekly off")

	def test_unsalaried_staff_earn_no_double_pay(self):
		with patch.object(extra, "applies_to_employee", return_value=False):
			self.assertIsNone(self.log(SUNDAY, 6)["day_off"])

	def test_hr_cannot_decide_their_own_and_nobody_can_enter_a_decision_with_the_log(self):
		row = self.review(self.log(SUNDAY, 6))
		frappe.db.set_value("Employee", self.employee, "user_id", self.hr, update_modified=False)
		with self.assertRaises(frappe.PermissionError):
			self.decide(row)
		frappe.db.set_value("Employee", self.employee, "user_id", self.staff, update_modified=False)
		frappe.set_user(self.staff)
		forged = frappe.get_doc({"doctype": "Daily Work Log", "employee": self.employee, "date": date(2027, 1, 17), "day_off_decision": "Approved",
			"items": [{"task_title": "Event day", "description": "Ran the food distribution stall.", "time_spent_hours": 6}]}).insert()
		forged.day_off_decision = "Approved"
		forged.submit()
		self.assertFalse(frappe.db.get_value("Daily Work Log", forged.name, "day_off_decision"))
		with self.assertRaises(frappe.PermissionError):
			self.decide(row, user=self.staff)

	def test_my_time_shows_where_the_extra_pay_stands(self):
		state = lambda: next(row for row in my_time.get_my_month("2027-01")["days"] if row["date"] == str(SUNDAY))["extra_pay"]
		row = self.log(SUNDAY, 6)
		self.assertEqual(state(), "With manager")
		row = self.decide(self.review(row))
		frappe.set_user(self.staff)
		self.assertEqual(state(), "Approved")
		self.assertIsNone(logs.get_work_log(row["name"])["log"]["day_off"]["amount"])


class TestRestDays(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		department = get_or_create_department("Rest Day Test")
		cls.staff = get_or_create_user("restday.staff@example.com", ["Employee"])
		cls.manager = get_or_create_user("restday.manager@example.com", ["Employee", "Leave Approver"])
		cls.boss = get_or_create_employee(cls.manager, department, "Rest Day Manager")
		cls.employee = get_or_create_employee(cls.staff, department, "Rest Day Staff")

	def setUp(self):
		today = on_date("2027-01-12 10:00:00")
		today.start()
		self.addCleanup(today.stop)
		super().setUp()
		frappe.set_user("Administrator")
		frappe.db.savepoint("rest_days")
		self.addCleanup(self.rollback)
		clear_calendar_cache()
		frappe.db.set_value("Employee", self.employee, {"company": COMPANY, "reports_to": self.boss, "leave_approver": self.manager,
			"status": "Active", "date_of_joining": date(2026, 1, 1), "relieving_date": None})
		for doctype in ("Leave Application", "Leave Allocation", "Leave Adjustment", "Leave Ledger Entry", "HR Leave Posting", "Compensatory Leave Use",
			"Staff Time Request", "Daily Work Log", "Attendance", "Employee Work Leave Requirement"):
			frappe.db.delete(doctype, {"employee": self.employee})
		balances.sync_leave_masters()

	def rollback(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="rest_days")
		clear_calendar_cache()

	def ask(self, day, kind="Compensatory Credit"):
		frappe.set_user(self.staff)
		return portal.submit_time_request({"type": kind, "from_date": str(day), "to_date": str(day), "reason": "Rest day for running the weekend event."}, uuid.uuid4().hex)

	def approve(self, row):
		frappe.set_user(self.manager)
		return portal.decide_time_request(row["doctype"], row["name"], "approve", row["modified"])

	def work(self, day, hours=1):
		frappe.set_user(self.staff)
		return logs.save_work_log({"date": str(day), "items": [
			{"task_title": "Event day", "description": "Ran the food distribution stall.", "time_spent_hours": hours}]}, 1)["log"]

	def december_credit(self):
		self.work(date(2026, 12, 27), 6)
		self.approve(self.ask(date(2026, 12, 27)))

	def check_one_credit_was_carried_and_spent(self):
		frappe.set_user("Administrator")
		balances.process_employee_leave(self.employee)
		balances.process_employee_leave(self.employee)
		carried = frappe.get_all("HR Leave Posting", {"employee": self.employee, "leave_type": balances.COMP, "source": "Carry forward"}, pluck="days")
		self.assertEqual(carried, [1])
		self.assertEqual(balances.leave_balance(self.employee, balances.COMP, date(2027, 1, 31)), 0)
		with self.assertRaisesRegex(frappe.ValidationError, "Insufficient leave balance"):
			self.ask(date(2027, 1, 15), "Compensatory Leave")

	def test_a_december_credit_can_be_used_in_january(self):
		with on_date("2026-12-30 10:00:00"):
			self.december_credit()
		self.assertEqual(self.approve(self.ask(date(2027, 1, 14), "Compensatory Leave"))["status"], "Approved")
		self.check_one_credit_was_carried_and_spent()

	def test_a_january_rest_day_can_be_asked_for_in_december(self):
		with on_date("2026-12-30 10:00:00"):
			self.december_credit()
			leave = self.ask(date(2027, 1, 14), "Compensatory Leave")
			self.assertEqual(self.approve(leave)["status"], "Approved")
			with self.assertRaisesRegex(frappe.ValidationError, "compensatory credit"):
				self.ask(date(2027, 1, 15), "Compensatory Leave")
		self.check_one_credit_was_carried_and_spent()

	def test_a_short_sunday_earns_a_full_rest_day_within_the_next_week(self):
		with self.assertRaises(frappe.ValidationError):
			self.ask(SUNDAY)
		self.work(SUNDAY)
		row = self.ask(SUNDAY)
		self.assertEqual((row["days"], getdate(row["valid_until"]), row["requires_hr"]), (1, SUNDAY + timedelta(days=7), False))
		self.approve(row)
		with self.assertRaisesRegex(frappe.ValidationError, "compensatory credit"):
			self.ask(date(2027, 1, 18), "Compensatory Leave")
		leave = self.ask(date(2027, 1, 16), "Compensatory Leave")
		self.assertEqual(self.approve(leave)["status"], "Approved")

	def test_the_rest_day_can_come_first(self):
		coming, rest = date(2027, 1, 17), date(2027, 1, 14)
		with self.assertRaisesRegex(frappe.ValidationError, "up to a week before"):
			self.ask(date(2027, 1, 24))
		with self.assertRaises(frappe.ValidationError):
			self.ask(date(2027, 1, 15))
		self.approve(self.ask(coming))
		self.assertEqual(self.approve(self.ask(rest, "Compensatory Leave"))["status"], "Approved")
		slip = frappe._dict(employee=self.employee, company=COMPANY, payroll_frequency="Monthly", start_date=date(2027, 1, 1), end_date=date(2027, 1, 31))
		with self.assertRaisesRegex(frappe.ValidationError, "rest day was taken"):
			extra.hold_salary(slip)
		with on_date("2027-01-18 10:00:00"):
			self.work(coming)
		with patch.object(extra, "slip_work", return_value=[]):
			extra.hold_salary(slip)

	def test_holiday_work_keeps_two_months(self):
		add_holiday(date(2027, 1, 11))
		self.work(date(2027, 1, 11))
		row = self.ask(date(2027, 1, 11))
		self.assertEqual((row["days"], getdate(row["valid_until"])), (1, date(2027, 3, 11)))
		self.approve(row)
		self.assertEqual(self.ask(date(2027, 2, 24), "Compensatory Leave")["status"], "Open")

	def test_a_rest_day_asked_for_in_december_counts_in_january(self):
		with on_date("2026-12-29 10:00:00"):
			clear_calendar_cache()
			self.approve(self.ask(date(2027, 1, 3)))
		posting = frappe.db.get_value("HR Leave Posting", {"employee": self.employee, "source": "Compensatory credit"}, ["posting_date", "days"], as_dict=True)
		self.assertEqual((posting.posting_date, posting.days), (date(2027, 1, 1), 1))

	def test_my_time_offers_the_rest_day_for_the_coming_weekly_off(self):
		frappe.set_user(self.staff)
		self.assertEqual([row["date"] for row in my_time.get_my_month("2027-01")["days"] if row["can_ask_rest"]], ["2027-01-17"])
