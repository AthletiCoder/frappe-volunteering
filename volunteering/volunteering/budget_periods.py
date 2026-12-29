"""Monthly, quarterly and yearly budgets for a project, within April–March years.

Unspent money rolls forward inside a financial year. It crosses 31 March only
when a Projects Manager carries it over and says why. "Whole project" budgets
never reach this module's checks.
"""

import json
import math
from collections import defaultdict
from datetime import date

import frappe
from frappe import _
from frappe.utils import add_months, cstr, flt, getdate, nowdate

WHOLE_PROJECT = "Whole project"
MONTHS = {"Monthly": 1, "Quarterly": 3, "Yearly": 12}
BUDGET_PERIODS = (WHOLE_PROJECT, *MONTHS)
YEAR_START_MONTH = 4
OTHERS_LABEL = "Others"
TOTAL = ""  # The whole project's own series, next to one series for each label.


def period_of(values):
	return (values or {}).get("budget_period") or WHOLE_PROJECT


def is_periodic(values):
	return period_of(values) in MONTHS


# --- Dates ---------------------------------------------------------------


def year_start(day):
	day = getdate(day)
	return date(day.year - (day.month < YEAR_START_MONTH), YEAR_START_MONTH, 1)


def period_start(day, period):
	day, first = getdate(day), year_start(day)
	months = (day.year - first.year) * 12 + day.month - first.month
	return add_months(first, months - months % MONTHS[period])


def year_periods(first, period):
	return [add_months(first, offset) for offset in range(0, 12, MONTHS[period])]


def year_label(first):
	return f"{first.year}–{str(first.year + 1)[-2:]}"


def period_label(start, period):
	if period == "Yearly":
		return year_label(start)
	if period == "Quarterly":
		return f"{start:%b}–{add_months(start, 2):%b %Y}"
	return f"{start:%B %Y}"


# --- Proposal and project rows -------------------------------------------


def clean_periods(value):
	"""Accept {"2027-04-01": 5000} from a client; empty amounts are left out."""
	if value in (None, ""):
		return {}
	if not isinstance(value, dict) or len(value) > 600:
		frappe.throw(_("Enter the budget amounts by period."))
	cleaned = {}
	for start, amount in value.items():
		try:
			day = date.fromisoformat(cstr(start))
			amount = float(amount or 0)
		except (TypeError, ValueError):
			frappe.throw(_("Enter a valid amount for each budget period."))
		if not math.isfinite(amount) or amount < 0:
			frappe.throw(_("Budget amounts must be finite and non-negative."))
		if flt(amount, 2):
			cleaned[day.isoformat()] = flt(amount, 2)
	return dict(sorted(cleaned.items()))


def row_periods(doc, budget_key):
	"""Extra keys for one label. Whole-project budgets add nothing."""
	extra = {}
	if not is_periodic(doc):
		return extra
	for field, name in (("amount", "periods"), ("carried_in", "carried")):
		values = {
			getdate(row.period_start).isoformat(): flt(row.get(field), 2)
			for row in doc.get("period_budgets") or []
			if row.budget_key == budget_key and flt(row.get(field), 2)
		}
		if values:
			extra[name] = dict(sorted(values.items()))
	return extra


def keep_unseen_periods(patch, before, project=None):
	"""An app that does not know about periods must not wipe them."""
	if "account_budgets" not in patch or "budget_period" in patch:
		return patch
	if "budget_period" in before:
		source, rows = before, before.get("account_budgets")
	elif project:
		source, rows = project, None
	else:
		return patch
	if not is_periodic(source):
		return patch
	if source is before:
		patch["budget_period"] = before["budget_period"]
	if rows is None:
		rows = [
			{"budget_key": row.budget_key, **row_periods(project, row.budget_key)}
			for row in (project.get("account_budgets") or [] if project else [])
		]
	known = {row.get("budget_key"): row.get("periods") for row in rows}
	for row in patch["account_budgets"]:
		if "periods" not in row and known.get(row.get("budget_key")):
			row["periods"] = known[row["budget_key"]]
	return patch


