"""Warns when someone would work more than 10 days in a row, from the January 2027 leave policy.

An ordinary week has a day off, and a swap only moves it, so this needs work on a day off. Nothing is
blocked: the employee, their manager and HR see the dates and agree a rest day.
"""

from collections import defaultdict
from datetime import timedelta

import frappe
from frappe.utils import flt, getdate, nowdate

from volunteering.volunteering.hr_policy import fixed_credits, policy_on

MAX_DAYS = 10
MARGIN = 45  # Days read on each side of a period, so a run that crosses its edge keeps its full length.
CREDIT, SWAP = "Compensatory Credit", "Weekly Off Swap"


def _worked_a_day_off(names, first, last):
	"""People who may have worked on a day off. Nobody else can reach the limit."""
	between, found = ["between", [first, last]], set()
	for doctype, filters in (("Staff Time Request", {"request_type": CREDIT, "status": ["in", ["Open", "Approved"]]}),
		("Staff Time Request", {"request_type": SWAP, "status": "Approved"})):
		found.update(frappe.get_all(doctype, filters={**filters, "employee": ["in", names], "from_date": between}, pluck="employee"))
	for log in frappe.get_all("Daily Work Log", filters={"employee": ["in", names], "docstatus": 1, "date": between, "total_hours": [">", 0]},
		fields=["employee", "date"], limit_page_length=0):
		if log.employee not in found and getdate(log.date).weekday() == policy_on(log.date)["weekly_off_day"]:
			found.add(log.employee)
	return sorted(found)


def long_runs(names, first, last, worked=(), off=()):
	"""Runs of more than 10 working days that touch first to last, for each person: {employee: [run]}.

	``worked`` and ``off`` are days to treat as worked or free, to see what a request would lead to.
	"""
	first, last, today = getdate(first), getdate(last), getdate(nowdate())
	if not names or not fixed_credits(policy_on(last)):
		return {}
	start, end = first - timedelta(days=MARGIN), last + timedelta(days=MARGIN)
	names = list(names) if worked else _worked_a_day_off(names, start, end)
	if not names:
		return {}
	from volunteering.volunteering.employee_calendars import holiday_on

	of = {"employee": ["in", names]}
	logs, away, planned = set(), set(), set()
	for log in frappe.get_all("Daily Work Log", filters={**of, "docstatus": 1, "date": ["between", [start, end]]},
		fields=["employee", "date", "total_hours"], limit_page_length=0):
		if flt(log.total_hours) > 0:
			logs.add((log.employee, getdate(log.date)))
	for leave in frappe.get_all("Leave Application", filters={**of, "docstatus": 1, "status": "Approved", "from_date": ["<=", end], "to_date": [">=", start]},
		fields=["employee", "from_date", "to_date", "half_day", "half_day_date"], limit_page_length=0):
		for offset in range((getdate(leave.to_date) - getdate(leave.from_date)).days + 1):
			day = getdate(leave.from_date) + timedelta(days=offset)
			if not (leave.half_day and getdate(leave.half_day_date or leave.from_date) == day):
				away.add((leave.employee, day))
	for row in frappe.get_all("Attendance", filters={**of, "docstatus": 1, "status": "Absent", "attendance_date": ["between", [start, end]]},
		fields=["employee", "attendance_date"], limit_page_length=0):
		away.add((row.employee, getdate(row.attendance_date)))
	for row in frappe.get_all("Staff Time Request", filters={**of, "request_type": CREDIT, "status": ["in", ["Open", "Approved"]], "from_date": ["between", [today, end]]},
		fields=["employee", "from_date"], limit_page_length=0):
		planned.add((row.employee, getdate(row.from_date)))
	people = {row.name: row for row in frappe.get_all("Employee", filters={"name": ["in", names]}, fields=["name", "date_of_joining", "relieving_date"], limit_page_length=0)}
	worked, off = {getdate(day) for day in worked}, {getdate(day) for day in off}

	def works(person, day):
		if day < getdate(person.date_of_joining) or (person.relieving_date and day > getdate(person.relieving_date)) or day in off:
			return False
		key = (person.name, day)
		if key in logs or day in worked:
			return True
		if holiday_on(person.name, day):
			return key in planned
		return key not in away

	result = defaultdict(list)
	for name in names:
		run = []
		for offset in range((end - start).days + 2):
			day = start + timedelta(days=offset)
			if day <= end and works(people[name], day):
				run.append(day)
				continue
			if len(run) > MAX_DAYS and run[0] <= last and run[-1] >= first and fixed_credits(policy_on(run[-1])):
				result[name].append({"from_date": str(run[0]), "to_date": str(run[-1]), "days": len(run), "limit": MAX_DAYS})
			run = []
	return dict(result)


def coming_run(employee):
	"""The run this person is in now, or will start in the next two weeks."""
	today = getdate(nowdate())
	return next(iter(long_runs([employee], today, today + timedelta(days=14)).get(employee, [])), None)


def run_after(employee, request_type, start, end):
	"""The run this swap or work on a day off would lead to, if any."""
	start, end = getdate(start), getdate(end or start)
	if request_type not in (CREDIT, SWAP):
		return None
	runs = long_runs([employee], min(start, end), max(start, end), worked=[start], off=[end] if request_type == SWAP else ())
	return next(iter(runs.get(employee, [])), None)


@frappe.whitelist(methods=["POST"])
def check_working_days(details):
	"""Shown before a request is sent. The person can still send it."""
	from volunteering.volunteering.time_leave_portal import _employee

	raw = frappe.parse_json(details)
	if not isinstance(raw, dict) or not raw.get("from_date"):
		return {"run": None}
	return {"run": run_after(_employee(raw.get("employee")), raw.get("type"), raw["from_date"], raw.get("to_date"))}
