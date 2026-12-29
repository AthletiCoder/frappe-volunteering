"""Team time in Home: everyone's days for a month, and the work logs waiting for review.

Read only. Decisions and corrections go through time_leave_portal, work_log_portal and hr_attendance.
"""

from collections import defaultdict
from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from volunteering.volunteering.day_off_pay import extra_pay_kind, logs_for_hr
from volunteering.volunteering.hr_leave_balances import leave_type_label
from volunteering.volunteering.attendance_service import get_holiday_info, is_grace_period_open
from volunteering.volunteering.employee_requirements import requirements_by_employee, work_logs_disabled
from volunteering.volunteering.hr_policy import is_policy_manager
from volunteering.volunteering.people_management import SEVAMRITA_COMPANY
from volunteering.volunteering.rest_runs import long_runs
from volunteering.volunteering.work_log_portal import REVIEW_FROM, _month, awaits_review, day_status, in_employment, leave_on, work_logging_access

SCOPES = ("everyone", "reports")
QUEUE_LIMIT = 200


def latest_closed_day():
	"""The most recent day whose time for logging is over. Later days are not missing yet."""
	day = getdate(nowdate()) - timedelta(days=1)
	while is_grace_period_open(day):
		day -= timedelta(days=1)
	return day


def _access(scope):
	"""Who the signed-in person may look at: HR sees everyone, managers their direct reports."""
	access = work_logging_access()
	if not access["can_review_team"]:
		frappe.throw(_("You do not have a team to review."), frappe.PermissionError)
	own = (access["employee"] or {}).get("name")
	scope = scope or ("everyone" if access["is_hr"] else "reports")
	if scope not in SCOPES:
		frappe.throw(_("Choose everyone or your direct reports."))
	if scope == "everyone" and not access["is_hr"]:
		frappe.throw(_("Only HR can view everyone’s time."), frappe.PermissionError)
	has_reports = bool(own and frappe.db.exists("Employee", {"reports_to": own}))
	filters = {"company": SEVAMRITA_COMPANY, "name": ["!=", own or ""]}
	if scope == "reports":
		filters["reports_to"] = own or "__none__"
	return {"scope": scope, "scopes": [name for name in SCOPES if (access["is_hr"] if name == "everyone" else has_reports)]}, filters


def month_days(people, first, last, shows_attendance, all_days_off=False):
	"""Each person's days from first to last: work log, attendance, approved leave and days off."""
	today, closed = getdate(nowdate()), latest_closed_day()
	names = [person.name for person in people]
	logs, leaves, attendance = {}, defaultdict(list), {}
	if names:
		# Active logs come before cancelled ones, as in the employee's calendar.
		for log in frappe.get_all(
			"Daily Work Log", filters={"employee": ["in", names], "date": ["between", [first, last]]},
			fields=["name", "employee", "date", "status", "docstatus", "total_hours"],
			order_by="docstatus asc, creation desc", limit_page_length=0,
		):
			logs.setdefault((log.employee, getdate(log.date)), log)
		for leave in frappe.get_all(
			"Leave Application",
			filters={"employee": ["in", names], "docstatus": 1, "status": "Approved", "from_date": ["<=", last], "to_date": [">=", first]},
			fields=["employee", "leave_type", "from_date", "to_date", "half_day", "half_day_date"], limit_page_length=0,
		):
			leaves[leave.employee].append(leave)
		if shows_attendance:
			for row in frappe.get_all(
				"Attendance", filters={"employee": ["in", names], "attendance_date": ["between", [first, last]], "docstatus": ["<", 2]},
				fields=["employee", "attendance_date", "status"], order_by="docstatus desc, modified desc", limit_page_length=0,
			):
				attendance.setdefault((row.employee, getdate(row.attendance_date)), row.status)
	requirements = requirements_by_employee(names, last)

	result = {}
	for person in people:
		days = result[person.name] = []
		for offset in range((last - first).days + 1):
			day = first + timedelta(days=offset)
			log = logs.get((person.name, day))
			active = bool(log and log.docstatus < 2)
			status = day_status(person, day, log, leaves[person.name], work_logs_disabled(person.name, day, requirements), today)
			leave, half = leave_on(leaves[person.name], day)
			# Up to today, working days already come back from day_status; only a logged day can hide a holiday.
			look = status == "Holiday" or ((active or all_days_off) and in_employment(person, day))
			holiday = get_holiday_info(person.name, day) if look else None
			days.append({
				"date": day.isoformat(), "status": status, "to_review": awaits_review(status, day), "missing": status == "Not filled" and day <= closed,
				"attendance": attendance.get((person.name, day), ""),
				"log": log.name if active else "", "hours": log.total_hours if active else None,
				"cancelled": log.name if log and not active else "",
				"leave": leave_type_label(leave.leave_type, day) if leave else "", "half_day": half,
				"holiday": (holiday.get("description") or _("Holiday")) if holiday else "",
			})
	return result


