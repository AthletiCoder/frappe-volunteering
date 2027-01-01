"""Extra pay and rest days for work on a weekly off or a paid holiday, from January 2027.

The manager reviews the work log as usual, then an HR Manager decides the extra pay. Approved
work is added to that month's salary slip: twice the hourly wage for each hour on a weekly off,
or twice a day's wage for a paid holiday. The rest day itself is a compensatory credit.

Staff paid only by the hour get their usual hourly rate on any day. HR counts these hours in their
payable hours for the month, so nothing is decided or added here.
"""

from datetime import date, timedelta

import frappe
from frappe import _
from frappe.utils import cstr, escape_html, flt, get_url, getdate, now_datetime, nowdate

from volunteering.volunteering.hr_policy import applies_to_employee, is_policy_manager, policy_on, reason_text, require_policy_manager

PAY_FROM = date(2027, 1, 1)
WAGE_DAYS = 26
TIMES = 2
REST_WINDOW = 7
WEEKLY_OFF, HOLIDAY = "Weekly off", "Paid holiday"
COMPONENT = "Double pay for days off"
APPROVED, DECLINED = "Approved", "Declined"
WITH_MANAGER, WITH_HR = "With manager", "With HR"
HOURLY = "Usual hourly rate"
DECISION_FIELDS = ("day_off_decision", "day_off_reason", "day_off_decided_by", "day_off_decided_on")


def day_off(employee, day):
	"""Which kind of day off this is for the employee, after approved swaps. Empty before the policy starts."""
	from volunteering.volunteering.employee_calendars import calendar_days

	day = getdate(day)
	row = calendar_days(employee, day.year).get(day) if day >= PAY_FROM else None
	return "" if not row else WEEKLY_OFF if row["weekly_off"] else HOLIDAY


def extra_pay_kind(employee, day):
	return day_off(employee, day) if applies_to_employee(employee, day) else ""


def _state(log):
	if paid_by_hour(log.employee, log.date):
		return HOURLY
	if log.status == "Submitted":
		return WITH_MANAGER
	return log.day_off_decision or WITH_HR


def worked_days(employee, first, last):
	"""Submitted work on this employee's days off, and where each stands."""
	rows = []
	first = max(getdate(first), PAY_FROM)
	if first > getdate(last):
		return rows
	for log in frappe.get_all("Daily Work Log", filters={"employee": employee, "docstatus": 1, "date": ["between", [first, last]]},
		fields=["name", "employee", "date", "status", "total_hours", "day_off_decision"], order_by="date asc", limit_page_length=0):
		kind = extra_pay_kind(employee, log.date)
		if kind:
			rows.append(frappe._dict(log=log.name, date=log.date, kind=kind, hours=flt(log.total_hours), state=_state(log)))
	return rows


def _monthly_gross(employee, day):
	"""Monthly gross salary for the month of this day, with the regular monthly earnings."""
	from frappe.utils import get_last_day
	from volunteering.volunteering.hr_resources import payroll_profile_on

	profile = payroll_profile_on(employee, get_last_day(day))
	if not profile:
		return None
	return flt(profile["monthly_gross"]) + sum(
		flt(row["amount"]) for row in profile.get("payroll_rows") or [] if row["schedule"] == "Monthly" and row["kind"] == "Earning")


def paid_by_hour(employee, day):
	"""A recorded salary with no monthly pay to double."""
	return _monthly_gross(employee, day) == 0


def extra_pay(employee, day, kind, hours):
	"""What the work earns on top of the salary, or None when no salary is recorded yet."""
	gross = _monthly_gross(employee, day)
	if gross is None:
		return None
	daily = gross / WAGE_DAYS
	if kind == HOLIDAY:
		return flt(daily * TIMES, 2)
	return flt(daily / flt(policy_on(day)["full_day_hours"]) * TIMES * flt(hours), 2)


