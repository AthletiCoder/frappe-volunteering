"""The leave book, notices and registers of the January 2027 leave policy, from records already in Home.

Forms O, P and Q: Maharashtra Shops and Establishments Rules, 2018 (rules 19, 20 and 26).
Forms I, IV and IX: Maharashtra Code on Wages Rules, 2026 (rule 40).
Anything the ERP does not record is left blank, and the screen says so. Nothing here changes leave or pay.
"""

import base64
import re
from calendar import monthrange
from datetime import date

import frappe
from frappe import _
from frappe.utils import add_days, add_years, cint, cstr, flt, formatdate, get_url, getdate, nowdate

from volunteering.volunteering import hr_leave_balances as balances
from volunteering.volunteering.day_off_pay import APPROVED, COMPONENT as DAY_OFF_PAY, WEEKLY_OFF, extra_pay, worked_days
from volunteering.volunteering.employee_requirements import requirements_by_employee, work_logs_disabled
from volunteering.volunteering.form_files import col, to_excel, to_pdf
from volunteering.volunteering.hr_policy import fixed_credits, is_policy_manager, leave_year, policy_on, require_policy_manager
from volunteering.volunteering.payroll_rows import COMPANY, HOME_BASIC

SETTINGS = "HR Form Details"
SETTING_FIELDS = ("employer_name", "owner_name", "manager_name", "pan_tan", "registration_number", "address")
EARNED, CASUAL, COMP = balances.PAID, balances.CASUAL, balances.COMP
CARRIED = ("Carry forward", "Opening balance")
KEEP_YEARS = 5
FORMS = {
	"O": {"title": "Form O", "name": "Leave book", "period": "year", "person": True},
	"P": {"title": "Form P", "name": "Notice of maximum leave accumulated", "period": "year"},
	"Q": {"title": "Form Q", "name": "Muster roll and wage register", "period": "month"},
	"I": {"title": "Form I", "name": "Employee register", "period": ""},
	"IV": {"title": "Form IV", "name": "Wage register", "period": "month"},
	"IX": {"title": "Form IX", "name": "Attendance register", "period": "month"},
}
BLANK = {
	"O": "Payment dates come from Salary payments. A salary paid outside Home leaves them blank.",
	"Q": "Left blank: working hours, rest intervals and the minimum wage rate.",
	"I": "Left blank: family details, Aadhaar, nominee, nationality, skill category and identification marks. The full PF account number, PAN and addresses appear if they are in the employee's record.",
	"IV": "Left blank: society, insurance, fines and damages, because Home does not record them separately.",
	"IX": "Left blank: in and out times and shifts. Work logs record hours, not times.",
}
LEGEND = ("P present, A absent, ½ half day, WO weekly off, H paid holiday, EL earned leave, CL casual leave, CO compensatory leave, "
	"LWP leave without pay, L other leave, WO-P or H-P worked on a day off, – not recorded.")
MARKS = {EARNED: "EL", CASUAL: "CL", COMP: "CO", "Leave Without Pay": "LWP", "Maternity Leave": "ML", "Paternity Leave": "PL"}


def _day(value):
	return formatdate(value, "dd-MM-yyyy") if value else ""


def _details():
	saved = frappe.get_single(SETTINGS)
	return {field: cstr(saved.get(field)) for field in SETTING_FIELDS}


def _employer(details):
	return details["employer_name"] or COMPANY


def _month(value):
	if not re.fullmatch(r"20\d{2}-(0[1-9]|1[0-2])", cstr(value)):
		frappe.throw(_("Choose a month."))
	first = getdate(f"{value}-01")
	if first > getdate(nowdate()):
		frappe.throw(_("Choose this month or an earlier one."))
	return first, first.replace(day=monthrange(first.year, first.month)[1])


def _policy_years():
	"""Leave years the new policy covers, newest first."""
	year, years = leave_year()[0].year, []
	while year >= 2027 and fixed_credits(policy_on(date(year, 12, 31))):
		years.append(year)
		year -= 1
	return years


def _year(value):
	if cint(value) not in _policy_years():
		frappe.throw(_("The leave book starts with the leave policy of January 2027."))
	return leave_year(date(cint(value), 12, 31))


PERSON_FIELDS = ["name", "employee_name", "first_name", "middle_name", "last_name", "employee_number", "user_id", "status", "gender", "date_of_birth", "date_of_joining",
	"relieving_date", "reason_for_leaving", "department", "designation", "branch", "employment_type", "cell_number", "current_address", "permanent_address",
	"pan_number", "provident_fund_account", "image"]


def _people(first, last, volunteers=False):
	"""Paid employees who worked for the Foundation at any time between two dates."""
	from volunteering.volunteering.employment_type import is_unpaid_employment_type

	meta = frappe.get_meta("Employee")
	return [person for person in frappe.get_all("Employee", filters={"company": COMPANY, "date_of_joining": ["<=", last]},
		fields=[field for field in PERSON_FIELDS if field == "name" or meta.has_field(field)], order_by="date_of_joining asc, name asc", limit_page_length=0)
		if (person.status != "Left" and not person.relieving_date or person.relieving_date and getdate(person.relieving_date) >= first)
		and (volunteers or not is_unpaid_employment_type(person.employment_type))]


# Form O

def _paid_months(employee, first, last):
	"""When each month's salary was paid: {(year, month): date}."""
	from volunteering.volunteering.salary_payments_portal import _payments, _salaries

	slips = [row for row in _salaries() if row.employee == employee and first <= getdate(row.end_date) <= last]
	paid = {}
	for row in _payments(slips, limit=0):
		end = getdate(row["end_date"])
		paid[(end.year, end.month)] = max(paid.get((end.year, end.month), ""), row["posting_date"])
	return paid