def apply_budget_rows(doc, rows):
	"""Set approved labels and their period amounts, keeping carried-over money."""
	from volunteering.volunteering.project_account_mapping import resolve_budget_rows

	carried = {
		(row.budget_key, getdate(row.period_start)): flt(row.carried_in)
		for row in doc.get("period_budgets") or []
		if flt(row.carried_in)
	}
	amounts = {}
	labels = []
	for row in rows:
		row = dict(row)
		for start, amount in clean_periods(row.pop("periods", None)).items():
			amounts[(row.get("budget_key"), getdate(start))] = amount
		labels.append(row)
	doc.set("account_budgets", resolve_budget_rows(doc, labels))
	keys = {row.get("budget_key") for row in labels}
	_set_rows(doc, amounts, {at: value for at, value in carried.items() if at[0] in keys})


def _set_rows(doc, amounts, carried):
	doc.set(
		"period_budgets",
		[
			{
				"budget_key": key,
				"period_start": start,
				"amount": amounts.get((key, start), 0),
				"carried_in": carried.get((key, start), 0),
			}
			for key, start in sorted(set(amounts) | set(carried))
		]
		if is_periodic(doc)
		else [],
	)


def validate_periods(doc):
	period = period_of(doc)
	if period not in BUDGET_PERIODS:
		frappe.throw(_("Choose a whole-project, monthly, quarterly or yearly budget."))
	doc.budget_period = period
	if not is_periodic(doc):
		doc.set("period_budgets", [])
		return
	labels = {row.budget_key: row for row in doc.get("account_budgets") or []}
	seen, totals = set(), defaultdict(float)
	for row in doc.get("period_budgets") or []:
		start, at = getdate(row.period_start), (row.budget_key, getdate(row.period_start))
		if row.budget_key not in labels:
			frappe.throw(_("A period budget belongs to a label that is not in the expense break up."))
		if at in seen or start != period_start(start, period):
			frappe.throw(_("The budget amounts do not match the chosen budget period. Enter them again."))
		seen.add(at)
		for amount in (flt(row.amount), flt(row.carried_in)):
			if not math.isfinite(amount) or amount < 0:
				frappe.throw(_("Budget amounts must be finite and non-negative."))
		if flt(row.carried_in) and start != year_start(start):
			frappe.throw(_("Money can only be carried over into the first period of a financial year."))
		totals[row.budget_key] += flt(row.amount)
	if not any(totals.values()):
		frappe.throw(_("Allot at least one {0} amount to an expense label.").format(_(period).lower()))
	for key, label in labels.items():
		if cstr(label.employee_label).strip().casefold() == OTHERS_LABEL.casefold():
			if totals.get(key):
				frappe.throw(
					_(
						"Others is the money not yet allotted to a period. Use another label, such as Miscellaneous."
					)
				)
		elif abs(flt(label.approved_amount) - totals.get(key, 0)) > 0.005:
			frappe.throw(
				_(
					"{0} has {1} budgets. Change its amounts by period in Home → Projects on the website."
				).format(label.employee_label, _(period).lower())
			)


# --- Spending by date ----------------------------------------------------


def _entries(doc):
	"""Split one claim or order into (series, key, date, amount, spent) entries."""
	from volunteering.volunteering import budget_service as service

	entries = []
	if doc.doctype == "Expense Claim":
		approved = doc.get("workflow_state") in ("Pending Accounts Classification", "Approved")
		spent = doc.get("workflow_state") == "Approved"
		for row in doc.get("expenses") or []:
			day = getdate(row.get("expense_date") or doc.get("posting_date") or nowdate())
			amount = service._expense_claim_row_amount(row, approved)
			entries.append(("total", TOTAL, day, amount, spent))
			entries.append(
				("label", row.get("project_expense_account") or service.UNASSIGNED_ACCOUNT, day, amount, spent)
			)
		return entries
	if doc.doctype == "Purchase Order":
		day = getdate(doc.get("transaction_date") or nowdate())
		committed = service._get_budget_document_amount(doc)
		home = bool(doc.get("home_purchase_request_key"))
		billed = 0
		for account, amount in service.get_document_account_amounts(doc).items():
			posted = home and account != service.UNASSIGNED_ACCOUNT
			billed += amount if posted else 0
			entries.append(("account", account, day, amount, posted))
		billed = max(0, min(committed, billed))
		entries.append(("total", TOTAL, day, billed, True))
		entries.append(("total", TOTAL, day, committed - billed, False))
	return entries


