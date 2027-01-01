"""Record a salary slip submitted in Home in the accounts.

HRMS only posts slips that belong to a Payroll Entry. A slip submitted on its own gets one
Journal Entry here, with the same rows a Payroll Entry would post for that employee.
"""

import frappe
from frappe import _
from frappe.utils import cstr, flt, getdate, nowdate

from volunteering.volunteering.payroll_rows import COMPANY, HOME_BASIC

MARKER = "Salary slip submitted in Home:"
COMPONENT_LABELS = {HOME_BASIC: "Basic pay", "SF Employee PF": "Employee PF", "SF Professional Tax": "Professional Tax"}
# Marks the row holding what the employee is owed, which Accounts later pays.
NET_PAY = "Salary to pay"
LEDGER_TAB = {"SF Employee PF", "SF Professional Tax"}


def posting_date(slip):
	"""The last day of the salary period, so the cost falls in the month it was earned."""
	return min(getdate(slip.end_date), getdate(nowdate()))


def _ledger(name):
	account = frappe.db.get_value(
		"Account", name, ["name", "account_name", "company", "account_type", "is_group", "disabled"], as_dict=True,
	) if name else None
	return account if account and account.company == COMPANY and not account.is_group and not account.disabled else None


def payable_setup(for_update=False):
	"""The payroll payable ledger, and whether it can track what each employee is owed."""
	from volunteering.volunteering.salary_slips_portal import _configured_ledgers

	account = _ledger(_configured_ledgers()["payable"])
	if account and for_update:
		account.account_type = frappe.db.get_value("Account", account.name, "account_type", for_update=True)
	return {
		"ledger": account.name if account else "", "label": account.account_name if account else "",
		"ready": bool(account and account.account_type == "Payable"),
	}


def _missing_ledger(component):
	label = COMPONENT_LABELS.get(component, component)
	if component == HOME_BASIC:
		return _("Choose the salary expense ledger under Home payroll ledgers.")
	if component in LEDGER_TAB:
		return _("Choose the ledger for {0} in Ledger mappings.").format(label)
	return _("The salary component {0} has no active ledger. Accounts can set it on the component in Desk.").format(label)


def _advance(row):
	"""The employee advance a deduction recovers, if it does."""
	source = frappe.db.get_value(
		"Additional Salary", row.additional_salary, ["ref_doctype", "ref_docname"], as_dict=True,
	) if row.get("additional_salary") else None
	return source.ref_docname if source and source.ref_doctype == "Employee Advance" else None


def _cost_centers(slip, default):
	run = frappe.new_doc("Payroll Entry")
	run.update({"company": slip.company, "cost_center": default, "end_date": slip.end_date})
	return run.get_payroll_cost_centers_for_employee(slip.employee, slip.salary_structure)


def posting_rows(slip):
	"""Journal rows for a slip, and what must be set up before it can be posted."""
	default_cost_center, currency = frappe.db.get_value("Company", COMPANY, ["cost_center", "default_currency"])
	problems = []
	if slip.currency != currency:
		problems.append(_("Only salaries in {0} can be posted from Home. Use a Payroll Entry in Desk.").format(currency))
	payable = payable_setup()
	if not payable["ledger"]:
		problems.append(_("Choose the payroll payable ledger under Home payroll ledgers."))
	elif not payable["ready"]:
		problems.append(_("{0} cannot track what each employee is owed yet. An Accounts Manager can set this up in Accounts → Salary payments.").format(payable["label"]))
	centers = _cost_centers(slip, default_cost_center)
	precision = frappe.get_precision("Journal Entry Account", "debit_in_account_currency")

	totals, ledgers = {}, {}
	for side, table in (("debit", "earnings"), ("credit", "deductions")):
		for row in slip.get(table) or []:
			if not flt(row.amount) or (row.do_not_include_in_total and row.do_not_include_in_accounts):
				continue
			account = _ledger(frappe.db.get_value(
				"Salary Component Account", {"parent": row.salary_component, "company": COMPANY}, "account",
			))
			if not account:
				problem = _missing_ledger(row.salary_component)
				if problem not in problems:
					problems.append(problem)
				continue
			ledgers[account.name] = account
			advance = _advance(row) if side == "credit" else None
			for center, percentage in centers.items():
				key = (side, account.name, center or default_cost_center, advance)
				totals[key] = totals.get(key, 0) + flt(row.amount) * flt(percentage) / 100
	if problems:
		return [], problems

	rows, owed = [], 0
	for (side, account, center, advance), amount in totals.items():
		amount = flt(amount, precision)
		if not amount:
			continue
		owed += amount if side == "debit" else -amount
		row = {"account": account, "cost_center": center, f"{side}_in_account_currency": amount}
		if advance:
			row.update(reference_type="Employee Advance", reference_name=advance, is_advance="Yes")
		rows.append(row)
	owed = flt(owed, precision)
	if owed:
		side = "credit" if owed > 0 else "debit"
		rows.append({
			"account": payable["ledger"], "cost_center": default_cost_center, "user_remark": NET_PAY,
			f"{side}_in_account_currency": abs(owed),
		})
	for row in rows:
		if row.get("user_remark") == NET_PAY or ledgers[row["account"]].account_type in ("Receivable", "Payable"):
			row.update(party_type="Employee", party=slip.employee)
	return rows, []


def _posted_entry(slip):
	name = slip.get("journal_entry")
	entry = frappe.db.get_value("Journal Entry", name, ["name", "posting_date", "docstatus"], as_dict=True) if name else None
	return entry if entry and entry.docstatus == 1 else None


