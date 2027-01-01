"""Earned leave paid out: above the limit, on request and on leaving, then through the salary slip."""

import uuid
from unittest.mock import patch

import frappe
from frappe.utils import flt

from volunteering.volunteering import home_service
from volunteering.volunteering import hr_leave_balances as balances
from volunteering.volunteering import hr_policy as policy
from volunteering.volunteering import leave_payouts as payouts
from volunteering.volunteering import salary_payments_portal as payments
from volunteering.volunteering import salary_slips_portal as slips, statutory_forms
from volunteering.volunteering.employee_calendars import sync_employee_calendar
from volunteering.volunteering.test_day_off_pay import on_date
from volunteering.volunteering import test_leave_policy_2027 as policy_tests
from volunteering.volunteering.test_salary_accounting import SalaryCase
from volunteering.volunteering.time_leave_portal import leave_units

EARNED, CASUAL = balances.PAID, balances.CASUAL
NOTE = "Checked with the accounts team"
RESIGNED, RETIRED = payouts.LEAVING_REASONS[:2]


class PayoutCase(policy_tests.TestLeavePolicy2027):
	def setUp(self):
		super().setUp()
		frappe.db.delete(payouts.DOCTYPE, {"employee": self.employee})
		frappe.db.set_value("Employee", self.employee, {"relieving_date": None, "status": "Active"})

	def on(self, day):
		super().on(day)
		part = patch.object(payouts, "nowdate", return_value=str(day))
		self.clock.append(part)
		part.start()
		self.addCleanup(self._stop, part)

	def hr_view(self):
		frappe.set_user(self.hr)
		return payouts.get_leave_payouts(self.employee)

	def only(self, view=None):
		rows = [row for row in (view or self.hr_view())["payouts"] if row["status"] != "Cancelled"]
		self.assertEqual(len(rows), 1)
		return rows[0]

	def request(self, days):
		frappe.set_user(self.staff)
		return payouts.ask_leave_payout(days)["payouts"][0]

	def leave_on(self, day):
		frappe.db.set_value("Employee", self.employee, {"relieving_date": day, "status": "Left"})
		plan = self.hr_view()["settlement"]
		return plan

	def settle(self, plan, reason=RESIGNED, rate=1000):
		frappe.set_user(self.hr)
		return payouts.settle_leave(self.employee, plan["leaving_on"], plan["payable"], reason, rate)

	def waiting(self, user=None):
		return [row["subtitle"] for row in payouts.waiting_for_hr(user or self.hr) if row["route"].endswith(f"{self.employee}?tab=leave")]


# The inherited policy tests already run in their own module.
for name in dir(policy_tests.TestLeavePolicy2027):
	if name.startswith("test_"):
		setattr(PayoutCase, name, None)