class Spending:
	"""Committed money by series, key and period; approved money kept alongside."""

	def __init__(self, project, period, exclude=None):
		from volunteering.volunteering import budget_service as service

		self.period = period
		self.committed = defaultdict(lambda: defaultdict(float))
		self.spent = defaultdict(lambda: defaultdict(float))
		by_account = defaultdict(list)
		for row in service._get_account_budget_rows(project):
			if row.expense_account:
				by_account[row.expense_account].append(row.budget_key)
		for doctype in service.BUDGET_TRACKED_DOCTYPES:
			for found in service._active_budget_documents(doctype, project):
				if exclude == (doctype, found.name):
					continue
				doc = frappe.get_doc(doctype, found.name)
				entries = _entries(doc)
				self.add(entries)
				# Orders carry ledger accounts, not labels. Count them under a
				# label only when exactly one label uses that account.
				self.add(
					("label", by_account[key][0], day, amount, spent)
					for series, key, day, amount, spent in entries
					if series == "account" and len(by_account[key]) == 1
				)
				if doctype == "Expense Claim":
					self.add(_claim_account_entries(doc))

	def add(self, entries):
		for series, key, day, amount, spent in entries:
			start = period_start(day, self.period)
			self.committed[(series, key)][start] += flt(amount)
			if spent:
				self.spent[(series, key)][start] += flt(amount)


def _claim_account_entries(doc):
	"""Claims by ledger account, for the few projects with account budgets."""
	from volunteering.volunteering import budget_service as service

	dates = {row.get("name"): row.get("expense_date") for row in doc.get("expenses") or []}
	fallback = doc.get("posting_date") or nowdate()
	spent = doc.get("workflow_state") == "Approved"
	if doc.get("account_allocations"):
		return [
			(
				"account",
				row.expense_account or service.UNASSIGNED_ACCOUNT,
				getdate(dates.get(row.get("expense_detail")) or fallback),
				flt(row.allocated_amount) * flt(doc.get("exchange_rate") or 1),
				spent,
			)
			for row in doc.get("account_allocations")
		]
	approved = doc.get("workflow_state") in ("Pending Accounts Classification", "Approved")
	return [
		(
			"account",
			row.get("default_account") or service.UNASSIGNED_ACCOUNT,
			getdate(row.get("expense_date") or fallback),
			service._expense_claim_row_amount(row, approved),
			spent,
		)
		for row in doc.get("expenses") or []
	]


# --- What is available ---------------------------------------------------


