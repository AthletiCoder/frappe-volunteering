"""My time in Home: the signed-in person's own days for a month.

Read only. Work logs are saved through work_log_portal and requests through time_leave_portal.
"""

import frappe
from frappe import _
from frappe.utils import add_days, getdate, nowdate

from volunteering.volunteering.day_off_pay import can_ask_ahead, worked_days
from volunteering.volunteering.employee_requirements import requirements_by_employee, work_logs_disabled
from volunteering.volunteering.hr_policy import applies_to_employee, is_policy_manager, policy_on
from volunteering.volunteering.late_work_logs import approved_days
from volunteering.volunteering.rest_runs import coming_run
from volunteering.volunteering.team_time import latest_closed_day, month_days
from volunteering.volunteering.work_log_portal import _calendar_employee, _month, in_employment, work_logging_access


@frappe.whitelist(methods=["POST"])
def get_my_month(month: str = ""):
	access = work_logging_access()
	if not access["employee"]:
		frappe.throw(_("My time needs an active employee record linked to your account."), frappe.PermissionError)
	person = _calendar_employee(access, "")
	first, last = _month(month)
	today = getdate(nowdate())
	# HR Managers may log their own older days, as in the work log editor.
	earliest = first if is_policy_manager() else getdate(add_days(today, -policy_on()["work_log_days"]))
	requirements = requirements_by_employee([person.name], last)
	reopened = approved_days(person.name, first, last)
	paid = frappe.get_all("Salary Slip", filters={"employee": person.name, "docstatus": 1, "start_date": ["<=", last], "end_date": [">=", first]},
		fields=["start_date", "end_date"])
	days = month_days([person], first, last, True, all_days_off=True)[person.name]
	extra_pay = {row.date: row.state for row in worked_days(person.name, first, last)}
	for row in days:
		day = getdate(row["date"])
		disabled = work_logs_disabled(person.name, day, requirements)
		row.update(
			# Days stay open while logging is off, so the screen can explain why.
			can_log=not row["log"] and in_employment(person, day) and (earliest <= day <= today or day in reopened),
			# Too late to log without the manager's approval. A draft never submitted counts too.
			can_ask_log=(not disabled and in_employment(person, day) and day < earliest and day not in reopened
				and row["status"] in ("Not filled", "Holiday", "Draft") and not any(slip.start_date <= day <= slip.end_date for slip in paid)),
			logging_off=disabled and not row["log"],
			extra_pay=extra_pay.get(day, ""),
			can_ask_rest=in_employment(person, day) and can_ask_ahead(person.name, day),
			attendance_applies=in_employment(person, day) and applies_to_employee(person.name, day),
		)
	return {
		"employee": person.name, "employee_name": person.employee_name, "month": first.strftime("%Y-%m"),
		"today": str(today), "closed_through": latest_closed_day().isoformat(), "days": days,
		"long_run": coming_run(person.name),
	}
