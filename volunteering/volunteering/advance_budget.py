"""What an advance approver sees about the project's budget before deciding.

Bills and purchase orders use up a budget; an advance does not. Money already
handed out, or approved and waiting to be paid, will still turn into bills, so
it is set aside here before saying what is left for the request on screen.
"""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import cstr, flt, getdate, nowdate

from volunteering.volunteering.budget_periods import (
	TOTAL,
	Plan,
	Spending,
	is_periodic,
	period_of,
	year_start,
)
from volunteering.volunteering.employee_advance_controls import advance_residual_amount

SERIES = ("total", TOTAL)


@frappe.whitelist(methods=["POST"])
def get_advance_budget(name: str):
	"""Project totals for the person who must decide this advance now, and nobody else."""
	from volunteering.volunteering import budget_service as service
	from volunteering.volunteering.advance_workflow_portal import _can_approve

	doc = frappe.get_doc("Employee Advance", cstr(name).strip())
	if not _can_approve(doc, frappe.session.user):
		frappe.throw(_("This advance is not awaiting your decision."), frappe.PermissionError)

	values = service._project_budget_fields(doc.intended_project)
	advances = Advances(doc)
	request = flt(doc.advance_amount, 2)
	if is_periodic(values):
		# Money needed on a date already past will now be spent from today on.
		day = max(getdate(doc.get("required_by_date") or nowdate()), getdate(nowdate()))
		figures = _period_figures(doc.intended_project, period_of(values), advances, day)
	else:
		figures = _project_figures(service.get_budget_commitment_breakdown(doc.intended_project), advances)
	now = figures["now"]
	now["left"] = flt(now["available"] - now["spent"] - now["pending"], 2)
	now["left_after"] = flt(now["left"] - advances.held - advances.to_pay - request, 2)
	return {
		"period": period_of(values),
		"request": request,
		"held": flt(advances.held, 2),
		"to_pay": flt(advances.to_pay, 2),
		"waiting": {"count": advances.waiting_count, "amount": flt(advances.waiting, 2)},
		"person_held": flt(advances.person_held, 2),
		**figures,
	}


class Advances:
	"""Every other advance for the same project: what was paid, when, and what is not yet billed."""

	def __init__(self, request):
		rows = frappe.get_all(
			"Employee Advance",
			filters={
				"intended_project": request.intended_project,
				"name": ["!=", request.name],
				"docstatus": ["<", 2],
			},
			fields=[
				"name", "employee", "docstatus", "workflow_state", "status", "posting_date",
				"advance_amount", "paid_amount", "claimed_amount", "return_amount",
			],
			limit_page_length=0,
		)
		names = [row.name for row in rows if flt(row.paid_amount) > 0]
		dated, in_claims = _payments(names), _amounts_in_waiting_claims(names)
		self.payments = []  # (date, amount, part of it still with the employee, same employee)
		self.held = self.person_held = self.to_pay = self.waiting = 0
		self.waiting_count = 0
		for row in rows:
			mine = row.employee == request.employee
			paid = flt(row.paid_amount, 2)
			if row.docstatus == 0:
				if row.workflow_state == "Pending Approval":
					self.waiting += flt(row.advance_amount)
					self.waiting_count += 1
				continue
			if row.workflow_state == "Approved":
				self.to_pay += max(flt(row.advance_amount) - paid, 0)
			if paid <= 0:
				continue
			with_employee = advance_residual_amount(row)
			# Bills waiting for approval are already counted against the budget.
			held = max(with_employee - in_claims.get(row.name, 0), 0)
			self.held += held
			self.person_held += held if mine else 0
			# The oldest payment is treated as used up first.
			for day, amount in reversed(_all_dated(dated.get(row.name, []), paid, row.posting_date)):
				part = min(held, amount)
				held -= part
				self.payments.append((day, amount, part, mine))

	def given(self, start_of=None):
		"""Totals by period, or one total under None for a whole-project budget."""
		totals = defaultdict(lambda: {"given": 0, "given_to_person": 0, "still_held": 0})
		for day, amount, held, mine in self.payments:
			row = totals[start_of(day) if start_of else None]
			row["given"] += amount
			row["given_to_person"] += amount if mine else 0
			row["still_held"] += held
		return defaultdict(
			lambda: {"given": 0, "given_to_person": 0, "still_held": 0},
			{at: {key: flt(value, 2) for key, value in row.items()} for at, row in totals.items()},
		)


def _all_dated(payments, paid, fallback):
	"""Date the whole paid amount, even for advances older than the payment records."""
	payments = sorted(payments)
	missing = flt(paid - sum(amount for _day, amount in payments), 2)
	if missing > 0:
		payments = sorted([(getdate(fallback), missing), *payments])
	return payments