class Plan:
	"""One project's allotments, for the total, each label and each ledger account."""

	def __init__(self, project, period):
		from volunteering.volunteering import budget_service as service

		self.period = period
		self.allotted = defaultdict(lambda: defaultdict(float))
		self.carried = defaultdict(lambda: defaultdict(float))
		self.labels = {row.budget_key: row for row in service._get_account_budget_rows(project)}
		starts = []
		for row in frappe.get_all(
			"Project Period Budget",
			filters={"parent": project, "parenttype": "Project"},
			fields=["budget_key", "period_start", "amount", "carried_in"],
			limit_page_length=0,
		):
			start = getdate(row.period_start)
			if flt(row.amount) or flt(row.carried_in):
				starts.append(start)
			series = [("total", TOTAL), ("label", row.budget_key)]
			account = (self.labels.get(row.budget_key) or {}).get("expense_account")
			if account:
				series.append(("account", account))
			for at in series:
				self.allotted[at][start] += flt(row.amount)
				self.carried[at][start] += flt(row.carried_in)
		# Spending before the first budgeted period is not taken out of later ones.
		self.first = min(starts) if starts else None

	def year(self, at, first, committed):
		"""Month by month (or quarter, or year), with unspent money rolling forward."""
		allotted, carried = self.allotted.get(at, {}), self.carried.get(at, {})
		starts = year_periods(first, self.period)
		rolled = flt(carried.get(first))
		rows = []
		for start in starts:
			own, used = flt(allotted.get(start)), flt(committed.get(start))
			available = rolled + own
			if start == starts[-1]:
				available -= flt(carried.get(add_months(first, 12)))
			rows.append(
				frappe._dict(
					start=start,
					allotted=own,
					available=flt(available, 2),
					committed=flt(used, 2),
					remaining=flt(available - used, 2),
				)
			)
			if self.first and start >= self.first:
				rolled = available - used
		return rows

	def violation(self, at, name, committed, added):
		"""The first period this document would push over, or None.

		Spending in April also uses up what May was going to receive, so later
		periods of the same financial year are checked as well.
		"""
		for first in sorted({year_start(day) for day, amount in added.items() if amount}):
			mine = [day for day, amount in added.items() if amount and year_start(day) == first]
			rows = self.year(at, first, committed)
			for index, row in enumerate(rows):
				if row.start < min(mine) or row.remaining >= 0:
					continue
				if self.first and row.start < self.first and row.start not in mine:
					continue
				period = period_label(row.start, self.period)
				funded = self.carried.get(at, {}).get(first) or any(item.allotted for item in rows[: index + 1])
				if not funded:
					return _("{0}: no budget is allotted for {1}.").format(name, period)
				return _("{0}, {1}: committed {2} against {3} available; over by {4}.").format(
					name,
					period,
					frappe.format_value(row.committed, "Currency"),
					frappe.format_value(max(row.available, 0), "Currency"),
					frappe.format_value(-row.remaining, "Currency"),
				)
		return None


def _added(entries, period):
	totals = defaultdict(lambda: defaultdict(float))
	for series, key, day, amount, _spent in entries:
		totals[(series, key)][period_start(day, period)] += flt(amount)
	return totals


def document_violations(doc, values, exclude):
	"""Period overruns this claim or order causes, for each control the project uses."""
	from volunteering.volunteering import budget_service as service

	total_mode = values.get("project_budget_control") or "No Control"
	label_mode = values.get("account_budget_control") or "No Control"
	if doc.get("home_purchase_request_key"):
		label_mode = "No Control"  # Accounts chooses the ledger with the supplier bill.
	if total_mode == label_mode == "No Control":
		return []
	period = period_of(values)
	plan, spending = Plan(doc.project, period), Spending(doc.project, period, exclude)
	entries = _entries(doc)
	spending.add(entries)
	added = _added(entries, period)
	found = []
	for at, amounts in added.items():
		series, key = at
		mode = total_mode if series == "total" else label_mode
		if mode == "No Control" or not any(amounts.values()):
			continue
		if series == "total":
			name = _("Project budget")
		elif series == "label":
			if key not in plan.labels:
				found.append(
					frappe._dict(
						mode=mode,
						message=_("Expense category budget: select a label approved for this project."),
					)
				)
				continue
			name = _("Expense category {0}").format(plan.labels[key].employee_label)
		else:
			problem = _account_problem(doc.project, key, service._account_allocations(doc.project))
			if problem:
				found.append(frappe._dict(mode=mode, message=problem))
				continue
			name = _("Expense Account {0}").format(key)
		message = plan.violation(at, name, spending.committed[at], amounts)
		if message:
			found.append(frappe._dict(mode=mode, message=message))
	return found


