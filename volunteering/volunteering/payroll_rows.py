"""Employee-specific amounts for existing payroll components."""

import calendar
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

import frappe
from frappe import _
from frappe.utils import cstr, getdate

COMPANY = "Sevamrita Foundation"
HOME_BASIC = "SF Home Basic"
KINDS = {"Earning": ("Expense",), "Deduction": ("Asset", "Liability")}
RESERVED = {"SF Employee PF", "SF Employer PF", "SF Professional Tax", HOME_BASIC, "Double pay for days off", "Leave payout"}
CENT = Decimal("0.01")
MAX_AMOUNT = Decimal("10000000")


def valid_ledger(account, kind):
	allowed = KINDS.get(kind, ())
	return bool(
		account and account.company == COMPANY and account.root_type in allowed
		and not account.is_group and not account.disabled
		and account.account_type not in {"Payable", "Receivable", "Bank", "Cash"}
	)


def options():
	accounts = frappe.get_all(
		"Account", filters={"company": COMPANY, "root_type": ["in", ["Expense", "Asset", "Liability"]]},
		fields=["name", "account_name", "account_type", "company", "root_type", "is_group", "disabled"],
		order_by="account_name",
	)
	ledgers = {kind: {row.name: row.account_name for row in accounts if valid_ledger(row, kind)} for kind in KINDS}
	mappings = {
		row.parent: row.account for row in frappe.get_all(
			"Salary Component Account", filters={"company": COMPANY, "parenttype": "Salary Component"},
			fields=["parent", "account"],
		)
	}
	components = frappe.get_all(
		"Salary Component",
		filters={"disabled": 0, "type": ["in", list(KINDS)], "statistical_component": 0,
			"do_not_include_in_total": 0, "do_not_include_in_accounts": 0, "is_flexible_benefit": 0,
			"variable_based_on_taxable_salary": 0},
		fields=["name", "type"], order_by="name",
	)
	return {
		"components": [
			row for row in components if row.name not in RESERVED and mappings.get(row.name) in ledgers[row.type]
		],
		"ledgers": {
			kind: [{"name": name, "label": label} for name, label in values.items()]
			for kind, values in ledgers.items()
		},
	}


def create_component(name, kind, ledger, taxable):
	name = cstr(name).strip()
	if kind not in KINDS or not name or len(name) > 100:
		frappe.throw(_("Enter a salary component name and choose Earning or Deduction."))
	if name.casefold() in {component.casefold() for component in RESERVED | {"Basic"}}:
		frappe.throw(_("Choose a different name for this salary component."))
	if frappe.db.exists("Salary Component", name):
		frappe.throw(_("A salary component with that name already exists. Choose it from the list."))
	account = frappe.db.get_value(
		"Account", ledger, ["company", "root_type", "is_group", "disabled", "account_type"], as_dict=True,
	) if ledger else None
	if not valid_ledger(account, kind):
		frappe.throw(_("Choose an active ledger for this salary component."))
	return frappe.get_doc({
		"doctype": "Salary Component",
		"salary_component": name,
		"type": kind,
		"is_tax_applicable": int(kind == "Earning" and taxable),
		"accounts": [{"company": COMPANY, "account": ledger}],
	}).insert(ignore_permissions=True)


def positive_decimal(value, maximum, label):
	try:
		amount = Decimal(str(value))
	except InvalidOperation:
		amount = Decimal("0")
	if not amount.is_finite() or not 0 < amount <= maximum or amount != amount.quantize(CENT):
		frappe.throw(_("Enter a positive {0} with up to two decimal places.").format(label))
	return amount


def clean_rows(raw, basic_component, effective_from):
	if not isinstance(raw, list) or len(raw) > 50:
		frappe.throw(_("Enter up to 50 salary rows."))
	if not raw:
		return []
	components = {row.name: row.type for row in options()["components"]}
	result = []
	for row in raw:
		if not isinstance(row, dict):
			frappe.throw(_("Enter a valid salary row."))
		component = cstr(row.get("component"))
		kind = components.get(component)
		if not kind or component == (basic_component or "Basic"):
			frappe.throw(_("Choose an eligible salary component with a ledger mapping. Enter Basic pay in its own field."))
		schedule = row.get("schedule")
		if schedule not in ("Monthly", "One-time", "Hourly") or (schedule == "Hourly" and kind != "Earning"):
			frappe.throw(_("Choose a valid schedule for this salary row."))
		amount = positive_decimal(row.get("amount"), MAX_AMOUNT, _("amount"))
		clean = {"component": component, "kind": kind, "schedule": schedule, "amount": float(amount)}
		if schedule != "Monthly":
			month = cstr(row.get("month"))
			if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", month):
				frappe.throw(_("Choose a payroll month for this salary row."))
			if month < effective_from.strftime("%Y-%m"):
				frappe.throw(_("Choose a payroll month on or after this profile's effective month."))
			clean["month"] = month
		if schedule == "Hourly":
			year, month_number = map(int, month.split("-"))
			hours = positive_decimal(row.get("hours"), Decimal(calendar.monthrange(year, month_number)[1] * 24), _("hour total"))
			clean["hours"] = float(hours)
			if amount * hours > MAX_AMOUNT:
				frappe.throw(_("The calculated hourly pay must be at most 1 crore."))
		result.append(clean)
	return result


def rows_for_month(profile, month):
	rows = []
	for row in profile.get("payroll_rows", []):
		if row["schedule"] != "Monthly" and row["month"] != month:
			continue
		total = Decimal(str(row["amount"]))
		if row["schedule"] == "Hourly":
			total *= Decimal(str(row["hours"]))
		rows.append({**row, "total": float(total.quantize(CENT, rounding=ROUND_HALF_UP))})
	return rows


def rows_for_slip(profile, start, end, relieving_date=None):
	"""Apply profile rows on monthly close, or the final payroll when an employee leaves."""
	start, end = getdate(start), getdate(end)
	closing_day = end.replace(day=calendar.monthrange(end.year, end.month)[1])
	if relieving_date:
		closing_day = min(closing_day, getdate(relieving_date))
	return rows_for_month(profile, end.strftime("%Y-%m")) if start <= closing_day <= end else []