def _payments(names):
	"""The dates on which Accounts paid each advance; money returned is left out."""
	if not names:
		return {}
	entries = frappe.get_all(
		"Advance Payment Ledger Entry",
		filters={
			"against_voucher_type": "Employee Advance",
			"against_voucher_no": ["in", names],
			"event": "Submit",
			"delinked": 0,
		},
		fields=["against_voucher_no", "voucher_type", "voucher_no", "amount"],
		limit_page_length=0,
	)
	accounts = dict(
		frappe.get_all(
			"Employee Advance", filters={"name": ["in", names]}, fields=["name", "advance_account"], as_list=True
		)
	)
	payable = {
		account
		for account in set(accounts.values())
		if account and frappe.get_cached_value("Account", account, "account_type") == "Payable"
	}
	dates, found = {}, defaultdict(list)
	for entry in entries:
		sign = -1 if accounts.get(entry.against_voucher_no) in payable else 1
		if flt(entry.amount) * sign <= 0 or entry.voucher_type == "Expense Claim":
			continue
		voucher = (entry.voucher_type, entry.voucher_no)
		if voucher not in dates:
			dates[voucher] = frappe.db.get_value(*voucher, "posting_date")
		if dates[voucher]:
			found[entry.against_voucher_no].append((getdate(dates[voucher]), abs(flt(entry.amount))))
	return found


def _amounts_in_waiting_claims(names):
	"""Bills already submitted against an advance and not yet approved."""
	from volunteering.volunteering.budget_service import EXCLUDED_WORKFLOW_STATES

	if not names:
		return {}
	open_claims = {"docstatus": 0, "workflow_state": ["not in", list(EXCLUDED_WORKFLOW_STATES)]}
	amounts, seen = defaultdict(float), set()
	links = frappe.get_all(
		"Expense Claim Advance",
		filters={"employee_advance": ["in", names], "docstatus": 0, "parenttype": "Expense Claim"},
		fields=["parent", "employee_advance", "allocated_amount"],
		limit_page_length=0,
	)
	waiting = set(
		frappe.get_all(
			"Expense Claim",
			filters={**open_claims, "name": ["in", [link.parent for link in links] or [""]]},
			pluck="name",
		)
	)
	for link in links:
		if link.parent in waiting:
			seen.add(link.parent)
			amounts[link.employee_advance] += flt(link.allocated_amount)
	for claim in frappe.get_all(
		"Expense Claim",
		filters={**open_claims, "manager_float_advance": ["in", names]},
		fields=["name", "manager_float_advance", "total_sanctioned_amount", "total_claimed_amount"],
		limit_page_length=0,
	):
		if claim.name not in seen:
			amounts[claim.manager_float_advance] += flt(
				claim.total_sanctioned_amount or claim.total_claimed_amount
			)
	return amounts


def _project_figures(breakdown, advances):
	return {
		"now": {
			"label": "",
			"has_budget": breakdown["has_project_budget"],
			"approved": flt(breakdown["approved_budget"], 2),
			"brought_forward": 0,
			"moved_on": 0,
			"available": flt(breakdown["approved_budget"], 2),
			"spent": flt(breakdown["approved_expenditure"], 2),
			"pending": flt(breakdown["pending_commitments"], 2),
			**advances.given()[None],
		},
		"earlier": [],
	}


def _period_figures(project, period, advances, day):
	plan = Plan(project, period)
	calendar = plan.calendar
	spending = Spending(project, calendar)
	given = advances.given(calendar.start)
	target, today = calendar.start(day), calendar.start(getdate(nowdate()))
	# Periods with only advances in them still belong in the list.
	committed = defaultdict(float, spending.committed[SERIES])
	for start in (*given, target):
		committed[start] += 0
	starts = [*committed, *plan.allotted[SERIES]]
	now, earlier = None, []
	for first in sorted({year_start(start) for start in starts if start <= target}):
		moved_on = flt(plan.carried[SERIES].get(calendar.next_start(first)))
		periods = calendar.year(first)
		for row in plan.year(SERIES, first, committed):
			if row.start > target:
				continue
			spent = flt(spending.spent[SERIES].get(row.start), 2)
			out = moved_on if periods and row.start == periods[-1] else 0
			outside = calendar.outside(row.start)
			brought = 0 if outside else flt(row.available - row.allotted + out, 2)
			figures = {
				"label": calendar.label(row.start),
				# An uncovered date has no budget, though unspent money passes over it.
				"has_budget": not outside and bool(row.allotted or brought > 0),
				"approved": flt(row.allotted, 2),
				"brought_forward": brought,
				"moved_on": flt(out, 2),
				"available": 0 if outside else row.available,
				"spent": spent,
				"pending": flt(row.committed - spent, 2),
				**given[row.start],
			}
			if row.start == target:
				now = figures
				continue
			figures["left"] = flt(figures["available"] - row.committed, 2)
			figures["running"] = row.start == today
			if any(figures[key] for key in ("has_budget", "spent", "pending", "given")):
				earlier.append(figures)
	return {"now": now, "earlier": earlier[::-1]}