def _account_problem(project, account, allocations):
	from volunteering.volunteering import budget_service as service

	if account == service.UNASSIGNED_ACCOUNT:
		return _(
			"Expense Account budget: an expense line has no Expense Account. "
			"Choose an account linked to the Project or set the Purchase Order item account."
		)
	if account not in allocations:
		return _("Expense Account budget: {0} has no allocation on Project {1}.").format(account, project)
	return None


def supplier_bill_violations(invoice, values, allocations):
	"""A supplier bill counts in the period of its order, like the order itself."""
	from volunteering.volunteering import budget_service as service

	period, mode = period_of(values), values.get("account_budget_control")
	plan, spending = Plan(invoice.project, period), Spending(invoice.project, period)
	orders = {}
	entries = []
	for row in invoice.items:
		order = row.get("purchase_order")
		if order and order not in orders:
			orders[order] = frappe.db.get_value("Purchase Order", order, "transaction_date")
		day = getdate(orders.get(order) or invoice.get("posting_date") or nowdate())
		entries.append(("account", row.expense_account, day, service._purchase_order_row_amount(row), False))
	spending.add(entries)
	found = []
	for at, amounts in _added(entries, period).items():
		if not any(amounts.values()):
			continue
		message = _account_problem(invoice.project, at[1], allocations) or plan.violation(
			at, _("Expense Account {0}").format(at[1]), spending.committed[at], amounts
		)
		if message:
			found.append(frappe._dict(mode=mode, message=message))
	return found


# --- Budget health and carrying over -------------------------------------


def get_period_summary(project, values):
	"""Every financial year with a budget or spending, for people who may see finances."""
	period = period_of(values)
	plan, spending = Plan(project, period), Spending(project, period)
	total = ("total", TOTAL)
	allotted = sum(plan.allotted[total].values())
	starts = [*plan.allotted[total], *spending.committed[total]]
	today = getdate(nowdate())
	current = period_start(today, period)
	years = []
	for first in sorted({year_start(start) for start in starts}):
		next_year = add_months(first, 12)
		labels = []
		for series, key in sorted(
			{at for at in [*plan.allotted, *spending.committed] if at[0] == "label"},
			key=lambda at: list(plan.labels).index(at[1]) if at[1] in plan.labels else len(plan.labels),
		):
			row = _year_figures(plan, spending, (series, key), first)
			if any(row[field] for field in ("allotted", "carried_in", "carried_out", "committed")):
				label = plan.labels.get(key)
				labels.append(
					{
						"budget_key": key,
						"label": label.employee_label if label else _("No label"),
						"can_carry": bool(label),
						**row,
					}
				)
		years.append(
			{
				"start": first.isoformat(),
				"label": year_label(first),
				"next_label": year_label(next_year),
				"ended": today >= next_year,
				**_year_figures(plan, spending, total, first),
				"labels": labels,
				"periods": [
					{
						**row,
						"start": row.start.isoformat(),
						"label": period_label(row.start, period),
						"current": row.start == current,
						"budgeted": bool(plan.first and row.start >= plan.first),
						"spent": flt(spending.spent[total].get(row.start), 2),
					}
					for row in plan.year(total, first, spending.committed[total])
				],
			}
		)
	return {
		"period": period,
		"allotted": flt(allotted, 2),
		"not_allotted": flt(flt(values.get("total_approved_budget")) - allotted, 2),
		"years": years,
	}


def _year_figures(plan, spending, at, first):
	next_year = add_months(first, 12)
	starts = year_periods(first, plan.period)
	allotted = sum(flt(plan.allotted[at].get(start)) for start in starts)
	committed = sum(flt(spending.committed[at].get(start)) for start in starts)
	spent = sum(flt(spending.spent[at].get(start)) for start in starts)
	carried_in = flt(plan.carried[at].get(first))
	carried_out = flt(plan.carried[at].get(next_year))
	# Money spent before budgeting began is shown, but not held against the year.
	counted = sum(
		flt(spending.committed[at].get(start)) for start in starts if plan.first and start >= plan.first
	)
	return {
		"allotted": flt(allotted, 2),
		"carried_in": flt(carried_in, 2),
		"carried_out": flt(carried_out, 2),
		"spent": flt(spent, 2),
		"committed": flt(committed, 2),
		"pending": flt(committed - spent, 2),
		"remaining": flt(allotted + carried_in - carried_out - counted, 2),
	}


