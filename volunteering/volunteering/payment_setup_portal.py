"""Payment modes, cash limit, donation payment mode and organisation bank accounts in Home.

Accounts Users can view this setup. Accounts Managers can change it. It edits the same
ERPNext records Desk uses: Mode of Payment, Bank Account (company accounts), Cashfree
Settings and Volunteering Accounting Settings.
"""

from __future__ import annotations

import re

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt

from volunteering.volunteering.chart_of_accounts_portal import (
	SEVAMRITA_COMPANY,
	can_manage,
	can_view_ledgers,
)
from volunteering.volunteering.donation_accounting_setup import CASHFREE_MODE_OF_PAYMENT

MODE_TYPES = ("Cash", "Bank", "General", "Phone")
LEDGER_TYPES = ("Bank", "Cash")
CASH_MODE = "Cash"
SETTINGS = "Volunteering Accounting Settings"
DONATION_SETTINGS = "Cashfree Settings"
ACCOUNT_NUMBER = re.compile(r"^[A-Z0-9]{6,30}$")
IFSC = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
MAX_CASH_LIMIT = 10_000_000


def _require_viewer():
	if not can_view_ledgers():
		frappe.throw(
			_("Only Accounts Users, Accounts Managers and Administrator may view payment setup."),
			frappe.PermissionError,
		)
	return _company()


def _require_manager():
	if not can_manage():
		frappe.throw(
			_("Only Accounts Managers and Administrator may change payment setup."), frappe.PermissionError
		)
	return _company()


def _company():
	if not frappe.db.exists("Company", SEVAMRITA_COMPANY):
		frappe.throw(_("Set up Sevamrita Foundation before managing payment setup."))
	return SEVAMRITA_COMPANY


def _clean(value, label, length, required=False):
	value = " ".join(cstr(value).strip().split())
	if required and not value:
		frappe.throw(_("{0} is required.").format(label))
	if len(value) > length:
		frappe.throw(_("{0} cannot exceed {1} characters.").format(label, length))
	return value


def _check_modified(doc, modified):
	if modified and cstr(doc.modified) != cstr(modified):
		frappe.throw(
			_("{0} changed since you opened it. Reload and try again.").format(doc.name),
			frappe.TimestampMismatchError,
		)


def _donation_mode():
	if not frappe.db.exists("DocType", DONATION_SETTINGS):
		return None
	return frappe.db.get_single_value(DONATION_SETTINGS, "mode_of_payment") or None


def _protected_reasons():
	reasons = {
		CASH_MODE: _("Cash reimbursements, supplier payments and the cash limit rely on this mode."),
		CASHFREE_MODE_OF_PAYMENT: _("Online donations through Cashfree are recorded with this mode."),
	}
	donation_mode = _donation_mode()
	if donation_mode and donation_mode not in reasons:
		reasons[donation_mode] = _("Online donations are recorded with this mode.")
	return reasons


def _ledgers(company):
	return {
		row.name: row
		for row in frappe.get_all(
			"Account",
			filters={"company": company, "is_group": 0, "account_type": ["in", LEDGER_TYPES]},
			fields=["name", "account_name", "account_type", "disabled"],
			order_by="account_name asc",
			limit_page_length=0,
		)
	}


def _mode_warnings(mode_type, account, ledgers):
	warnings = []
	if mode_type not in LEDGER_TYPES:
		warnings.append(
			_("{0} modes are not offered when disbursing advances or paying suppliers in Home.").format(mode_type)
		)
	if account:
		ledger = ledgers.get(account)
		if not ledger:
			warnings.append(_("Its default account is not a Bank or Cash account of this company."))
		elif ledger.disabled:
			warnings.append(_("Its default account is disabled."))
		elif mode_type in LEDGER_TYPES and ledger.account_type != mode_type:
			warnings.append(
				_("A {0} mode defaults to a {1} account.").format(mode_type, ledger.account_type)
			)
	return warnings


def _validate_ledger(account, company, mode_type=None):
	ledger = frappe.db.get_value(
		"Account", account, ["company", "is_group", "account_type", "disabled"], as_dict=True
	)
	if not ledger or ledger.company != company or ledger.is_group or ledger.account_type not in LEDGER_TYPES:
		frappe.throw(_("Choose a Bank or Cash account of {0}.").format(company))
	if ledger.disabled:
		frappe.throw(_("{0} is disabled. Choose an enabled account.").format(account))
	if mode_type in LEDGER_TYPES and ledger.account_type != mode_type:
		frappe.throw(
			_("A {0} payment mode needs a {0} account as its default, not a {1} account.").format(
				mode_type, ledger.account_type
			)
		)
	return ledger


