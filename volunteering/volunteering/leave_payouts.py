"""Earned leave paid out in money, from the January 2027 leave policy.

There are four kinds: days above the carry-forward limit when the policy starts or a year ends, days an
employee asks to be paid for, and the settlement when someone leaves. HR enters the average daily rate.
A payout is added to the first monthly salary slip that ends on or after its date, or HR records that it
was paid separately. In a slip it counts as paid once Accounts has paid that salary in full.
"""

import math

import frappe
from frappe import _
from frappe.utils import add_days, add_months, cstr, escape_html, flt, formatdate, get_url, getdate, now_datetime, nowdate

from volunteering.volunteering import hr_leave_balances as balances
from volunteering.volunteering.employee_requirements import leave_applies
from volunteering.volunteering.hr_policy import fixed_credits, is_policy_manager, leave_year, policy_on, reason_text, require_policy_manager
from volunteering.volunteering.payroll_rows import COMPANY

DOCTYPE = "HR Leave Payout"
COMPONENT = "Leave payout"
OPENING, YEAR_END, ASKED, LEAVING = "Opening balance", "Year end", "Requested", "Leaving"
REQUESTED, TO_PAY, IN_SLIP, PAID, NOTHING, DECLINED, CANCELLED = "Requested", "To pay", "In salary slip", "Paid", "Nothing to pay", "Declined", "Cancelled"
GIVEN = (IN_SLIP, PAID)  # No longer HR's to change without cancelling the slip or the payment.
KEEP_DAYS = 30  # An employee can ask to be paid for earned leave above this balance.
LEAVING_REASONS = ("Resignation, discharge or dismissal", "Retirement", "Death")
FIELDS = ("name", "employee", "employee_name", "kind", "status", "leave_date", "days", "rate", "amount", "reason", "leaving_reason",
	"unearned_days", "due_on", "salary_slip", "paid_on", "payment_note", "modified")
MAX_RATE = 1000000


def _quarters(days, rounding=math.floor):
	"""Leave is kept in quarter days."""
	return rounding(round(flt(days) * 4, 6)) / 4


def _save(doc):
	doc.amount = flt(flt(doc.days) * flt(doc.rate), 2)
	doc.flags.payout_service = True
	doc.save(ignore_permissions=True)
	return doc


def _new(employee, kind, leave_date, days, key, **values):
	return _save(frappe.get_doc({"doctype": DOCTYPE, "employee": employee, "kind": kind, "leave_date": leave_date, "days": days,
		"employee_name": frappe.db.get_value("Employee", employee, "employee_name"), "unique_key": key, "status": TO_PAY, **values}))


def _retry(work):
	from volunteering.volunteering.expense_claim_requests import _retry_snapshot_conflict

	return _retry_snapshot_conflict(work)


# Days above the carry-forward limit

def record_excess(employee, kind, start, days, rate=None):
	"""Keep one payout in step with the days above the limit, until it is paid."""
	key = f"{kind}:{employee}:{start}"
	name = frappe.db.get_value(DOCTYPE, {"unique_key": key}, "name")
	if not name:
		return _new(employee, kind, start, days, key, rate=flt(rate)) if days > 0 else None
	doc = frappe.get_doc(DOCTYPE, name, for_update=True)
	if doc.days == days and (rate is None or flt(rate) == flt(doc.rate)):
		return doc
	if doc.status in GIVEN:
		if kind == OPENING:
			frappe.throw(_("The payout for {0} is already paid or in a salary slip.").format(doc.employee_name))
		doc.add_comment("Info", _("The days above the limit changed from {0:g} to {1:g} after this was paid or added to a salary slip. Correct the difference by hand.").format(flt(doc.days), flt(days)))
		return doc
	doc.update({"days": days, "rate": doc.rate if rate is None else flt(rate), "status": TO_PAY if days > 0 else CANCELLED})
	return _save(doc)


# Leaving

def _balance_at(employee, leave_type, day):
	"""The balance on a past day. HRMS dates every credit from the start of the leave year, so later ones are taken off."""
	later = frappe.get_all("HR Leave Posting", filters={"employee": employee, "leave_type": leave_type, "source": "Scheduled credit",
		"posting_date": ["between", [add_days(day, 1), leave_year(day)[1]]]}, pluck="days")
	return flt(balances.leave_balance(employee, leave_type, day) - sum(later), 3)


