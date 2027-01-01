"""Leave balances use HRMS allocations and signed Leave Adjustment ledger entries."""
import calendar
import math

import frappe
from frappe import _
from frappe.utils import add_days, add_months, cstr, flt, getdate, nowdate

from volunteering.volunteering.hr_policy import fixed_credits, policy_on, leave_year, require_policy_manager, reason_text
from volunteering.volunteering.employee_requirements import leave_applies

PAID = "Privilege Leave"  # Shown as "Earned Leave" from 2027; the stored name stays for the Android app.
CASUAL = "Casual Leave"
COMP = "Compensatory Leave"
LWP = "Leave Without Pay"


def sync_leave_masters():
	policy = policy_on()
	if policy.get("_revision"):
		frappe.db.set_single_value("Payroll Settings", "payroll_based_on", "Attendance" if policy["attendance_based_payroll"] else "Leave")
	for name, values in {
		PAID: {"is_earned_leave": 1, "earned_leave_frequency": "Monthly", "allocate_on_day": "First Day",
			"rounding": "0.25", "is_carry_forward": 1, "maximum_carry_forwarded_leaves": policy["carry_forward_days"],
			"max_leaves_allowed": 0, "allow_negative": policy["allow_negative_paid_leave"], "include_holiday": 0},
		COMP: {"is_compensatory": 1, "is_carry_forward": 1, "is_earned_leave": 0,
			"maximum_carry_forwarded_leaves": 0, "max_leaves_allowed": 0, "allow_negative": 0, "include_holiday": 0},
		# HRMS lets an allocation start at zero only for earned leave; the dated credits are posted here.
		CASUAL: {"is_earned_leave": 1, "earned_leave_frequency": "Quarterly", "allocate_on_day": "First Day", "rounding": "0.25", "is_carry_forward": 0, "max_leaves_allowed": 0, "max_continuous_days_allowed": 0,
			"applicable_after": 0, "allow_encashment": 0, "allow_negative": 0, "include_holiday": 0, "is_lwp": 0},
		LWP: {"is_lwp": 1, "include_holiday": 0},
	}.items():
		doc = frappe.get_doc("Leave Type", name) if frappe.db.exists("Leave Type", name) else frappe.new_doc("Leave Type")
		if not doc.is_new() and all(doc.get(key) == value for key, value in values.items()):
			continue
		doc.leave_type_name = name
		doc.update(values)
		doc.save(ignore_permissions=True)
	# Older HRMS allocations retain their original earned-leave schedules and
	# annual caps. HR explicitly adopts their verified balance before the managed
	# calendar-year schedule takes over; editing one part alone could over-credit
	# leave or make the old annual cap reject later monthly credits.


def lock_employee(employee):
	frappe.db.get_value("Employee", employee, "name", for_update=True)


def salary_processed(employee, start, end):
	return frappe.db.exists("Salary Slip", {"employee": employee, "docstatus": 1,
		"start_date": ["<=", end], "end_date": [">=", start]})


def require_unprocessed_salary(employee, start, end):
	if salary_processed(employee, start, end):
		frappe.throw(_("Payroll is already submitted for these dates. Arrange a payroll correction before changing their attendance or leave."))


def current_allocation(employee, leave_type, day=None):
	day = getdate(day or nowdate())
	return frappe.db.get_value("Leave Allocation", {"employee": employee, "leave_type": leave_type, "docstatus": 1,
		"from_date": ["<=", day], "to_date": [">=", day]}, ["name", "from_date", "to_date", "sf_managed_policy"], as_dict=True)