def _units(leave, first, last):
	from volunteering.volunteering.time_leave_portal import leave_units

	return flt(sum(units for day, units in leave_units(leave.employee, leave.from_date, leave.to_date, leave.half_day, leave.half_day_date) if first <= day <= last), 3)


def _days(value):
	return f"{flt(value):g} day" + ("" if abs(flt(value)) == 1 else "s")


def _earned_rows(person, first, last, leaves, payouts):
	rows, paid = [], _paid_months(person.name, first, last)
	for row in frappe.get_all("HR Leave Posting", filters={"employee": person.name, "leave_type": EARNED, "posting_date": ["between", [first, last]], "days": ["!=", 0]},
		fields=["posting_date", "days", "reason", "source", "source_name"], order_by="posting_date asc, creation asc", limit_page_length=0):
		# The payout itself is shown below with its amount.
		rows.append((getdate(row.posting_date), 0, [_day(row.posting_date), flt(row.days), *[""] * 9, row.reason]))
	for leave in leaves:
		if leave.leave_type != EARNED or leave.status != "Approved":
			continue
		start, end = getdate(leave.from_date), getdate(leave.to_date)
		moieties = [paid.get((day.year, day.month), "") for day in ([start] if (start.year, start.month) == (end.year, end.month) else [start, end])]
		rows.append((max(start, first), 1, ["", "", f"{_day(start)} to {_day(end)}", *(_day(day) for day in [*moieties, ""][:2]), *[""] * 6, _("{0} taken").format(_days(_units(leave, first, last)))]))
	for row in frappe.get_all("HR Refused Leave", filters={"employee": person.name, "refused_on": ["between", [first, last]]},
		fields=["applied_on", "refused_on", "reason", "from_date", "to_date", "days", "counted", "note"], order_by="refused_on asc, creation asc"):
		text = _("{0} asked for, {1} to {2}.").format(_days(row.days), _day(row.from_date), _day(row.to_date))
		text += " " + (_("Carried forward without limit.") if row.counted else _("Not carried forward: {0}").format(row.note))
		rows.append((getdate(row.refused_on), 2, [*[""] * 5, _day(row.applied_on), _day(row.refused_on), row.reason, "", "", "", text]))
	for row in payouts:
		if row.kind == "Leaving":
			rows.append((getdate(row.leave_date), 3, [*[""] * 8, _day(row.leave_date), _paid_text(row), "", _("Settlement of {0}").format(_days(row.days))]))
	return [row for _date, _order, row in sorted(rows, key=lambda item: item[:2])]


def _paid_text(row):
	amount = f"Rs. {flt(row.amount):,.2f}"
	if row.status == "In salary slip":
		return _("{0}, with salary slip {1}, not yet paid").format(amount, row.salary_slip)
	if row.status != "Paid":
		return _("{0}, not yet paid").format(amount) if row.amount else _("Not yet paid")
	return ", ".join([_day(row.paid_on), amount, *([_("with salary slip {0}").format(row.salary_slip)] if row.salary_slip else [])])


def _festival_rows(person, first, last):
	from volunteering.volunteering.employee_calendars import calendar_days

	today, joined, left = getdate(nowdate()), getdate(person.date_of_joining), person.relieving_date and getdate(person.relieving_date)
	worked = {getdate(row.date): row for row in worked_days(person.name, first, last) if row.kind != WEEKLY_OFF}
	rows = []
	for day, holiday in sorted(calendar_days(person.name, first.year).items()):
		if holiday["weekly_off"] or day < joined or (left and day > left):
			continue
		work = worked.get(day)
		payment = "" if not work else f"Rs. {flt(extra_pay(person.name, day, work.kind, work.hours)):,.2f}" if work.state == APPROVED else _(work.state)
		rows.append([_day(day), _day(day), 1, "" if day > today else 0 if work else 1, 1 if day > today else 0, payment, holiday["description"]])
	return rows


def _casual_rows(person, first, last, leaves):
	from volunteering.volunteering.time_leave_portal import leave_units

	today, balance, rows = getdate(nowdate()), 0, []
	posted = frappe.get_all("HR Leave Posting", filters={"employee": person.name, "leave_type": CASUAL, "posting_date": ["between", [first, last]], "days": ["!=", 0]},
		fields=["posting_date", "days", "reason", "source"], order_by="posting_date asc, creation asc", limit_page_length=0)
	taken = [(day, units) for leave in leaves if leave.leave_type == CASUAL and leave.status == "Approved"
		for day, units in leave_units(person.name, leave.from_date, leave.to_date, leave.half_day, leave.half_day_date)]
	for quarter in range(4):
		start = getdate(frappe.utils.add_months(first, quarter * 3))
		end = getdate(add_days(frappe.utils.add_months(start, 3), -1))
		if start > today or end < getdate(person.date_of_joining) or (person.relieving_date and start > getdate(person.relieving_date)):
			continue
		changes = [row for row in posted if start <= getdate(row.posting_date) <= end]
		total = flt(balance + sum(row.days for row in changes), 3)
		used = flt(sum(units for day, units in taken if start <= day <= end), 3)
		balance = flt(total - used, 3)
		notes = [f"{row.reason} ({row.days:+g})" for row in changes if row.source != "Scheduled credit"]
		if quarter == 3 and balance > 0:
			notes.append(_("Unused casual leave ends on {0}").format(_day(end)))
		rows.append([_day(start), _day(end), total, used, balance, ". ".join(notes)])
	return rows