@frappe.whitelist(methods=["POST"])
def carry_over_unspent(project, year, amounts, reason, modified):
	"""A Projects Manager decides how much of an ended year's money moves to the next."""
	from volunteering.volunteering import project_proposals as proposals
	from volunteering.volunteering import project_workspace as workspace
	from volunteering.volunteering.budget_service import get_budget_health
	from volunteering.volunteering.home_cutover import require_home_project

	workspace._logged_in()
	if not workspace.is_project_manager():
		frappe.throw(_("Only a Projects Manager may carry over unspent budgets."), frappe.PermissionError)
	require_home_project(project)
	reason = cstr(reason).strip()
	if not reason:
		frappe.throw(_("Explain why this money is being carried over."))
	frappe.db.sql("SELECT name FROM `tabProject` WHERE name=%s FOR UPDATE", project)
	doc = frappe.get_doc("Project", project)
	if str(doc.modified) != cstr(modified):
		frappe.throw(_("This project changed. Refresh before carrying money over."), frappe.TimestampMismatchError)
	if not is_periodic(doc):
		frappe.throw(_("This project has one budget for the whole project, so nothing needs to move."))
	if doc.budget_status == "Closed":
		frappe.throw(_("This project is financially closed."))
	first = getdate(year)
	next_year = add_months(first, 12)
	if first != year_start(first) or getdate(nowdate()) < next_year:
		frappe.throw(_("Unspent money can be carried over once the financial year has ended."))
	amounts = json.loads(amounts) if isinstance(amounts, str) else amounts
	if not isinstance(amounts, dict):
		frappe.throw(_("Enter the amount to carry over for each label."))

	summary = get_period_summary(project, doc)
	row = next((item for item in summary["years"] if item["start"] == first.isoformat()), None)
	if not row:
		frappe.throw(_("This project has no budget for {0}.").format(year_label(first)))
	labels = {item["budget_key"]: item for item in row["labels"]}
	wanted = {}
	for key, amount in amounts.items():
		amount = flt(proposals._amount(amount, _("Amount to carry over")), 2)
		label = labels.get(key)
		if not label or not any(item.budget_key == key for item in doc.account_budgets):
			frappe.throw(_("Choose a label from this project."))
		most = max(0, flt(label["remaining"] + label["carried_out"], 2))
		if amount > most:
			frappe.throw(
				_("{0} has {1} unspent in {2}. Carry over that much or less.").format(
					label["label"], frappe.format_value(most, "Currency"), row["label"]
				)
			)
		wanted[key] = amount
	kept = sum(label["carried_out"] for key, label in labels.items() if key not in wanted)
	most = max(0, flt(row["remaining"] + row["carried_out"], 2))
	if flt(sum(wanted.values()) + kept, 2) > most:
		frappe.throw(
			_("The project has {0} unspent in {1} overall. Carry over that much or less.").format(
				frappe.format_value(most, "Currency"), row["label"]
			)
		)

	allotted, carried = {}, {}
	for item in doc.period_budgets:
		at = (item.budget_key, getdate(item.period_start))
		if flt(item.amount):
			allotted[at] = flt(item.amount)
		if flt(item.carried_in):
			carried[at] = flt(item.carried_in)
	for key, amount in wanted.items():
		carried.pop((key, next_year), None)
		if amount:
			carried[(key, next_year)] = amount
	_set_rows(doc, allotted, carried)
	doc.project_budget_revision_reason = _("Carried over from {0}: {1}").format(row["label"], reason)
	token = proposals._application.set((doc.name, "carry-over"))
	try:
		doc.save(ignore_permissions=True)
	finally:
		proposals._application.reset(token)
	return get_budget_health(project)
