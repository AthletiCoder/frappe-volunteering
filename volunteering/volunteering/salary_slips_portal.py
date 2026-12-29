"""Generate, read and submit payroll slips through Home using the HRMS document lifecycle."""

from calendar import monthrange

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, getdate, nowdate
from pypika import Order

from volunteering.volunteering.day_off_pay import APPROVED, COMPONENT as DAY_OFF_PAY, slip_work
from volunteering.volunteering.expense_claim_requests import _retry_snapshot_conflict
from volunteering.volunteering.hr_leave_balances import lock_employee
from volunteering.volunteering.hr_policy import hr_leave_validation_access, is_policy_manager, reason_text
from volunteering.volunteering.payroll_attendance import attendance_review, calendar_payroll, reviews_attendance, save_decisions
from volunteering.volunteering.leave_payouts import COMPONENT as LEAVE_PAYOUT, slip_payouts
from volunteering.volunteering.payroll_rows import COMPANY, HOME_BASIC, valid_ledger
from volunteering.volunteering.salary_accounting import accounting_details, post_salary
from volunteering.volunteering.work_log_portal import _month

HOME_STRUCTURE = "Sevamrita Home Monthly"
SUMMARY_FIELDS = ("name", "employee", "employee_name", "start_date", "end_date", "docstatus", "status", "currency", "net_pay")


def can_manage_slips(permission="read"):
	return (
		is_policy_manager() and frappe.has_permission("Salary Slip", ptype=permission)
		and frappe.has_permission("Company", ptype="read", doc=COMPANY)
	)


def _require_slips(permission="read"):
	if not can_manage_slips(permission):
		frappe.throw(_("Only authorised HR payroll managers can access salary slips here."), frappe.PermissionError)


def _employee(employee):
	with hr_leave_validation_access():
		people = frappe.get_list(
			"Employee", filters={"name": employee, "company": COMPANY},
			fields=["name", "status", "date_of_joining", "relieving_date"], limit_page_length=1,
		)
	if not people:
		frappe.throw(_("Choose a Sevamrita employee you can access."), frappe.PermissionError)
	return people[0]


def _account(name):
	return frappe.db.get_value(
		"Account", name, ["name", "company", "root_type", "is_group", "disabled", "account_type", "account_currency"],
		as_dict=True,
	) if name else None


def _valid_payable(account):
	return bool(
		account and account.company == COMPANY and account.root_type == "Liability"
		and account.account_currency == "INR" and not account.is_group and not account.disabled
		and account.account_type != "Receivable"
	)


def _valid_expense(account):
	return valid_ledger(account, "Earning") and account.account_currency == "INR"


def _configured_ledgers():
	expense = frappe.db.get_value("Salary Component Account", {"parent": HOME_BASIC, "company": COMPANY}, "account")
	if not expense:
		expense = frappe.db.get_value("Salary Component Account", {"parent": "Basic", "company": COMPANY}, "account")
	payable = frappe.db.get_value("Company", COMPANY, "sf_home_payroll_payable")
	if not payable:
		payable = frappe.db.get_value("Company", COMPANY, "default_payroll_payable_account")
	if not payable:
		payable = frappe.db.get_value("Account", {"company": COMPANY, "account_name": "Payroll Payable", "is_group": 0}, "name")
	return {
		"expense": expense if _valid_expense(_account(expense)) else "",
		"payable": payable if _valid_payable(_account(payable)) else "",
	}