def _other_rows(person, first, last, leaves, payouts):
	"""What the policy asks the leave book to keep and the prescribed columns have no place for."""
	rows = []
	for credit in frappe.get_all("Staff Time Request", filters={"employee": person.name, "request_type": ["in", ["Compensatory Credit", "Weekly Off Swap"]],
		"status": "Approved", "from_date": ["between", [first, last]]}, fields=["request_type", "from_date", "to_date", "credit_days", "expired_days", "valid_until"], order_by="from_date asc"):
		if credit.request_type == "Weekly Off Swap":
			rows.append((getdate(credit.from_date), [_("Weekly off swapped"), _day(credit.from_date), _day(credit.to_date), "", _("Worked on the first date, off on the second")]))
			continue
		note = _("To be taken by {0}").format(_day(credit.valid_until)) if credit.valid_until else ""
		if flt(credit.expired_days):
			note = _("{0} expired unused on {1}").format(_days(credit.expired_days), _day(credit.valid_until))
		rows.append((getdate(credit.from_date), [_("Compensatory leave earned"), _day(credit.from_date), "", flt(credit.credit_days), note]))
	for leave in leaves:
		if leave.status == "Rejected" and leave.leave_type != EARNED:
			rows.append((getdate(leave.from_date), [_("{0} refused").format(_label(leave)), _day(leave.from_date), _day(leave.to_date), flt(leave.total_leave_days), ""]))
		elif leave.status == "Approved" and leave.leave_type not in (EARNED, CASUAL):
			rows.append((getdate(leave.from_date), [_("{0} taken").format(_label(leave)), _day(leave.from_date), _day(leave.to_date), _units(leave, first, last), ""]))
	for row in payouts:
		if row.kind != "Leaving" and row.status in ("To pay", "In salary slip", "Paid"):
			rows.append((getdate(row.leave_date), [_("Earned leave paid out"), _day(row.leave_date), "", flt(row.days), _paid_text(row)]))
	return [row for _date, row in sorted(rows, key=lambda item: item[0])]


def _label(leave):
	return balances.leave_type_label(leave.leave_type, leave.from_date)


def leave_book(employee, year):
	from volunteering.volunteering.leave_payouts import with_payment

	first, last = _year(year)
	person = frappe.get_all("Employee", filters={"name": employee}, fields=["name", "employee_name", "department", "date_of_joining", "relieving_date", "status"])[0]
	today = getdate(nowdate())
	leaves = frappe.get_all("Leave Application", filters={"employee": employee, "docstatus": 1, "from_date": ["<=", last], "to_date": [">=", first]},
		fields=["name", "employee", "leave_type", "status", "from_date", "to_date", "half_day", "half_day_date", "total_leave_days"], order_by="from_date asc", limit_page_length=0)
	payouts = with_payment(frappe.get_all("HR Leave Payout", filters={"employee": employee, "leave_date": ["between", [first, last]], "status": ["!=", "Cancelled"]},
		fields=["kind", "status", "leave_date", "days", "amount", "paid_on", "salary_slip"], order_by="leave_date asc"))
	details, notes = _details(), []
	if first <= today <= last and (person.status == "Active"):
		now = {row["leave_type"]: row for row in balances.balances_on(employee)}
		if now:
			earned = _("Balance on {0}: earned leave {1}").format(_day(today), _days(now[EARNED]["balance"]))
			if now[EARNED]["refused_days"]:
				earned += _(" (including {0} refused)").format(_days(now[EARNED]["refused_days"]))
			notes.append(earned + _(", casual leave {0}.").format(_days(now[CASUAL]["balance"])))
	notes.append(_("Leave taken is paid with the monthly salary. The second moiety is used when leave runs into another month."))
	group = {4: "Payment for leave made on", 5: "Refusal of leave", 6: "Payment for leave on discharge of a worker quitting employment, if admissible"}
	return {
		"name": person.employee_name, "heading": ["Form 'O'", "(See rule 19)", "LEAVE BOOK", str(first.year)],
		"details": [("Name of the establishment", COMPANY), ("Name of the employer", _employer(details)), ("Name of the worker", f"{person.employee_name} ({person.name})"),
			("Date of entry into service", _day(person.date_of_joining)), ("Description of the Department (if applicable)", _short(person.department)),
			("Receipt of leave book", "(Signature or thumb impression of worker)")],
		"sections": [
			{"columns": [col("Leave due on", 1, "Accumulation of leave", width="9.5%"), col("No. of days", 2, "Accumulation of leave"), col("From – To", 3, "Leave allowed", width="9.5%"),
				col("1st Moiety", 4, group[4]), col("2nd Moiety", 4, group[4]), col("Application Date", 5, group[5]), col("Date of Refusal", 5, group[5]), col("Reason for refusal", 5, group[5], width="14%"),
				col("Date of discharge", 6, group[6]), col("Date and amount paid", 6, group[6]), col("Signature or left hand thumb impression of worker", 6, group[6]), col("Remarks", 7, width="18%")],
				"rows": _earned_rows(person, first, last, leaves, payouts)},
			{"title": "DETAILS OF FESTIVAL LEAVE", "columns": [col("From", group="Period", width="12%"), col("To", group="Period", width="12%"), col("Total Leave"), col("Availed Leave"), col("Balance Leave"),
				col("Payment made in lieu of Festival Leave, when called for work"), col("Remarks")], "rows": _festival_rows(person, first, last)},
			{"title": "DETAILS OF CASUAL LEAVE", "columns": [col("From", group="Period", width="12%"), col("To", group="Period", width="12%"), col("Total Leave"), col("Availed Leave"), col("Balance Leave"), col("Remarks")],
				"rows": _casual_rows(person, first, last, leaves)},
			{"title": "OTHER LEAVE AND REST DAYS (additional record)", "columns": [col("Particulars"), col("From", width="12%"), col("To", width="12%"), col("No. of days", width="10%"), col("Remarks")],
				"rows": _other_rows(person, first, last, leaves, payouts)},
		],
		"notes": notes, "signature": ("", _("Name and Signature of Authority")),
	}