def _modes(company, ledgers):
	modes = frappe.get_all(
		"Mode of Payment",
		fields=["name", "type", "enabled", "modified"],
		order_by="name asc",
		limit_page_length=0,
	)
	names = [mode.name for mode in modes]
	defaults, other_companies = {}, {}
	for row in frappe.get_all(
		"Mode of Payment Account",
		filters={"parent": ["in", names or [""]], "parenttype": "Mode of Payment"},
		fields=["parent", "company", "default_account"],
		limit_page_length=0,
	):
		if row.company == company:
			defaults[row.parent] = row.default_account
		else:
			other_companies[row.parent] = other_companies.get(row.parent, 0) + 1
	usage = dict(
		frappe.db.sql(
			"""SELECT mode_of_payment, COUNT(*) FROM `tabPayment Entry`
			WHERE docstatus = 1 AND IFNULL(mode_of_payment, '') != '' GROUP BY mode_of_payment"""
		)
	)
	protected = _protected_reasons()
	return [
		{
			"name": mode.name,
			"type": mode.type or "",
			"enabled": bool(cint(mode.enabled)),
			"modified": cstr(mode.modified),
			"default_account": defaults.get(mode.name) or "",
			"other_company_defaults": other_companies.get(mode.name, 0),
			"payments": cint(usage.get(mode.name)),
			"protected_reason": protected.get(mode.name) or "",
			"warnings": _mode_warnings(mode.type or "", defaults.get(mode.name), ledgers),
		}
		for mode in modes
	]


def _mask(number):
	number = cstr(number)
	return f"••••••{number[-4:]}" if number else ""


def _company_bank_accounts(company, reveal):
	rows = frappe.get_all(
		"Bank Account",
		filters={"is_company_account": 1, "company": company},
		fields=[
			"name", "account_name", "bank", "bank_account_no", "branch_code", "account",
			"is_default", "disabled", "modified",
		],
		order_by="disabled asc, is_default desc, account_name asc",
		limit_page_length=0,
	)
	return [
		{
			"name": row.name,
			"account_name": row.account_name,
			"bank": row.bank,
			"account_number": cstr(row.bank_account_no) if reveal else _mask(row.bank_account_no),
			"ifsc": row.branch_code or "",
			"account": row.account or "",
			"is_default": bool(cint(row.is_default)),
			"disabled": bool(cint(row.disabled)),
			"modified": cstr(row.modified),
		}
		for row in rows
	]


def _workspace(company):
	manage = can_manage()
	ledgers = _ledgers(company)
	limit = frappe.db.get_single_value(SETTINGS, "cash_payment_limit")
	return {
		"company": company,
		"can_manage": manage,
		"mode_types": list(MODE_TYPES),
		"modes": _modes(company, ledgers),
		"ledgers": [
			{"name": row.name, "label": row.account_name or row.name, "type": row.account_type}
			for row in ledgers.values()
			if not row.disabled
		],
		"cash_payment_limit": flt(limit) or 2000,
		"cash_limit_is_default": not flt(limit),
		"donation_mode": _donation_mode() or "",
		"donation_settings_available": bool(frappe.db.exists("DocType", DONATION_SETTINGS)),
		"bank_accounts": _company_bank_accounts(company, reveal=manage),
		"banks": frappe.get_all("Bank", pluck="name", order_by="name asc", limit_page_length=0),
	}


@frappe.whitelist(methods=["POST"])
def get_payment_setup():
	return _workspace(_require_viewer())


