"""Earned leave that was asked for and refused, from the January 2027 leave policy.

Each refusal is recorded on its own. The days stay in the balance and carry into the next year on top of
the usual limit, and are not paid out at the year end. Leave taken later uses the ordinary days first.
HR can leave a refusal out, for example when the same leave was moved to other dates.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, cstr, flt, getdate, now_datetime, nowdate

from volunteering.volunteering import hr_leave_balances as balances
from volunteering.volunteering.hr_policy import fixed_credits, leave_year, policy_on, reason_text, require_policy_manager

DOCTYPE = "HR Refused Leave"
FIELDS = ("name", "leave_application", "applied_on", "from_date", "to_date", "days", "refused_on", "refused_by", "reason", "counted", "note", "modified")


def keeps_days(leave_type, day):
	return leave_type == balances.PAID and fixed_credits(policy_on(leave_year(day)[0]))


def _save(doc):
	doc.flags.refusal_service = True
	doc.save(ignore_permissions=True)
	return doc


def on_leave_decided(doc, method=None):
	"""Record a rejected request, and take the record back if that rejection is cancelled."""
	if not keeps_days(doc.leave_type, doc.from_date):
		return
	name = frappe.db.get_value(DOCTYPE, {"leave_application": doc.name}, "name")
	if doc.docstatus == 2:
		if name and frappe.db.get_value(DOCTYPE, name, "counted"):
			_count(frappe.get_doc(DOCTYPE, name, for_update=True), 0, _("The rejected request was cancelled."))
		return
	if doc.status != "Rejected" or name:
		return
	refusal = _save(frappe.get_doc({"doctype": DOCTYPE, "employee": doc.employee, "employee_name": doc.employee_name, "leave_application": doc.name,
		"applied_on": getdate(doc.creation), "from_date": doc.from_date, "to_date": doc.to_date, "days": doc.total_leave_days,
		"refused_on": nowdate(), "refused_by": frappe.session.user, "reason": cstr(doc.flags.get("decision_reason")), "counted": 1}))
	_correct_carry(refusal)


def _correct_carry(refusal):
	# A refusal for last year, decided this year, changes what was carried forward.
	balances.correct_carry(refusal.employee, refusal.from_date, _("refused leave {0}").format(refusal.leave_application), f"{refusal.name}:{refusal.modified}")


def refused_days(employee, first, last):
	"""Refused days between two dates. The same day counts once, and not at all if paid leave was later given for it."""
	from volunteering.volunteering.time_leave_portal import leave_units

	if not frappe.db.table_exists(DOCTYPE):
		return 0
	names = frappe.get_all(DOCTYPE, filters={"employee": employee, "counted": 1, "from_date": ["<=", last], "to_date": [">=", first]}, pluck="leave_application")
	if not names:
		return 0
	fields = ["from_date", "to_date", "half_day", "half_day_date"]
	refused, given = {}, {}
	for row in frappe.get_all("Leave Application", filters={"name": ["in", names]}, fields=fields):
		for day, units in leave_units(employee, row.from_date, row.to_date, row.half_day, row.half_day_date):
			refused[day] = max(refused.get(day, 0), units)
	for row in frappe.get_all("Leave Application", filters={"employee": employee, "docstatus": 1, "status": "Approved",
		"leave_type": ["in", [balances.PAID, balances.CASUAL, balances.COMP]], "from_date": ["<=", last], "to_date": [">=", first]}, fields=fields):
		for day, units in leave_units(employee, row.from_date, row.to_date, row.half_day, row.half_day_date):
			given[day] = given.get(day, 0) + units
	return flt(sum(max(0, units - given.get(day, 0)) for day, units in refused.items() if getdate(first) <= day <= getdate(last)), 3)


def refused_kept(employee, year_start, unused):
	"""Refused days still in hand when ``unused`` days are left in the leave year that began on ``year_start``."""
	if unused <= 0 or not fixed_credits(policy_on(year_start)) or not frappe.db.table_exists(DOCTYPE):
		return 0
	first, last = leave_year(year_start)
	if not frappe.db.exists(DOCTYPE, {"employee": employee, "counted": 1, "from_date": ["<=", last]}):
		return 0
	before, earlier = getdate(add_days(first, -1)), 0
	if frappe.db.exists(DOCTYPE, {"employee": employee, "counted": 1, "from_date": ["<", first]}):
		allocation = balances.current_allocation(employee, balances.PAID, before)
		if allocation:
			from hrms.hr.doctype.leave_allocation.leave_allocation import get_unused_leaves

			earlier = refused_kept(employee, leave_year(before)[0], flt(get_unused_leaves(employee, balances.PAID, allocation.from_date, allocation.to_date)))
	return flt(min(unused, earlier + refused_days(employee, first, last)), 3)


def refused_now(employee, balance):
	return refused_kept(employee, leave_year()[0], balance)


# HR

def _workspace(employee):
	rows = frappe.get_all(DOCTYPE, filters={"employee": employee}, fields=list(FIELDS), order_by="from_date desc, creation desc", limit_page_length=0)
	names = {row.name: row.full_name for row in frappe.get_all("User", filters={"name": ["in", [row.refused_by for row in rows] or ["__none__"]]}, fields=["name", "full_name"])}
	person = frappe.db.get_value("Employee", employee, "user_id")
	return {"own": bool(person and person == frappe.session.user and frappe.session.user != "Administrator"),
		"kept": refused_now(employee, balances.leave_balance(employee, balances.PAID)) if rows else 0,
		"rows": [{**row, **{key: str(row[key] or "") for key in ("applied_on", "from_date", "to_date", "refused_on", "modified")},
			"refused_by": names.get(row.refused_by, row.refused_by)} for row in rows]}


def _check(employee):
	from volunteering.volunteering.payroll_rows import COMPANY

	require_policy_manager()
	if not frappe.db.exists("Employee", {"name": employee, "company": COMPANY}):
		frappe.throw(_("Choose a Sevamrita employee."), frappe.PermissionError)


@frappe.whitelist(methods=["POST"])
def get_refused_leave(employee: str):
	_check(employee)
	return _workspace(employee)


@frappe.whitelist(methods=["POST"])
def count_refused_leave(name: str, expected_modified: str, counted: int, reason: str):
	from volunteering.volunteering.expense_claim_requests import _retry_snapshot_conflict

	return _retry_snapshot_conflict(lambda: _change(name, expected_modified, cint(counted), reason))


def _change(name, expected_modified, counted, reason):
	employee = frappe.db.get_value(DOCTYPE, name, "employee")
	if not employee:
		frappe.throw(_("This refused leave record is unavailable."))
	_check(employee)
	if frappe.db.get_value("Employee", employee, "user_id") == frappe.session.user and frappe.session.user != "Administrator":
		frappe.throw(_("Another HR Manager or a System Manager must handle your own refused leave."), frappe.PermissionError)
	balances.lock_employee(employee)
	doc = frappe.get_doc(DOCTYPE, name, for_update=True)
	if cstr(doc.modified) != cstr(expected_modified):
		frappe.throw(_("This record changed. Reload the page."), frappe.TimestampMismatchError)
	if counted and frappe.db.get_value("Leave Application", doc.leave_application, "docstatus") != 1:
		frappe.throw(_("The rejected request was cancelled, so its days cannot be counted."))
	_count(doc, counted, reason_text(reason))
	return _workspace(employee)


def _count(doc, counted, reason):
	if cint(doc.counted) == counted:
		return
	doc.update({"counted": counted, "note": reason, "changed_by": frappe.session.user, "changed_on": now_datetime()})
	_save(doc)
	_correct_carry(doc)