def _short(department):
	return frappe.db.get_value("Department", department, "department_name") or department if department else ""


# Form P

def _at_limit(year, employee=None):
	"""Who began this leave year with the most leave that can be kept."""
	start = _year(year)[0]
	limit = flt(policy_on(start)["carry_forward_days"])
	filters = {"leave_type": EARNED, "posting_date": start, "source": ["in", CARRIED]}
	if employee:
		filters["employee"] = employee
	rows = frappe.get_all("HR Leave Posting", filters=filters, fields=["name", "employee", "days", "notice_sent_on", "notice_sent_by"], limit_page_length=0)
	corrected = {}
	for row in frappe.get_all("HR Leave Posting", filters={"source": "Carry correction", "source_name": ["in", [row.name for row in rows] or ["__none__"]]}, fields=["source_name", "days"]):
		corrected[row.source_name] = corrected.get(row.source_name, 0) + flt(row.days)
	for row in rows:
		row.days = flt(row.days + corrected.get(row.name, 0), 3)
	rows = [row for row in rows if row.days >= limit]
	people = {row.name: row for row in frappe.get_all("Employee", filters={"name": ["in", [row.employee for row in rows] or ["__none__"]], "company": COMPANY},
		fields=["name", "employee_name", "user_id", "status", "date_of_joining", "current_address", "permanent_address"])}
	return sorted(({**row, "person": people[row.employee]} for row in rows if row.employee in people), key=lambda row: row["person"].employee_name)


def _notice(row, year):
	start, person, details = _year(year)[0], row["person"], _details()
	limit = flt(policy_on(start)["carry_forward_days"])
	# The form's own wording says unused leave lapses. The Foundation's policy treats its staff better.
	policy = _("Under the Foundation's leave policy, earned leave above {0:g} days at the end of a year is paid out instead of lapsing. Leave that was applied for and refused is kept in addition to the {0:g} days.").format(limit)
	return {
		"name": person.employee_name, "heading": ["Form 'P'", "(See rule 20)", "NOTICE OF MAXIMUM LEAVE ACCUMULATED"],
		"details": [("Name of the establishment", COMPANY), ("Name of the Authorised Person / Manager", details["manager_name"]), ("Address of the establishment", details["address"])],
		"text": [f"To,\nShri/Smt. {person.employee_name} ({person.name})\nAddress: {person.current_address or person.permanent_address or ''}",
			"It is hereby informed that as per section 18 (5) of the Maharashtra Shops and Establishments (Regulation of Employment and Conditions of Service) Act, 2017 (Mah. LXI of 2017) "
			"the maximum leave that can be accumulated is for 45 days. Maximum leave of 45 days has been accumulated at your credit. "
			"Hence, no further leave due to you, but not availed by you will not be accumulated and it shall lapse, if unavailed."],
		"sections": [{"title": "Details of the leave accumulated", "columns": [col("Sr. No.", width="12%"), col("Number of accumulated leave"),
			col("From", group="Period for which leave is accumulated"), col("Till", group="Period for which leave is accumulated")],
			"rows": [[1, flt(row["days"]), _day(person.date_of_joining), _day(add_days(start, -1))]]}],
		"notes": [policy], "signature": (f"Date: {_day(row['notice_sent_on'] or nowdate())}\nPlace:".replace("\n", "    "), _("Name and Signature of Authorised Person / Manager")),
	}


def notices_to_send():
	"""How many employees still need this year's Form P. It is due early in the first quarter."""
	years, today = _policy_years(), getdate(nowdate())
	if not years or today > getdate(add_days(leave_year(today)[0], 89)):
		return 0
	return sum(not row["notice_sent_on"] for row in _at_limit(years[0]))


def waiting_for_hr(user):
	if not is_policy_manager(user) or not frappe.db.has_column("HR Leave Posting", "notice_sent_on"):
		return []
	count = notices_to_send()
	return [{"id": "Form P", "kind": _("Leave notice"), "title": _("Leave limit notices"),
		"subtitle": _("1 employee has 45 days of leave") if count == 1 else _("{0} employees have 45 days of leave").format(count),
		"route": "/volunteering/hr-setup?tab=forms", "modified": str(leave_year()[0])}] if count else []


# Registers

def _mark(day, person, date_, calendar, requirements, leave_types):
	"""One day of the muster roll and how much of it was worked."""
	if day["status"] in ("Future", "Outside employment"):
		return "", 0
	off = calendar.get(date_)
	if off:
		code = "WO" if off["weekly_off"] else "H"
		return (f"{code}-P", 1) if flt(day["hours"]) > 0 else (code, 0)
	code = MARKS.get(leave_types.get(day["leave"]), "L") if day["leave"] else ""
	if code and not day["half_day"]:
		return code, 0
	status = day["attendance"]
	if code:
		present = status != "Absent"
		return (f"½ {code}", 0.5) if present else (f"A {code}", 0)
	if status == "Half Day":
		return "½", 0.5
	if status == "Absent":
		return "A", 0
	if status in ("Present", "Work From Home") or work_logs_disabled(person.name, date_, requirements):
		return "P", 1
	return "–", 0


