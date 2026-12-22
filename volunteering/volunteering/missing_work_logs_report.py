"""Work logs employees were required to submit and did not, for HR follow-up."""

from collections import defaultdict
from datetime import date, timedelta

import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from volunteering.volunteering.attendance_service import is_grace_period_open
from volunteering.volunteering.employee_requirements import requirements_by_employee, work_logs_disabled
from volunteering.volunteering.people_management import SEVAMRITA_COMPANY
from volunteering.volunteering.work_log_portal import day_status, leave_on, work_logging_access

DEFAULT_DAYS = 7
MAX_DAYS = 62


def _latest_closed_day():
	"""The most recent day whose time for logging is over. Later days are not missing yet."""
	day = getdate(nowdate()) - timedelta(days=1)
	while is_grace_period_open(day):
		day -= timedelta(days=1)
	return day


def _range(from_date, to_date, latest):
	if not from_date and not to_date:
		return latest - timedelta(days=DEFAULT_DAYS - 1), latest
	try:
		start, end = date.fromisoformat(from_date), date.fromisoformat(to_date)
	except (TypeError, ValueError):
		frappe.throw(_("Enter a valid start and end date."))
	if start > end:
		frappe.throw(_("End date must be on or after the start date."))
	if end > latest:
		frappe.throw(_("Employees can still log work for later days. Choose an end date of {0} or earlier.").format(frappe.format(latest, "Date")))
	if (end - start).days >= MAX_DAYS:
		frappe.throw(_("Choose a period of up to {0} days.").format(MAX_DAYS))
	return start, end


@frappe.whitelist(methods=["POST"])
def get_missing_work_logs(from_date=None, to_date=None):
	# The same people who can already open every employee's work logs.
	if not work_logging_access()["is_hr"]:
		frappe.throw(_("Only HR can view missing work logs."), frappe.PermissionError)
	latest = _latest_closed_day()
	start, end = _range(from_date, to_date, latest)
	today = getdate(nowdate())

	people = frappe.get_all(
		"Employee", filters={"company": SEVAMRITA_COMPANY, "status": "Active"},
		fields=["name", "employee_name", "department", "date_of_joining", "relieving_date"],
		order_by="employee_name asc, name asc", limit_page_length=0,
	)
	names = [person.name for person in people]
	logs, leaves = {}, defaultdict(list)
	if names:
		# Active logs come before cancelled ones, as in the employee's calendar.
		for log in frappe.get_all(
			"Daily Work Log", filters={"employee": ["in", names], "date": ["between", [start, end]]},
			fields=["name", "employee", "date", "status", "docstatus"], order_by="docstatus asc, creation desc", limit_page_length=0,
		):
			logs.setdefault((log.employee, getdate(log.date)), log)
		for leave in frappe.get_all(
			"Leave Application",
			filters={"employee": ["in", names], "docstatus": 1, "status": "Approved", "from_date": ["<=", end], "to_date": [">=", start]},
			fields=["employee", "leave_type", "from_date", "to_date", "half_day", "half_day_date"], limit_page_length=0,
		):
			leaves[leave.employee].append(leave)
	requirements = requirements_by_employee(names, end)

	rows = []
	for person in people:
		missing, drafts = [], []
		for offset in range((end - start).days + 1):
			day = start + timedelta(days=offset)
			log = logs.get((person.name, day))
			status = day_status(person, day, log, leaves[person.name], work_logs_disabled(person.name, day, requirements), today)
			if status == "Not filled":
				missing.append({"date": day.isoformat(), "half_day": leave_on(leaves[person.name], day)[1]})
			elif status == "Draft":
				drafts.append({"date": day.isoformat(), "name": log.name})
		if missing or drafts:
			rows.append({"employee": person.name, "employee_name": person.employee_name, "department": person.department or "",
				"missing": missing, "drafts": drafts})
	rows.sort(key=lambda row: (-len(row["missing"]), -len(row["drafts"])))
	return {
		"from_date": start.isoformat(), "to_date": end.isoformat(), "latest_date": latest.isoformat(), "max_days": MAX_DAYS,
		"employees": rows, "checked": len(people),
		"missing_total": sum(len(row["missing"]) for row in rows), "draft_total": sum(len(row["drafts"]) for row in rows),
	}