def slip_work(slip):
	"""Work on days off within a monthly salary slip, with its pay."""
	from volunteering.volunteering.payroll_attendance import calendar_payroll

	if not slip.employee or not calendar_payroll(slip):
		return []
	return [{**row, "amount": None if row.state == HOURLY else extra_pay(slip.employee, row.date, row.kind, row.hours)}
		for row in worked_days(slip.employee, slip.start_date, slip.end_date)]


def approved_pay(work):
	approved = [row for row in work if row["state"] == APPROVED]
	if any(row["amount"] is None for row in approved):
		frappe.throw(_("Save this employee's payroll profile before paying their work on days off."))
	return flt(sum(row["amount"] for row in approved), 2)


def ensure_component(name=COMPONENT, abbreviation="SFDOFF"):
	"""An earning Home adds to salary slips itself, in the same expense ledger as Basic pay."""
	from volunteering.volunteering.payroll_rows import COMPANY
	from volunteering.volunteering.salary_slips_portal import _configured_ledgers

	if frappe.db.exists("Salary Component", name):
		doc = frappe.get_doc("Salary Component", name)
		if doc.type != "Earning" or doc.disabled:
			frappe.throw(_("The salary component {0} must be an active earning.").format(name))
	else:
		doc = frappe.get_doc({"doctype": "Salary Component", "salary_component": name, "salary_component_abbr": abbreviation,
			"type": "Earning", "depends_on_payment_days": 0, "is_tax_applicable": 1})
	expense = _configured_ledgers()["expense"]
	missing = expense and not any(row.company == COMPANY and row.account for row in doc.accounts)
	if missing:
		doc.append("accounts", {"company": COMPANY, "account": expense})
	if doc.is_new() or missing:
		doc.save(ignore_permissions=True)
	return doc.name


def hold_salary(slip):
	"""Stop a salary being finalised while its work on days off is undecided."""
	pending = [row for row in slip_work(slip) if row["state"] in (WITH_MANAGER, WITH_HR)]
	if pending:
		frappe.throw(_("Work on these days off is still waiting for approval: {0}. Review it in Team time before submitting salary.").format(
			", ".join(_day(row["date"]) for row in pending)))
	for credit in frappe.get_all("Staff Time Request", filters={"employee": slip.employee, "request_type": "Compensatory Credit",
		"status": "Approved", "from_date": ["between", [max(getdate(slip.start_date), PAY_FROM), slip.end_date]]}, fields=["name", "from_date"]):
		if frappe.db.exists("Compensatory Leave Use", {"credit": credit.name}) and not frappe.db.exists(
			"Daily Work Log", {"employee": slip.employee, "date": credit.from_date, "docstatus": 1}):
			frappe.throw(_("A rest day was taken for work on {0}, but no work log is submitted for that day. Add the work log, or reverse the rest day, before submitting salary.").format(
				_day(credit.from_date)))


def log_details(doc, own):
	"""What the work log screen shows about a day off. Only HR Managers see the amount."""
	if doc.docstatus != 1:
		return None
	kind = extra_pay_kind(doc.employee, doc.date)
	if not kind:
		return None
	state, manages = _state(doc), is_policy_manager() and doc.employee != own
	from volunteering.volunteering.hr_leave_balances import salary_processed

	return {
		"kind": kind, "state": state, "reason": doc.day_off_reason or "",
		"decided_by": frappe.db.get_value("User", doc.day_off_decided_by, "full_name") if doc.day_off_decided_by else "",
		"can_decide": bool(manages and state not in (WITH_MANAGER, HOURLY) and not salary_processed(doc.employee, doc.date, doc.date)),
		"amount": extra_pay(doc.employee, doc.date, kind, doc.total_hours) if manages and state != HOURLY else None,
	}


def _day(value):
	return frappe.format(value, {"fieldtype": "Date"})


def tell_hr(doc):
	"""The manager reviewed work on a day off, so HR can now decide its pay."""
	from volunteering.volunteering.late_work_logs import hr_managers
	from volunteering.volunteering.time_leave_portal import _notify

	if not extra_pay_kind(doc.employee, doc.date) or paid_by_hour(doc.employee, doc.date):
		return
	own = frappe.db.get_value("Employee", doc.employee, "user_id")
	for user in hr_managers():
		if user != own:
			_notify(user, doc, _("{0} worked on a day off, {1}. The manager has reviewed it; decide the double pay.").format(
				escape_html(doc.employee_name), _day(doc.date)), get_url("/volunteering/team-time"))