def _muster(people, first, last):
	"""{employee: (31 marks, days worked, overtime hours, overtime dates)}"""
	from volunteering.volunteering.employee_calendars import calendar_days
	from volunteering.volunteering.team_time import month_days

	days, requirements = month_days(people, first, last, True), requirements_by_employee([person.name for person in people], last)
	leave_types = {balances.leave_type_label(name, first): name for name in frappe.get_all("Leave Type", pluck="name")}
	result = {}
	for person in people:
		calendar, marks, total = calendar_days(person.name, first.year), [], 0
		for day in days[person.name]:
			mark, worked = _mark(day, person, getdate(day["date"]), calendar, requirements, leave_types)
			marks.append(mark)
			total += worked
		overtime = [row for row in worked_days(person.name, first, last) if row.state == APPROVED]
		result[person.name] = (marks + [""] * (31 - len(marks)), total, flt(sum(row.hours for row in overtime), 2), [_day(row.date) for row in overtime])
	return result


def _is(name, *words):
	return any(re.search(rf"\b{word}\b", name, re.IGNORECASE) for word in words)


def _wages(people, first, last):
	"""Pay of each person's submitted slip for the month, sorted into the registers' columns."""
	from volunteering.volunteering.hr_resources import payroll_profile_on
	from volunteering.volunteering.salary_payments_portal import _payments, _salaries

	names = [person.name for person in people] or ["__none__"]
	slips = frappe.get_all("Salary Slip", filters={"employee": ["in", names], "company": COMPANY, "docstatus": 1, "start_date": [">=", first], "end_date": ["<=", last]},
		fields=["name", "employee", "gross_pay", "total_deduction", "net_pay", "start_date", "end_date",
			# Added by the lending app, which may not be installed.
			*(["total_loan_repayment"] if frappe.get_meta("Salary Slip").has_field("total_loan_repayment") else [])], order_by="start_date asc", limit_page_length=0)
	parts = {}
	for row in frappe.get_all("Salary Detail", filters={"parent": ["in", [slip.name for slip in slips] or ["__none__"]], "parenttype": "Salary Slip",
		"parentfield": ["in", ["earnings", "deductions"]], "do_not_include_in_total": 0}, fields=["parent", "parentfield", "salary_component", "amount"], limit_page_length=0):
		parts.setdefault(row.parent, []).append(row)
	wanted, payments = {slip.name for slip in slips}, {}
	salaries = [row for row in _salaries() if row.name in wanted]
	for row in _payments(salaries, limit=0):
		payments.setdefault(row["employee"], []).append(row)
	result = {}
	for slip in slips:
		pay = result.setdefault(slip.employee, frappe._dict(dict.fromkeys(("basic", "hra", "da", "allowances", "overtime", "gross", "pf", "pension", "esi", "professional_tax",
			"income_tax", "loan", "advances", "other", "deductions", "net", "paid"), 0), payments=payments.get(slip.employee, [])))
		for row in parts.get(slip.name, []):
			name = row.salary_component
			if row.parentfield == "earnings":
				key = ("basic" if name == HOME_BASIC or _is(name, "basic") else "overtime" if name == DAY_OFF_PAY or _is(name, "overtime")
					else "hra" if _is(name, "house rent", "hra") else "da" if _is(name, "dearness", "da") else "allowances")
			else:
				key = ("professional_tax" if _is(name, "professional tax") else "pension" if _is(name, "pension") else "pf" if _is(name, "pf", "epf", "provident fund")
					else "esi" if _is(name, "esi", "esic") else "income_tax" if _is(name, "income tax", "tds") else "advances" if _is(name, "advance", "advances")
					else "loan" if _is(name, "loan") else "other")
			pay[key] += flt(row.amount)
		pay.gross += flt(slip.gross_pay)
		pay.loan += flt(slip.get("total_loan_repayment"))
		pay.deductions += flt(slip.total_deduction) + flt(slip.get("total_loan_repayment"))
		pay.net += flt(slip.net_pay)
	for employee, pay in result.items():
		pay.paid = sum(flt(row["amount"]) for row in pay.payments)
		profile = payroll_profile_on(employee, last) or {}
		monthly = sum(flt(row["amount"]) for row in profile.get("payroll_rows") or [] if row["schedule"] == "Monthly" and row["kind"] == "Earning")
		pay.rate_basic = flt(profile.get("monthly_basic")) if profile else ""
		pay.rate_allowances = flt(flt(profile.get("monthly_gross")) - flt(profile.get("monthly_basic")) + monthly, 2) if profile else ""
	return result


def _bank_numbers():
	"""Accounts Managers see account numbers in full. HR sees the last digits, as in People."""
	from volunteering.volunteering.employee_bank_accounts import _current_by_employee, _is_accounts_manager

	full = _is_accounts_manager()
	return {employee: {**row, "number": row["account_number"] if full else row["account_number_masked"]} for employee, row in _current_by_employee(reveal=full).items()}


def _register_head(details, owner=True):
	rows = [("Name of the Establishment", COMPANY), ("Name of the Employer", _employer(details))]
	if owner:
		rows += [("Name of the Owner", details["owner_name"]), ("PAN/TAN of the Employer", details["pan_tan"]), ("Registration Number of the establishment (LIN)", details["registration_number"])]
	return rows


def _payment_text(pay):
	return "\n".join(_day(row["posting_date"]) for row in pay.payments), "\n".join(row["reference_no"] or row["name"] for row in pay.payments)