def ensure_allocation(employee, leave_type=PAID, day=None, start_override=None):
	day = getdate(day or nowdate())
	policy = policy_on(day); start, end = leave_year(day, policy)
	if leave_type in (PAID, CASUAL) and fixed_credits(policy_on(start)):
		_end_allocations_before(employee, leave_type, start)
	existing = current_allocation(employee, leave_type, day)
	if existing: return frappe.get_doc("Leave Allocation", existing.name)
	joining = getdate(frappe.db.get_value("Employee", employee, "date_of_joining"))
	start = max(start, joining, getdate(start_override)) if start_override else max(start, joining)
	if start > day: frappe.throw(_("Leave cannot be allocated before the employee joins."))
	# An overlapping legacy allocation is never silently shortened or re-granted.
	overlap = frappe.db.exists("Leave Allocation", {"employee": employee, "leave_type": leave_type, "docstatus": 1,
		"from_date": ["<=", end], "to_date": [">=", start]})
	if overlap:
		frappe.throw(_("An older leave allocation overlaps this leave year. HR must review and adopt its balance first."))
	doc = frappe.get_doc({"doctype": "Leave Allocation", "employee": employee, "leave_type": leave_type,
		"from_date": start, "to_date": end, "new_leaves_allocated": 0,
		# A next-year request must not carry/expire this year's balance early.
		# The managed year-opening posting below performs carry-forward once due.
		"carry_forward": 0, "sf_managed_policy": 1, "sf_policy_revision": policy.get("_revision")})
	doc.insert(ignore_permissions=True); doc.submit()
	return doc


def _end_allocations_before(employee, leave_type, start):
	"""Leave credited on fixed dates starts with the leave year, so older allocations end the day before."""
	cutoff = getdate(add_days(start, -1))
	for name in frappe.get_all("Leave Allocation", filters={"employee": employee, "leave_type": leave_type, "docstatus": 1,
		"from_date": ["<=", cutoff], "to_date": [">", cutoff]}, pluck="name"):
		close_allocation(name, cutoff)
		frappe.get_doc("Leave Allocation", name).add_comment("Info", _("Closed on {0}: the leave policy from {1} starts a new balance.").format(cutoff, start))


def close_allocation(name, cutoff):
	frappe.db.set_value("Leave Allocation", name, "to_date", cutoff)
	# Adjustments attached to the old allocation must also end at the cutover,
	# otherwise both their credit and the verified opening remain spendable.
	frappe.db.sql("""UPDATE `tabLeave Ledger Entry` SET to_date=%s
		WHERE to_date>%s AND (transaction_type='Leave Allocation' AND transaction_name=%s
		OR transaction_type='Leave Adjustment' AND transaction_name IN
		(SELECT name FROM `tabLeave Adjustment` WHERE leave_allocation=%s AND docstatus=1))""",
		(cutoff, cutoff, name, name))
	frappe.db.sql("DELETE FROM `tabEarned Leave Schedule` WHERE parent=%s AND is_allocated=0 AND allocation_date>%s", (name, cutoff))


def record_posting(employee, leave_type, day, days, reason, source, source_name, key):
	posting = frappe.get_doc({"doctype": "HR Leave Posting", "employee": employee, "leave_type": leave_type,
		"posting_date": day, "days": days, "reason": reason, "source": source, "source_name": source_name,
		"unique_key": key, "policy_revision": policy_on(day).get("_revision")})
	posting.flags.policy_posting = True; posting.insert(ignore_permissions=True)
	return posting


def post_leave(employee, leave_type, days, day, reason, source, source_name, key):
	"""Exactly-once ledger posting; the caller holds the employee transaction lock."""
	name = frappe.db.get_value("HR Leave Posting", {"unique_key": key}, "name")
	if name:
		posted = frappe.get_doc("HR Leave Posting", name)
		if source != "Monthly accrual" and (posted.employee != employee or posted.leave_type != leave_type or flt(posted.days) != flt(days) or posted.reason != reason):
			frappe.throw(_("This request reference was used for a different leave adjustment."))
		return posted
	allocation = ensure_allocation(employee, leave_type, day)
	if source != "Carry forward": _carry_forward(employee, leave_type, allocation, getdate(day))
	posting = record_posting(employee, leave_type, day, days, reason, source, source_name, key)
	if not days: return posting  # A zero amount still needs a durable receipt, but no ledger entry.
	adjustment = frappe.get_doc({"doctype": "Leave Adjustment", "employee": employee, "leave_type": leave_type,
		"leave_allocation": allocation.name, "adjustment_type": "Allocate" if days > 0 else "Reduce",
		"leaves_to_adjust": abs(days), "posting_date": day, "from_date": day, "to_date": allocation.to_date,
		"allocated_leaves": allocation.total_leaves_allocated, "reason_for_adjustment": reason,
		"sf_policy_posting": posting.name})
	adjustment.flags.hr_policy_posting = True
	adjustment.insert(ignore_permissions=True); adjustment.submit()
	posting.db_set("adjustment", adjustment.name)
	return posting


