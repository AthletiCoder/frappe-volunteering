"""The HR attendance and work log calendar in Home."""

from datetime import date

import frappe
from frappe import _
from frappe.utils import cstr, get_last_day, getdate, nowdate

from volunteering.volunteering.attendance_service import (
	ensure_attendance,
	get_approved_leave,
	get_attendance_record,
	get_submitted_work_log_hours,
)
from volunteering.volunteering.expense_claim_requests import _retry_snapshot_conflict
from volunteering.volunteering.hr_leave_balances import leave_type_label, lock_employee, require_unprocessed_salary
from volunteering.volunteering.hr_policy import require_policy_manager, reason_text
from volunteering.volunteering.payroll_attendance import follow_attendance, pay_by_day, save_decisions
from volunteering.volunteering.people_management import SEVAMRITA_COMPANY
from volunteering.volunteering.salary_slips_portal import can_manage_slips
from volunteering.volunteering.work_log_portal import get_work_log_calendar

ATTENDANCE_STATES = ("Present", "Half Day", "Absent", "Work From Home")


def _employee(employee):
	person = frappe.db.get_value(
		"Employee", {"name": employee, "company": SEVAMRITA_COMPANY},
		["name", "date_of_joining", "relieving_date", "user_id"], as_dict=True,
	) if employee else None
	if not person:
		frappe.throw(_("Choose a Sevamrita employee."), frappe.PermissionError)
	return person


def _employed(person, day):
	return (not person.date_of_joining or day >= person.date_of_joining) and (
		not person.relieving_date or day <= person.relieving_date
	)


def _is_own_record(person):
	return frappe.session.user != "Administrator" and frappe.session.user == person.user_id


def _attendance_summary(record):
	if not record:
		return None
	return {
		"status": record.status,
		"half_day_status": record.half_day_status,
		"leave_type": record.leave_type,
		"regularized": bool(record.custom_regularized),
		"version": f"{record.name}|{record.modified}",
	}


@frappe.whitelist(methods=["POST"])
def get_attendance_employees():
	require_policy_manager()
	return {
		"today": nowdate(),
		"employees": frappe.get_all(
			"Employee", filters={"company": SEVAMRITA_COMPANY},
			fields=["name", "employee_name", "status"], order_by="employee_name, name",
		),
		"statuses": ATTENDANCE_STATES,
	}


@frappe.whitelist(methods=["POST"])
def get_attendance_calendar(employee: str, month: str = ""):
	require_policy_manager()
	person = _employee(employee)
	calendar = get_work_log_calendar(month, person.name)
	first, last = calendar["days"][0]["date"], calendar["days"][-1]["date"]
	today = getdate(calendar["today"])
	attendance = {}
	for row in frappe.get_all("Attendance", filters={
		"employee": employee, "attendance_date": ["between", [first, last]], "docstatus": ["<", 2],
	}, fields=["name", "attendance_date", "modified", "status", "half_day_status", "leave_type", "custom_regularized"],
		order_by="docstatus desc, modified desc"):
		attendance.setdefault(row.attendance_date, _attendance_summary(row))
	payroll = frappe.get_all("Salary Slip", filters={
		"employee": employee, "docstatus": 1, "start_date": ["<=", last], "end_date": [">=", first],
	}, fields=["start_date", "end_date"])
	approved_leaves = frappe.get_all("Leave Application", filters={
		"employee": employee, "docstatus": 1, "status": "Approved",
		"from_date": ["<=", last], "to_date": [">=", first],
	}, fields=["from_date", "to_date", "leave_type"])
	pay = pay_by_day(employee, first, last)
	manages_pay = can_manage_slips("write") and not _is_own_record(person)
	for row in calendar["days"]:
		day = getdate(row["date"])
		row["pay"] = pay.get(day)
		row["attendance"] = attendance.get(day)
		row["in_employment"] = _employed(person, day)
		row["payroll_submitted"] = any(slip.start_date <= day <= slip.end_date for slip in payroll)
		row["approved_leave"] = next((leave_type_label(leave.leave_type, day) for leave in approved_leaves if leave.from_date <= day <= leave.to_date), "")
		row["can_add_log"] = bool(row["can_open"] and not row["name"] and not row["logging_off"] and not row["payroll_submitted"])
		row["can_correct"] = bool(
			day <= today and row["in_employment"] and not _is_own_record(person)
			and not row["payroll_submitted"] and not row["approved_leave"]
		)
		row["can_change_pay"] = bool(row["pay"] and manages_pay and not row["payroll_submitted"])
	return {
		"today": calendar["today"], "month": calendar["month"],
		"days": calendar["days"], "is_own_record": _is_own_record(person),
	}