def form_q(first, last, volunteers=False):
	people, details = _people(first, last, volunteers), _details()
	muster, wages, banks = _muster(people, first, last), _wages(people, first, last), _bank_numbers()
	columns = [col("Sr. No.", 1, width="4%"), col("Full Name of the worker", 2, width="14%"), col("Designation of the worker and nature of work", 3, width="14%"), col("Age", 4), col("Sex", 5), col("Date of entry into service", 6),
		col("From", 7, "Working hours"), col("To", 7, "Working hours"), col("From", 8, "Interval for Rest"), col("To", 8, "Interval for Rest"),
		*(col(str(day), 9, "Date of the Month", mark=True) for day in range(1, 32)), col("Total Days worked", 10),
		*(col(label, number, money=True) for number, label in enumerate(("Minimum rate of wages payable Rs.", "Total production in case of piece rate Rs.", "Actual Wages Paid Rs.",
			"House Rent Allowance Paid Rs.", "Dearness Allowance Paid Rs.", "Gross Amount Payable Rs."), 11)), col("Total hours of overtime worked during the month", 17), col("Overtime earnings Rs.", 18, money=True),
		*(col(label, number, "Deductions", money=True) for number, label in enumerate(("Provident Fund Contribution Rs.", "Family Pension Rs.", "ESI Contribution Rs.", "Professional Tax Rs.",
			"Income Tax Rs. (if any)", "Loan and Interest Rs.", "Advances Rs.", "Other Deductions Rs. (if any)"), 19)), col("Total Deduction Rs.", 27, money=True), col("Net Payable Rs.", 28, money=True),
		col("Date of Payment", 29), col("Bank Account Number of Worker", 30), col("Cheque Number and date / RTGS/NEFT transfer date", 31), col("Amount Deposited Rs.", 32, money=True), col("Signature / Thumb Impression of the worker (if required)", 33)]
	rows = []
	for number, person in enumerate(people, 1):
		marks, total, hours, _dates = muster[person.name]
		pay = wages.get(person.name)
		born = person.date_of_birth and getdate(person.date_of_birth)
		age = last.year - born.year - ((last.month, last.day) < (born.month, born.day)) if born else ""
		row = [number, person.employee_name, person.designation, age, person.gender, _day(person.date_of_joining), "", "", "", "", *marks, total]
		if pay:
			paid_on, reference = _payment_text(pay)
			row += ["", "", flt(pay.basic + pay.allowances, 2), pay.hra, pay.da, pay.gross, hours or "", pay.overtime, pay.pf, pay.pension, pay.esi, pay.professional_tax, pay.income_tax, pay.loan,
				pay.advances, pay.other, pay.deductions, pay.net, paid_on, (banks.get(person.name) or {}).get("number"), reference, pay.paid or "", ""]
		else:
			row += ["", "", "", "", "", "", hours or "", *[""] * 16]
		rows.append(row)
	who = [0, 1]
	return {"name": f"Form Q {first:%b %Y}", "heading": ["Form 'Q'", "(See rule 26(1))", "MUSTER-ROLL CUM WAGE REGISTER"],
		"details": [*_register_head(details, owner=False), ("Month", f"{first:%B %Y}")],
		"sections": [{"columns": columns, "rows": rows, "parts": [range(0, 16), [*who, *range(16, 42)], [*who, *range(42, 50)], [*who, *range(50, 60)], [*who, *range(60, 65)]]}],
		"notes": [LEGEND, _("Actual wages include allowances other than house rent and dearness. Overtime is approved work on days off, paid at double the usual wage.")],
		"signature": ("", _("Signature of employer or authorised representative"))}


def form_iv(first, last, volunteers=False):
	people, details = _people(first, last, volunteers), _details()
	muster, wages = _muster(people, first, last), _wages(people, first, last)
	rate, earned, cuts = "Rate of wages", "Amount of wages earned", "Deductions"
	columns = [col("Sr. No.", 1, width="4%"), col("Employee Code", 2), col("Name of the employee", 3, width="13%"), col("Designation", 4), col("Department", 5), col("Duration of Payment of wages", 6), col("Wage Period From-To", 7),
		col("Total no. of days worked during the wage period", 8), col("Total overtime hours worked", 9),
		*(col(label, number, group, money=True) for number, label, group in ((10, "Basic", rate), (11, "DA", rate), (12, "Allowances", rate), (13, "Basic", earned), (14, "DA", earned), (15, "Allowances", earned),
			(16, "Over time", earned), (17, "Total wages earned", earned), (18, "EPF", cuts), (19, "ESIC", cuts), (20, "Society", cuts), (21, "Income Tax", cuts), (22, "Insurance", cuts), (23, "Advances", cuts),
			(24, "Recovery of Fine", cuts), (25, "Recovery on account of Damages/Losses", cuts), (26, "Total Deductions", cuts), (27, "Others", cuts), (28, "Net Payment", ""))),
		col("Date of Payment", 29), col("Receipt by employee / Bank transaction ID", 30), col("Nature of acts and omissions for which fine imposed with Date", 31), col("Amount of fine imposed", 32),
		col("Damage or loss caused to the employer by neglect or default of the employee", 33), col("Signature of Employer/Employer Representative*", 34)]
	rows = []
	for person in people:
		pay = wages.get(person.name)
		if not pay:
			continue
		paid_on, reference = _payment_text(pay)
		_marks, total, hours, _dates = muster[person.name]
		rows.append([len(rows) + 1, person.name, person.employee_name, person.designation, _short(person.department), "Monthly", f"{_day(first)} to {_day(last)}", total, hours or "",
			pay.rate_basic, "", pay.rate_allowances, pay.basic, pay.da, flt(pay.allowances + pay.hra, 2), pay.overtime, pay.gross, flt(pay.pf + pay.pension, 2), pay.esi, "", pay.income_tax, "",
			flt(pay.advances + pay.loan, 2), "", "", pay.deductions, flt(pay.professional_tax + pay.other, 2), pay.net, paid_on, reference, "", "", "", ""])
	who = [0, 2]
	return {"name": f"Form IV {first:%b %Y}", "heading": ["FORM IV", "[See rules 17 and 40(1)(ii)]", "REGISTER OF WAGES, OVERTIME, ADVANCES, FINES AND DEDUCTIONS FOR DAMAGE AND LOSS"],
		"details": [*_register_head(details), ("Month", f"{first:%B %Y}")],
		"sections": [{"columns": columns, "rows": rows, "parts": [range(0, 12), [*who, *range(12, 21)], [*who, *range(21, 28)], [*who, *range(28, 34)]]}],
		"notes": [_("Others is part of Total Deductions. It includes professional tax. Loan recoveries are under Advances. Overtime is approved work on days off, paid at double the usual wage."), "* Only if the register is kept physically."],
		"signature": ("", "")}


