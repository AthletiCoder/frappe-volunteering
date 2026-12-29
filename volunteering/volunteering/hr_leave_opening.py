"""The earned leave each person starts the 2027 leave policy with, entered by HR.

HR can enter and change it until the policy starts. It is then added to the leave ledger once;
later corrections are ordinary balance adjustments with a reason.
"""

import math

import frappe
from frappe import _
from frappe.utils import add_days, cstr, flt, getdate, now_datetime, nowdate

from volunteering.volunteering import hr_leave_balances as balances
from volunteering.volunteering.employee_requirements import leave_applies
from volunteering.volunteering.hr_policy import fixed_credits, policy_on, require_policy_manager
from volunteering.volunteering.payroll_rows import COMPANY

DOCTYPE = "HR Leave Opening"


def policy_start():
	"""The day leave credited on fixed dates began, or will begin."""
	for row in frappe.get_all("HR Policy Revision", fields=["effective_from", "settings"], order_by="effective_from asc, creation asc"):
		if fixed_credits(frappe.parse_json(row.settings)):
			return getdate(row.effective_from)


def _key(employee, start):
	return f"{employee}:{start}"


def unposted_opening(employee, start):
	row = frappe.db.get_value(DOCTYPE, {"unique_key": _key(employee, start)}, ["days", "posting"], as_dict=True)
	return flt(row.days) if row and not row.posting else 0


def post_opening(employee, start):
	if getdate(nowdate()) < getdate(start):
		return
	name = frappe.db.get_value(DOCTYPE, {"unique_key": _key(employee, start), "posting": ["is", "not set"]}, "name")
	if name:
		_post(employee, start, name)
	pay_out_excess(employee, start)


def pay_out_excess(employee, start):
	"""Leave above the limit becomes a payout once the policy has started."""
	from volunteering.volunteering.leave_payouts import OPENING, record_excess
	row = frappe.db.get_value(DOCTYPE, {"unique_key": _key(employee, start), "posting": ["is", "set"], "paid_out_days": [">", 0]},
		["paid_out_days", "payout_rate"], as_dict=True)
	if row:
		record_excess(employee, OPENING, start, flt(row.paid_out_days), flt(row.payout_rate) or None)


def _post(employee, start, name):
	doc = frappe.get_doc(DOCTYPE, name, for_update=True)
	posting = balances.post_leave(employee, balances.PAID, flt(doc.days), start, "Earned leave brought forward",
		"Opening balance", doc.name, f"opening:{employee}:{start}")
	doc.posting = posting.name
	doc.flags.opening_service = True
	doc.save(ignore_permissions=True)


def _people(start):
	return [row for row in frappe.get_all("Employee", filters={"company": COMPANY, "date_of_joining": ["<", start]},
		fields=["name", "employee_name", "user_id", "status", "relieving_date"], order_by="employee_name, name", limit_page_length=0)
		# Someone who left after the start still needs a balance for their settlement.
		if (row.status == "Active" or (row.relieving_date and getdate(row.relieving_date) >= getdate(start)))
		and leave_applies(row.name, max(getdate(nowdate()), start))]


def _balance_before(employee, start):
	return flt(balances.leave_balance(employee, balances.PAID, add_days(start, -1)), 3)


def _workspace():
	start = policy_start()
	if not start:
		return {"start": None, "rows": []}
	saved = {row.employee: row for row in frappe.get_all(DOCTYPE, filters={"effective_from": start}, fields=["*"], limit_page_length=0)}
	policy = policy_on(start)
	rows = []
	for person in _people(start):
		row, now = saved.get(person.name), _balance_before(person.name, start)
		rows.append({
			"employee": person.name, "employee_name": person.employee_name, "current_balance": now,
			"own": bool(person.user_id and person.user_id == frappe.session.user),
			"opening": {key: row[key] for key in ("modified", "remaining_days", "days", "paid_out_days", "payout_rate", "payout_amount", "entered_by")} if row else None,
			"added": bool(row and row.posting), "previous_balance": flt(row.previous_balance, 3) if row else None,
			# Leave approved or cancelled after HR entered the balance.
			"balance_changed": bool(row and flt(row.previous_balance, 3) != now),
		})
	return {"start": str(start), "before": str(add_days(start, -1)), "started": getdate(nowdate()) >= start, "limit": policy["carry_forward_days"],
		"first_credits": {"earned": policy["earned_leave_days"] / 4, "casual": policy["casual_leave_days"] / 4}, "rows": rows}


@frappe.whitelist(methods=["POST"])
def get_leave_openings():
	require_policy_manager()
	return _workspace()


def _number(value, label, person, low, high):
	try:
		number = float(value)
	except (TypeError, ValueError):
		number = math.nan
	if not math.isfinite(number) or not low <= number <= high:
		frappe.throw(_("Enter {0} for {1}.").format(label, person))
	return number


@frappe.whitelist(methods=["POST"])
def save_leave_openings(rows):
	from volunteering.volunteering.expense_claim_requests import _retry_snapshot_conflict

	require_policy_manager()
	rows = frappe.parse_json(rows)
	if not isinstance(rows, list) or not 1 <= len(rows) <= 500 or not all(isinstance(row, dict) for row in rows):
		frappe.throw(_("Enter at least one opening balance."))
	return _retry_snapshot_conflict(lambda: _save(rows))


def _save(rows):
	start = policy_start()
	if not start:
		frappe.throw(_("The new leave policy is not set up yet."))
	people, limit = {row.name: row for row in _people(start)}, flt(policy_on(start)["carry_forward_days"])
	for raw in sorted(rows, key=lambda row: cstr(row.get("employee"))):
		person = people.pop(raw.get("employee"), None)
		if not person:
			frappe.throw(_("Choose each active employee with leave once."))
		if person.user_id == frappe.session.user and frappe.session.user != "Administrator":
			frappe.throw(_("Another HR Manager or a System Manager must enter your own opening balance."), frappe.PermissionError)
		balances.lock_employee(person.name)
		name = frappe.db.get_value(DOCTYPE, {"unique_key": _key(person.name, start)}, "name", for_update=True)
		doc = frappe.get_doc(DOCTYPE, name) if name else frappe.new_doc(DOCTYPE)
		if cstr(doc.modified if name else "") != cstr(raw.get("expected_modified")):
			frappe.throw(_("The opening balance of {0} changed. Reload the page.").format(person.employee_name))
		remaining = _number(raw.get("remaining_days"), _("the leave remaining"), person.employee_name, -366, 366)
		if remaining * 4 % 1:
			frappe.throw(_("Use quarter days for {0}, for example 12.25.").format(person.employee_name))
		if doc.posting and remaining != flt(doc.remaining_days):
			frappe.throw(_("The opening balance of {0} is already in use. Adjust the balance in People instead, with a reason.").format(person.employee_name))
		paid_out = max(0, remaining - limit)
		rate = _number(raw.get("payout_rate") or 0, _("an average daily rate"), person.employee_name, 0, 1000000) if paid_out else 0
		if not doc.posting:
			doc.previous_balance = _balance_before(person.name, start)
		doc.update({
			"employee": person.name, "employee_name": person.employee_name, "effective_from": start, "unique_key": _key(person.name, start),
			"remaining_days": remaining, "days": remaining - paid_out, "paid_out_days": paid_out,
			"payout_rate": rate, "payout_amount": flt(paid_out * rate, 2),
			"entered_by": frappe.session.user, "entered_on": now_datetime(),
		})
		doc.flags.opening_service = True
		doc.save(ignore_permissions=True)
		if getdate(nowdate()) >= start:
			balances.ensure_current_balance(person.name)
	return _workspace()
