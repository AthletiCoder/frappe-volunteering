"""Leave from January 2027: fixed-date credits, HR's opening balances, paid/unpaid splits and the yearly holiday list."""

import uuid
from datetime import date, timedelta
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate

from volunteering.volunteering import hr_leave_balances as balances
from volunteering.volunteering import hr_leave_opening as opening
from volunteering.volunteering import hr_policy as policy
from volunteering.volunteering import holiday_calendar as holidays
from volunteering.volunteering import time_leave_portal as portal
from volunteering.volunteering.accounting_test_utils import get_or_create_department, get_or_create_employee, get_or_create_user
from volunteering.volunteering.employee_calendars import clear_calendar_cache

START = date(2027, 1, 1)
EARNED, CASUAL = balances.PAID, balances.CASUAL
REASON = "Family function out of town"


class TestLeavePolicy2027(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		with patch("frappe.core.doctype.user.user.User.password_strength_test"):
			cls.staff = get_or_create_user("leave2027.staff@example.com", ["Employee"])
			cls.manager = get_or_create_user("leave2027.manager@example.com", ["Employee", "Leave Approver"])
			cls.hr = get_or_create_user("leave2027.hr@example.com", ["HR Manager"])
		department = get_or_create_department("Leave 2027")
		manager = get_or_create_employee(cls.manager, department, "Leave 2027 Manager")
		cls.employee = get_or_create_employee(cls.staff, department, "Leave 2027 Staff")
		frappe.db.set_value("Employee", cls.employee, {"reports_to": manager, "leave_approver": cls.manager, "company": "Sevamrita Foundation"})

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		policy.ensure_policy_defaults()
		for doctype in ("Leave Application", "Leave Allocation", "Leave Adjustment", "Leave Ledger Entry", "HR Leave Posting", "HR Leave Opening",
			"Staff Time Request", "Employee Work Leave Requirement", "Attendance", "Daily Work Log"):
			frappe.db.delete(doctype, {"employee": self.employee})
		frappe.db.delete("HR Holiday", {"holiday_date": [">=", START]})
		self.join("2025-06-01")

	def join(self, day):
		frappe.db.set_value("Employee", self.employee, "date_of_joining", day)

	def on(self, day):
		"""Run as if today were ``day``."""
		for part in getattr(self, "clock", ()):
			part.stop()
		modules = ("hr_policy", "hr_leave_balances", "hr_leave_opening", "holiday_calendar", "time_leave_portal", "leave_policy", "hr_resources",
			"hr_special_leave", "employee_calendars", "employee_requirements", "attendance_service", "my_time", "refused_leave", "rest_runs", "team_time", "day_off_pay", "statutory_forms")
		self.clock = [patch(f"volunteering.volunteering.{name}.nowdate", return_value=str(day)) for name in modules
			if hasattr(frappe.get_module(f"volunteering.volunteering.{name}"), "nowdate")]
		self.clock.append(patch("hrms.hr.doctype.leave_application.leave_application.nowdate", return_value=str(day)))
		for part in self.clock:
			part.start()
			self.addCleanup(self._stop, part)
		clear_calendar_cache()
		balances.sync_leave_masters()

	def _stop(self, part):
		try:
			part.stop()
		except RuntimeError:
			pass

	def credit(self, day):
		self.on(day)
		balances.ensure_current_balance(self.employee)
		return self.earned(day), self.casual(day)

	def earned(self, day):
		return balances.leave_balance(self.employee, EARNED, day)

	def casual(self, day):
		return balances.leave_balance(self.employee, CASUAL, day)

	def enter(self, days, rate=0, user=None):
		frappe.set_user(user or self.hr)
		row = next(row for row in opening.get_leave_openings()["rows"] if row["employee"] == self.employee)
		result = opening.save_leave_openings([{"employee": self.employee, "remaining_days": days, "payout_rate": rate,
			"expected_modified": str(row["opening"]["modified"]) if row["opening"] else ""}])
		frappe.set_user("Administrator")
		return next(row for row in result["rows"] if row["employee"] == self.employee)

	def ask(self, first, last, leave_type=EARNED, **extra):
		frappe.set_user(self.staff)
		details = {"type": leave_type, "from_date": first, "to_date": last, "reason": REASON, "category": "Normal", **extra}
		return details, portal.check_leave_balance(details)

	def test_the_policy_is_seeded_once_and_starts_on_1_january(self):
		policy.ensure_leave_policy_2027()
		self.assertEqual(frappe.db.count("HR Policy Revision", {"policy_key": "leave-policy-2027-01-01"}), 1)
		before, after = policy.policy_on("2026-12-31"), policy.policy_on(START)
		self.assertEqual((before["monthly_leave"], before["casual_leave_days"], before["optional_holidays"]), (2.5, 0, 2))
		self.assertEqual([after[key] for key in ("earned_leave_days", "casual_leave_days", "monthly_leave", "carry_forward_days", "optional_holidays", "allow_negative_paid_leave")],
			[20, 10, 0, 45, 0, 0])
		self.assertEqual(after["work_log_days"], before["work_log_days"])
		self.assertEqual(opening.policy_start(), START)

	def test_credits_follow_the_fixed_dates_and_are_given_once(self):
		self.assertEqual(self.credit("2027-01-01"), (5, 2.5))
		self.assertEqual(self.credit("2027-03-31"), (5, 2.5))
		self.assertEqual(self.credit("2027-04-01"), (10, 5))
		self.assertEqual(self.credit("2027-07-01"), (15, 7.5))
		self.assertEqual(self.credit("2027-10-01"), (20, 10))
		balances.ensure_current_balance(self.employee)
		self.assertEqual(self.credit("2027-12-31"), (20, 10))
		self.assertEqual(self.credit("2028-01-01"), (25, 2.5), "Earned leave carries over and casual leave does not.")

	def test_carry_forward_stops_at_45(self):
		self.on("2027-12-31")
		self.enter(40)
		self.assertEqual(self.credit("2027-12-31")[0], 60)
		self.assertEqual(self.credit("2028-01-01")[0], 50)
		self.assertIn("15 days above the 45-day limit", frappe.db.get_value("HR Leave Posting", {"employee": self.employee, "source": "Carry forward", "leave_type": EARNED}, "reason"))

	def test_new_joiners_match_the_policy_examples(self):
		for joined, casual, earned in (("2027-01-15", 2.5, 5), ("2027-02-28", 2, 4), ("2027-03-20", 2, 2), ("2027-04-01", 2.5, 5),
			("2027-08-20", 2, 4), ("2027-10-15", 2.5, 5), ("2027-12-25", 2, 2)):
			self.join(joined)
			rows = balances.scheduled_credits(self.employee, START)
			with self.subTest(joined):
				later = [day for day in ("2027-04-01", "2027-07-01", "2027-10-01") if day > joined]
				self.assertEqual([(str(day), days) for day, kind, days in rows if kind == CASUAL], [(joined, casual), *((day, 2.5) for day in later)])
				self.assertEqual([(str(day), days) for day, kind, days in rows if kind == EARNED], [(joined, earned), *((day, 5) for day in later)])
		self.join("2027-03-20")
		self.assertEqual(self.credit("2027-03-20"), (2, 2))
		self.assertEqual(self.credit("2027-04-01"), (7, 4.5))
		self.assertEqual(self.credit("2028-01-01"), (22, 2.5))

	def test_hr_opening_replaces_the_old_balance(self):
		self.on("2026-12-24")
		balances.ensure_current_balance(self.employee)
		old = self.earned("2026-12-24")
		row = self.enter(12.5)
		self.assertEqual((row["current_balance"], row["added"], row["balance_changed"]), (old, False, False))
		self.assertEqual(self.earned("2026-12-24"), old, "Nothing changes before 1 January.")
		self.assertEqual(self.enter(14)["opening"]["days"], 14, "HR can change it until then.")
		self.assertEqual(self.credit("2027-01-01"), (19, 2.5))
		balances.ensure_current_balance(self.employee)
		self.assertEqual(self.earned("2027-01-01"), 19)
		with self.assertRaisesRegex(frappe.ValidationError, "already in use"):
			self.enter(20)
		frappe.set_user(self.hr)
		balances.adjust_leave_balance(self.employee, -1, REASON, uuid.uuid4().hex)
		balances.adjust_leave_balance(self.employee, 1, REASON, uuid.uuid4().hex, CASUAL)
		self.assertEqual((self.earned("2027-01-01"), self.casual("2027-01-01")), (18, 3.5))

	def test_opening_after_the_start_minus_balances_and_payout(self):
		self.assertEqual(self.credit("2027-01-05"), (5, 2.5))
		self.assertTrue(self.enter(-2)["added"])
		self.assertEqual(self.earned("2027-01-05"), 3)

	def test_leave_above_45_is_paid_out_at_the_rate_hr_enters(self):
		self.on("2026-12-24")
		row = self.enter(52.5, 1100)["opening"]
		self.assertEqual((row["days"], row["paid_out_days"], row["payout_amount"]), (45, 7.5, 8250))
		self.assertEqual(self.credit("2027-01-01")[0], 50)

	def test_an_older_allocation_that_runs_past_january_is_closed(self):
		self.on("2026-12-24")
		doc = frappe.get_doc({"doctype": "Leave Allocation", "employee": self.employee, "leave_type": EARNED, "from_date": "2026-04-01",
			"to_date": "2027-03-31", "new_leaves_allocated": 18, "carry_forward": 0}).insert()
		doc.submit()
		self.assertEqual(self.credit("2026-12-24")[0], 18)
		self.enter(6)
		self.assertEqual(self.credit("2027-01-01"), (11, 2.5))
		self.assertEqual(getdate(frappe.db.get_value("Leave Allocation", doc.name, "to_date")), date(2026, 12, 31))
		self.assertEqual(self.earned("2026-12-31"), 18)

	def test_credits_from_the_old_rules_are_replaced_when_the_update_is_late(self):
		self.on("2027-01-03")
		balances.ensure_allocation(self.employee, EARNED, START)
		balances.post_leave(self.employee, EARNED, 2.5, START, "Monthly earned leave", "Monthly accrual", "x", f"monthly:{self.employee}:2027-01")
		self.assertEqual(self.credit("2027-01-03"), (5, 2.5))

	def test_half_yearly_credits_already_given_are_corrected_once(self):
		def given(day, joined, earned, casual):
			self.join(joined)
			self.on(day)
			with patch.object(balances, "scheduled_credits", return_value=[(getdate(max(joined, "2027-01-01")), EARNED, earned), (getdate(max(joined, "2027-01-01")), CASUAL, casual)]):
				balances.ensure_current_balance(self.employee)
			self.assertEqual((self.earned(day), self.casual(day)), (earned, casual))
		given("2027-01-02", "2025-06-01", 10, 2.5)
		# Eight days already approved: the correction still goes through and shows what is owed.
		self.insert_leave("2027-01-04", "2027-01-12", 8)
		self.assertEqual(self.credit("2027-01-14"), (-3, 2.5))
		self.assertEqual(self.credit("2027-01-15"), (-3, 2.5))
		self.assertEqual(self.credit("2027-04-01"), (2, 5))
		for doctype in ("Leave Application", "Leave Allocation", "Leave Adjustment", "Leave Ledger Entry", "HR Leave Posting"):
			frappe.db.delete(doctype, {"employee": self.employee})
		given("2027-01-15", "2027-01-11", 10, 10)
		self.assertEqual(self.credit("2027-01-16"), (5, 2.5))
		self.assertEqual(self.credit("2027-04-01"), (10, 5))

	def insert_leave(self, first, last, days):
		frappe.set_user("Administrator")
		doc = frappe.get_doc({"doctype": "Leave Application", "employee": self.employee, "leave_type": EARNED, "from_date": first, "to_date": last,
			"status": "Approved", "total_leave_days": days, "company": "Sevamrita Foundation", "posting_date": first})
		doc.name = frappe.generate_hash(length=12)
		doc.docstatus = 1
		doc.db_insert()
		doc.create_leave_ledger_entry()

	def test_only_hr_enters_openings_and_not_their_own(self):
		self.on("2026-12-24")
		for user in (self.staff, self.manager):
			with self.assertRaises(frappe.PermissionError):
				self.enter(5, user=user)
		frappe.db.set_value("Employee", self.employee, "user_id", self.hr)
		with self.assertRaises(frappe.PermissionError):
			self.enter(5)
		frappe.db.set_value("Employee", self.employee, "user_id", self.staff)
		for days in (1.1, "", 400, "nan"):
			with self.assertRaises(frappe.ValidationError):
				self.enter(days)

	def test_a_request_beyond_the_balance_is_split_with_the_notice_of_the_whole_absence(self):
		self.on("2027-01-04")
		self.enter(5)
		self.credit("2027-01-04")
		details, result = self.ask("2027-01-25", "2027-02-06")
		self.assertEqual([(row["type"], row["from_date"], row["to_date"], row["days"]) for row in result["split"]],
			[(EARNED, "2027-01-25", "2027-02-04", 10), (portal.LWP, "2027-02-05", "2027-02-06", 2)])
		with self.assertRaisesRegex(frappe.ValidationError, "covers 10 of these 12 working days"):
			portal.submit_time_request(details, uuid.uuid4().hex)
		with self.assertRaisesRegex(frappe.ValidationError, "balance changed"):
			portal.submit_time_request({**details, "split": result["split"][:1]}, uuid.uuid4().hex)
		key = uuid.uuid4().hex
		first = portal.submit_time_request({**details, "split": result["split"]}, key)
		self.assertEqual((first["parts"], first["type_label"]), (2, "Earned Leave"))
		self.assertEqual(portal.submit_time_request({**details, "split": result["split"]}, key)["name"], first["name"])
		self.assertEqual(frappe.db.count("Leave Application", {"employee": self.employee}), 2)
		frappe.set_user(self.manager)
		portal.decide_time_request("Leave Application", first["name"], "approve", first["modified"])
		self.assertEqual(self.earned("2027-02-28"), 0)
		unpaid = frappe.get_doc("Leave Application", {"employee": self.employee, "leave_type": portal.LWP})
		portal.decide_time_request("Leave Application", unpaid.name, "approve", str(unpaid.modified))
		self.assertEqual(frappe.db.count("Leave Application", {"employee": self.employee, "status": "Approved", "docstatus": 1}), 2)
		self.assertEqual(self.earned("2027-02-28"), 0, "Unpaid days take nothing from the balance.")
		_details, again = self.ask("2027-03-01", "2027-03-01")
		self.assertEqual(again["split"][0]["type"], portal.LWP)

	def test_splitting_does_not_shorten_the_notice(self):
		self.on("2027-01-04")
		self.enter(-3)
		self.credit("2027-01-04")
		details, result = self.ask("2027-01-11", "2027-01-15")
		self.assertEqual([row["days"] for row in result["split"]], [2, 3])
		with self.assertRaisesRegex(frappe.ValidationError, "14 days' notice"):
			portal.submit_time_request({**details, "split": result["split"]}, uuid.uuid4().hex)

	def test_casual_leave_counts_credits_due_by_the_leave_date(self):
		self.credit("2027-02-01")
		self.assertEqual([row["days"] for row in self.ask("2027-03-01", "2027-03-03", CASUAL)[1]["split"]], [2, 1])
		self.assertIsNone(self.ask("2027-04-05", "2027-04-08", CASUAL)[1]["split"])
		result = self.ask("2027-03-01", "2027-03-03", CASUAL)[1]
		self.assertEqual(result["other_covers"], EARNED)
		details, _result = self.ask("2027-04-05", "2027-04-09", CASUAL)
		row = portal.submit_time_request(details, uuid.uuid4().hex)
		self.assertEqual(row["days"], 5)
		self.assertEqual(self.ask("2027-03-01", "2027-03-01", CASUAL)[1]["split"][0]["type"], portal.LWP, "Leave already asked for in April is kept.")

	def test_december_requests_for_january_use_the_new_policy(self):
		self.on("2026-12-24")
		self.assertIn(CASUAL, portal.request_types())
		self.assertIn("Optional Holiday", portal.request_types())
		self.assertIsNone(self.ask("2027-01-12", "2027-01-13", CASUAL)[1]["split"])
		self.assertEqual([row["days"] for row in self.ask("2027-01-18", "2027-01-30")[1]["split"]], [5, 7])
		frappe.set_user("Administrator")
		self.enter(7)
		self.assertIsNone(self.ask("2027-01-18", "2027-01-30")[1]["split"])
		with self.assertRaisesRegex(frappe.ValidationError, "Casual leave starts"):
			portal.submit_time_request({"type": CASUAL, "from_date": "2026-12-29", "to_date": "2026-12-29", "reason": REASON}, uuid.uuid4().hex)
		self.on("2027-01-02")
		self.assertNotIn("Optional Holiday", portal.request_types())

	def test_january_leave_approved_in_december_comes_out_of_the_new_balance(self):
		self.on("2026-12-24")
		self.enter(10)
		details, _result = self.ask("2027-01-18", "2027-01-20")
		row = portal.submit_time_request(details, uuid.uuid4().hex)
		frappe.set_user(self.manager)
		portal.decide_time_request("Leave Application", row["name"], "approve", row["modified"])
		frappe.set_user("Administrator")
		self.assertEqual(self.credit("2027-01-01"), (15, 2.5))
		self.assertEqual(self.credit("2027-01-31"), (12, 2.5))
		self.assertEqual(len(self.ask("2027-02-01", "2027-02-13")[1]["split"] or [1]), 1)
		self.assertEqual([part["days"] for part in self.ask("2027-02-01", "2027-02-20")[1]["split"]], [12, 6])

	def test_an_ill_person_cannot_avoid_the_certificate_through_a_split(self):
		self.on("2027-01-04")
		self.enter(-4)
		self.credit("2027-01-06")
		details, result = self.ask("2027-01-06", "2027-01-08", category="Medical", manager_notified_on="2027-01-06")
		self.assertEqual([row["days"] for row in result["split"]], [1, 2])
		first = portal.submit_time_request({**details, "split": result["split"]}, uuid.uuid4().hex)
		frappe.set_user(self.manager)
		with self.assertRaisesRegex(frappe.ValidationError, "medical certificate"):
			portal.decide_time_request("Leave Application", first["name"], "approve", first["modified"])

	def test_hr_enters_a_year_of_holidays_together(self):
		self.on("2026-12-24")
		frappe.set_user(self.hr)
		year = holidays.get_holiday_year(2027)
		self.assertEqual([row["holiday_date"] for row in year["national"]], ["2027-01-26", "2027-05-01", "2027-08-15", "2027-10-02"])
		rows = [*year["national"], *({"holiday_name": f"Festival {day}", "holiday_date": f"2027-09-{day:02}"} for day in range(1, 11))]
		saved = holidays.save_holiday_year(2027, rows)["holidays"]
		self.assertEqual(len(saved), 14, "There is no upper limit.")
		self.assertTrue(balances and portal.leave_units(self.employee, "2027-01-25", "2027-01-27"))
		clear_calendar_cache()
		self.assertEqual(len(portal.leave_units(self.employee, "2027-01-25", "2027-01-27")), 2)
		gone, moved = saved[-1], saved[5]
		result = holidays.save_holiday_year(2027, [{**moved, "holiday_date": "2027-11-09"}], [gone])["holidays"]
		self.assertEqual((len(result), str(result[-1]["holiday_date"])), (13, "2027-11-09"))
		again = holidays.save_holiday_year(2027, [{"holiday_name": "Back again", "holiday_date": str(gone["holiday_date"])}])["holidays"]
		self.assertEqual(len(again), 14)
		with self.assertRaises(frappe.ValidationError):
			holidays.save_holiday_year(2027, [{"holiday_name": "Wrong year", "holiday_date": "2028-01-26"}])

	def test_holiday_changes_during_the_year_need_a_reason_and_a_future_date(self):
		self.on("2026-12-24")
		frappe.set_user(self.hr)
		rows = holidays.save_holiday_year(2027, holidays.get_holiday_year(2027)["national"])["holidays"]
		self.on("2027-03-01")
		with self.assertRaises(frappe.ValidationError):
			holidays.save_holiday_year(2027, [{**rows[1], "holiday_name": "May Day"}])
		holidays.save_holiday_year(2027, [{**rows[1], "holiday_name": "May Day"}], reason="Correcting the published name")
		with self.assertRaisesRegex(frappe.ValidationError, "today or a future"):
			holidays.save_holiday_year(2027, [], [rows[0]], reason="Trying to change the past")
		frappe.set_user(self.staff)
		with self.assertRaises(frappe.PermissionError):
			holidays.save_holiday_year(2027, [{"holiday_name": "Mine", "holiday_date": "2027-06-01"}])

	def test_how_leave_is_credited_changes_only_with_a_new_leave_year(self):
		self.on("2026-12-24")
		frappe.set_user(self.hr)
		current = policy.get_hr_policy_workspace()
		with self.assertRaisesRegex(frappe.ValidationError, "first day of a leave year"):
			policy.publish_hr_policy({"monthly_leave": 2.5, "earned_leave_days": 0, "casual_leave_days": 0}, "2027-02-10", REASON,
				current["revision"], current["publication_revision"], "time_leave")