def form_ix(first, last, volunteers=False):
	people, details = _people(first, last, volunteers), _details()
	muster = _muster(people, first, last)
	columns = [col("Sr. No.", 1, width="4%"), col("Employee Code", 2, width="9%"), col("Name", 3, width="14%"), col("Designation", 4, width="10%"), col("Shift", 5), col("Place of work / Section / Department", 6, width="10%"),
		*(col(str(day), 7, "Date and time of attendance", mark=True) for day in range(1, 32)), col("Total number of days worked", 8), col("Total number of overtime hours worked", 9),
		col("Brief details of tour or assignment outside the work place, if any", 10), col("Signature of Register keeper*", 11)]
	rows = [[number, person.name, person.employee_name, person.designation, "", person.branch or _short(person.department), *muster[person.name][0], muster[person.name][1], muster[person.name][2] or "", "", ""]
		for number, person in enumerate(people, 1)]
	who = [0, 2]
	return {"name": f"Form IX {first:%b %Y}", "heading": ["FORM IX", "[See rule 40(1)(iii)]", "ATTENDANCE REGISTER CUM MUSTER ROLL"],
		"details": [*_register_head(details)[:3], _register_head(details)[4], ("For the Month of", f"{first:%B %Y}")],
		"sections": [{"columns": columns, "rows": rows, "parts": [range(0, 21), [*who, *range(21, 41)]]}],
		"notes": [LEGEND, "* Only if the register is kept physically."], "signature": ("", "")}


REGISTER_FIELDS = ("Employee Code", "Name", "Surname", "Gender", "Father's/Mother's/Spouse Name", "Date of Birth", "Place of Birth", "Nationality", "Education Level", "Date of Joining", "Designation",
	"Category (HS/S/SS/US)*", "Type of Employment (P/T/FT/T/B)**", "Details of Posting", "Pay", "Promotion", "Mobile Number", "Universal Account Number (UAN)", "PAN", "Nominee", "Details of Family", "EPS/NPS",
	"ESIC IP No.", "AADHAAR", "Bank A/c Number", "Bank", "Branch (IFSC)", "Present Address", "Permanent Address", "Service Book No.", "Date of Exit", "Reason for Exit", "Mark of Identification", "Photo",
	"Specimen Signature/Thumb Impression", "Remarks")


def _register_rows(volunteers):
	from volunteering.volunteering.hr_resources import payroll_profile_on

	today = getdate(nowdate())
	people, banks = _people(getdate(add_years(today, -KEEP_YEARS)), today, volunteers), _bank_numbers()
	education = {}
	for row in frappe.get_all("Employee Education", filters={"parent": ["in", [person.name for person in people] or ["__none__"]], "parenttype": "Employee"}, fields=["parent", "qualification", "level"], order_by="idx asc"):
		education[row.parent] = row.qualification or row.level or education.get(row.parent)
	rows = []
	for person in people:
		profile, bank = payroll_profile_on(person.name, person.relieving_date or today) or {}, banks.get(person.name) or {}
		account = cstr(person.get("provident_fund_account"))
		uan = account if re.fullmatch(r"\d{12}", account) else ""
		rows.append([person.name, " ".join(filter(None, (person.first_name, person.middle_name))) or person.employee_name, person.last_name, person.gender, "", _day(person.date_of_birth), "", "", education.get(person.name),
			_day(person.date_of_joining), person.designation, "", person.employment_type, ", ".join(filter(None, (_short(person.department), person.branch))), f"Rs. {flt(profile['monthly_gross']):,.2f} a month" if profile else "", "", person.cell_number,
			uan, person.get("pan_number"), "", "", "" if uan else account, "", "", bank.get("number"), bank.get("bank_name"), " / ".join(filter(None, (bank.get("branch"), bank.get("ifsc")))), person.current_address, person.permanent_address, "",
			_day(person.relieving_date), person.reason_for_leaving, "", _("In Home") if person.image else "", "", ""])
	return rows


def form_i(volunteers=False, excel=False):
	details, rows = _details(), _register_rows(volunteers)
	head = {"heading": ["FORM I", "[See rule 40(1)(i)]", "EMPLOYEE REGISTER"], "details": _register_head(details), "signature": ("", ""),
		"notes": ["* Highly Skilled, Skilled, Semi skilled or Unskilled.", "** Permanent, Temporary, Fixed Term, Trainee or Badli."]}
	if excel:
		return [{**head, "name": "Form I", "sections": [{"columns": [col(label, number) for number, label in enumerate(REGISTER_FIELDS, 1)], "rows": rows}]}]
	columns = [col("No.", width="6%"), col("Particulars", width="34%"), col("Details")]
	return [{**head, "name": row[1], "sections": [{"columns": columns, "rows": [[number, label, value] for number, (label, value) in enumerate(zip(REGISTER_FIELDS, row, strict=True), 1)]}]} for row in rows]