@frappe.whitelist(methods=["POST"])
def get_team_month(month: str = "", scope: str = ""):
	options, filters = _access(scope)
	first, last = _month(month)
	people = [person for person in frappe.get_all(
		"Employee", filters=filters,
		fields=["name", "employee_name", "designation", "status", "date_of_joining", "relieving_date"],
		order_by="employee_name asc, name asc", limit_page_length=0,
	) if person.status == "Active" or (person.relieving_date and getdate(person.relieving_date) >= first)]
	# Managers already see their reports' attendance, and HR Managers everyone's. HR Users see work logs only.
	shows_attendance = options["scope"] == "reports" or is_policy_manager()
	days = month_days(people, first, last, shows_attendance)
	runs = long_runs([person.name for person in people], first, last)
	return {
		**options, "month": first.strftime("%Y-%m"), "today": nowdate(), "closed_through": latest_closed_day().isoformat(),
		"shows_attendance": shows_attendance, "can_correct": is_policy_manager(),
		"people": [{
			"employee": person.name, "employee_name": person.employee_name, "designation": person.designation or "",
			"days": days[person.name], "missing": sum(day["missing"] for day in days[person.name]),
			"long_runs": runs.get(person.name, []),
		} for person in people],
	}


@frappe.whitelist(methods=["POST"])
def get_logs_to_review(scope: str = ""):
	"""Submitted work logs nobody has reviewed, oldest first, from the day reviews began."""
	from volunteering.volunteering.time_leave_portal import access as request_access

	access = work_logging_access()
	can_review_requests = bool(access["can_open_time_leave"] and request_access()["can_review"])
	if not access["can_review_team"] and can_review_requests:
		# Named as an approver without having a team: requests only.
		return {"scope": "", "scopes": [], "can_review_requests": True, "employees": [], "rows": [], "total": 0}
	options, filters = _access(scope)
	names = frappe.get_all("Employee", filters=filters, pluck="name", limit_page_length=0)
	waiting = {"employee": ["in", names or ["__none__"]], "docstatus": 1, "status": "Submitted", "date": [">=", REVIEW_FROM]}
	rows = frappe.get_all(
		"Daily Work Log", filters=waiting, fields=["name", "employee", "employee_name", "date", "total_hours", "modified"],
		order_by="date asc, employee_name asc", limit_page_length=QUEUE_LIMIT,
	)
	# Work on days off comes back to HR once the manager has reviewed it.
	to_pay = logs_for_hr(names) if is_policy_manager() else []
	rows = to_pay + rows
	tasks = defaultdict(list)
	if rows:
		for item in frappe.get_all(
			"Daily Work Log Item", filters={"parent": ["in", [row.name for row in rows]], "parenttype": "Daily Work Log"},
			fields=["parent", "task_title"], order_by="idx asc", limit_page_length=0,
		):
			tasks[item.parent].append(item.task_title)
	for row in rows:
		row.update(date=str(row.date), modified=str(row.modified), tasks=tasks[row.name], day_off=extra_pay_kind(row.employee, row.date), to_pay=row in to_pay)
	today = getdate(nowdate())
	coming = long_runs(names, today, today + timedelta(days=14))
	people = {row.name: row.employee_name for row in frappe.get_all("Employee", filters={"name": ["in", list(coming) or ["__none__"]]}, fields=["name", "employee_name"])}
	return {**options, "long_runs": [{"employee": name, "employee_name": people[name], **runs[0]} for name, runs in coming.items()],
		"today": str(today), "can_review_requests": can_review_requests, "employees": names, "rows": rows, "total": frappe.db.count("Daily Work Log", waiting) + len(to_pay)}