@frappe.whitelist(methods=["POST"])
def correct_attendance(employee: str, work_date: str, status: str, reason: str, expected_version: str):
	require_policy_manager()
	reason = reason_text(reason)
	if status not in ATTENDANCE_STATES:
		frappe.throw(_("Choose a valid attendance status. Use the leave workflow to change approved leave."))
	try:
		day = date.fromisoformat(work_date)
	except (TypeError, ValueError):
		frappe.throw(_("Choose a valid attendance date."))
	return _retry_snapshot_conflict(lambda: _correct(employee, day, status, reason, expected_version))


def _correct(employee, day, status, reason, expected_version):
	lock_employee(employee)
	person = _employee(employee)
	if _is_own_record(person):
		frappe.throw(_("Another HR Manager must correct your attendance."), frappe.PermissionError)
	if day > getdate(nowdate()) or not _employed(person, day):
		frappe.throw(_("Choose today or a past date within the employee’s employment."))
	require_unprocessed_salary(employee, day, day)
	if get_approved_leave(employee, day):
		frappe.throw(_("Review the approved leave application before changing attendance for this date."))

	existing = get_attendance_record(employee, day, for_update=True)
	previous = _attendance_summary(existing)
	if cstr(expected_version) != (previous["version"] if previous else ""):
		frappe.throw(_("Attendance changed while you were reviewing it. Reload the calendar and try again."), frappe.TimestampMismatchError)
	name, _action = ensure_attendance(
		employee, day, status, working_hours=existing.working_hours if existing else get_submitted_work_log_hours(employee, day),
		half_day_status="Absent" if status == "Half Day" else None,
	)
	if not name:
		frappe.throw(_("The attendance record could not be updated."))
	attendance = frappe.get_doc("Attendance", name)
	attendance.db_set("custom_regularized", 1)
	follow_attendance(employee, day)
	attendance.add_comment("Info", _("HR attendance correction from {0} to {1}. {2}").format(
		frappe.utils.escape_html(existing.status if existing else _("No attendance recorded")),
		frappe.utils.escape_html(status),
		frappe.utils.escape_html(reason),
	))
	return _attendance_summary(attendance)


@frappe.whitelist(methods=["POST"])
def set_day_pay(employee: str, work_date: str, decision: str, reason: str, unpaid_days: float | str | None = None):
	"""Pay a day, or not, whatever its attendance says. The attendance itself is left as it is."""
	require_policy_manager()
	if not can_manage_slips("write"):
		frappe.throw(_("Only authorised HR payroll managers can change how a day is paid."), frappe.PermissionError)
	try:
		day = date.fromisoformat(work_date)
	except (TypeError, ValueError):
		frappe.throw(_("Choose a valid date."))
	return _retry_snapshot_conflict(lambda: _set_day_pay(employee, day, decision, unpaid_days, reason))


def _set_day_pay(employee, day, decision, unpaid_days, reason):
	lock_employee(employee)
	person = _employee(employee)
	if _is_own_record(person):
		frappe.throw(_("Another HR Manager must change how your day is paid."), frappe.PermissionError)
	require_unprocessed_salary(employee, day, day)
	# A salary slip follows the rules in force at the end of its month, so a single day must too.
	month_end = get_last_day(day)
	if day not in pay_by_day(employee, day, month_end):
		frappe.throw(_("Attendance does not decide this employee’s pay on this date."))
	save_decisions(frappe._dict(employee=employee, actual_start_date=day, actual_end_date=day), [
		{"date": str(day), "decision": decision, "unpaid_days": unpaid_days, "reason": reason},
	])
	return pay_by_day(employee, day, month_end)[day]
