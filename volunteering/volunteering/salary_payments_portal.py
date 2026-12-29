"""Accounts pays salaries recorded from Home: what is owed, to whom, and each payment.

What is owed is read from the ledger, so a payment made or cancelled in Desk counts too.
"""

import math

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, getdate, nowdate

from volunteering.volunteering.employee_bank_accounts import (
	_current_by_employee,
	_is_accounts_manager,
	_matches_approved_account,
	REQUEST_DOCTYPE,
)
from volunteering.volunteering.expense_claim_requests import _retry_snapshot_conflict
from volunteering.volunteering.payroll_rows import COMPANY
from volunteering.volunteering.salary_accounting import NET_PAY, owed_by_entry, payable_setup

ROUTE = "/volunteering/salary-payments"
PAYMENT_FIELDS = {"amount", "paid_from", "mode_of_payment", "posting_date", "reference_no", "reference_date", "party_bank_account"}


def _require_access():
	if not _is_accounts_manager():
		frappe.throw(_("Only an Accounts Manager can pay salaries."), frappe.PermissionError)


def _salaries(name=None):
	"""Submitted slips with an entry of their own. A Payroll Entry pays its slips in Desk."""
	slip, entry, row = (frappe.qb.DocType(name) for name in ("Salary Slip", "Journal Entry", "Journal Entry Account"))
	query = (
		frappe.qb.from_(slip)
		.join(entry).on((entry.name == slip.journal_entry) & (entry.docstatus == 1))
		.join(row).on((row.parent == entry.name) & (row.user_remark == NET_PAY) & (row.party == slip.employee))
		.select(
			slip.name, slip.employee, slip.employee_name, slip.start_date, slip.end_date, slip.status,
			entry.name.as_("journal_entry"), row.account, row.credit_in_account_currency.as_("amount"),
		)
		.where((slip.docstatus == 1) & (slip.company == COMPANY) & (slip.payroll_entry.isnull() | (slip.payroll_entry == "")))
		.orderby(slip.end_date).orderby(slip.employee_name)
	)
	if name:
		query = query.where(slip.name == name)
	return query.run(as_dict=True)


def _unpaid():
	salaries = _salaries()
	owed = owed_by_entry([row.journal_entry for row in salaries])
	for row in salaries:
		row.owed = owed.get(row.journal_entry, 0)
	return [row for row in salaries if row.owed > 0], salaries


def salaries_to_pay():
	"""How many salaries Accounts can pay now, for the Home queue."""
	return sum(row.status != "Withheld" for row in _unpaid()[0])


def _payments(salaries, limit=100):
	by_entry = {row.journal_entry: row for row in salaries}
	if not by_entry:
		return []
	payment, ref = frappe.qb.DocType("Payment Entry"), frappe.qb.DocType("Payment Entry Reference")
	query = (
		frappe.qb.from_(payment).join(ref).on(ref.parent == payment.name)
		.select(
			payment.name, payment.posting_date, payment.paid_from, payment.mode_of_payment, payment.reference_no,
			ref.reference_name, ref.allocated_amount,
		)
		.where((payment.docstatus == 1) & (ref.reference_doctype == "Journal Entry") & ref.reference_name.isin(list(by_entry)))
		.orderby(payment.posting_date, order=frappe.qb.desc).orderby(payment.creation, order=frappe.qb.desc)
	)
	rows = (query.limit(limit) if limit else query).run(as_dict=True)
	return [{
		"name": row.name, "posting_date": str(row.posting_date), "amount": row.allocated_amount,
		"paid_from": frappe.get_cached_value("Account", row.paid_from, "account_name"),
		"mode_of_payment": row.mode_of_payment or "", "reference_no": row.reference_no or "",
		"employee": by_entry[row.reference_name].employee, "employee_name": by_entry[row.reference_name].employee_name,
		"start_date": str(by_entry[row.reference_name].start_date), "end_date": str(by_entry[row.reference_name].end_date),
	} for row in rows]


def _bank_details(employees):
	details = {}
	for employee, row in _current_by_employee(reveal=True).items():
		if employee in employees:
			details[employee] = {
				key: row[key] for key in ("bank_account", "account_holder_name", "bank_name", "branch", "account_type", "account_number", "ifsc")
			} if _matches_approved_account(frappe.get_doc(REQUEST_DOCTYPE, row["name"])) else None
	return details


def _workspace():
	unpaid, salaries = _unpaid()
	banks = _bank_details({row.employee for row in unpaid})
	accounts = frappe.get_all(
		"Account",
		filters={"company": COMPANY, "is_group": 0, "disabled": 0, "account_type": ["in", ["Bank", "Cash"]], "account_currency": "INR"},
		fields=["name", "account_name", "account_type"], order_by="account_type asc, account_name asc",
	)
	return {
		"setup": payable_setup(),
		"unpaid": [{
			"slip": row.name, "employee": row.employee, "employee_name": row.employee_name,
			"start_date": str(row.start_date), "end_date": str(row.end_date),
			"amount": row.amount, "owed": row.owed, "withheld": row.status == "Withheld", "bank": banks.get(row.employee),
		} for row in unpaid],
		"payments": _payments(salaries),
		"accounts": accounts,
		"modes": frappe.get_all("Mode of Payment", filters={"enabled": 1}, fields=["name", "type"], order_by="name asc"),
		"today": nowdate(),
	}


