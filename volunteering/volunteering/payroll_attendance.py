"""How each day's attendance is paid in Sevamrita's monthly payroll, and HR's changes to that."""

from datetime import timedelta
import math

import frappe
from frappe import _
from frappe.utils import cstr, flt, getdate

from volunteering.volunteering.hr_leave_balances import leave_type_label
from volunteering.volunteering.hr_policy import applies_to_employee, policy_on, reason_text
from volunteering.volunteering.payroll_rows import COMPANY

DOCTYPE = "Payroll Attendance Decision"
NOT_RECORDED = "Not recorded"
REPLACED = "Replaced by an attendance correction"


def calendar_payroll(slip):
	return (
		slip.company == COMPANY and slip.payroll_frequency == "Monthly"
		and not slip.salary_slip_based_on_timesheet
		and getdate(slip.start_date).replace(day=1) == getdate(slip.end_date).replace(day=1)
	)


def reviews_attendance(slip, policy):
	return calendar_payroll(slip) and policy.get("attendance_based_payroll") and applies_to_employee(slip.employee, slip.end_date)


def _unpaid_by_hours(row, leave_share):
	"""The unpaid part of a working day when only the hours logged are paid, or None if that does not apply."""
	hours, full_day = flt(row["work_hours"]), flt(policy_on(row["date"])["full_day_hours"])
	if row["day_off"] or leave_share == 1 or not 0 < hours < full_day:
		return None
	return max(0, round(1 - leave_share - hours / full_day, 6))


def _automatic_unpaid(row, leave_share, regularized):
	"""The unpaid part of a working day that attendance alone implies, leaving out its leave. None: not known yet."""
	from volunteering.volunteering.attendance_service import is_grace_period_open

	rest = 1 - leave_share
	# Too few hours for a half day are paid for the time worked, unless HR itself marked the day.
	by_hours = None if regularized else _unpaid_by_hours(row, leave_share)
	short = rest if by_hours is None else by_hours
	status = row["attendance"]
	if not rest or row["present_by_default"] or status in ("Present", "Work From Home"):
		return 0
	if status == "Absent":
		return short
	if status == "Half Day":
		if not leave_share:
			return 0.5
		if row["half_day_status"] == "Present":
			return 0
		# Half-day leave marks the other half absent until a work log arrives.
		if not regularized and row["work_logging_disabled"]:
			return 0
		return None if not regularized and is_grace_period_open(row["date"]) else short
	return None


def _basis(row, leave_share):
	"""The attendance a decision was made for. The decision stands only while this stays the same."""
	if row["day_off"]:
		return "Day off"
	parts = [row["leave_type"], "half day" if leave_share == 0.5 else ""] if leave_share else []
	if leave_share < 1:
		parts += [row["attendance"], row["half_day_status"]]
		if row["work_hours"] and "Absent" in (row["attendance"], row["half_day_status"]):
			parts.append(f"{flt(row['work_hours'], 2):g} hours logged")
	return ", ".join(part for part in parts if part) or NOT_RECORDED


def _still_stands(decision, basis, mark, leave_unpaid):
	if not decision:
		return False
	if not decision.attendance_basis:
		# Saved before the attendance was kept with the decision.
		return not leave_unpaid and not (mark.modified and mark.modified > decision.modified)
	# A day HR decided before anything was recorded is later marked absent by the daily job.
	return decision.attendance_basis == basis or (decision.attendance_basis == NOT_RECORDED and basis.split(",")[0] == "Absent")