def owed_by_entry(entries, for_update=False):
	"""What is still unpaid on each salary entry, from the ledger."""
	if not entries:
		return {}
	ledger, row = frappe.qb.DocType("Payment Ledger Entry"), frappe.qb.DocType("Journal Entry Account")
	query = (
		frappe.qb.from_(row)
		.join(ledger).on(
			(ledger.against_voucher_no == row.parent) & (ledger.account == row.account) & (ledger.party == row.party)
		)
		.select(row.parent, ledger.amount)
		.where(
			(row.user_remark == NET_PAY) & row.parent.isin(entries) & (ledger.party_type == "Employee")
			& (ledger.against_voucher_type == "Journal Entry") & (ledger.delinked == 0)
		)
	)
	if for_update:
		query = query.for_update()
	owed = {}
	for entry, amount in query.run():
		owed[entry] = owed.get(entry, 0) + flt(amount)
	return {entry: flt(amount, 2) for entry, amount in owed.items()}


def paid_in_full(slips):
	"""{slip: date} for the salaries Accounts has paid completely, with the day of the last payment."""
	if not slips:
		return {}
	entries = {row.journal_entry: row for row in frappe.get_all("Salary Slip", filters={"name": ["in", list(slips)], "docstatus": 1, "journal_entry": ["is", "set"]},
		fields=["name", "journal_entry", "net_pay", "posting_date"], limit_page_length=0)}
	# A Payroll Entry shares one entry between its slips, so nothing is known about each of them.
	owed = owed_by_entry(list(entries))
	cleared = [entry for entry, amount in owed.items() if amount <= 0]
	last = {row.entry: row.paid_on for row in frappe.db.sql(
		"""select against_voucher_no entry, max(posting_date) paid_on from `tabPayment Ledger Entry`
		where against_voucher_type='Journal Entry' and against_voucher_no in %s and voucher_no!=against_voucher_no
			and delinked=0 and party_type='Employee' group by against_voucher_no""", (cleared,), as_dict=True)} if cleared else {}
	result = {entries[entry].name: getdate(paid_on) for entry, paid_on in last.items()}
	# Deductions took the whole salary, so there was nothing to transfer.
	result.update({row.name: getdate(row.posting_date) for entry, row in entries.items() if entry not in owed and not flt(row.net_pay, 2)})
	return result


def is_salary_owed_to(entry, employee):
	"""Whether a journal entry records this employee's own submitted salary."""
	return bool(
		frappe.db.exists("Salary Slip", {"journal_entry": entry, "employee": employee, "docstatus": 1, "company": COMPANY})
		and frappe.db.exists("Journal Entry Account", {"parent": entry, "party": employee, "user_remark": NET_PAY, "docstatus": 1})
	)


def accounting_details(slip, can_submit):
	"""What the slip screen shows: the entry to be posted, or the one that was."""
	if slip.docstatus.is_draft():
		if not can_submit:
			return None
		rows, problems = posting_rows(slip)
		return {
			"status": "planned", "posting_date": str(posting_date(slip)), "problems": problems,
			"rows": [{
				"ledger": frappe.get_cached_value("Account", row["account"], "account_name"),
				"debit": row.get("debit_in_account_currency", 0), "credit": row.get("credit_in_account_currency", 0),
			} for row in rows],
		}
	if not slip.docstatus.is_submitted():
		return None
	entry = _posted_entry(slip)
	if entry:
		return {
			"status": "posted", "journal_entry": entry.name, "posting_date": str(entry.posting_date),
			# A Payroll Entry's slips share an entry and are paid in Desk, so their payment is not known here.
			"owed": owed_by_entry([entry.name]).get(entry.name),
		}
	return {"status": "nothing" if not flt(slip.gross_pay) else "missing"}


def post_salary(slip):
	"""Post a slip in the caller's transaction, so a slip is never submitted without its entry."""
	if _posted_entry(slip):
		return
	rows, problems = posting_rows(slip)
	if problems:
		frappe.throw("<br>".join(frappe.utils.escape_html(problem) for problem in problems), title=_("Salary not submitted"))
	if not rows:
		return
	entry = frappe.new_doc("Journal Entry")
	entry.update({
		"voucher_type": "Journal Entry", "company": COMPANY, "posting_date": posting_date(slip),
		"user_remark": _("{0} {1}. {2}, {3} to {4}.").format(
			MARKER, slip.name, slip.employee_name, slip.start_date, slip.end_date,
		),
	})
	for row in rows:
		entry.append("accounts", row)
	# HR may submit salaries without access to journals; the slip's own checks decide who can.
	entry.flags.ignore_permissions = True
	entry.insert()
	entry.submit()
	slip.db_set("journal_entry", entry.name)


def cancel_posting(slip):
	"""Undo only an entry made here. A Payroll Entry cancels its own."""
	if slip.get("payroll_entry") or not _posted_entry(slip):
		return
	entry = frappe.get_doc("Journal Entry", slip.journal_entry)
	if cstr(entry.user_remark).startswith(f"{MARKER} {slip.name}."):
		if frappe.db.exists("Payment Entry Reference", {"reference_doctype": "Journal Entry", "reference_name": entry.name, "docstatus": 1}):
			frappe.throw(_("This salary has been paid. Cancel its Payment Entry before cancelling the slip."))
		entry.flags.ignore_permissions = True
		entry.cancel()
		# Frappe refuses to save a corrected copy that still links to a cancelled entry.
		slip.db_set("journal_entry", None)
		slip.add_comment("Info", _("Cancelled its accounts entry {0}").format(entry.name))
