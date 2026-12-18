"""Verified unpaid attendance used by Sevamrita's monthly payroll."""

from datetime import timedelta
import math

import frappe
from frappe import _
from frappe.utils import cstr, flt, getdate

from volunteering.volunteering.hr_policy import applies_to_employee, reason_text
from volunteering.volunteering.payroll_rows import COMPANY

DOCTYPE = "Payroll Attendance Decision"


def calendar_payroll(slip):
	return (
		slip.company == COMPANY and slip.payroll_frequency == "Monthly"
		and not slip.salary_slip_based_on_timesheet
		and getdate(slip.start_date).replace(day=1) == getdate(slip.end_date).replace(day=1)
	)


def reviews_attendance(slip, policy):
	return calendar_payroll(slip) and policy.get("attendance_based_payroll") and applies_to_employee(slip.employee, slip.end_date)


def attendance_review(slip):
	"""List scheduled days, their evidence and any HR decision. Weekly offs stay paid.

	When HR has turned off someone's work logging, a working day with no attendance
	counts as present. HR records an Unpaid decision only for a known absence.
	"""
	from volunteering.volunteering.employee_calendars import calendar_days
	from volunteering.volunteering.employee_requirements import requirements_by_employee, work_logs_disabled

	start, end = getdate(slip.actual_start_date), getdate(slip.actual_end_date)
	last_day = min(end, getdate())
	calendar = calendar_days(slip.employee, start.year)
	filters = {"employee": slip.employee, "docstatus": 1}
	attendance = {row.attendance_date: row for row in frappe.get_all("Attendance", filters={
		**filters, "attendance_date": ["between", [start, last_day]],
	}, fields=["attendance_date", "status", "half_day_status"])}
	logs = {row.date: row.total_hours for row in frappe.get_all("Daily Work Log", filters={
		**filters, "date": ["between", [start, last_day]],
	}, fields=["date", "total_hours"])}
	leaves = frappe.get_all("Leave Application", filters={
		**filters, "status": "Approved", "from_date": ["<=", last_day], "to_date": [">=", start],
	}, fields=["from_date", "to_date", "half_day", "half_day_date", "leave_type"])
	decisions = {row.attendance_date: row for row in frappe.get_all(DOCTYPE, filters={
		"employee": slip.employee, "attendance_date": ["between", [start, last_day]],
	}, fields=["attendance_date", "decision", "unpaid_days", "reason", "modified_by"])}
	requirements = requirements_by_employee([slip.employee], last_day)
	rows = []
	for offset in range((last_day - start).days + 1):
		day = start + timedelta(days=offset)
		if day in calendar:
			continue
		leave = next((row for row in leaves if row.from_date <= day <= row.to_date), None)
		available = 1.0
		if leave:
			available = 0.5 if leave.half_day and (leave.half_day_date == day or leave.from_date == leave.to_date) else 0
		mark = attendance.get(day) or frappe._dict()
		decision = decisions.get(day) if available else None
		logging_off = work_logs_disabled(slip.employee, day, requirements)
		present_by_default = bool(logging_off and not mark.status)
		confirmed = present_by_default or mark.status in ("Present", "Work From Home") or (
			mark.status == "Half Day" and available == 0.5 and mark.half_day_status == "Present"
		)
		# A revised leave approval may reduce the time available for an existing HR decision.
		invalid = bool(decision and decision.unpaid_days > available)
		rows.append({
			"date": day, "attendance": mark.status, "half_day_status": mark.half_day_status,
			"work_hours": logs.get(day), "work_logging_disabled": logging_off, "present_by_default": present_by_default,
			"leave_type": leave.leave_type if leave else None, "available_days": available,
			"decision": decision.decision if decision else "", "reason": decision.reason if decision else "",
			"reviewed_by": decision.modified_by if decision else "",
			"unpaid_days": flt(decision.unpaid_days) if decision and not invalid else 0,
			"pending": bool(available and (invalid or (not confirmed and not decision))),
		})
	return rows


def save_decisions(slip, changes):
	if not isinstance(changes, list) or not 1 <= len(changes) <= 31:
		frappe.throw(_("Choose at least one work date to review."))
	rows = {str(row["date"]): row for row in attendance_review(slip)}
	seen = set()
	for change in changes:
		key = cstr(change.get("date")) if isinstance(change, dict) else ""
		if key in seen or key not in rows or not rows[key]["available_days"]:
			frappe.throw(_("Choose a distinct scheduled date with time available for review."))
		seen.add(key)
		decision = change.get("decision")
		if decision not in ("Unpaid", "Exempt"):
			frappe.throw(_("Choose Unpaid or Paid exemption."))
		reason = reason_text(change.get("reason"))
		try:
			unpaid = round(float(change.get("unpaid_days")), 6) if decision == "Unpaid" else 0
		except (TypeError, ValueError):
			unpaid = 0
		if decision == "Unpaid" and (not math.isfinite(unpaid) or not 0 < unpaid <= rows[key]["available_days"]):
			frappe.throw(_("Enter verified unpaid time between zero and {0} days for {1}.").format(rows[key]["available_days"], key))
		name = frappe.db.get_value(DOCTYPE, {"employee": slip.employee, "attendance_date": key}, "name", for_update=True)
		doc = frappe.get_doc(DOCTYPE, name) if name else frappe.new_doc(DOCTYPE)
		doc.update({"employee": slip.employee, "attendance_date": key, "decision": decision, "unpaid_days": unpaid, "reason": reason})
		doc.save(ignore_permissions=True)