class TestLeavePayouts(PayoutCase):
	def test_an_opening_balance_above_45_becomes_one_payout_on_1_january(self):
		self.on("2026-12-24")
		self.enter(52.5)
		self.assertEqual(self.hr_view()["payouts"], [], "Nothing is paid before the policy starts.")
		self.assertEqual(self.credit("2027-01-01")[0], 50)
		balances.ensure_current_balance(self.employee)
		row = self.only()
		self.assertEqual((row["kind"], row["days"], row["status"], row["needs_rate"], row["leave_date"]), ("Opening balance", 7.5, "To pay", True, "2027-01-01"))
		self.assertEqual(self.waiting(), ["Enter the daily rate for 7.5 days of leave"])
		row = self.only(payouts.set_leave_payout_rate(row["name"], row["modified"], 1100))
		self.assertEqual((row["amount"], self.waiting()), (8250, []))
		self.assertEqual(self.enter(52.5, 1200)["opening"]["payout_amount"], 9000)
		self.assertEqual(self.only()["amount"], 9000, "A rate changed in Opening balances reaches the payout.")
		row = self.only()
		row = self.only(payouts.mark_leave_payout_paid(row["name"], row["modified"], "2027-01-01", NOTE))
		self.assertEqual((row["status"], row["paid_on"].isoformat()), ("Paid", "2027-01-01"))
		with self.assertRaisesRegex(frappe.ValidationError, "already paid"):
			self.enter(52.5, 1300)

	def test_a_year_end_balance_above_45_is_paid_out_not_lost(self):
		self.on("2026-12-24")
		self.enter(40)
		self.assertEqual(self.credit("2027-12-31")[0], 60)
		self.assertEqual(self.credit("2028-01-01")[0], 50)
		row = self.only()
		self.assertEqual((row["kind"], row["days"], row["leave_date"], row["needs_rate"]), ("Year end", 15, "2028-01-01", True))

	def test_an_employee_can_ask_only_for_days_above_30(self):
		self.on("2026-12-24")
		self.enter(28)
		self.assertEqual(self.credit("2027-01-05")[0], 33)
		frappe.set_user(self.staff)
		self.assertEqual(payouts.get_my_leave_payouts()["payable_days"], 3)
		for wrong in (3.25, 0, -1, 1.1, float("nan")):
			with self.assertRaises(frappe.ValidationError):
				payouts.ask_leave_payout(wrong)
		row = self.request(2.5)
		self.assertEqual((row["status"], self.earned("2027-01-05")), ("Requested", 33))
		with self.assertRaisesRegex(frappe.ValidationError, "still waiting"):
			payouts.ask_leave_payout(1)
		self.assertEqual(self.waiting(), ["Asked to be paid for 2.5 days of leave"])
		with self.assertRaises(frappe.PermissionError):
			payouts.decide_leave_payout(row["name"], row["modified"], "Approved", 900)
		frappe.set_user(self.manager)
		with self.assertRaises(frappe.PermissionError):
			payouts.get_leave_payouts(self.employee)
		row = self.only()
		with self.assertRaisesRegex(frappe.ValidationError, "average daily rate"):
			payouts.decide_leave_payout(row["name"], row["modified"], "Approved", 0)
		row = self.only(payouts.decide_leave_payout(row["name"], row["modified"], "Approved", 900))
		self.assertEqual((row["status"], row["amount"], self.earned("2027-01-05")), ("To pay", 2250, 30.5))
		self.assertTrue(frappe.db.exists("Notification Log", {"for_user": self.staff, "document_name": row["name"]}))
		with self.assertRaises(frappe.ValidationError):
			payouts.decide_leave_payout(row["name"], row["modified"], "Approved", 900)
		payouts.undo_leave_payout(row["name"], row["modified"], NOTE)
		self.assertEqual((self.earned("2027-01-05"), self.hr_view()["payouts"][0]["status"]), (33, "Cancelled"))

	def test_declined_and_withdrawn_requests_leave_the_balance_alone(self):
		self.on("2026-12-24")
		self.enter(40)
		self.credit("2027-01-05")
		self.request(5)
		row = self.only()
		payouts.decide_leave_payout(row["name"], row["modified"], "Declined", 0, NOTE)
		frappe.set_user(self.staff)
		payouts.withdraw_leave_payout(self.request(5)["name"])
		self.assertEqual(self.earned("2027-01-05"), 45)

	def test_leave_already_agreed_is_not_paid_out(self):
		self.on("2026-12-24")
		self.enter(40)
		self.credit("2027-01-05")
		# 43 days from February leave 2 of 45, plus nothing until April.
		self.insert_leave("2027-02-01", "2027-03-22", 43)
		frappe.set_user(self.staff)
		self.assertEqual(payouts.get_my_leave_payouts()["payable_days"], 2)

	def test_hr_who_are_employees_themselves_can_approve_and_settle(self):
		self.on("2026-12-24")
		self.enter(40)
		self.credit("2027-02-14")
		# Linking a user to an employee record limits them to that record in HRMS.
		own = frappe.db.get_value("Employee", {"name": ["!=", self.employee], "status": "Active"}, "name")
		frappe.get_doc({"doctype": "User Permission", "user": self.hr, "allow": "Employee", "for_value": own, "apply_to_all_doctypes": 1}).insert(ignore_permissions=True)
		self.request(5)
		row = self.only()
		self.only(payouts.decide_leave_payout(row["name"], row["modified"], "Approved", 900))
		self.assertEqual(self.earned("2027-02-14"), 40)
		self.on("2027-02-15")
		self.settle(self.leave_on("2027-02-15"))
		self.assertEqual(self.earned("2027-02-15"), 0)

	def test_nobody_handles_their_own_payout(self):
		self.on("2027-01-05")
		frappe.db.set_value("Employee", self.employee, "user_id", self.hr)
		self.addCleanup(frappe.db.set_value, "Employee", self.employee, "user_id", self.staff)
		self.assertTrue(self.hr_view()["own"])
		with self.assertRaisesRegex(frappe.PermissionError, "your own leave payout"):
			payouts.settle_leave(self.employee, "2027-01-05", 0, RESIGNED, 0)

	def test_leaving_cancels_unearned_leave_and_pays_the_rest(self):
		self.on("2026-12-24")
		self.enter(10)
		self.credit("2027-02-14")
		plan = self.leave_on("2027-02-14")
		# 45 of the quarter's 90 days: half of 5 days is earned.
		self.assertEqual((plan["balance"], plan["unearned"], plan["payable"], plan["casual"]), (15, 2.5, 12.5, 2.5))
		self.assertEqual(self.waiting()[0][:12], "Settle leave")
		self.assertEqual(plan["due_on"][RESIGNED], "2027-02-16", "Monday and Tuesday after a Sunday.")
		self.assertEqual(plan["due_on"][RETIRED], "2027-04-14")
		with self.assertRaisesRegex(frappe.ValidationError, "balance changed"):
			payouts.settle_leave(self.employee, "2027-02-14", 15, RESIGNED, 1000)
		with self.assertRaisesRegex(frappe.ValidationError, "average daily rate"):
			self.settle(plan, rate=0)
		row = self.only(self.settle(plan))
		self.assertEqual((row["kind"], row["days"], row["amount"], row["unearned_days"], str(row["due_on"])), ("Leaving", 12.5, 12500, 2.5, "2027-02-16"))
		self.assertEqual((self.earned("2027-02-14"), self.casual("2027-02-14"), self.waiting()), (0, 0, []))
		with self.assertRaisesRegex(frappe.ValidationError, "already settled"):
			self.settle(plan)
		self.on("2027-02-17")
		self.assertEqual(self.waiting()[0][:22], "Leaving settlement was")
		payouts.undo_leave_payout(row["name"], row["modified"], NOTE)
		self.assertEqual((self.earned("2027-02-17"), self.casual("2027-02-17")), (15, 2.5))
		self.assertEqual(self.hr_view()["settlement"]["payable"], 12.5)

	def test_a_changed_leaving_date_is_settled_again_in_full(self):
		self.on("2026-12-24")
		self.enter(10)
		self.credit("2027-02-14")
		row = self.only(self.settle(self.leave_on("2027-02-14")))
		row = self.only(payouts.mark_leave_payout_paid(row["name"], row["modified"], "2027-02-14", NOTE))
		self.on("2027-03-31")
		self.assertTrue(self.leave_on("2027-03-31")["date_changed"])
		row = self.only(payouts.undo_leave_payout(row["name"], row["modified"], NOTE))
		self.assertEqual((row["status"], row["paid_on"]), ("To pay", None))
		again = payouts.undo_leave_payout(row["name"], row["modified"], NOTE)["settlement"]
		self.assertEqual((again["settled"], again["unearned"], again["payable"]), (False, 0, 15))

	def test_leaving_never_recovers_leave_already_used(self):
		self.on("2026-12-24")
		self.enter(0)
		self.credit("2027-01-20")
		sync_employee_calendar(self.employee, 2027)
		days = [day for day, _units in leave_units(self.employee, "2027-01-04", "2027-01-15")][:4]
		for day in days:
			self.insert_leave(day, day, 1)
		plan = self.leave_on("2027-01-20")
		# Only 1 of 5 days is left, though 3.75 of the credit is unearned.
		self.assertEqual((plan["balance"], plan["unearned"], plan["payable"]), (1, 1, 0))
		row = self.only(self.settle(plan, rate=0))
		self.assertEqual((row["status"], row["amount"], self.earned("2027-01-20"), self.waiting()), ("Nothing to pay", 0, 0, []))

	def test_credits_after_the_leaving_date_are_not_paid(self):
		self.on("2026-12-24")
		self.enter(10)
		self.assertEqual(self.credit("2027-04-02")[0], 20)
		plan = self.leave_on("2027-03-31")
		self.assertEqual((plan["balance"], plan["unearned"], plan["payable"]), (15, 0, 15))
		self.settle(plan)
		self.assertEqual((self.earned("2027-04-02"), self.casual("2027-04-02")), (0, 0))
		balances.ensure_current_balance(self.employee, "2027-07-05")
		self.assertEqual(self.earned("2027-07-05"), 0)

	def test_a_past_year_can_be_opened_without_taking_back_the_carry_forward(self):
		self.on("2026-12-24")
		self.enter(20)
		self.credit("2027-12-31")
		self.assertEqual(self.credit("2028-01-03")[0], 45)
		balances.ensure_current_balance(self.employee, "2027-12-31")
		self.assertEqual((self.earned("2028-01-03"), self.earned("2027-12-31")), (45, 40))

	def test_a_payout_approved_after_the_leaving_date_is_undone_first(self):
		self.on("2026-12-24")
		self.enter(40)
		self.credit("2027-01-20")
		self.request(5)
		row = self.only()
		row = self.only(payouts.decide_leave_payout(row["name"], row["modified"], "Approved", 900))
		self.assertIn("payout approved after", self.leave_on("2027-01-15")["problem"])
		payouts.undo_leave_payout(row["name"], row["modified"], NOTE)
		self.assertEqual(self.hr_view()["settlement"]["problem"], "")

	def test_a_joiner_earns_from_the_start_of_their_joining_month(self):
		self.join("2027-02-20")
		self.credit("2027-02-28")
		plan = self.leave_on("2027-02-28")
		# 28 of 59 days of a 4-day credit, rounded up to a quarter day.
		self.assertEqual((plan["balance"], plan["unearned"], plan["payable"]), (4, 2, 2))

	def test_leaving_waits_for_the_date_the_opening_balance_and_open_leave(self):
		self.credit("2027-01-05")
		self.assertIn("settle the leave from", self.leave_on("2027-01-10")["problem"])
		self.assertIn("opening balance", self.leave_on("2027-01-05")["problem"])
		self.enter(5)
		self.insert_leave("2027-01-11", "2027-01-12", 2)
		self.assertIn("Cancel their approved leave", self.leave_on("2027-01-05")["problem"])
		self.assertIsNone(self.leave_on("2026-12-20"), "Leaving before the policy began is not settled here.")

	def test_leaving_in_december_but_settled_in_january_is_paid_once(self):
		self.on("2026-12-24")
		self.enter(45)
		self.credit("2027-12-31")
		self.credit("2028-01-03")
		self.assertEqual(self.only()["kind"], "Year end")
		plan = self.leave_on("2027-12-31")
		self.assertEqual((plan["balance"], plan["payable"]), (65, 65))
		row = self.only(self.settle(plan))
		self.assertEqual((row["kind"], row["days"], self.earned("2028-01-03"), self.casual("2028-01-03")), ("Leaving", 65, 0, 0))

	def test_payouts_reach_the_waiting_list_and_only_hr(self):
		self.on("2026-12-24")
		self.enter(50)
		self.credit("2027-01-01")
		with patch.object(home_service, "INBOX_CAP", 1000):
			self.assertTrue([row for row in home_service._approver_inbox(self.hr, None) if row["kind"] == "Leave payout" and self.employee in row["route"]])
		self.assertEqual(self.waiting(self.manager), [])

	def test_records_change_only_through_home(self):
		self.on("2026-12-24")
		self.enter(50)
		self.credit("2027-01-01")
		doc = frappe.get_doc(payouts.DOCTYPE, self.only()["name"])
		doc.amount = 1
		with self.assertRaises(frappe.PermissionError):
			doc.save(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			doc.delete(ignore_permissions=True)


class TestLeavePayoutSalary(SalaryCase):
	def setUp(self):
		today = on_date("2027-02-02 10:00:00")
		today.start()
		self.addCleanup(today.stop)
		super().setUp()
		frappe.db.delete(payouts.DOCTYPE, {"employee": self.employee})

	def owe(self, days, rate, day="2027-01-10", kind="Requested"):
		return payouts._new(self.employee, kind, day, days, uuid.uuid4().hex, rate=rate).name

	def paid(self, slip):
		return [row["amount"] for row in slip["earnings"] if row["component"] == payouts.COMPONENT]

	def again(self, slip):
		current = slips.get_salary_slip(self.employee, slip["name"])
		return slips.recalculate_salary_slip(self.employee, slip["name"], current["modified"])

	def state(self, name):
		return tuple(frappe.db.get_value(payouts.DOCTYPE, name, ["status", "salary_slip"]))

	def test_the_slip_pays_once_posts_to_accounts_and_gives_back_on_cancel(self):
		slip = self.draft()
		one, later = self.owe(2.5, 900), self.owe(1, 900, "2027-02-01")
		self.assertTrue(slips.get_salary_slip(self.employee, slip["name"])["needs_recalculation"])
		with self.assertRaisesRegex(frappe.ValidationError, "out of date|changed"):
			self.submit(slips.get_salary_slip(self.employee, slip["name"]))
		slip = self.again(self.again(slip))
		self.assertEqual((self.paid(slip), slip["net_pay"], slip["needs_recalculation"]), ([2250], 22250, False))
		done = self.submit(slip)
		self.assertEqual(self.ledger(done["accounting"]["journal_entry"])[self.expense].debit, 22250)
		self.assertEqual((self.state(one), self.state(later)), (("In salary slip", slip["name"]), ("To pay", None)))
		self.assertEqual([row["days"] for row in done["leave_payouts"]], [2.5])
		frappe.set_user(self.hr)
		with self.assertRaisesRegex(frappe.ValidationError, "Cancel that slip first"):
			payouts.undo_leave_payout(one, str(frappe.db.get_value(payouts.DOCTYPE, one, "modified")), NOTE)
		frappe.set_user("Administrator")
		frappe.get_doc("Salary Slip", slip["name"]).cancel()
		self.assertEqual(self.state(one), ("To pay", None))

	def test_it_is_paid_only_once_accounts_has_paid_the_whole_salary(self):
		name, cash = self.owe(2.5, 900), self.account("Asset", "Cash")
		slip = self.submit(self.draft())

		def shown():
			frappe.set_user(self.hr)
			row = next(row for row in payouts.get_leave_payouts(self.employee)["payouts"] if row["name"] == name)
			book = str(statutory_forms.leave_book(self.employee, 2027))
			self.assertEqual("not yet paid" in book, row["status"] != "Paid")
			return row["status"], row["paid_on"] and str(row["paid_on"])

		def pay(owed, amount, day):
			frappe.set_user(self.accounts)
			return payments.pay_salary(slip["name"], owed, {"amount": amount, "paid_from": cash, "posting_date": day})["payment_entry"]

		self.assertEqual(shown(), ("In salary slip", None))
		pay(22250, 22000, "2027-02-01")
		self.assertEqual(shown(), ("In salary slip", None), "Part of the salary is still owed.")
		last = pay(250, 250, "2027-02-02")
		self.assertEqual(shown(), ("Paid", "2027-02-02"))
		frappe.set_user("Administrator")
		frappe.get_doc("Payment Entry", last).cancel()
		self.assertEqual(shown(), ("In salary slip", None), "A cancelled payment is owed again.")

	def test_a_missing_rate_stops_the_salary(self):
		self.owe(2.5, 0)
		slip = self.draft()
		with self.assertRaisesRegex(frappe.ValidationError, "daily rate"):
			self.submit(slip)

	def test_a_payout_paid_separately_is_not_paid_again(self):
		name = self.owe(2.5, 900)
		slip = self.draft()
		self.assertEqual(self.paid(slip), [2250])
		payouts.mark_leave_payout_paid(name, str(frappe.db.get_value(payouts.DOCTYPE, name, "modified")), "2027-02-01", NOTE)
		slip = self.again(slip)
		self.assertEqual((self.paid(slip), slip["net_pay"]), ([], 20000))

	def test_the_final_slip_can_be_made_after_someone_is_marked_left(self):
		first = self.draft()
		frappe.delete_doc("Salary Slip", first["name"], force=True, ignore_permissions=True)
		frappe.db.set_value("Employee", self.employee, {"status": "Left", "relieving_date": "2027-01-15"})
		frappe.clear_document_cache("Employee", self.employee)
		self.addCleanup(frappe.clear_document_cache, "Employee", self.employee)
		self.owe(4, 1000, "2027-01-15", "Leaving")
		slip = slips.generate_salary_slip(self.employee, self.month)["slip"]
		self.assertEqual((slip["payment_days"], self.paid(slip), slip["net_pay"]), (15, [4000], flt(20000 * 15 / 31 + 4000, 2)))
		with self.assertRaisesRegex(frappe.ValidationError, "active for this payroll month"):
			slips.generate_salary_slip(self.employee, "2027-02")