def _ensure_basic_component(expense):
	existing = frappe.db.get_value("Salary Component", HOME_BASIC, "name", for_update=True)
	doc = frappe.get_doc("Salary Component", existing, for_update=True) if existing else frappe.get_doc({
		"doctype": "Salary Component", "salary_component": HOME_BASIC, "type": "Earning",
		"depends_on_payment_days": 1, "is_tax_applicable": 1, "remove_if_zero_valued": 0,
	})
	if doc.type != "Earning" or doc.disabled or not doc.depends_on_payment_days or doc.do_not_include_in_total:
		frappe.throw(_("The Home Basic salary component must be an active earning based on payable days."))
	row = next((item for item in doc.accounts if item.company == COMPANY), None)
	if not row:
		doc.append("accounts", {"company": COMPANY, "account": expense})
	elif row.account != expense:
		row.account = expense
	else:
		return doc
	return doc.save(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def get_home_payroll_ledgers():
	_require_slips("create")
	accounts = frappe.get_all(
		"Account", filters={"company": COMPANY, "is_group": 0, "disabled": 0, "root_type": ["in", ["Expense", "Liability"]]},
		fields=["name", "account_name", "company", "root_type", "is_group", "disabled", "account_type", "account_currency"],
		order_by="account_name",
	)
	return {
		**_configured_ledgers(),
		"expense_options": [{"name": row.name, "label": row.account_name} for row in accounts if _valid_expense(row)],
		"payable_options": [{"name": row.name, "label": row.account_name} for row in accounts if _valid_payable(row)],
	}


@frappe.whitelist(methods=["POST"])
def save_home_payroll_ledgers(expense, payable, reason):
	_require_slips("create")
	reason = reason_text(reason)
	frappe.db.get_value("Company", COMPANY, "name", for_update=True)
	if not _valid_expense(_account(expense)) or not _valid_payable(_account(payable)):
		frappe.throw(_("Choose active INR salary expense and payroll liability ledgers."))
	component = _ensure_basic_component(expense)
	frappe.db.set_value("Company", COMPANY, "sf_home_payroll_payable", payable)
	component.add_comment("Info", _("Home payroll ledgers updated by {0}. Expense {1}. Payable {2}. {3}").format(
		*(frappe.utils.escape_html(value) for value in (frappe.session.user, expense, payable, reason)),
	))
	return _configured_ledgers()


@frappe.whitelist(methods=["POST"])
def get_salary_slip_employees():
	_require_slips()
	with hr_leave_validation_access():
		return frappe.get_list(
			"Employee", filters={"company": COMPANY}, fields=["name", "employee_name", "status"],
			order_by="employee_name, name", limit_page_length=0,
		)


@frappe.whitelist(methods=["POST"])
def list_salary_slips(employee, year=None):
	_require_slips()
	person = _employee(employee)
	filters = {"employee": employee, "company": COMPANY}
	if year:
		first, _ = _month(f"{year}-01")
		_, last = _month(f"{year}-12")
		filters.update(start_date=["<=", last], end_date=[">=", first])
	with hr_leave_validation_access():
		slips = frappe.get_list(
			"Salary Slip", filters=filters, fields=SUMMARY_FIELDS, order_by="end_date desc, creation desc",
			limit_page_length=0 if year else 24,
		)
	return {"slips": slips, "can_generate": _on_payroll(person) and can_manage_slips("create")}


def _on_payroll(person, first=None):
	"""Active, or left with a final salary still to make."""
	return person.status == "Active" or bool(person.status == "Left" and person.relieving_date and (not first or getdate(person.relieving_date) >= first))


def _proration_base(slip, row):
	base = flt(row.default_amount)
	days = cint(slip.total_working_days)
	if (
		not base or days <= 0 or not slip.salary_structure or slip.salary_slip_based_on_timesheet
		or not row.depends_on_payment_days or row.additional_salary or row.additional_amount
	):
		return None
	# Show the simple formula when it reconciles to the stored amount. Older
	# slips can have manual overrides or component-specific rounding.
	precision = row.precision("amount")
	if flt(base * flt(slip.payment_days) / days, precision) == flt(row.amount, precision):
		return base
	return None


def _calculation_details(slip):
	payroll_days = flt(slip.total_working_days)
	if payroll_days <= 0:
		return None
	absent_days = flt(slip.absent_days)
	unpaid_leave = flt(slip.leave_without_pay)
	return {
		"payroll_days": payroll_days,
		"uses_calendar_days": calendar_payroll(slip) and payroll_days == _calendar_month_days(slip),
		"absent_days": absent_days,
		"unpaid_leave": unpaid_leave,
		"other_days": flt(flt(slip.payment_days) + absent_days + unpaid_leave - payroll_days, 6),
		"timesheet": {"hours": slip.total_working_hours, "rate": slip.hour_rate} if slip.salary_slip_based_on_timesheet else None,
		"attendance": sorted(
			slip.get_employee_attendance(slip.actual_start_date, slip.actual_end_date),
			key=lambda record: record.attendance_date,
		),
	}


def _calendar_month_days(slip):
	month = getdate(slip.start_date)
	return monthrange(month.year, month.month)[1]


def _slip_details(slip):
	from volunteering.volunteering.hr_policy import policy_on

	with hr_leave_validation_access():
		slip.check_permission("read")
		can_recalculate = slip.docstatus.is_draft() and calendar_payroll(slip) and slip.has_permission("write")
		can_submit = (
			slip.docstatus.is_draft() and not slip.payroll_entry and can_manage_slips("submit")
			and slip.has_permission("write") and slip.has_permission("submit")
		)
	details = {key: slip.get(key) for key in SUMMARY_FIELDS}
	for field in ("earnings", "deductions", "employer_contributions"):
		details[field] = [
			{
				"component": row.salary_component, "amount": row.amount,
				"included_in_total": not row.do_not_include_in_total, "proration_base": _proration_base(slip, row),
			}
			for row in slip.get(field) or []
		]
	details.update({key: slip.get(key) for key in (
		"posting_date", "payment_days", "gross_pay", "total_deduction", "total_loan_repayment",
	)})
	review = attendance_review(slip) if can_recalculate and reviews_attendance(slip, policy_on(slip.end_date)) else None
	work = slip_work(slip) if can_recalculate else []
	day_off_pay = sum(flt(row.amount) for row in slip.get("earnings") or [] if row.salary_component == DAY_OFF_PAY)
	payouts = slip_payouts(slip)
	leave_pay = sum(flt(row.amount) for row in slip.get("earnings") or [] if row.salary_component == LEAVE_PAYOUT)
	details.update(
		day_off_work=work,
		leave_payouts=payouts,
		calculation=_calculation_details(slip),
		attendance_review=review,
		# Attendance or a day's pay changed after this draft was worked out.
		needs_recalculation=bool(
			(review and abs(sum(row["unpaid_days"] for row in review) - flt(slip.absent_days)) > 0.005)
			or (can_recalculate and abs(sum(flt(row["amount"]) for row in work if row["state"] == APPROVED) - day_off_pay) > 0.005)
			or (can_recalculate and abs(sum(flt(row.amount) for row in payouts) - leave_pay) > 0.005)
		),
		can_recalculate=can_recalculate,
		needs_calendar_recalculation=bool(can_recalculate and flt(slip.total_working_days) != _calendar_month_days(slip)),
		modified=cstr(slip.modified),
		can_submit=can_submit,
		in_payroll_run=bool(slip.payroll_entry),
		accounting=accounting_details(slip, can_submit),
		emails_on_submit=bool(can_submit and cint(frappe.db.get_single_value("Payroll Settings", "email_salary_slip_to_employee"))),
	)
	return details


def _get_slip(employee, name, *, for_update=False):
	_employee(employee)
	slip_name = frappe.db.get_value(
		"Salary Slip", {"name": name, "employee": employee, "company": COMPANY}, "name", for_update=for_update,
	)
	if not slip_name:
		frappe.throw(_("Salary slip not available for this employee."), frappe.PermissionError)
	return frappe.get_doc("Salary Slip", slip_name, for_update=for_update)


@frappe.whitelist(methods=["POST"])
def get_salary_slip(employee: str, name: str):
	_require_slips()
	return _slip_details(_get_slip(employee, name))


@frappe.whitelist(methods=["POST"])
def recalculate_salary_slip(employee: str, name: str, expected_modified: str, decisions=None):
	_require_slips("write")
	return _retry_snapshot_conflict(lambda: _recalculate(employee, name, expected_modified, frappe.parse_json(decisions)))


def _recalculate(employee, name, expected_modified, decisions):
	from volunteering.volunteering.hr_leave_balances import require_unprocessed_salary
	from volunteering.volunteering.hr_policy import policy_on

	lock_employee(employee)
	slip = _get_slip(employee, name, for_update=True)
	with hr_leave_validation_access():
		slip.check_permission("read")
		slip.check_permission("write")
		if not slip.docstatus.is_draft() or not calendar_payroll(slip):
			frappe.throw(_("Choose a draft monthly salary slip."))
		_check_modified(slip, expected_modified)
		require_unprocessed_salary(employee, slip.start_date, slip.end_date)
		if decisions is not None:
			if not reviews_attendance(slip, policy_on(slip.end_date)):
				frappe.throw(_("Attendance does not decide pay for this payroll period."))
			save_decisions(slip, decisions)
		slip.save()
	return _slip_details(slip)


def _check_modified(slip, expected_modified):
	if cstr(slip.modified) != expected_modified:
		frappe.throw(_("This draft has changed since you opened it. Reopen the slip and review it again."),
			frappe.TimestampMismatchError)


@frappe.whitelist(methods=["POST"])
def submit_salary_slip(employee: str, name: str, expected_modified: str):
	_require_slips("submit")
	return _retry_snapshot_conflict(lambda: _submit(employee, name, expected_modified))


def _submit(employee, name, expected_modified):
	lock_employee(employee)
	slip = _get_slip(employee, name, for_update=True)
	with hr_leave_validation_access():
		for permission in ("read", "write", "submit"):
			slip.check_permission(permission)
		if slip.docstatus.is_submitted():
			return _slip_details(slip)
		if not slip.docstatus.is_draft():
			frappe.throw(_("Only draft salary slips can be submitted."))
		if slip.payroll_entry:
			frappe.throw(_("Submit this salary slip with its Payroll Entry so the payroll accrual is recorded."))
		_check_modified(slip, expected_modified)
		if calendar_payroll(slip) and flt(slip.total_working_days) != _calendar_month_days(slip):
			frappe.throw(_("Recalculate the draft to include paid weekly offs before submitting it."))
		slip.submit()
		post_salary(slip)
	return _slip_details(slip)


def _active_assignment(employee, last):
	assignment = frappe.qb.DocType("Salary Structure Assignment")
	structure = frappe.qb.DocType("Salary Structure")
	rows = (
		frappe.qb.from_(assignment).join(structure).on(assignment.salary_structure == structure.name)
		.select(assignment.from_date, structure.name, structure.payroll_frequency, structure.currency)
		.where(
			(assignment.employee == employee) & (assignment.company == COMPANY) & (assignment.docstatus == 1)
			& (assignment.from_date <= last) & (structure.docstatus == 1) & (structure.is_active == "Yes")
		)
		.orderby(assignment.from_date, order=Order.desc)
		.limit(1)
		.run(as_dict=True)
	)
	return rows[0] if rows else None


def _ensure_home_assignment(employee, actual_start, profile):
	if not profile:
		frappe.throw(_("Save a payroll profile effective for this month in Employee setup first."))
	if flt(profile["monthly_gross"]) != flt(profile["monthly_basic"]):
		frappe.throw(_("Enter any earnings above Basic as salary rows in Employee setup before generating a Home salary slip."))
	frappe.db.get_value("Company", COMPANY, "name", for_update=True)
	ledgers = _configured_ledgers()
	if not all(ledgers.values()):
		frappe.throw(_("Set the salary expense and payroll payable ledgers in Home payroll ledgers first."))
	basic = _ensure_basic_component(ledgers["expense"])
	if not frappe.db.get_value("Salary Structure", HOME_STRUCTURE, "name", for_update=True):
		frappe.get_doc({
			"doctype": "Salary Structure", "name": HOME_STRUCTURE, "company": COMPANY,
			"is_active": "Yes", "payroll_frequency": "Monthly", "currency": "INR",
			"earnings": [{"salary_component": basic.name, "amount_based_on_formula": 1, "formula": "base"}],
		}).insert(ignore_permissions=True).submit()
	frappe.get_doc({
		"doctype": "Salary Structure Assignment", "employee": employee, "company": COMPANY,
		"salary_structure": HOME_STRUCTURE, "from_date": actual_start, "currency": "INR",
		"payroll_payable_account": ledgers["payable"], "base": profile["monthly_basic"],
	}).insert(ignore_permissions=True).submit()


@frappe.whitelist(methods=["POST"])
def generate_salary_slip(employee, month):
	_require_slips("create")
	if not month:
		frappe.throw(_("Choose a payroll month."))
	first, last = _month(month)
	return _retry_snapshot_conflict(lambda: _generate(employee, first, last))


def _generate(employee, first, last):
	from volunteering.volunteering.hr_resources import payroll_profile_on

	lock_employee(employee)
	person = _employee(employee)
	existing = frappe.db.get_value(
		"Salary Slip",
		{"employee": employee, "company": COMPANY, "docstatus": ["<", 2], "start_date": first, "end_date": last},
		"name", order_by="docstatus desc, creation desc", for_update=True,
	)
	if existing:
		return {"slip": _slip_details(frappe.get_doc("Salary Slip", existing, for_update=True)), "created": False}
	if frappe.db.get_value(
		"Salary Slip",
		{"employee": employee, "company": COMPANY, "docstatus": ["<", 2], "start_date": ["<=", last], "end_date": [">=", first]},
		"name", for_update=True,
	):
		frappe.throw(_("A salary slip already covers part of this month. Open it from the slip history."))
	if not _on_payroll(person, first) or (person.date_of_joining and getdate(person.date_of_joining) > last) or (
		person.relieving_date and getdate(person.relieving_date) < first
	):
		frappe.throw(_("Choose an employee who is active for this payroll month."))
	actual_start = max(first, getdate(person.date_of_joining)) if person.date_of_joining else first
	assignment = _active_assignment(employee, last)
	with hr_leave_validation_access():
		if assignment:
			if assignment.payroll_frequency != "Monthly" or getdate(assignment.from_date) > actual_start:
				frappe.throw(_("Choose a full payroll month with a monthly salary structure effective at its start."))
			currency = assignment.currency
		else:
			_ensure_home_assignment(employee, actual_start, payroll_profile_on(employee, last))
			currency = "INR"
		slip = frappe.get_doc({
			"doctype": "Salary Slip", "employee": employee, "company": COMPANY,
			"start_date": first, "end_date": last, "posting_date": nowdate(),
			"payroll_frequency": "Monthly", "currency": currency,
		}).insert()
	return {"slip": _slip_details(slip), "created": True}