def _carry_forward(employee, leave_type, allocation, day):
	start, end = leave_year(day)
	# Casual leave ends with its year. HR sets the earned leave each person starts the new policy with.
	if leave_type == CASUAL or (leave_type == PAID and is_policy_start(start)): return
	if getdate(allocation.from_date) != start or day > getdate(nowdate()): return
	key = f"carry:{employee}:{leave_type}:{start}"
	if frappe.db.exists("HR Leave Posting", {"unique_key": key}): return
	previous = frappe.db.get_value("Leave Allocation", {"employee": employee, "leave_type": leave_type,
		"docstatus": 1, "to_date": ["<", start]}, ["name", "from_date", "to_date"], as_dict=True, order_by="to_date desc")
	if not previous: return
	reason, excess = "Leave year opening carry-forward", 0
	if leave_type == PAID:
		from hrms.hr.doctype.leave_allocation.leave_allocation import get_unused_leaves
		unused, limit = flt(get_unused_leaves(employee, leave_type, previous.from_date, previous.to_date)), policy_on(start)["carry_forward_days"]
		amount, excess = _split_carry(employee, start, unused, limit)
		if amount > limit: reason += f". {amount - limit:g} refused days are kept above the {limit:g}-day limit."
		if excess: reason += f". {excess:g} days above the {limit:g}-day limit are to be paid out."
	else:
		amount = 0
		for credit in frappe.get_all("Staff Time Request", filters={"employee": employee, "request_type": "Compensatory Credit",
			"status": "Approved", "from_date": ["<", start], "valid_until": [">=", start]}, fields=["name", "credit_days", "expired_days"]):
			used = sum(row.days for row in frappe.get_all("Compensatory Leave Use", filters={"credit": credit.name, "leave_date": ["<", start]}, fields=["days"]))
			amount += max(0, flt(credit.credit_days)-flt(credit.expired_days)-used)
	if amount:
		post_leave(employee, leave_type, amount, start, reason, "Carry forward", previous.name, key)
	else:
		record_posting(employee, leave_type, start, 0, "No unused leave carried forward", "Carry forward", previous.name, key)
	if excess: _pay_out_excess(employee, start, excess)


def _carry_comp(employee, day):
	"""Rest days earned before the new year and still valid move into it."""
	start = leave_year(day)[0]
	comp = current_allocation(employee, COMP, day)
	if not comp and frappe.db.exists("Staff Time Request", {"employee": employee, "request_type": "Compensatory Credit",
		"status": "Approved", "from_date": ["<", start], "valid_until": [">=", start]}):
		comp = ensure_allocation(employee, COMP, day)
	if comp: _carry_forward(employee, COMP, frappe.get_doc("Leave Allocation", comp.name), day)


def _split_carry(employee, start, unused, limit, paid=0):
	"""What carries into the year beginning on ``start``, and the days above the limit to pay out.

	Leave that was refused carries on top of the limit, unless those days were already paid out.
	"""
	from volunteering.volunteering.refused_leave import refused_kept
	above = max(0, flt(unused - limit, 3))
	if not above or not fixed_credits(policy_on(start)): return min(unused, limit), 0
	refused = min(refused_kept(employee, leave_year(add_days(start, -1))[0], unused), max(0, above - paid))
	return flt(limit + refused, 3), flt(above - refused, 3)


def _pay_out_excess(employee, start, days):
	from volunteering.volunteering.leave_payouts import YEAR_END, record_excess
	record_excess(employee, YEAR_END, start, days)


def is_policy_start(start):
	"""True for the leave year in which fixed-date credits replaced the monthly ones."""
	return fixed_credits(policy_on(start)) and not fixed_credits(policy_on(add_days(start, -1)))