# What HR sees and downloads

def _leave_people(year):
	from volunteering.volunteering.employee_requirements import leave_applies

	first, last = _year(year)
	return [person for person in _people(first, last, volunteers=True) if leave_applies(person.name, min(last, getdate(person.relieving_date or last)))]


def _workspace(year=None):
	years = _policy_years()
	year = cint(year) or (years[0] if years else None)
	return {
		"forms": [{"id": key, **form, "blank": BLANK.get(key, "")} for key, form in FORMS.items()], "today": nowdate(), "years": years, "details": _details(), "establishment": COMPANY,
		"people": [{"employee": person.name, "employee_name": person.employee_name} for person in sorted(_leave_people(year), key=lambda row: row.employee_name)] if year else [],
		"notices": [{"name": row["name"], "employee": row["employee"], "employee_name": row["person"].employee_name, "days": row["days"], "sent_on": str(row["notice_sent_on"] or ""),
			"has_login": bool(row["person"].user_id and row["person"].status == "Active")} for row in _at_limit(year)] if year else [],
	}


@frappe.whitelist(methods=["POST"])
def get_statutory_forms(year: int = 0):
	require_policy_manager()
	return _workspace(year)


@frappe.whitelist(methods=["POST"])
def save_form_details(details):
	require_policy_manager()
	raw = frappe.parse_json(details)
	if not isinstance(raw, dict) or set(raw) - set(SETTING_FIELDS):
		frappe.throw(_("Enter the establishment details."))
	doc = frappe.get_single(SETTINGS)
	for field in SETTING_FIELDS:
		value = cstr(raw.get(field)).strip()
		if len(value) > (500 if field == "address" else 140):
			frappe.throw(_("Shorten the {0}.").format(doc.meta.get_label(field)))
		doc.set(field, value)
	doc.save(ignore_permissions=True)
	return _workspace()


def _file(forms, stem, kind, landscape=False):
	if not forms:
		frappe.throw(_("There is nobody to include in this form."))
	if kind not in ("pdf", "excel"):
		frappe.throw(_("Choose PDF or Excel."))
	content = to_excel(forms) if kind == "excel" else to_pdf(forms, landscape)
	return {"filename": f"{re.sub(r'[^A-Za-z0-9._-]+', '-', stem).strip('-')}.{'xlsx' if kind == 'excel' else 'pdf'}",
		"content_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if kind == "excel" else "application/pdf",
		"content_base64": base64.b64encode(content).decode("ascii")}


@frappe.whitelist(methods=["POST"])
def download_statutory_form(form: str, kind: str = "pdf", year: int = 0, month: str = "", employee: str = "", volunteers: int = 0):
	require_policy_manager()
	volunteers = bool(cint(volunteers))
	if form == "O":
		names = [person.name for person in _leave_people(year)]
		if employee:
			names = [name for name in names if name == employee]
		return _file([leave_book(name, year) for name in names], f"Form-O-{cint(year)}{f'-{employee}' if employee else ''}", kind)
	if form == "P":
		rows = _at_limit(year, employee or None)
		return _file([_notice(row, year) for row in rows], f"Form-P-{cint(year)}{f'-{employee}' if employee else ''}", kind)
	if form == "I":
		return _file(form_i(volunteers, kind == "excel"), f"Form-I-{nowdate()}", kind)
	if form not in FORMS:
		frappe.throw(_("Choose a form."))
	first, last = _month(month)
	made = {"Q": form_q, "IV": form_iv, "IX": form_ix}[form](first, last, volunteers)
	return _file([made], f"Form-{form}-{month}", kind, landscape=True)


@frappe.whitelist(methods=["POST"])
def send_leave_notice(name: str):
	"""Give Form P to the employee in Home, or record that a printed copy was handed over."""
	from volunteering.volunteering.time_leave_portal import _notify

	require_policy_manager()
	posting = frappe.get_doc("HR Leave Posting", name, for_update=True) if frappe.db.exists("HR Leave Posting", name) else None
	year = getdate(posting.posting_date).year if posting else 0
	row = next((row for row in _at_limit(year, posting.employee) if row["name"] == name), None) if posting else None
	if not row:
		frappe.throw(_("This notice is unavailable. Reload the page."))
	if not row["notice_sent_on"]:
		posting.db_set({"notice_sent_on": nowdate(), "notice_sent_by": frappe.session.user})
		if row["person"].status == "Active":
			_notify(row["person"].user_id, posting, _("You have reached the most earned leave you can keep, {0:g} days. Read the notice under Leave balance in My time.").format(flt(policy_on(posting.posting_date)["carry_forward_days"])), get_url("/volunteering/my-time"))
	return _workspace(year)


# The employee's own copy

def _own():
	from volunteering.volunteering.leave_payouts import _own_employee

	return _own_employee()


@frappe.whitelist(methods=["POST"])
def get_my_leave_book():
	employee, years = _own(), _policy_years()
	joined = getdate(frappe.db.get_value("Employee", employee, "date_of_joining")).year
	return {"years": [year for year in years if year >= joined],
		"notices": [year for year in years if any(row["notice_sent_on"] for row in _at_limit(year, employee))]}


@frappe.whitelist(methods=["POST"])
def download_my_leave_book(year: int, notice: int = 0):
	employee = _own()
	if not cint(notice):
		return _file([leave_book(employee, year)], f"My-leave-book-{cint(year)}", "pdf")
	return _file([_notice(row, year) for row in _at_limit(year, employee) if row["notice_sent_on"]], f"Leave-limit-notice-{cint(year)}", "pdf")
