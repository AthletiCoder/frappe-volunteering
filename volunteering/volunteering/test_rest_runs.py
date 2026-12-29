"""The warning for more than 10 working days in a row."""

import uuid

import frappe

from volunteering.volunteering import my_time, rest_runs, team_time
from volunteering.volunteering import test_leave_policy_2027 as policy_tests
from volunteering.volunteering import time_leave_portal as portal

SUNDAY = "2027-02-14"


class RestCase(policy_tests.TestLeavePolicy2027):
	def request(self, kind, day, off=None):
		doc = frappe.get_doc({"doctype": "Staff Time Request", "employee": self.employee, "company": "Sevamrita Foundation", "request_type": kind,
			"from_date": day, "to_date": off or day, "status": "Approved", "reason": "Annual event at the centre", "credit_days": 1})
		doc.name = frappe.generate_hash(length=10)
		doc.db_insert()
		policy_tests.clear_calendar_cache()

	def leave(self, day, half=0):
		doc = frappe.get_doc({"doctype": "Leave Application", "employee": self.employee, "leave_type": policy_tests.CASUAL, "from_date": day, "to_date": day,
			"half_day": half, "half_day_date": day if half else None, "status": "Approved", "total_leave_days": 0.5 if half else 1, "company": "Sevamrita Foundation", "posting_date": day})
		doc.name = frappe.generate_hash(length=12)
		doc.docstatus = 1
		doc.db_insert()

	def runs(self, first="2027-02-01", last="2027-02-28"):
		return rest_runs.long_runs([self.employee], first, last).get(self.employee, [])


for name in dir(policy_tests.TestLeavePolicy2027):
	if name.startswith("test_"):
		setattr(RestCase, name, None)


class TestRestRuns(RestCase):
	def test_an_ordinary_month_and_a_swap_stay_quiet(self):
		self.on("2027-02-01")
		self.assertEqual(self.runs(), [])
		self.request("Weekly Off Swap", SUNDAY, "2027-02-17")
		self.assertEqual(self.runs(), [])

	def test_working_a_sunday_joins_two_weeks(self):
		self.on("2027-02-01")
		self.request("Compensatory Credit", SUNDAY)
		run = {"from_date": "2027-02-08", "to_date": "2027-02-20", "days": 13, "limit": 10}
		self.assertEqual(self.runs(), [run])
		self.assertEqual(self.runs("2027-03-01", "2027-03-31"), [])
		self.on("2027-02-09")
		self.assertEqual(rest_runs.coming_run(self.employee), run)
		frappe.set_user(self.staff)
		self.assertEqual(my_time.get_my_month("2027-02")["long_run"], run)
		frappe.set_user(self.manager)
		row = next(row for row in team_time.get_team_month("2027-02")["people"] if row["employee"] == self.employee)
		self.assertEqual(row["long_runs"], [run])

	def test_a_full_day_off_ends_the_run_and_a_half_day_does_not(self):
		self.on("2027-02-01")
		self.request("Compensatory Credit", SUNDAY)
		self.leave("2027-02-17", half=1)
		self.assertEqual(self.runs()[0]["days"], 13)
		self.leave("2027-02-18")
		self.assertEqual(self.runs(), [], "Ten days are allowed.")

	def test_the_request_form_warns_but_does_not_block(self):
		self.on("2027-02-09")
		frappe.set_user(self.staff)
		self.assertIsNone(rest_runs.check_working_days({"type": "Casual Leave", "from_date": SUNDAY})["run"])
		self.assertIsNone(rest_runs.check_working_days({"type": "Weekly Off Swap", "from_date": SUNDAY, "to_date": "2027-02-17"})["run"])
		# Taking the rest day after the next Sunday would be 7 days; working the Sunday outright is 13.
		self.assertEqual(rest_runs.check_working_days({"type": "Compensatory Credit", "from_date": SUNDAY, "to_date": SUNDAY})["run"]["days"], 13)
		row = portal.submit_time_request({"type": "Compensatory Credit", "from_date": SUNDAY, "to_date": SUNDAY, "reason": "Annual event at the centre"}, uuid.uuid4().hex)
		self.assertEqual(row["long_run"]["days"], 13)

	def test_nothing_is_checked_before_the_policy(self):
		self.on("2026-12-20")
		self.request("Compensatory Credit", "2026-12-20")
		self.assertEqual(self.runs("2026-12-01", "2026-12-31"), [])