def scheduled_credits(employee, start):
	"""Earned and casual leave credited in the leave year beginning on ``start``: (date, leave type, days)."""
	person = frappe.db.get_value("Employee", employee, ["date_of_joining", "relieving_date"], as_dict=True)
	joined, last_day = getdate(person.date_of_joining), person.relieving_date and getdate(person.relieving_date)
	first = (joined.year - start.year) * 12 + joined.month - start.month
	rows = []
	if first > 11: return rows
	policy = policy_on(max(start, joined))
	quarters = range(0, 12, 3)
	if joined >= start:
		# Joiners get the months left in their quarter, the joining month in full, rounded up. Casual leave is at least 2 days.
		left, quarters = 3 - first % 3, range(first // 3 * 3 + 3, 12, 3)
		for leave_type, field, least in ((PAID, "earned_leave_days", 0), (CASUAL, "casual_leave_days", 2)):
			quarter = flt(policy[field]) / 4
			rows.append((joined, leave_type, min(quarter, max(least, math.ceil(round(quarter * left / 3, 6))))))
	for leave_type, field in ((PAID, "earned_leave_days"), (CASUAL, "casual_leave_days")):
		for month in quarters:
			day = getdate(add_months(start, month))
			rows.append((day, leave_type, flt(policy_on(day)[field]) / 4))
	return [row for row in rows if row[2] and (not last_day or row[0] <= last_day)]


def _credit_key(employee, leave_type, day):
	return f"credit:{employee}:{leave_type}:{day}"


def _ensure_scheduled_balance(employee, day, start):
	from volunteering.volunteering.hr_leave_opening import post_opening
	allocation = ensure_allocation(employee, PAID, day)
	ensure_allocation(employee, CASUAL, day)
	if is_policy_start(start):
		# If the site was updated after the policy began, take back what the old rules credited.
		replaced = sum(flt(row.days) for row in frappe.get_all("HR Leave Posting", filters={"employee": employee, "leave_type": PAID,
			"source": ["in", ["Monthly accrual", "Carry forward"]], "posting_date": ["between", list(leave_year(start))]}, fields=["days"]))
		if replaced:
			post_leave(employee, PAID, -replaced, start, "Replaced by the new leave policy", "Policy start", str(start), f"policy-start:{employee}:{start}")
		post_opening(employee, start)
	else:
		before = getdate(add_days(start, -1))
		if (getdate(frappe.db.get_value("Employee", employee, "date_of_joining")) <= before
			and not frappe.db.exists("HR Leave Posting", {"unique_key": f"carry:{employee}:{PAID}:{start}"})):
			# Finish last year first, in case the daily job missed a credit.
			_ensure_scheduled_balance(employee, before, leave_year(before)[0])
		_carry_forward(employee, PAID, allocation, day)
	_carry_comp(employee, day)
	posted = {row.unique_key: flt(row.days) for row in frappe.get_all("HR Leave Posting", filters={"employee": employee,
		"source": ["in", ["Scheduled credit", "Policy start"]]}, fields=["unique_key", "days"])}
	for credit_day, leave_type, days in scheduled_credits(employee, start):
		key = _credit_key(employee, leave_type, credit_day)
		if credit_day <= day and key not in posted and leave_applies(employee, credit_day):
			post_leave(employee, leave_type, days, credit_day, "Earned leave" if leave_type == PAID else "Casual leave", "Scheduled credit", str(credit_day), key)
		elif key in posted and is_policy_start(start) and posted[key] != days and f"{key}:quarterly" not in posted:
			# The first version of this policy credited earned leave every half-year and joiners for more than their quarter.
			post_leave(employee, leave_type, days - posted[key], credit_day, "Changed to the quarterly credit", "Policy start", str(credit_day), f"{key}:quarterly")


def _movements(employee, leave_type, start, end, exclude=None, include_open=False):
	"""Signed (date, days) changes to one balance in a leave year, including credits still to come."""
	from volunteering.volunteering.time_leave_portal import leave_units
	rows = [(max(start, getdate(row.from_date)), flt(row.leaves)) for row in frappe.get_all("Leave Ledger Entry", filters={
		"employee": employee, "leave_type": leave_type, "docstatus": 1, "is_expired": 0,
		"transaction_type": ["!=", "Leave Application"], "from_date": ["<=", end], "to_date": [">=", start]}, fields=["from_date", "leaves"])]
	posted = set(frappe.get_all("HR Leave Posting", filters={"employee": employee, "leave_type": leave_type}, pluck="unique_key"))
	rows += [(day, days) for day, credited, days in scheduled_credits(employee, start)
		if credited == leave_type and _credit_key(employee, leave_type, day) not in posted and leave_applies(employee, day)]
	if leave_type == PAID and is_policy_start(start):
		from volunteering.volunteering.hr_leave_opening import unposted_opening
		rows.append((start, unposted_opening(employee, start)))
	elif leave_type == PAID and f"carry:{employee}:{PAID}:{start}" not in posted:
		previous, last = leave_year(add_days(start, -1))
		if fixed_credits(policy_on(previous)) and getdate(frappe.db.get_value("Employee", employee, "date_of_joining")) <= last:
			unused = sum(days for day, days in _movements(employee, PAID, previous, last, exclude, include_open))
			rows.append((start, _split_carry(employee, start, unused, policy_on(start)["carry_forward_days"])[0]))
	filters = {"employee": employee, "leave_type": leave_type, "from_date": ["<=", end], "to_date": [">=", start], "name": ["!=", exclude or ""]}
	leaves = frappe.get_all("Leave Application", filters={**filters, "docstatus": 1, "status": "Approved"}, fields=["from_date", "to_date", "half_day", "half_day_date"])
	if include_open:
		leaves += frappe.get_all("Leave Application", filters={**filters, "docstatus": 0, "status": ["in", ["Open", "Approved"]]}, fields=["from_date", "to_date", "half_day", "half_day_date"])
	for leave in leaves:
		rows += [(day, -units) for day, units in leave_units(employee, leave.from_date, leave.to_date, leave.half_day, leave.half_day_date) if start <= day <= end]
	return rows


def paid_days(employee, leave_type, days, exclude=None, include_open=False):
	"""Which of the requested (date, units) the balance covers, without taking leave already agreed for later dates."""
	start, end = leave_year(days[0][0])
	rows = _movements(employee, leave_type, start, end, exclude, include_open)
	covered = []
	for day, units in days:
		checkpoints = {day} | {moved for moved, _change in rows if moved > day}
		if min(sum(change for moved, change in rows if moved <= point) for point in checkpoints) >= units - 1e-6:
			covered.append(day); rows.append((day, -units))
	return covered


def balances_on(employee, day=None):
	day = getdate(day or nowdate())
	if not fixed_credits(policy_on(leave_year(day)[0])): return []
	start = leave_year(day)[0]
	coming = [row for row in scheduled_credits(employee, start) if row[0] > day]
	from volunteering.volunteering.refused_leave import refused_kept
	now = {leave_type: leave_balance(employee, leave_type, day) for leave_type in (PAID, CASUAL)}
	return [{"leave_type": leave_type, "label": label, "balance": now[leave_type],
		"refused_days": refused_kept(employee, start, now[leave_type]) if leave_type == PAID else 0,
		"next_credit": next(({"date": str(when), "days": days} for when, credited, days in sorted(coming) if credited == leave_type), None)}
		for leave_type, label in ((PAID, "Earned Leave"), (CASUAL, "Casual Leave"))]


def leave_type_label(leave_type, day):
	return "Earned Leave" if leave_type == PAID and fixed_credits(policy_on(day)) else leave_type


def leave_balance(employee, leave_type, day=None):
	from hrms.hr.doctype.leave_application.leave_application import get_leave_balance_on
	from volunteering.volunteering.hr_policy import hr_leave_validation_access
	# HR staff also have an own-Employee User Permission. Scope only the leave
	# calculation; preserve the acting user, Company filters and saved permissions.
	with hr_leave_validation_access():
		return flt(get_leave_balance_on(employee, leave_type, getdate(day or nowdate())))


def paid_balance(employee, day=None):
	return leave_balance(employee, PAID, day)


def credit_month(employee, credit_date):
	credit_date = getdate(credit_date); lock_employee(employee)
	if not leave_applies(employee, credit_date): return None
	policy = policy_on(credit_date)
	allocation = ensure_allocation(employee, PAID, credit_date)
	if not allocation.get("sf_managed_policy"): return None  # Legacy credits remain under their original schedule.
	joining = getdate(frappe.db.get_value("Employee", employee, "date_of_joining"))
	if credit_date < joining: return None
	amount = flt(policy["monthly_leave"])
	if credit_date.month == joining.month and credit_date.year == joining.year:
		length = calendar.monthrange(joining.year, joining.month)[1]
		amount = round(amount * (length - joining.day + 1) / length * 4) / 4
	if not amount: return None
	return post_leave(employee, PAID, amount, credit_date, "Monthly earned leave", "Monthly accrual", str(credit_date), f"monthly:{employee}:{credit_date:%Y-%m}")


def ensure_current_balance(employee, day=None):
	"""Only credit elapsed months for new managed allocations, never future months."""
	day = getdate(day or nowdate()); lock_employee(employee)
	if not leave_applies(employee, day): return
	year_start = leave_year(day)[0]
	if fixed_credits(policy_on(year_start)): return _ensure_scheduled_balance(employee, day, year_start)
	allocation = ensure_allocation(employee, PAID, day)
	if not allocation.get("sf_managed_policy"): return
	_carry_forward(employee, PAID, allocation, day)
	_carry_comp(employee, day)
	posted_months = set(frappe.get_all("HR Leave Posting", filters={"employee": employee, "source": "Monthly accrual"}, pluck="unique_key"))
	first = getdate(allocation.from_date)
	# A mid-month cutover includes that month's entitlement in its verified opening.
	month = first.replace(day=1)
	if first.day > 1:
		joining = getdate(frappe.db.get_value("Employee", employee, "date_of_joining"))
		if first == joining:
			credit_month(employee, first)
		month = getdate(add_months(month, 1))
	while month <= day:
		if f"monthly:{employee}:{month:%Y-%m}" not in posted_months: credit_month(employee, month)
		month = getdate(add_months(month, 1))


def _opening_due():
	from volunteering.volunteering.hr_leave_opening import policy_start
	start = policy_start()
	return str(start) if start and getdate(nowdate()) < start else None


@frappe.whitelist(methods=["POST"])
def preview_leave_adoption(employee):
	require_policy_manager()
	allocation = current_allocation(employee, PAID)
	if allocation: allocation.sf_managed_policy = bool(allocation.sf_managed_policy)
	start, end = leave_year()
	return {"employee": employee, "allocation": allocation, "today": nowdate(), "leave_year_from": start, "leave_year_to": end,
		"needs_adoption": bool(allocation and (not allocation.sf_managed_policy or getdate(allocation.to_date) != end)),
		"balance": paid_balance(employee), "balances": balances_on(employee), "opening_due": _opening_due(), "has_future_leave": bool(frappe.db.exists("Leave Application", {
			"employee": employee, "docstatus": ["<", 2], "status": ["in", ["Open", "Approved"]], "to_date": [">=", nowdate()]}))}


@frappe.whitelist(methods=["POST"])
def adopt_leave_year(employee, opening_balance, reason, expected_allocation=None, request_key=None):
	require_policy_manager(); reason = reason_text(reason); lock_employee(employee)
	if not request_key: frappe.throw(_("A request reference is required."))
	key = f"adoption:{employee}:{request_key}"
	if frappe.db.exists("HR Leave Posting", {"unique_key": key}): return preview_leave_adoption(employee)
	preview = preview_leave_adoption(employee)
	allocation = preview["allocation"]
	if not allocation or allocation.name != expected_allocation:
		frappe.throw(_("The allocation changed. Preview it again."))
	if not preview["needs_adoption"]: frappe.throw(_("This employee already uses the configured leave year."))
	if preview["has_future_leave"]:
		frappe.throw(_("Resolve open/future approved leave before changing this employee's leave year."))
	if frappe.db.exists("Leave Adjustment", {"leave_allocation": allocation.name, "docstatus": 1, "posting_date": [">=", nowdate()]}):
		frappe.throw(_("This allocation has a current or future adjustment. Review it before adopting the leave year."))
	require_unprocessed_salary(employee, nowdate(), preview["leave_year_to"])
	try: balance = float(opening_balance)
	except (ValueError, TypeError): frappe.throw(_("Enter the verified opening balance."))
	if not (-366 <= balance <= 366): frappe.throw(_("Enter a finite opening balance between -366 and 366."))
	cutoff = getdate(add_days(nowdate(), -1))
	if getdate(allocation.from_date) > cutoff: frappe.throw(_("Use a balance adjustment for an allocation created today."))
	close_allocation(allocation.name, cutoff)
	frappe.get_doc("Leave Allocation", allocation.name).add_comment("Info", _("HR calendar-year adoption by {0}: {1}").format(frappe.session.user, frappe.utils.escape_html(reason)))
	new = ensure_allocation(employee, PAID, nowdate(), start_override=nowdate())
	post_leave(employee, PAID, balance, nowdate(), reason, "Year adoption", allocation.name, key)
	return preview_leave_adoption(employee)


@frappe.whitelist(methods=["POST"])
def adjust_leave_balance(employee, days, reason, request_key, leave_type=PAID):
	require_policy_manager()
	if leave_type != PAID and not (leave_type == CASUAL and fixed_credits(policy_on(leave_year()[0]))): frappe.throw(_("Choose earned or casual leave."))
	reason = reason_text(reason); lock_employee(employee)
	ensure_current_balance(employee)
	amount = flt(days)
	if not amount or not -120 <= amount <= 120: frappe.throw(_("Enter a non-zero adjustment between -120 and 120 days."))
	if amount * 4 != round(amount * 4): frappe.throw(_("Use quarter-day increments for a leave adjustment."))
	if not request_key or len(cstr(request_key)) > 100: frappe.throw(_("A valid request reference is required."))
	post_leave(employee, leave_type, amount, nowdate(), reason, "HR adjustment", frappe.session.user, f"hr:{employee}:{request_key}")
	return {"balance": leave_balance(employee, leave_type)}


def daily_leave_jobs():
	sync_leave_masters()
	for employee in frappe.get_all("Employee", filters={"status": "Active"}, pluck="name"):
		frappe.enqueue("volunteering.volunteering.hr_leave_balances.process_employee_leave", employee=employee, enqueue_after_commit=True)


def process_employee_leave(employee):
	# Separate transactions prevent a lock conflict for one person from rolling
	# back another person's accrual, or retaining locks across the entire staff.
	from volunteering.volunteering.expense_claim_requests import _retry_snapshot_conflict
	def process():
		ensure_current_balance(employee)
		from volunteering.volunteering.time_leave_portal import expire_compensatory_credits
		expire_compensatory_credits(employee)
	return _retry_snapshot_conflict(process)


def reconcile_leave_carry(doc, method=None):
	"""Late approval/cancellation adjusts the next year's carry with a new entry."""
	if doc.leave_type != PAID or not doc.get("sf_policy_revision"): return
	if doc.status != "Approved" and doc.docstatus != 2: return
	correct_carry(doc.employee, doc.from_date, f"leave {doc.name}: {doc.status}", f"{doc.name}:{doc.modified}:{doc.docstatus}")


def correct_carry(employee, day, cause, reference):
	"""Work out again what was carried forward from the leave year of ``day``, and post the difference today."""
	from volunteering.volunteering.leave_payouts import DOCTYPE as PAYOUT, GIVEN, YEAR_END
	lock_employee(employee)
	for carry in frappe.get_all("HR Leave Posting", filters={"employee": employee, "leave_type": PAID,
		"source": "Carry forward", "posting_date": ["between", [add_days(day, 1), nowdate()]]},
		fields=["name", "source_name", "days", "posting_date"]):
		previous = frappe.db.get_value("Leave Allocation", carry.source_name, ["from_date", "to_date"], as_dict=True)
		if not previous or not (getdate(previous.from_date) <= getdate(day) <= getdate(previous.to_date)): continue
		from hrms.hr.doctype.leave_allocation.leave_allocation import get_unused_leaves
		start = getdate(carry.posting_date)
		unused, limit = flt(get_unused_leaves(employee, PAID, previous.from_date, previous.to_date)), policy_on(start)["carry_forward_days"]
		paid = flt(frappe.db.get_value(PAYOUT, {"unique_key": f"{YEAR_END}:{employee}:{start}", "status": ["in", GIVEN]}, "days"))
		target, excess = _split_carry(employee, start, unused, limit, paid)
		if fixed_credits(policy_on(start)): _pay_out_excess(employee, start, excess)
		already = flt(carry.days) + sum(row.days for row in frappe.get_all("HR Leave Posting", filters={"source": "Carry correction", "source_name": carry.name}, fields=["days"]))
		difference = flt(target-already)
		if difference:
			import hashlib
			key = hashlib.sha256(f"carry-correction:{carry.name}:{reference}".encode()).hexdigest()
			post_leave(employee, PAID, difference, nowdate(), f"Carry-forward corrected after {cause}", "Carry correction", carry.name, key)