@frappe.whitelist(methods=["POST"])
def save_payment_mode(values):
	"""Create a mode, or change an existing mode's type, status and default account."""
	company = _require_manager()
	values = frappe.parse_json(values) or {}
	existing = cstr(values.get("name")).strip()
	mode_type = cstr(values.get("type")).strip()
	if mode_type not in MODE_TYPES:
		frappe.throw(_("Choose a payment mode type: {0}.").format(", ".join(MODE_TYPES)))
	enabled = 1 if values.get("enabled") in (True, 1, "1") else 0
	account = cstr(values.get("default_account")).strip()

	if existing:
		if not frappe.db.exists("Mode of Payment", existing):
			frappe.throw(_("Payment mode {0} no longer exists. Reload the page.").format(existing))
		doc = frappe.get_doc("Mode of Payment", existing)
		_check_modified(doc, values.get("modified"))
		reason = _protected_reasons().get(doc.name)
		if reason and not enabled:
			frappe.throw(_("{0} cannot be disabled. {1}").format(doc.name, reason))
		if reason and doc.type and mode_type != doc.type:
			frappe.throw(_("The type of {0} cannot be changed. {1}").format(doc.name, reason))
	else:
		name = _clean(values.get("mode_of_payment"), _("Payment mode name"), 140, required=True)
		if frappe.db.exists("Mode of Payment", name) or frappe.db.sql(
			"SELECT name FROM `tabMode of Payment` WHERE LOWER(name) = LOWER(%s)", name
		):
			frappe.throw(_("A payment mode named {0} already exists.").format(name))
		doc = frappe.new_doc("Mode of Payment")
		doc.mode_of_payment = name
	if account:
		_validate_ledger(account, company, mode_type)

	doc.type = mode_type
	doc.enabled = enabled
	rows = [row for row in doc.get("accounts") or [] if row.company != company]
	doc.set("accounts", [])
	for row in rows:
		doc.append("accounts", {"company": row.company, "default_account": row.default_account})
	if account:
		doc.append("accounts", {"company": company, "default_account": account})
	if doc.is_new():
		doc.insert(ignore_permissions=True)
	else:
		doc.save(ignore_permissions=True)
	return _workspace(company)


@frappe.whitelist(methods=["POST"])
def save_cash_payment_limit(limit):
	company = _require_manager()
	try:
		amount = float(cstr(limit).strip())
	except ValueError:
		amount = 0
	if amount <= 0 or amount > MAX_CASH_LIMIT:
		frappe.throw(_("Enter a cash payment limit above zero and up to {0}.").format(MAX_CASH_LIMIT))
	settings = frappe.get_single(SETTINGS)
	settings.cash_payment_limit = round(amount, 2)
	settings.save(ignore_permissions=True)
	return _workspace(company)


@frappe.whitelist(methods=["POST"])
def save_donation_mode(mode):
	company = _require_manager()
	if not frappe.db.exists("DocType", DONATION_SETTINGS):
		frappe.throw(_("Online donation settings are not installed."))
	mode = cstr(mode).strip()
	if not mode or not frappe.db.exists("Mode of Payment", {"name": mode, "enabled": 1}):
		frappe.throw(_("Choose an enabled payment mode for online donations."))
	settings = frappe.get_single(DONATION_SETTINGS)
	settings.mode_of_payment = mode
	settings.save(ignore_permissions=True)
	return _workspace(company)


@frappe.whitelist(methods=["POST"])
def save_company_bank_account(values):
	"""Add or update one of the organisation's own bank accounts."""
	company = _require_manager()
	values = frappe.parse_json(values) or {}
	existing = cstr(values.get("name")).strip()
	number = re.sub(r"[\s-]+", "", cstr(values.get("account_number"))).upper()
	if not ACCOUNT_NUMBER.fullmatch(number):
		frappe.throw(_("Enter a valid bank account number containing 6 to 30 letters or digits."))
	ifsc = cstr(values.get("ifsc")).strip().upper()
	if ifsc and not IFSC.fullmatch(ifsc):
		frappe.throw(_("IFSC must contain four letters, zero, and six letters or digits."))
	ledger = cstr(values.get("account")).strip()
	if not ledger:
		frappe.throw(_("Choose the Bank account in the Chart of Accounts that this bank account posts to."))
	if _validate_ledger(ledger, company).account_type != "Bank":
		frappe.throw(_("Choose a Bank account, not a Cash account."))

	if existing:
		doc = frappe.get_doc("Bank Account", existing) if frappe.db.exists("Bank Account", existing) else None
		if not doc or not doc.is_company_account or doc.company != company:
			frappe.throw(_("Choose one of {0}'s own bank accounts.").format(company))
		_check_modified(doc, values.get("modified"))
	else:
		from volunteering.volunteering.employee_bank_accounts import _ensure_bank

		doc = frappe.new_doc("Bank Account")
		doc.account_name = _clean(values.get("account_name"), _("Account name"), 140, required=True)
		doc.bank = _ensure_bank(_clean(values.get("bank"), _("Bank name"), 100, required=True))
		doc.is_company_account = 1
		doc.company = company

	doc.bank_account_no = number
	doc.branch_code = ifsc
	doc.account = ledger
	doc.disabled = 1 if values.get("disabled") in (True, 1, "1") else 0
	doc.is_default = 0 if doc.disabled else (1 if values.get("is_default") in (True, 1, "1") else 0)
	if doc.is_new():
		doc.insert(ignore_permissions=True)
	else:
		doc.save(ignore_permissions=True)
	return _workspace(company)