def logs_for_hr(employees):
	"""Reviewed work on days off that HR has not decided, for the last few payroll months."""
	first = max(PAY_FROM, (getdate(nowdate()).replace(day=1) - timedelta(days=62)).replace(day=1))
	rows = frappe.get_all("Daily Work Log", filters={"employee": ["in", employees or ["__none__"]], "docstatus": 1, "status": "Reviewed",
		"day_off_decision": ["is", "not set"], "date": [">=", first]},
		fields=["name", "employee", "employee_name", "date", "total_hours", "modified"], order_by="date asc, employee_name asc", limit_page_length=0)
	return [row for row in rows if extra_pay_kind(row.employee, row.date) and not paid_by_hour(row.employee, row.date)]


@frappe.whitelist(methods=["POST"])
def decide_day_off_pay(name: str, expected_modified: str, decision: str, reason: str = ""):
	from volunteering.volunteering.expense_claim_requests import _retry_snapshot_conflict

	return _retry_snapshot_conflict(lambda: _decide(name, expected_modified, decision, reason))


def _decide(name, expected_modified, decision, reason):
	from volunteering.volunteering.hr_leave_balances import lock_employee, require_unprocessed_salary
	from volunteering.volunteering.time_leave_portal import _notify
	from volunteering.volunteering.work_log_portal import _check_version, get_work_log

	require_policy_manager()
	employee = frappe.db.get_value("Daily Work Log", name, "employee")
	if not employee:
		frappe.throw(_("This work log is unavailable."))
	lock_employee(employee)
	doc = frappe.get_doc("Daily Work Log", name, for_update=True)
	staff = frappe.db.get_value("Employee", employee, "user_id")
	if staff == frappe.session.user and staff != "Administrator":
		frappe.throw(_("Another HR Manager must decide the pay for your own work."), frappe.PermissionError)
	if decision not in (APPROVED, DECLINED):
		frappe.throw(_("Choose whether to approve the double pay."))
	if doc.docstatus != 1 or not extra_pay_kind(employee, doc.date):
		frappe.throw(_("This work log is not for a weekly off or paid holiday."))
	if paid_by_hour(employee, doc.date):
		frappe.throw(_("This employee is paid by the hour, at the usual rate on any day. Count these hours in their payable hours in Salary setup."))
	if doc.status != "Reviewed":
		frappe.throw(_("The manager must review this work log first."))
	_check_version(doc, expected_modified)
	reason = reason_text(reason) if decision == DECLINED or cstr(reason).strip() else ""
	require_unprocessed_salary(employee, doc.date, doc.date)
	doc.db_set({"day_off_decision": decision, "day_off_reason": reason,
		"day_off_decided_by": frappe.session.user, "day_off_decided_on": now_datetime()})
	outcome = _("approved") if decision == APPROVED else _("not approved")
	doc.add_comment("Info", _("Double pay {0} by {1}. {2}").format(outcome, frappe.session.user, escape_html(reason)))
	_notify(staff, doc, _("Double pay for your work on {0} was {1}.").format(_day(doc.date), outcome),
		get_url(f"/volunteering/my-time?date={getdate(doc.date)}"))
	return get_work_log(name=doc.name)


# Rest days

def rest_window(employee, worked):
	"""First and last day a rest day for this weekly off can be taken, or None for any other day."""
	worked = getdate(worked)
	if day_off(employee, worked) != WEEKLY_OFF:
		return None
	return worked - timedelta(days=REST_WINDOW), worked + timedelta(days=REST_WINDOW)


def can_ask_ahead(employee, day):
	"""A weekly off the employee is about to work, close enough for its rest day to come first."""
	today = getdate(nowdate())
	return bool(today < getdate(day) <= today + timedelta(days=REST_WINDOW) and rest_window(employee, day))
