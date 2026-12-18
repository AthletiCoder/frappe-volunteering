"""Date-range totals for approved leave recorded in the leave ledger."""

from collections import defaultdict
from datetime import date

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

from volunteering.volunteering.hr_policy import hr_leave_validation_access, is_policy_manager
from volunteering.volunteering.people_management import SEVAMRITA_COMPANY


def _require_report_access():
	if not is_policy_manager():
		frappe.throw(_("Only HR Managers or System Managers can view this report."), frappe.PermissionError)


@frappe.whitelist(methods=["POST"])
def get_leave_taken_workspace():
	_require_report_access()
	today = getdate(nowdate())
	return {
		"employees": frappe.get_all(
			"Employee", filters={"company": SEVAMRITA_COMPANY},
			fields=["name", "employee_name", "status"], order_by="employee_name asc, name asc",
		),
		"today": today.isoformat(),
		"month_start": today.replace(day=1).isoformat(),
	}


@frappe.whitelist(methods=["POST"])
def get_leave_taken(employee: str, from_date: str, to_date: str):
	_require_report_access()
	person = frappe.db.get_value(
		"Employee", {"name": employee, "company": SEVAMRITA_COMPANY},
		["name", "employee_name"], as_dict=True,
	)
	if not person:
		frappe.throw(_("Choose a Sevamrita employee."))
	try:
		start, end = date.fromisoformat(from_date), date.fromisoformat(to_date)
	except (TypeError, ValueError):
		frappe.throw(_("Enter a valid start and end date."))
	if start > end:
		frappe.throw(_("End date must be on or after the start date."))
	if end > getdate(nowdate()):
		frappe.throw(_("Choose an end date of today or earlier to see leave taken."))

	entries = frappe.get_all(
		"Leave Ledger Entry",
		filters={
			"employee": person.name, "docstatus": 1, "transaction_type": "Leave Application",
			"leaves": ["<", 0], "from_date": ["<=", end], "to_date": [">=", start],
		},
		fields=["leave_type", "leaves", "from_date", "to_date", "transaction_name", "holiday_list"],
	)
	totals = defaultdict(float)
	with hr_leave_validation_access():
		for entry in entries:
			# Newer applications have a ledger entry per day. Legacy entries that
			# straddle the report boundary need HRMS's calendar calculation.
			if start <= entry.from_date and entry.to_date <= end:
				days = -flt(entry.leaves)
			else:
				days = _days_in_range(person.name, entry, max(start, entry.from_date), min(end, entry.to_date))
			if days > 0:
				totals[entry.leave_type] += days
	return {
		"employee": person,
		"from_date": start.isoformat(),
		"to_date": end.isoformat(),
		"total_days": sum(totals.values()),
		"leave_types": [{"leave_type": kind, "days": days} for kind, days in sorted(totals.items())],
	}


def _days_in_range(employee, entry, start, end):
	from hrms.hr.doctype.leave_application.leave_application import get_number_of_leave_days

	half_day_date = frappe.db.get_value("Leave Application", entry.transaction_name, "half_day_date") if flt(entry.leaves) % 1 else None
	half_day = bool(half_day_date and start <= getdate(half_day_date) <= end)
	return get_number_of_leave_days(
		employee, entry.leave_type, start, end, half_day=half_day, half_day_date=half_day_date,
		holiday_list=entry.holiday_list,
	)