def _unearned(employee, day):
	"""The part of the current quarter's credit not yet earned by the leaving date, in the employee's favour."""
	start = leave_year(day)[0]
	posted = set(frappe.get_all("HR Leave Posting", filters={"employee": employee, "source": "Scheduled credit"}, pluck="unique_key"))
	credits = [(when, days) for when, leave_type, days in balances.scheduled_credits(employee, start)
		if leave_type == balances.PAID and when <= day and balances._credit_key(employee, leave_type, when) in posted]
	months = (day.year - start.year) * 12 + day.month - start.month
	first = getdate(add_months(start, months // 3 * 3))
	last = getdate(add_days(add_months(first, 3), -1))
	current = [row for row in credits if row[0] >= first]
	if not current:
		return 0
	when, days = current[-1]
	# A joiner's credit counts the whole month they joined in.
	first = max(first, when.replace(day=1))
	earned = _quarters(days * ((day - first).days + 1) / ((last - first).days + 1), math.ceil)
	return max(0, days - earned)


def _due_date(employee, day, reason):
	from volunteering.volunteering.employee_calendars import holiday_on

	if reason != LEAVING_REASONS[0]:
		return getdate(add_months(day, 2))
	left = 2
	while left:
		day = getdate(add_days(day, 1))
		left -= not holiday_on(employee, day)
	return day


def _settlement_on(employee):
	return frappe.db.get_value(DOCTYPE, {"employee": employee, "kind": LEAVING, "status": ["!=", CANCELLED]}, ["name", "leave_date"], as_dict=True)


def settlement_applies(employee, relieving_date):
	return bool(relieving_date and fixed_credits(policy_on(leave_year(relieving_date)[0])) and leave_applies(employee, relieving_date))


def _settlement(employee):
	"""What leaving means for this person's leave, or None when there is nothing to settle."""
	day = frappe.db.get_value("Employee", employee, "relieving_date")
	day = getdate(day) if day else None
	if not settlement_applies(employee, day):
		return None
	done = _settlement_on(employee)
	result = {"leaving_on": str(day), "settled": bool(done), "reasons": LEAVING_REASONS, "problem": "",
		"date_changed": bool(done and getdate(done.leave_date) != day)}
	if done:
		return result
	if day > getdate(nowdate()):
		return {**result, "problem": _("You can settle the leave from {0}.").format(_day(day))}
	balances.ensure_current_balance(employee, day)
	if balances.is_policy_start(leave_year(day)[0]) and not frappe.db.exists("HR Leave Opening", {"employee": employee}) and getdate(
		frappe.db.get_value("Employee", employee, "date_of_joining")) < leave_year(day)[0]:
		result["problem"] = _("Enter their opening balance in HR setup first.")
	elif frappe.db.exists("Leave Application", {"employee": employee, "docstatus": 0, "status": "Open"}):
		result["problem"] = _("Decide their open leave requests first.")
	elif frappe.db.exists("Leave Application", {"employee": employee, "docstatus": 1, "status": "Approved", "to_date": [">", day]}):
		result["problem"] = _("Cancel their approved leave after {0} first.").format(_day(day))
	elif frappe.db.exists(DOCTYPE, {"employee": employee, "kind": ASKED, "status": ["in", [TO_PAY, *GIVEN]], "leave_date": [">", day]}):
		result["problem"] = _("Cancel the leave payout approved after {0} first.").format(_day(day))
	balance = _balance_at(employee, balances.PAID, day)
	unearned = min(_unearned(employee, day), max(0, balance))
	return {**result, "balance": balance, "unearned": unearned, "payable": max(0, flt(balance - unearned, 3)),
		"casual": max(0, _balance_at(employee, balances.CASUAL, day)),
		"due_on": {reason: str(_due_date(employee, day, reason)) for reason in LEAVING_REASONS},
		"salary_done": bool(balances.salary_processed(employee, day, day))}


def _close_leave(doc, settlement):
	"""Take the whole balance out of the leave account, with one entry for each reason."""
	day, employee = getdate(doc.leave_date), doc.employee

	def take(leave_type, days, when, reason, part):
		if days:
			balances.post_leave(employee, leave_type, -days, when, reason, "Leave payout", doc.name, f"payout:{doc.name}:{part}")

	take(balances.PAID, settlement["unearned"], day, "Not earned by the leaving date", "unearned")
	take(balances.PAID, settlement["payable"], day, "Paid out on leaving", "paid")
	take(balances.CASUAL, settlement["casual"], day, "Casual leave ends on leaving", "casual")
	for row in frappe.get_all("HR Leave Posting", filters={"employee": employee, "posting_date": [">", day], "days": [">", 0],
		"source": ["in", ["Scheduled credit", "Carry forward"]], "leave_type": ["in", [balances.PAID, balances.CASUAL]]},
		fields=["name", "leave_type", "days", "posting_date"]):
		take(row.leave_type, row.days, row.posting_date, "Credited after the leaving date", row.name)


@frappe.whitelist(methods=["POST"])
def settle_leave(employee: str, leaving_on: str, payable: float, leaving_reason: str, rate: float = 0):
	require_policy_manager()
	return _retry(lambda: _settle(employee, leaving_on, payable, leaving_reason, rate))


def _settle(employee, leaving_on, payable, leaving_reason, rate):
	_manage(employee)
	now = _settlement(employee)
	if not now:
		frappe.throw(_("Enter the relieving date in their record first."))
	if now["settled"]:
		frappe.throw(_("This person's leave is already settled."))
	if now["problem"]:
		frappe.throw(now["problem"])
	if leaving_reason not in LEAVING_REASONS:
		frappe.throw(_("Choose why they are leaving."))
	if now["leaving_on"] != cstr(leaving_on) or flt(now["payable"], 3) != flt(payable, 3):
		frappe.throw(_("The leaving date or leave balance changed. Reload the page."))
	rate = _rate(rate) if now["payable"] else 0
	for name in frappe.get_all(DOCTYPE, filters={"employee": employee, "status": REQUESTED}, pluck="name"):
		request = frappe.get_doc(DOCTYPE, name)
		request.update({"status": CANCELLED, "payment_note": _("Included in the leaving settlement.")})
		_save(request)
	for name in frappe.get_all(DOCTYPE, filters={"employee": employee, "kind": YEAR_END, "leave_date": [">", now["leaving_on"]], "status": ["!=", CANCELLED]}, pluck="name"):
		# A new leave year began after they left; those days are part of this settlement.
		excess = frappe.get_doc(DOCTYPE, name, for_update=True)
		if excess.status in GIVEN:
			frappe.throw(_("Leave from the year they left was already paid out at the year end. Undo that payout first."))
		excess.status = CANCELLED
		_save(excess)
	doc = _new(employee, LEAVING, now["leaving_on"], now["payable"], f"leaving:{employee}:{frappe.generate_hash(length=10)}", rate=rate,
		unearned_days=now["unearned"], leaving_reason=leaving_reason, due_on=now["due_on"][leaving_reason] if now["payable"] else None,
		status=TO_PAY if now["payable"] else NOTHING, decided_by=frappe.session.user, decided_on=now_datetime())
	_close_leave(doc, now)
	return _workspace(employee)


# What an employee can ask for

def _payable_on_request(employee):
	"""Days above the limit an employee keeps, without touching leave already asked for."""
	today = getdate(nowdate())
	start, end = leave_year(today)
	if not leave_applies(employee, today) or not fixed_credits(policy_on(start)) or frappe.db.get_value("Employee", employee, "relieving_date"):
		return 0
	rows = balances._movements(employee, balances.PAID, start, end, include_open=True)
	points = {today} | {day for day, _change in rows if day > today}
	lowest = min(sum(change for day, change in rows if day <= point) for point in points)
	return max(0, _quarters(min(balances.leave_balance(employee, balances.PAID, today) - KEEP_DAYS, lowest)))


def _own_employee():
	employee = frappe.db.get_value("Employee", {"user_id": frappe.session.user, "status": "Active", "company": COMPANY}, "name")
	if not employee:
		frappe.throw(_("Leave payouts need an active employee record linked to your account."), frappe.PermissionError)
	return employee


def _rows(employee):
	return [{**row, "leave_date": str(row.leave_date), "modified": str(row.modified), "needs_rate": row.status == TO_PAY and not row.rate}
		for row in with_payment(frappe.get_all(DOCTYPE, filters={"employee": employee}, fields=list(FIELDS), order_by="creation desc", limit_page_length=0))]


def _mine(employee):
	return {"keep_days": KEEP_DAYS, "payable_days": _payable_on_request(employee),
		"payouts": [{key: row[key] for key in ("name", "kind", "status", "leave_date", "days", "amount", "reason", "payment_note", "paid_on", "modified")}
			for row in _rows(employee) if row["status"] != CANCELLED]}


@frappe.whitelist(methods=["POST"])
def get_my_leave_payouts():
	return _mine(_own_employee())


@frappe.whitelist(methods=["POST"])
def ask_leave_payout(days: float, reason: str = ""):
	return _retry(lambda: _ask(days, reason))


def _ask(days, reason):
	from volunteering.volunteering.late_work_logs import hr_managers

	employee = _own_employee()
	balances.lock_employee(employee)
	balances.ensure_current_balance(employee)
	if frappe.db.exists(DOCTYPE, {"employee": employee, "status": REQUESTED}):
		frappe.throw(_("Your last payout request is still waiting for HR."))
	_check_days(employee, days)
	doc = _new(employee, ASKED, nowdate(), flt(days), f"asked:{employee}:{frappe.generate_hash(length=10)}", status=REQUESTED,
		reason=cstr(reason).strip()[:500], requested_by=frappe.session.user)
	for user in hr_managers():
		_tell(user, doc, _("{0} asked to be paid for {1:g} days of earned leave.").format(escape_html(doc.employee_name), doc.days), _person_link(employee))
	return _mine(employee)


def _check_days(employee, days):
	most = _payable_on_request(employee)
	if not math.isfinite(flt(days)) or flt(days) <= 0 or _quarters(days) != flt(days):
		frappe.throw(_("Enter the days in quarters, for example 2.5."))
	if flt(days) > most:
		frappe.throw(_("Only earned leave above {0} days can be paid out. {1:g} days are available now.").format(KEEP_DAYS, most))


@frappe.whitelist(methods=["POST"])
def withdraw_leave_payout(name: str):
	employee = _own_employee()
	balances.lock_employee(employee)
	doc = frappe.get_doc(DOCTYPE, name, for_update=True) if frappe.db.exists(DOCTYPE, {"name": name, "employee": employee}) else None
	if not doc or doc.status != REQUESTED:
		frappe.throw(_("Only a payout request that HR has not decided can be withdrawn."))
	doc.status = CANCELLED
	_save(doc)
	return _mine(employee)


# HR

def _manage(employee):
	"""Lock an employee whose payouts this HR user may decide."""
	require_policy_manager()
	person = frappe.db.get_value("Employee", {"name": employee, "company": COMPANY}, ["name", "user_id"], as_dict=True)
	if not person:
		frappe.throw(_("Choose a Sevamrita employee."), frappe.PermissionError)
	if person.user_id and person.user_id == frappe.session.user and frappe.session.user != "Administrator":
		frappe.throw(_("Another HR Manager or a System Manager must handle your own leave payout."), frappe.PermissionError)
	balances.lock_employee(employee)


def _open(name, expected_modified):
	employee = frappe.db.get_value(DOCTYPE, name, "employee")
	if not employee:
		frappe.throw(_("This leave payout is unavailable."))
	_manage(employee)
	doc = frappe.get_doc(DOCTYPE, name, for_update=True)
	if cstr(doc.modified) != cstr(expected_modified):
		frappe.throw(_("This leave payout changed. Reload the page."), frappe.TimestampMismatchError)
	return doc


def _rate(value):
	value = flt(value, 2)
	if not math.isfinite(value) or not 0 < value <= MAX_RATE:
		frappe.throw(_("Enter the average daily rate."))
	return value


def _workspace(employee):
	person = frappe.db.get_value("Employee", employee, "user_id")
	return {"own": bool(person and person == frappe.session.user and frappe.session.user != "Administrator"),
		"payouts": _rows(employee), "settlement": _settlement(employee), "today": nowdate()}


@frappe.whitelist(methods=["POST"])
def get_leave_payouts(employee: str):
	require_policy_manager()
	if not frappe.db.exists("Employee", {"name": employee, "company": COMPANY}):
		frappe.throw(_("Choose a Sevamrita employee."), frappe.PermissionError)
	return _retry(lambda: _workspace(employee))


@frappe.whitelist(methods=["POST"])
def decide_leave_payout(name: str, expected_modified: str, decision: str, rate: float = 0, reason: str = ""):
	return _retry(lambda: _decide(name, expected_modified, decision, rate, reason))


def _decide(name, expected_modified, decision, rate, reason):
	doc = _open(name, expected_modified)
	if doc.status != REQUESTED:
		frappe.throw(_("This payout request is already decided."))
	if decision not in ("Approved", "Declined"):
		frappe.throw(_("Choose whether to approve this payout."))
	doc.update({"decided_by": frappe.session.user, "decided_on": now_datetime()})
	if decision == "Approved":
		balances.ensure_current_balance(doc.employee)
		_check_days(doc.employee, doc.days)
		doc.update({"status": TO_PAY, "rate": _rate(rate), "leave_date": nowdate()})
		balances.post_leave(doc.employee, balances.PAID, -flt(doc.days), nowdate(), "Paid out at the employee's request", "Leave payout",
			doc.name, f"payout:{doc.name}:paid")
	else:
		doc.update({"status": DECLINED, "payment_note": reason_text(reason)})
	_save(doc)
	_tell(frappe.db.get_value("Employee", doc.employee, "user_id"), doc, _("Your request to be paid for {0:g} days of earned leave was {1}.").format(
		flt(doc.days), _("approved") if doc.status == TO_PAY else _("not approved")), get_url("/volunteering/my-time"))
	return _workspace(doc.employee)


@frappe.whitelist(methods=["POST"])
def set_leave_payout_rate(name: str, expected_modified: str, rate: float):
	return _retry(lambda: _set_rate(name, expected_modified, rate))


def _set_rate(name, expected_modified, rate):
	doc = _open(name, expected_modified)
	if doc.status != TO_PAY:
		frappe.throw(_("Only an unpaid payout can be changed."))
	doc.rate = _rate(rate)
	_save(doc)
	if doc.kind == OPENING:
		opening = frappe.db.get_value("HR Leave Opening", {"unique_key": f"{doc.employee}:{doc.leave_date}"}, "name")
		frappe.db.set_value("HR Leave Opening", opening, {"payout_rate": doc.rate, "payout_amount": doc.amount})
	return _workspace(doc.employee)


@frappe.whitelist(methods=["POST"])
def mark_leave_payout_paid(name: str, expected_modified: str, paid_on: str, note: str):
	"""Paid outside a salary slip, for example to meet the leaving deadline. Accounts records the money."""
	return _retry(lambda: _mark_paid(name, expected_modified, paid_on, note))


def _mark_paid(name, expected_modified, paid_on, note):
	doc = _open(name, expected_modified)
	if doc.status != TO_PAY or not doc.rate:
		frappe.throw(_("Enter the rate of an unpaid payout first."))
	if not paid_on or getdate(paid_on) > getdate(nowdate()):
		frappe.throw(_("Enter the day it was paid, up to today."))
	doc.update({"status": PAID, "paid_on": getdate(paid_on), "payment_note": reason_text(note)})
	_save(doc)
	return _workspace(doc.employee)


@frappe.whitelist(methods=["POST"])
def undo_leave_payout(name: str, expected_modified: str, reason: str):
	"""Correct a mistake: first the separate payment, then the payout itself."""
	return _retry(lambda: _undo(name, expected_modified, reason))


def _undo(name, expected_modified, reason):
	doc, reason = _open(name, expected_modified), reason_text(reason)
	if doc.salary_slip:
		frappe.throw(_("This is in salary slip {0}. Cancel that slip first.").format(doc.salary_slip))
	if doc.status == PAID:
		doc.update({"status": TO_PAY, "paid_on": None, "payment_note": ""})
	elif doc.status in (TO_PAY, NOTHING) and doc.kind in (ASKED, LEAVING):
		if leave_year(doc.leave_date)[0] != leave_year()[0]:
			frappe.throw(_("This payout is from an earlier leave year. Adjust the leave balance instead."))
		for row in frappe.get_all("HR Leave Posting", filters={"source": "Leave payout", "source_name": doc.name}, fields=["name", "leave_type", "days", "posting_date"]):
			balances.post_leave(doc.employee, row.leave_type, -row.days, row.posting_date, "Leave payout cancelled", "Leave payout cancelled",
				doc.name, f"undo:{row.name}")
		doc.status = CANCELLED
	else:
		frappe.throw(_("This payout cannot be cancelled."))
	_save(doc)
	doc.add_comment("Info", _("Changed back by {0}: {1}").format(frappe.session.user, escape_html(reason)))
	return _workspace(doc.employee)


def waiting_for_hr(user):
	"""Payouts that need HR: requests, missing rates and people who left without a settlement."""
	if not is_policy_manager(user) or not frappe.db.table_exists(DOCTYPE):
		return []
	mine, items = frappe.db.get_value("Employee", {"user_id": user}, "name"), []
	for row in frappe.get_all(DOCTYPE, filters={"status": ["in", [REQUESTED, TO_PAY]], "employee": ["!=", mine or ""]},
		fields=["name", "employee", "employee_name", "status", "kind", "days", "rate", "due_on", "modified"], limit_page_length=0):
		due = row.due_on and getdate(row.due_on) <= getdate(nowdate())
		if row.status == REQUESTED:
			text = _("Asked to be paid for {0:g} days of leave").format(row.days)
		elif not row.rate:
			text = _("Enter the daily rate for {0:g} days of leave").format(row.days)
		elif due:
			text = _("Leaving settlement was due on {0}").format(_day(row.due_on))
		else:
			continue
		items.append(_waiting(f"{DOCTYPE}::{row.name}", row, text, row.modified))
	from volunteering.volunteering.hr_leave_opening import policy_start

	start = policy_start()
	if start:
		for person in frappe.get_all("Employee", filters={"company": COMPANY, "relieving_date": ["between", [start, nowdate()]],
			"name": ["!=", mine or "__none__"]}, fields=["name as employee", "employee_name", "relieving_date", "modified"], limit_page_length=0):
			if not _settlement_on(person.employee) and settlement_applies(person.employee, person.relieving_date):
				items.append(_waiting(f"Leaving::{person.employee}", person, _("Settle leave: left on {0}").format(_day(person.relieving_date)), person.modified))
	return items


def _waiting(key, person, text, modified):
	return {"id": key, "kind": _("Leave payout"), "title": person.employee_name, "subtitle": text,
		"route": f"/volunteering/people/{person.employee}?tab=leave", "modified": str(modified)}


# Salary slips

def slip_payouts(slip):
	"""Leave this monthly slip pays out, or already paid."""
	from volunteering.volunteering.payroll_attendance import calendar_payroll

	if not slip.employee or not calendar_payroll(slip) or not frappe.db.table_exists(DOCTYPE):
		return []
	fields = ["name", "kind", "status", "days", "rate", "amount"]
	# While a slip is being submitted it is still a draft in the database, and its pay is worked out once more.
	saved = frappe.db.get_value("Salary Slip", slip.name, "docstatus") if slip.name else 0
	if saved:
		return frappe.get_all(DOCTYPE, filters={"salary_slip": slip.name}, fields=fields, order_by="creation asc") if saved == 1 else []
	return frappe.get_all(DOCTYPE, filters={"employee": slip.employee, "status": TO_PAY, "leave_date": ["<=", slip.end_date]},
		fields=fields, order_by="creation asc")


def payout_pay(slip):
	return flt(sum(flt(row.amount) for row in slip_payouts(slip)), 2)


def hold_salary(slip):
	if any(not row.rate for row in slip_payouts(slip)):
		frappe.throw(_("Enter the daily rate for this employee's leave payout in People, under Leave, before submitting salary."))


def add_to_slip(slip):
	for name in _on_slip(slip):
		doc = frappe.get_doc(DOCTYPE, name, for_update=True)
		doc.update({"status": IN_SLIP, "salary_slip": slip.name, "paid_on": None, "payment_note": ""})
		_save(doc)


def _on_slip(slip):
	from volunteering.volunteering.payroll_attendance import calendar_payroll

	if not calendar_payroll(slip) or not frappe.db.table_exists(DOCTYPE):
		return []
	names = frappe.get_all(DOCTYPE, filters={"employee": slip.employee, "status": TO_PAY, "leave_date": ["<=", slip.end_date]}, fields=["name", "amount"])
	paid = flt(sum(row.amount for row in slip.get("earnings") or [] if row.salary_component == COMPONENT), 2)
	if flt(sum(row.amount for row in names), 2) != paid:
		frappe.throw(_("The leave payout changed. Recalculate the draft, check it and submit it again."))
	return [row.name for row in names]


def with_payment(rows):
	"""Payouts in a salary slip are paid on the day Accounts finished paying that salary, as the ledger shows."""
	from volunteering.volunteering.salary_accounting import paid_in_full

	paid = paid_in_full({row.salary_slip for row in rows if row.salary_slip})
	for row in rows:
		if row.salary_slip:
			row.paid_on = paid.get(row.salary_slip)
			row.status = PAID if row.paid_on else IN_SLIP
	return rows


def release_slip(slip):
	for name in frappe.get_all(DOCTYPE, filters={"salary_slip": slip.name}, pluck="name"):
		doc = frappe.get_doc(DOCTYPE, name, for_update=True)
		doc.update({"status": TO_PAY, "salary_slip": None})
		_save(doc)


def _tell(user, doc, subject, link):
	from volunteering.volunteering.time_leave_portal import _notify

	_notify(user, doc, subject, link)


def _person_link(employee):
	return get_url(f"/volunteering/people/{employee}?tab=leave")


def _day(value):
	return formatdate(value, "d MMM yyyy")