@frappe.whitelist(methods=["POST"])
def get_salary_payments():
	_require_access()
	return _workspace()


@frappe.whitelist(methods=["POST"])
def set_up_payroll_payable():
	"""Let the payroll payable ledger track what each employee is owed. Entries already in it are not changed."""
	_require_access()
	setup = payable_setup(for_update=True)
	if not setup["ledger"]:
		frappe.throw(_("Choose the payroll payable ledger in HR management → Payroll first."))
	if not setup["ready"]:
		account = frappe.get_doc("Account", setup["ledger"])
		if account.account_type:
			frappe.throw(_("{0} is used for something else. Choose another payroll payable ledger in HR management → Payroll.").format(
				account.account_name,
			))
		account.account_type = "Payable"
		account.save(ignore_permissions=True)
		account.add_comment("Info", _("Set to track what each employee is owed, from Salary payments, by {0}").format(frappe.session.user))
	return _workspace()


@frappe.whitelist(methods=["POST"])
def pay_salary(slip, expected_owed, payment):
	"""Record one payment of a salary. No money is sent."""
	_require_access()
	data = frappe.parse_json(payment)
	if not isinstance(data, dict) or set(data) - PAYMENT_FIELDS:
		frappe.throw(_("Enter the payment details."))
	return _retry_snapshot_conflict(lambda: _pay(cstr(slip), flt(expected_owed, 2), data))


def _account(name):
	account = frappe.db.get_value(
		"Account", cstr(name).strip(), ["name", "company", "account_type", "account_currency", "is_group", "disabled"], as_dict=True,
	)
	if (
		not account or account.company != COMPANY or account.account_type not in ("Bank", "Cash")
		or account.account_currency != "INR" or cint(account.is_group) or cint(account.disabled)
	):
		frappe.throw(_("Choose one of the organisation's active bank or cash accounts."))
	return account


def _pay(name, expected_owed, data):
	# One payment at a time per slip. The ledger is read under this lock.
	frappe.db.get_value("Salary Slip", name, "name", for_update=True)
	salary = next(iter(_salaries(name)), None)
	if not salary:
		frappe.throw(_("This salary is not recorded in the accounts, so it cannot be paid here."))
	if salary.status == "Withheld":
		frappe.throw(_("This salary is withheld."))
	owed = owed_by_entry([salary.journal_entry], for_update=True).get(salary.journal_entry, 0)
	if owed <= 0:
		frappe.throw(_("This salary is already paid."))
	if owed != expected_owed:
		frappe.throw(_("The amount owed has changed since you opened this page. Refresh and check it again."), frappe.TimestampMismatchError)
	amount = flt(data.get("amount"))
	if not math.isfinite(amount) or amount <= 0 or amount != flt(amount, 2) or amount > owed:
		frappe.throw(_("Enter an amount above zero and no more than what is owed."))
	account = _account(data.get("paid_from"))
	posting_date = getdate(data.get("posting_date") or nowdate())
	if posting_date > getdate(nowdate()):
		frappe.throw(_("The payment date cannot be in the future."))
	mode = cstr(data.get("mode_of_payment")).strip()
	if mode and frappe.db.get_value("Mode of Payment", {"name": mode, "enabled": 1}, "type") != account.account_type:
		frappe.throw(_("Choose a payment mode that matches the account you are paying from."))

	entry = frappe.new_doc("Payment Entry")
	entry.update({
		"payment_type": "Pay", "company": COMPANY, "posting_date": posting_date, "mode_of_payment": mode or None,
		"party_type": "Employee", "party": salary.employee, "paid_from": account.name, "paid_to": salary.account,
		"paid_from_account_currency": "INR", "paid_to_account_currency": "INR",
		"paid_amount": amount, "received_amount": amount, "source_exchange_rate": 1, "target_exchange_rate": 1,
	})
	if account.account_type == "Bank":
		entry.reference_no = cstr(data.get("reference_no")).strip()
		entry.reference_date = getdate(data.get("reference_date") or posting_date)
		if not entry.reference_no:
			frappe.throw(_("Enter the bank's transaction reference number."))
		# The employee payment validator checks this exact destination under the employee lock.
		entry.party_bank_account = cstr(data.get("party_bank_account")).strip()
		if not entry.party_bank_account:
			frappe.throw(_("Refresh Salary payments and verify the employee's approved bank details before recording the payment."))
	entry.append("references", {
		"reference_doctype": "Journal Entry", "reference_name": salary.journal_entry, "allocated_amount": amount,
	})
	entry.setup_party_account_field()
	entry.set_missing_values()
	entry.set_missing_ref_details()
	entry.insert()
	entry.submit()
	return {"payment_entry": entry.name, "amount": amount, "workspace": _workspace()}