def attendance_review(slip):
	"""Every day up to today: its attendance, the pay that implies, and HR's change to it if any.

	Present is paid and absent is unpaid, except that hours too few for a half day are paid in proportion. Days off and paid leave are paid; leave without pay is not.
	When HR has turned off someone's work logging, a working day with no attendance counts as present.
	HR can pay or not pay any day without changing its attendance. Marking the attendance again drops
	that change, so pay follows attendance once more.

	``day_unpaid`` is the whole unpaid part of a day. ``unpaid_days`` leaves out leave without pay
	that the salary slip already counts from the leave application.
	"""
	from volunteering.volunteering.employee_calendars import calendar_days
	from volunteering.volunteering.employee_requirements import requirements_by_employee, work_logs_disabled

	start, end = getdate(slip.actual_start_date), getdate(slip.actual_end_date)
	last_day = min(end, getdate())
	calendar = calendar_days(slip.employee, start.year)
	filters = {"employee": slip.employee, "docstatus": 1}
	attendance = {row.attendance_date: row for row in frappe.get_all("Attendance", filters={
		**filters, "attendance_date": ["between", [start, last_day]],
	}, fields=["attendance_date", "status", "half_day_status", "custom_regularized", "modified"])}
	logs = {row.date: row.total_hours for row in frappe.get_all("Daily Work Log", filters={
		**filters, "date": ["between", [start, last_day]],
	}, fields=["date", "total_hours"])}
	leaves = frappe.get_all("Leave Application", filters={
		**filters, "status": "Approved", "from_date": ["<=", last_day], "to_date": [">=", start],
	}, fields=["from_date", "to_date", "half_day", "half_day_date", "leave_type"])
	without_pay = set(frappe.get_all("Leave Type", filters={"is_lwp": 1}, pluck="name"))
	decisions = {row.attendance_date: row for row in frappe.get_all(DOCTYPE, filters={
		"employee": slip.employee, "attendance_date": ["between", [start, last_day]],
	}, fields=["attendance_date", "decision", "unpaid_days", "reason", "modified_by", "modified", "attendance_basis"])}
	requirements = requirements_by_employee([slip.employee], last_day)
	rows = []
	for offset in range((last_day - start).days + 1):
		day = start + timedelta(days=offset)
		day_off = day in calendar
		leave = None if day_off else next((row for row in leaves if row.from_date <= day <= row.to_date), None)
		leave_share = 0
		if leave:
			leave_share = 0.5 if leave.half_day and (leave.half_day_date == day or leave.from_date == leave.to_date) else 1
		mark = attendance.get(day) or frappe._dict()
		logging_off = work_logs_disabled(slip.employee, day, requirements)
		row = {
			"date": day, "day_off": day_off, "attendance": mark.status, "half_day_status": mark.half_day_status,
			"work_hours": logs.get(day), "work_logging_disabled": logging_off,
			"present_by_default": bool(logging_off and not mark.status and not day_off and leave_share < 1),
			"leave_type": leave.leave_type if leave else None, "leave_label": leave_type_label(leave.leave_type, day) if leave else None, "half_day_leave": leave_share == 0.5,
		}
		leave_unpaid = leave_share if leave and leave.leave_type in without_pay else 0
		absence = 0 if day_off else _automatic_unpaid(row, leave_share, mark.custom_regularized)
		automatic = None if absence is None else leave_unpaid + absence
		by_hours = _unpaid_by_hours(row, leave_share)
		basis = _basis(row, leave_share)
		decision = decisions.get(day)
		if not _still_stands(decision, basis, mark, leave_unpaid):
			decision = None
		unpaid = flt(decision.unpaid_days) if decision else automatic
		rows.append({
			**row, "attendance_basis": basis, "automatic_unpaid": automatic, "day_unpaid": unpaid,
			"unpaid_by_hours": None if by_hours is None else leave_unpaid + by_hours,
			"full_day_hours": flt(policy_on(day)["full_day_hours"]),
			"unpaid_days": (unpaid if decision else absence) or 0,
			"decided": bool(decision), "changed_by_hr": bool(decision and automatic is not None and unpaid != automatic),
			"reason": decision.reason if decision else "", "reviewed_by": decision.modified_by if decision else "",
			"pending": unpaid is None,
		})
	return rows


def save_decisions(slip, changes):
	if not isinstance(changes, list) or not 1 <= len(changes) <= 31:
		frappe.throw(_("Choose at least one day."))
	rows = {str(row["date"]): row for row in attendance_review(slip)}
	seen = set()
	for change in changes:
		key = cstr(change.get("date")) if isinstance(change, dict) else ""
		if key in seen or key not in rows:
			frappe.throw(_("Choose different days, up to today, within the salary period."))
		seen.add(key)
		decision = change.get("decision")
		if decision not in ("Unpaid", "Exempt"):
			frappe.throw(_("Choose paid or unpaid."))
		reason = reason_text(change.get("reason"))
		try:
			unpaid = round(float(change.get("unpaid_days")), 6) if decision == "Unpaid" else 0
		except (TypeError, ValueError):
			unpaid = 0
		if decision == "Unpaid" and (not math.isfinite(unpaid) or not 0 < unpaid <= 1):
			frappe.throw(_("Enter the unpaid part of {0} as more than 0 and up to 1 day.").format(key))
		name = frappe.db.get_value(DOCTYPE, {"employee": slip.employee, "attendance_date": key}, "name", for_update=True)
		doc = frappe.get_doc(DOCTYPE, name) if name else frappe.new_doc(DOCTYPE)
		doc.update({
			"employee": slip.employee, "attendance_date": key, "decision": decision, "unpaid_days": unpaid,
			"reason": reason, "attendance_basis": rows[key]["attendance_basis"],
		})
		doc.save(ignore_permissions=True)


def follow_attendance(employee, day):
	"""Attendance was marked again, so an earlier pay decision no longer applies. It is kept for the record."""
	name = frappe.db.get_value(DOCTYPE, {"employee": employee, "attendance_date": day}, "name", for_update=True)
	if name:
		doc = frappe.get_doc(DOCTYPE, name)
		doc.attendance_basis = REPLACED
		doc.save(ignore_permissions=True)


def pay_by_day(employee, first, last):
	"""Each day's pay for one employee, or nothing where attendance does not decide pay."""
	person = frappe.db.get_value("Employee", employee, ["date_of_joining", "relieving_date"], as_dict=True)
	start = max(getdate(first), getdate(person.date_of_joining)) if person.date_of_joining else getdate(first)
	end = min(getdate(last), getdate(person.relieving_date)) if person.relieving_date else getdate(last)
	if start > end or not policy_on(last).get("attendance_based_payroll") or not applies_to_employee(employee, last):
		return {}
	period = frappe._dict(employee=employee, actual_start_date=start, actual_end_date=end)
	return {row["date"]: row for row in attendance_review(period)}
