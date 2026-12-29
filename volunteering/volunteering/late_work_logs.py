"""Asking to fill in a work log after its time is over.

The employee asks, their reporting manager decides and HR Managers are told. An approved
request reopens that one day for the employee; it never writes a log by itself.
"""

from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import escape_html, getdate, nowdate

LATE_LOG = "Late Work Log"


def approved_days(employee, first, last):
	"""Days in the range that an approved request has reopened for this employee."""
	return {getdate(day) for day in frappe.get_all("Staff Time Request", filters={
		"employee": employee, "request_type": LATE_LOG, "status": "Approved", "from_date": ["between", [first, last]],
	}, pluck="from_date", limit_page_length=0)} if employee else set()


def is_approved(employee, day):
	return bool(approved_days(employee, getdate(day), getdate(day)))


def earliest_open_day():
	"""The oldest day people can still log without asking."""
	from volunteering.volunteering.hr_policy import policy_on

	return getdate(nowdate()) - timedelta(days=int(policy_on()["work_log_days"]))


def check_request(employee, day):
	from volunteering.volunteering.employee_requirements import work_logs_disabled
	from volunteering.volunteering.hr_leave_balances import require_unprocessed_salary
	from volunteering.volunteering.work_log_portal import LOGGING_OFF_MESSAGE, in_employment

	day = getdate(day)
	if work_logs_disabled(employee, day):
		frappe.throw(_(LOGGING_OFF_MESSAGE), frappe.PermissionError)
	person = frappe.db.get_value("Employee", employee, ["date_of_joining", "relieving_date"], as_dict=True)
	if not in_employment(person, day):
		frappe.throw(_("Choose a day within your employment dates."))
	if day >= earliest_open_day():
		frappe.throw(_("You can still log work for this day yourself. No request is needed."))
	if frappe.db.exists("Daily Work Log", {"employee": employee, "date": day, "docstatus": 1}):
		frappe.throw(_("A work log is already submitted for this day."))
	require_unprocessed_salary(employee, day, day)


def _day(doc):
	return frappe.format(doc.from_date, {"fieldtype": "Date"})


def request_subject(doc, for_hr=False):
	subject = _("{0} asks to fill in the work log for {1}.").format(escape_html(doc.employee_name), _day(doc))
	if for_hr:
		manager = frappe.db.get_value("User", doc.approver, "full_name") or doc.approver
		subject += " " + _("Sent to {0} for approval.").format(escape_html(manager))
	return subject


def decision_subject(doc):
	if doc.status == "Approved":
		return _("You can now fill in your work log for {0}. Open My time and choose that day.").format(_day(doc))
	return _("Your request to fill in the work log for {0} was {1}.").format(_day(doc), _(doc.status).lower())


def hr_managers():
	"""Active HR Managers to tell about a request, whoever decides it."""
	holders = frappe.get_all("Has Role", filters={"role": "HR Manager", "parenttype": "User"}, pluck="parent")
	return sorted(frappe.get_all("User", filters={"name": ["in", [*holders, "__none__"]], "enabled": 1}, pluck="name"))
