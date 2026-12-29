"""Refused earned leave: recorded once, kept above the 45-day limit and never also paid out."""

import uuid

import frappe

from volunteering.volunteering import hr_leave_balances as balances
from volunteering.volunteering import leave_payouts as payouts
from volunteering.volunteering import refused_leave as refused
from volunteering.volunteering import test_leave_payouts as payout_tests
from volunteering.volunteering import time_leave_portal as portal

EARNED, CASUAL = balances.PAID, balances.CASUAL
BUSY = "Three others are already away that week"


class TestRefusedLeave(payout_tests.PayoutCase):
	def setUp(self):
		super().setUp()
		frappe.db.delete(refused.DOCTYPE, {"employee": self.employee})

	def request(self, first, last, leave_type=EARNED):
		frappe.set_user(self.staff)
		return portal.submit_time_request({"type": leave_type, "from_date": first, "to_date": last, "reason": "Family function out of town", "category": "Normal"}, uuid.uuid4().hex)

	def decide(self, row, action="reject"):
		frappe.set_user(self.manager)
		portal.decide_time_request("Leave Application", row["name"], action, row["modified"], BUSY)
		frappe.set_user("Administrator")

	def refuse(self, asked_on, first, last, leave_type=EARNED):
		self.on(asked_on)
		frappe.set_user("Administrator")
		balances.ensure_current_balance(self.employee)
		row = self.request(first, last, leave_type)
		self.decide(row)
		return row

	def carry(self):
		return sum(row.days for row in frappe.get_all("HR Leave Posting", filters={"employee": self.employee, "leave_type": EARNED,
			"source": ["in", ["Carry forward", "Carry correction"]]}, fields=["days"]))

	def excess(self):
		return sum(row.days for row in frappe.get_all(payouts.DOCTYPE, filters={"employee": self.employee, "kind": payouts.YEAR_END, "status": ["!=", "Cancelled"]}, fields=["days"]))

	def test_a_refusal_is_recorded_with_its_dates_and_reason(self):
		self.on("2027-01-04")
		self.enter(20)
		row = self.refuse("2027-01-04", "2027-02-01", "2027-02-03")
		record = frappe.get_doc(refused.DOCTYPE, {"leave_application": row["name"]})
		self.assertEqual((record.days, str(record.applied_on)[:4], str(record.refused_on), record.refused_by, record.reason, record.counted),
			(3, str(record.applied_on)[:4], "2027-01-04", self.manager, BUSY, 1))
		self.assertEqual(self.earned("2027-02-28"), 25, "Refused leave is not used.")
		frappe.set_user(self.staff)
		shown = next(item for item in portal.get_time_workspace()["requests"] if item["name"] == row["name"])
		self.assertEqual((shown["status"], shown["decision_reason"]), ("Rejected", BUSY), "The employee sees why.")
		frappe.set_user("Administrator")
		mine = next(item for item in balances.balances_on(self.employee) if item["leave_type"] == EARNED)
		self.assertEqual(mine["refused_days"], 3)
		self.refuse("2027-01-05", "2027-02-08", "2027-02-08", CASUAL)
		self.assertEqual(frappe.db.count(refused.DOCTYPE, {"employee": self.employee}), 1, "Only earned leave carries forward.")

	def test_refused_days_carry_above_45_and_only_the_rest_is_paid(self):
		self.on("2027-01-04")
		self.enter(40)
		self.refuse("2027-01-04", "2027-02-01", "2027-02-04")
		self.assertEqual(self.credit("2028-01-01")[0], 54)
		self.assertEqual((self.carry(), self.excess()), (49, 11))
		self.assertIn("4 refused days are kept above the 45-day limit", frappe.db.get_value("HR Leave Posting", {"employee": self.employee, "source": "Carry forward", "leave_type": EARNED}, "reason"))

	def test_refused_days_stay_for_later_years(self):
		self.on("2027-01-04")
		self.enter(40)
		self.refuse("2027-01-04", "2027-02-01", "2027-02-04")
		self.credit("2028-01-01")
		self.assertEqual(self.credit("2029-01-01")[0], 54)

	def test_the_projection_agrees_with_the_carry_forward(self):
		self.on("2027-01-04")
		self.enter(40)
		self.refuse("2027-01-04", "2027-02-01", "2027-02-04")
		self.on("2027-12-20")
		start = frappe.utils.getdate("2028-01-01")
		rows = balances._movements(self.employee, EARNED, start, frappe.utils.getdate("2028-12-31"))
		self.assertIn((start, 49), rows)

	def test_the_same_day_counts_once_and_not_when_leave_was_then_given(self):
		self.on("2027-01-04")
		self.enter(40)
		self.refuse("2027-01-04", "2027-02-01", "2027-02-03")
		self.refuse("2027-01-05", "2027-02-02", "2027-02-04")
		self.assertEqual(refused.refused_now(self.employee, 45), 4)
		row = self.request("2027-02-01", "2027-02-02")
		self.decide(row, "approve")
		self.assertEqual(refused.refused_now(self.employee, 43), 2)

	def test_hr_can_leave_one_out_and_the_carry_forward_follows(self):
		self.on("2027-01-04")
		self.enter(40)
		self.refuse("2027-01-04", "2027-02-01", "2027-02-04")
		self.credit("2028-01-01")
		for user in (self.staff, self.manager):
			frappe.set_user(user)
			with self.assertRaises(frappe.PermissionError):
				refused.get_refused_leave(self.employee)
		frappe.set_user(self.hr)
		row = refused.get_refused_leave(self.employee)["rows"][0]
		with self.assertRaises(frappe.ValidationError):
			refused.count_refused_leave(row["name"], row["modified"], 0, "short")
		row = refused.count_refused_leave(row["name"], row["modified"], 0, "They took other dates instead")["rows"][0]
		self.assertEqual((row["counted"], self.carry(), self.excess()), (0, 45, 15))
		row = refused.count_refused_leave(row["name"], row["modified"], 1, "Counted again after a check")["rows"][0]
		self.assertEqual((row["counted"], self.carry(), self.excess()), (1, 49, 11))

	def test_days_already_paid_out_are_not_also_kept(self):
		self.on("2027-01-04")
		self.enter(40)
		self.refuse("2027-01-04", "2027-02-01", "2027-02-04")
		frappe.set_user(self.hr)
		row = refused.get_refused_leave(self.employee)["rows"][0]
		row = refused.count_refused_leave(row["name"], row["modified"], 0, "They took other dates instead")["rows"][0]
		self.credit("2028-01-01")
		self.assertEqual((self.carry(), self.excess()), (45, 15))
		frappe.set_user(self.hr)
		paid = next(item for item in payouts.get_leave_payouts(self.employee)["payouts"] if item["kind"] == payouts.YEAR_END)
		paid = next(item for item in payouts.set_leave_payout_rate(paid["name"], paid["modified"], 1000)["payouts"] if item["name"] == paid["name"])
		payouts.mark_leave_payout_paid(paid["name"], paid["modified"], "2028-01-01", "Bank transfer TEST-1 on that day")
		refused.count_refused_leave(row["name"], row["modified"], 1, "Counted again after a check")
		self.assertEqual((self.carry(), self.excess()), (45, 15))

	def test_a_cancelled_rejection_no_longer_counts(self):
		self.on("2027-01-04")
		self.enter(20)
		row = self.refuse("2027-01-04", "2027-02-01", "2027-02-03")
		frappe.get_doc("Leave Application", row["name"]).cancel()
		self.assertEqual(refused.refused_now(self.employee, 25), 0)
		frappe.set_user(self.hr)
		record = refused.get_refused_leave(self.employee)["rows"][0]
		with self.assertRaisesRegex(frappe.ValidationError, "was cancelled"):
			refused.count_refused_leave(record["name"], record["modified"], 1, "Counted again after a check")

	def test_records_change_only_through_home(self):
		self.on("2027-01-04")
		self.enter(20)
		row = self.refuse("2027-01-04", "2027-02-01", "2027-02-03")
		record = frappe.get_doc(refused.DOCTYPE, {"leave_application": row["name"]})
		record.counted = 0
		with self.assertRaises(frappe.PermissionError):
			record.save()
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc(refused.DOCTYPE, record.name)
