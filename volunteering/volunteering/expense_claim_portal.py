# Copyright (c) 2026, Vadiraj Tirtha Das and contributors
# For license information, please see license.txt

"""Employee-facing Expense Claim submission service.

The portal exposes project-approved expense categories and eligible payment sources.
Company, employee, cost centre, payable account,
approval routing, sanctioned amounts and ledger fields remain server-controlled.
"""

from __future__ import annotations

import base64
import binascii
from copy import deepcopy
import json
import math
from pathlib import PurePath

import frappe
from frappe import _
from frappe.model.workflow import apply_workflow
from frappe.utils import cint, cstr, flt, getdate, nowdate

from volunteering.volunteering.approval_routing import get_requester_user
from volunteering.volunteering.authority import get_employee_for_user
from volunteering.volunteering.doctype.volunteering_accounting_settings.volunteering_accounting_settings import (
	get_accounting_settings,
)
from volunteering.volunteering.employee_advance_controls import advance_residual_amount
from volunteering.volunteering.expense_claim_permissions import can_file_for_another_employee
from volunteering.volunteering.home_cutover import (
	home_project_filter,
	is_home_advance,
	require_home_project,
)
from volunteering.volunteering.manager_float_service import (
	REIMBURSEMENT_MANAGER_ADVANCE,
	REIMBURSEMENT_OUT_OF_POCKET,
	get_manager_float_context,
	list_fundable_manager_advances,
)
from volunteering.volunteering.receipt_review import skips_manager_approval

MAX_EXPENSES = 10
MAX_INVOICES = 10
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_TOTAL_FILE_BYTES = 25 * 1024 * 1024
ALLOWED_SOURCE_VALUES = frozenset({"PERSONAL", "OWN_ADVANCE", "MANAGER_ADVANCE"})
LEGACY_EMERGENCY_FIELDS = ("is_emergency", "emergency_date", "emergency_reason")


def _claim_stage(row) -> str:
	"""Return a stable, employee-facing status bucket."""
	workflow_state = cstr(row.get("workflow_state") or "Draft")
	status = cstr(row.get("status"))
	if workflow_state == "Withdrawn":
		return "Withdrawn"
	if cint(row.get("docstatus")) == 2 or status == "Cancelled":
		return "Cancelled"
	if cint(row.get("is_paid")) or status == "Paid":
		return "Paid"
	if workflow_state == "Pending Receipt Review":
		return "Receipt review"
	if workflow_state == "Receipt Correction Required":
		return "Needs correction"
	if workflow_state == "Pending Approval":
		return "Manager approval"
	if workflow_state == "Pending Accounts Classification":
		return "Accounts classification"
	if workflow_state == "Rejected" or row.get("approval_status") == "Rejected":
		return "Rejected"
	if workflow_state == "Approved" or row.get("approval_status") == "Approved":
		return "Approved / unpaid"
	return "Draft"


def _next_claim_action(row) -> str:
	stage = _claim_stage(row)
	return {
		"Draft": _("Complete and submit the claim"),
		"Needs correction": _("Correct the receipts and resubmit"),
		"Receipt review": _("Waiting for independent receipt review"),
		"Manager approval": _("Waiting for manager approval"),
		"Accounts classification": _("Waiting for Accounts to classify and post the claim"),
		"Approved / unpaid": _("Waiting for Accounts to reimburse or settle it"),
		"Rejected": _("Review the decision before resubmitting"),
		"Paid": _("Complete"),
		"Cancelled": _("Closed"),
		"Withdrawn": _("Withdrawn by you; no further processing"),
	}.get(stage, stage)


def _claim_source(doc) -> str:
	if doc.get("manager_float_advance") or doc.get("reimbursement_source") == REIMBURSEMENT_MANAGER_ADVANCE:
		return _("Against manager's advance")
	if doc.get("advances"):
		return _("Against my advance")
	return _("Paid personally")


def _project_names(projects) -> dict[str, str]:
	projects = sorted({cstr(project) for project in projects if project})
	if not projects:
		return {}
	return {
		row.name: row.project_name or row.name
		for row in frappe.get_all(
			"Project",
			filters={"name": ["in", projects]},
			fields=["name", "project_name"],
		)
	}


def _claim_summary(row, project_names=None) -> dict:
	project_names = project_names or {}
	claimed = flt(row.get("total_claimed_amount"), 2)
	sanctioned = flt(row.get("total_sanctioned_amount"), 2)
	reimbursed = flt(row.get("total_amount_reimbursed"), 2)
	stage = _claim_stage(row)
	approved = stage in ("Accounts classification", "Approved / unpaid", "Paid")
	return {
		"name": row.name,
		"employee_name": row.get("employee_name") or "",
		"expense_submission_id": row.get("expense_submission_id") or "",
		"expense_submission_total": flt(row.get("expense_submission_total"), 2),
		"posting_date": row.posting_date,
		"creation": row.creation,
		"modified": row.modified,
		"project": row.project,
		"project_name": project_names.get(row.project) or row.project,
		"purpose": row.get("remark") or "",
		"currency": row.get("currency") or "INR",
		"claimed_amount": claimed,
		"sanctioned_amount": sanctioned,
		"approved_amount": sanctioned if approved else None,
		"is_approved": approved,
		"reimbursed_amount": reimbursed,
		"outstanding_amount": max(sanctioned - reimbursed, 0) if approved else (0 if stage in ("Withdrawn", "Rejected", "Cancelled") else None),
		"workflow_state": row.get("workflow_state") or "Draft",
		"receipt_review_status": row.get("receipt_review_status") or "Not Submitted",
		"approval_status": row.get("approval_status") or "Draft",
		"payment_status": "Paid" if stage == "Paid" else row.get("status") or "Unpaid",
		"stage": stage,
		"next_action": _next_claim_action(row),
		"docstatus": cint(row.get("docstatus")),
	}


@frappe.whitelist(methods=["POST"])
def get_my_expense_claims(view="mine", project="", from_date="", to_date=""):
	"""List personal claims, or claims this authorised filer entered for colleagues."""
	employee = _require_employee()
	filters = {"employee": employee, **home_project_filter()}
	if view == "filed":
		_require_delegated_claim_permission()
		filters.update(employee=["!=", employee], owner=frappe.session.user)
	elif view != "mine":
		frappe.throw(_("Choose a valid claims view."))
	project_names = _project_names(frappe.get_all("Expense Claim", filters=filters, pluck="project", distinct=True))
	projects = [
		{"value": name, "label": label}
		for name, label in sorted(project_names.items(), key=lambda pair: (pair[1].casefold(), pair[0]))
	]
	start = getdate(from_date) if from_date else None
	end = getdate(to_date) if to_date else None
	if start and end:
		if start > end:
			frappe.throw(_("Choose a to date on or after the from date."))
		filters["posting_date"] = ["between", [start, end]]
	elif start:
		filters["posting_date"] = [">=", start]
	elif end:
		filters["posting_date"] = ["<=", end]
	project = cstr(project).strip()
	if project:
		filters["project"] = project
	rows = frappe.get_all(
		"Expense Claim",
		filters=filters,
		fields=[
			"name",
			"employee_name",
			"expense_submission_id",
			"expense_submission_total",
			"posting_date",
			"creation",
			"modified",
			"project",
			"remark",
			"currency",
			"total_claimed_amount",
			"total_sanctioned_amount",
			"total_amount_reimbursed",
			"workflow_state",
			"receipt_review_status",
			"approval_status",
			"status",
			"is_paid",
			"docstatus",
		],
		order_by="posting_date desc, creation desc",
		limit=500,
	) if not project or project in project_names else []
	claims = [_claim_summary(row, project_names) for row in rows]
	counts = {"All": len(claims)}
	for claim in claims:
		counts[claim["stage"]] = counts.get(claim["stage"], 0) + 1
	return {
		"employee": employee, "claims": claims, "counts": counts, "projects": projects,
		"can_file_for_others": can_file_expense_claim_for_others(),
	}


def _expense_labels(project: str | None) -> dict[str, str]:
	if not project:
		return {}
	return {
		row.budget_key: row.employee_label
		for row in frappe.get_all(
			"Project Account Budget",
			filters={
				"parent": project,
				"parenttype": "Project",
				"parentfield": "account_budgets",
			},
			fields=["budget_key", "employee_label"],
			limit=500,
		)
	}


def _workflow_timeline(doc) -> list[dict]:
	events = [
		{
			"label": _("Claim created"),
			"when": doc.creation,
			"by": doc.owner,
			"detail": _("Saved as an expense claim."),
		}
	]
	seen = set()
	for version in frappe.get_all(
		"Version",
		filters={"ref_doctype": "Expense Claim", "docname": doc.name},
		fields=["creation", "owner", "data"],
		order_by="creation asc",
		limit=200,
	):
		try:
			changes = json.loads(version.data or "{}").get("changed") or []
		except TypeError, ValueError:
			continue
		for change in changes:
			if len(change) < 3 or change[0] != "workflow_state":
				continue
			state = cstr(change[2])
			key = (state, str(version.creation))
			if not state or key in seen:
				continue
			seen.add(key)
			events.append(
				{
					"label": state,
					"when": version.creation,
					"by": version.owner,
					"detail": _("Workflow status changed."),
				}
			)
	if doc.get("receipt_reviewed_on"):
		events.append(
			{
				"label": _("Receipt review: {0}").format(doc.get("receipt_review_status") or _("Reviewed")),
				"when": doc.receipt_reviewed_on,
				"by": doc.get("receipt_reviewed_by") or "",
				"detail": doc.get("receipt_review_notes") or "",
			}
		)
	if doc.get("withdrawn_on"):
		events.append({"label": _("Claim withdrawn"), "when": doc.withdrawn_on, "by": doc.withdrawn_by, "detail": doc.withdrawal_reason})
	if doc.get("clearance_date"):
		events.append(
			{
				"label": _("Payment cleared"),
				"when": doc.clearance_date,
				"by": "",
				"detail": _("The claim was marked paid or settled."),
			}
		)
	return sorted(events, key=lambda event: str(event.get("when") or ""))


def claim_filer_name(doc) -> str:
	if doc.owner and doc.owner != get_requester_user(doc):
		return frappe.db.get_value("User", doc.owner, "full_name") or doc.owner
	return ""


@frappe.whitelist(methods=["POST"])
def get_my_expense_claim(name: str):
	"""Employee-safe detail for one of the signed-in employee's claims."""
	employee = _require_employee()
	doc = frappe.get_doc("Expense Claim", cstr(name).strip())
	own = doc.employee == employee
	if not own and (doc.owner != frappe.session.user or not can_file_expense_claim_for_others()):
		frappe.throw(_("You can only view your own expense claims."), frappe.PermissionError)
	require_home_project(doc.project)
	projects = _project_names([doc.project])
	labels = _expense_labels(doc.project)
	from volunteering.volunteering.expense_claim_withdrawal import can_withdraw

	summary = _claim_summary(doc, projects)
	can_correct = own and doc.docstatus == 0 and doc.workflow_state in (
		"Receipt Correction Required",
		"Rejected",
	)
	summary.update(
		{
			"related_invoices": _related_submission_claims(doc),
			"source": _claim_source(doc),
			"pending_with": (
				frappe.db.get_value("User", doc.get("pending_approver"), "full_name")
				if doc.get("pending_approver")
				else ""
			),
			"receipt_reviewed_by": doc.get("receipt_reviewed_by") or "",
			"receipt_reviewed_on": doc.get("receipt_reviewed_on"),
			"receipt_review_notes": doc.get("receipt_review_notes") or "",
			"clearance_date": doc.get("clearance_date"),
			"is_emergency": cint(doc.get("is_emergency")),
			"emergency_reason": doc.get("emergency_reason") or "",
			"can_correct": can_correct,
			"can_withdraw": own and can_withdraw(doc),
			"can_delete": own and doc.docstatus == 0 and doc.workflow_state == "Draft",
			"filed_for_other": not own,
			"filed_by": claim_filer_name(doc),
			"withdrawn_by": doc.get("withdrawn_by"),
			"withdrawn_on": doc.get("withdrawn_on"),
			"withdrawal_reason": doc.get("withdrawal_reason"),
			"account_options": _account_options(frappe.get_doc("Project", doc.project))
			if can_correct
			else [],
			"expenses": [
				{
					"name": row.name,
					"account": row.get("project_expense_account") or "",
					"expense_date": row.expense_date,
					"category": labels.get(row.get("project_expense_account")) or _("Project expense"),
					"supplier_name": row.get("supplier_name") or "",
					"invoice_number": row.get("supplier_invoice_number") or "",
					"item_name": row.get("item_name") or "",
					"description": row.description or "",
					"amount": flt(row.amount, 2),
					"sanctioned_amount": flt(row.sanctioned_amount, 2),
					"receipt_attachment": row.get("receipt_attachment") or "",
				}
				for row in doc.expenses
			],
			"timeline": _workflow_timeline(doc),
		}
	)
	return summary


def _related_submission_claims(doc):
	"""Safe sibling summary for a submission whose current claim was authorised."""
	if not doc.get("expense_submission_id"):
		return []
	return frappe.get_all(
		"Expense Claim",
		filters={
			"expense_submission_id": doc.expense_submission_id,
			"employee": doc.employee,
			"project": doc.project,
		},
		fields=["name", "posting_date", "workflow_state", "total_claimed_amount"],
		order_by="posting_date asc, name asc",
	)


def can_file_expense_claim_for_others():
	return (
		"Employee" in frappe.get_roles()
		and can_file_for_another_employee(home=True)
		and frappe.has_permission("Expense Claim", "create")
	)


def _require_delegated_claim_permission():
	if not can_file_expense_claim_for_others():
		frappe.throw(_("You do not have permission to file claims for other employees."), frappe.PermissionError)


def _requires_shared_project(employee_user):
	return employee_user != frappe.session.user and not can_file_for_another_employee()


def _claimant(claimant=None):
	own = _require_employee()
	target = cstr(claimant).strip() or own
	if target != own:
		_require_delegated_claim_permission()
	person = frappe.db.get_value(
		"Employee", target,
		["name", "employee_name", "company", "department", "reports_to", "status", "user_id"],
		as_dict=True,
	)
	if not person or person.status != "Active" or not person.user_id:
		frappe.throw(_("Choose an active employee with a linked user account."), frappe.PermissionError)
	if target != own and (
		person.company != frappe.db.get_value("Employee", own, "company")
		or not frappe.db.get_value("User", person.user_id, "enabled")
	):
		frappe.throw(_("Choose an active employee in your company with an enabled user account."), frappe.PermissionError)
	return person, target != own


@frappe.whitelist(methods=["POST"])
def get_expense_claimants():
	"""Only list colleagues with a project that could accept a claim."""
	own = _require_employee()
	_require_delegated_claim_permission()
	shared_projects = None
	if not can_file_for_another_employee():
		shared_projects = _project_memberships(frappe.session.user)
		if not shared_projects:
			return []
	company = frappe.db.get_value("Employee", own, "company")
	project = frappe.qb.DocType("Project")
	budget = frappe.qb.DocType("Project Account Budget")
	member = frappe.qb.DocType("Project Participant")
	employee = frappe.qb.DocType("Employee")
	user = frappe.qb.DocType("User")
	query = (
		frappe.qb.from_(employee)
		.join(user).on(user.name == employee.user_id)
		.join(member).on(member.user == employee.user_id)
		.join(project).on(project.name == member.parent)
		.join(budget).on(budget.parent == project.name)
		.select(employee.name, employee.employee_name, employee.department)
		.distinct()
		.where(
			(employee.company == company) & (employee.name != own)
			& (employee.status == "Active") & (user.enabled == 1)
			& (member.parenttype == "Project") & (member.parentfield == "project_participants")
			& (project.company == company) & (project.project_setup_version > 0)
			& (project.operational_status == "Active") & (project.budget_status != "Closed")
			& (project.is_archived == 0) & (budget.parenttype == "Project")
			& (budget.parentfield == "account_budgets") & (budget.is_active == 1)
		)
		.orderby(employee.employee_name, employee.name)
	)
	if shared_projects is not None:
		query = query.where(member.parent.isin(sorted(shared_projects)))
	rows = query.run(as_dict=True)
	return [
		{"value": row.name, "label": row.employee_name, "description": " · ".join(filter(None, (row.department, row.name)))}
		for row in rows
	]


@frappe.whitelist(methods=["POST"])
def get_expense_claim_form(claimant=None):
	employee_values, delegated = _claimant(claimant)
	employee = employee_values.name
	shared_with = frappe.session.user if _requires_shared_project(employee_values.user_id) else None
	projects = _claimable_projects(employee_values.user_id, company=employee_values.company, shared_with=shared_with)
	if shared_with and not projects:
		frappe.throw(
			_("Choose an employee who shares an eligible project with you."), frappe.PermissionError
		)
	can_file_for_others = can_file_expense_claim_for_others()
	manager_employee = employee_values.reports_to
	manager = (
		frappe.db.get_value("Employee", manager_employee, ["employee_name", "user_id"], as_dict=True)
		if manager_employee
		else None
	)
	show_manager_advance = not delegated and bool(cint(get_accounting_settings().get("show_manager_advance_payment_source")))
	manager_advance_context = get_manager_float_context(employee) if show_manager_advance else {}
	manager_advances = manager_advance_context["fundable_advances"] if manager_advance_context.get("can_request") else []
	return {
		"employee": employee,
		"employee_name": employee_values.employee_name or employee,
		"department": employee_values.department,
		"currency": frappe.db.get_value("Company", employee_values.company, "default_currency") or "INR",
		"expense_date": nowdate(),
		"can_file_for_others": can_file_for_others,
		"skips_manager_approval": skips_manager_approval(employee),
		"requires_shared_project": can_file_for_others and not can_file_for_another_employee(),
		"projects": projects,
		"own_advances": [] if delegated else _own_advances(employee, employee_values.company),
		"manager_advance": {
			"enabled": show_manager_advance,
			"available": bool(manager_advances),
			"manager_name": manager.employee_name if manager else None,
			"maximum_available": flt(manager_advances[0]["residual"]) if manager_advances else 0,
		},
		"approver": {
			"name": manager.employee_name if manager else None,
			"user": manager.user_id if manager else None,
		},
	}


@frappe.whitelist(methods=["POST"])
def get_project_accounts(project: str, claimant=None):
	employee, _delegated = _claimant(claimant)
	project_doc = _validate_claim_project(project, employee)
	return _account_options(project_doc)


@frappe.whitelist(methods=["POST"])
def submit_expense_claim(payload, request_key=None):
	"""Create a draft, attach private item evidence, then enter receipt review."""
	data = frappe.parse_json(payload)
	from volunteering.volunteering.expense_claim_requests import submit_once

	return submit_once("single", request_key, data, lambda: _submit_single_invoice_or_expenses(data))


def _submit_single_invoice_or_expenses(data):
	if not isinstance(data, dict) or "invoice" not in data:
		return _submit_expense_claim_data(data)
	if "expenses" in data:
		frappe.throw(_("Provide either invoice details or expense items."))
	claim = data.copy()
	rows, receipt = _invoice_expenses(claim.pop("invoice"), 1)
	return _submit_expense_claim_data({**claim, "expenses": rows}, shared_receipt=receipt)


def _invoice_posting_date(expenses, company):
	"""An accounting claim cannot span invoice dates; its GL uses one posting date."""
	dates = {getdate(row.get("expense_date")) for row in expenses}
	if len(dates) != 1:
		frappe.throw(
			_("Invoices with different dates need separate accounting claims. Use Add another invoice in the expense form.")
		)
	date = dates.pop()
	_require_invoice_fiscal_year(date, company)
	return date


def _require_invoice_fiscal_year(date, company):
	from erpnext.accounts.utils import FiscalYearError, get_fiscal_year

	try:
		return get_fiscal_year(date, company=company)[0]
	except FiscalYearError:
		frappe.throw(
			_(
				"No active Fiscal Year covers invoice date {0}. Ask Accounts to configure that year before submitting; nothing has been posted."
			).format(date)
		)


def _reimbursement_source(data, delegated):
	source = cstr(data.get("reimbursement_source") or "PERSONAL").strip().upper()
	if source not in ALLOWED_SOURCE_VALUES:
		frappe.throw(_("Choose a valid reimbursement source."))
	if delegated and (source != "PERSONAL" or data.get("employee_advance")):
		frappe.throw(_("Claims filed for another employee must use personal reimbursement."))
	return source


def _submit_expense_claim_data(
	data, *, submission_id=None, submission_total=None, shared_receipt=None, advance_remaining=None
):
	if not isinstance(data, dict):
		frappe.throw(_("Expense claim details must be a valid object."))
	allowed = {
		"project",
		"purpose",
		"reimbursement_source",
		"employee_advance",
		*LEGACY_EMERGENCY_FIELDS,
		"expenses",
		"claimant",
	}
	if set(data) - allowed:
		frappe.throw(_("The expense claim contains unsupported fields."))

	employee_values, delegated = _claimant(data.get("claimant"))
	employee = employee_values.name
	project = _validate_claim_project(data.get("project"), employee_values)
	accounts = {row["value"] for row in _account_options(project)}
	expenses, attachments, total = _normalise_expenses(
		data.get("expenses"), accounts, shared_receipt=shared_receipt
	)
	posting_date = _invoice_posting_date(expenses, employee_values.company)
	source = _reimbursement_source(data, delegated)

	# Older clients may still send a claim-level purpose.
	purpose = _text(data.get("purpose"), _("Claim purpose"), 500)
	if not purpose:
		purpose = " · ".join(dict.fromkeys(row["item_name"] or row["description"] for row in expenses))
		if len(purpose) > 500:
			purpose = purpose[:497].rstrip() + "..."
	company_currency = frappe.db.get_value("Company", employee_values.company, "default_currency") or "INR"
	doc = frappe.get_doc(
		{
			"doctype": "Expense Claim",
			"employee": employee,
			"company": employee_values.company,
			"department": employee_values.department,
			"project": project.name,
			"posting_date": posting_date,
			"expense_submission_id": submission_id,
			"expense_submission_total": submission_total,
			"currency": company_currency,
			"exchange_rate": 1,
			"remark": purpose,
			"reimbursement_source": (
				REIMBURSEMENT_MANAGER_ADVANCE if source == "MANAGER_ADVANCE" else REIMBURSEMENT_OUT_OF_POCKET
			),
			"expenses": expenses,
		}
	)
	if submission_id:
		doc.flags.expense_submission_creation = True

	if source == "OWN_ADVANCE":
		_attach_own_advance(
			doc, data.get("employee_advance"), employee, total, max_allocatable=advance_remaining
		)
	elif data.get("employee_advance"):
		frappe.throw(_("An Employee Advance can only be selected for 'Against my advance'."))

	# Use normal document permission checks.  The service supplies internal
	# accounting values but never bypasses the employee's create permission.
	if delegated:
		doc.flags.home_delegated_claim = True
	doc.insert()
	for index, file_data in attachments:
		file_doc = _attach_receipt(doc.name, index, file_data)
		if shared_receipt:
			for row in doc.expenses:
				row.receipt_attachment = file_doc.file_url
		else:
			doc.expenses[index].receipt_attachment = file_doc.file_url
	# Persist only the trusted receipt pointers. Submit reloads the document and
	# validates it fully, so another whole-document save here repeated budget,
	# approval-routing and advance validation for every upload unnecessarily.
	for row in doc.expenses:
		row.db_set("receipt_attachment", row.receipt_attachment, update_modified=False)
	apply_workflow(doc, "Submit")
	doc.reload()
	warnings = list(
		dict.fromkeys(
			cstr(message.get("message"))
			for message in frappe.local.message_log or []
			if isinstance(message, dict) and message.get("message")
		)
	)
	return {
		"name": doc.name,
		"workflow_state": doc.workflow_state,
		"receipt_review_status": doc.get("receipt_review_status"),
		"skips_manager_approval": skips_manager_approval(employee),
		"total": flt(doc.total_claimed_amount),
		"warnings": warnings,
		**({"filed_for": employee_values.employee_name} if delegated else {}),
	}


@frappe.whitelist(methods=["POST"])
def submit_multi_invoice_expense_claim(payload, request_key=None):
	from volunteering.volunteering.expense_claim_requests import submit_once

	data = frappe.parse_json(payload)
	return submit_once("multiple", request_key, data, lambda: _submit_multi_invoice_expense_claim(data))


def _invoice_expenses(invoice, number):
	if not isinstance(invoice, dict) or set(invoice) - {
		"invoice_date", "invoice_number", "supplier_name", "receipt_filename", "receipt_content", "items",
	}:
		frappe.throw(_("Invoice {0} contains unsupported fields.").format(number))
	if not invoice.get("invoice_date"):
		frappe.throw(_("Enter the date shown on invoice {0}.").format(number))
	date = getdate(invoice["invoice_date"])
	if date > getdate(nowdate()):
		frappe.throw(_("Invoice {0} cannot have a future date.").format(number))
	receipt = _receipt(invoice, number)
	supplier = _text(invoice.get("supplier_name"), _("Supplier / payee"), 160)
	invoice_number = _text(invoice.get("invoice_number"), _("Invoice number"), 100)
	items = invoice.get("items")
	if not isinstance(items, list) or not items:
		frappe.throw(_("Add at least one expense item to invoice {0}.").format(number))
	rows = []
	for item in items:
		if not isinstance(item, dict) or set(item) - {"account", "item_name", "description", "amount"}:
			frappe.throw(_("Invoice {0} has an invalid expense item.").format(number))
		rows.append({
			**item, "expense_date": date, "supplier_name": supplier, "invoice_number": invoice_number,
		})
	return rows, receipt


def _submit_multi_invoice_expense_claim(payload):
	"""One employee submission, one dated accounting claim and receipt per invoice.

	The database savepoint makes partial bundles impossible even when this method is
	called from a test or another service that catches the validation exception.
	"""
	data = frappe.parse_json(payload)
	if not isinstance(data, dict):
		frappe.throw(_("Expense submission details must be a valid object."))
	allowed = {
		"project", "reimbursement_source", "employee_advance",
		*LEGACY_EMERGENCY_FIELDS, "invoices", "claimant",
	}
	if set(data) - allowed:
		frappe.throw(_("The expense submission contains unsupported fields."))
	invoices = data.get("invoices")
	if not isinstance(invoices, list) or not 2 <= len(invoices) <= MAX_INVOICES:
		frappe.throw(_("Add between 2 and {0} invoices.").format(MAX_INVOICES))

	# Validate the entire bundle and its receipts before creating any documents.
	employee_values, delegated = _claimant(data.get("claimant"))
	employee = employee_values.name
	project = _validate_claim_project(data.get("project"), employee_values)
	source = _reimbursement_source(data, delegated)
	company = employee_values.company
	accounts = {row["value"] for row in _account_options(project)}
	prepared = []
	file_bytes = 0
	for number, invoice in enumerate(invoices, 1):
		rows, receipt = _invoice_expenses(invoice, number)
		_require_invoice_fiscal_year(rows[0]["expense_date"], company)
		file_bytes += len(receipt[1])
		if file_bytes > MAX_TOTAL_FILE_BYTES:
			frappe.throw(_("The combined invoice files must be 25 MB or smaller."))
		_normalised, _attachments, invoice_total = _normalise_expenses(
			rows, accounts, shared_receipt=receipt
		)
		prepared.append((rows, receipt, invoice_total))

	total = flt(sum(row[2] for row in prepared), 2)
	if source == "MANAGER_ADVANCE":
		manager_employee = frappe.db.get_value("Employee", employee, "reports_to")
		if not manager_employee or not list_fundable_manager_advances(
			manager_employee, total, home_only=True
		):
			frappe.throw(
				_("The manager has no single paid advance that can cover the full invoice submission.")
			)
	# Keep the combined total for traceability. Each claim uses its own amount for approval.
	submission_id = frappe.generate_hash(length=16)
	savepoint = f"expense_submission_{submission_id}"
	frappe.db.savepoint(savepoint)
	results = []
	advance_remaining = None
	try:
		for rows, receipt, invoice_total in prepared:
			claim_data = {key: value for key, value in data.items() if key != "invoices"}
			claim_data["expenses"] = rows
			result = _submit_expense_claim_data(
				claim_data,
				submission_id=submission_id,
				submission_total=total,
				shared_receipt=receipt,
				advance_remaining=advance_remaining,
			)
			results.append(result)
			if source == "OWN_ADVANCE":
				claim = frappe.get_doc("Expense Claim", result["name"])
				allocated = sum(flt(row.allocated_amount) for row in claim.advances)
				if advance_remaining is None:
					advance = frappe.get_doc("Employee Advance", data.get("employee_advance"))
					advance_remaining = flt(advance_residual_amount(advance), 2)
				advance_remaining = max(flt(advance_remaining - allocated, 2), 0)
	except frappe.QueryDeadlockError:
		raise
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise
	return {
		"submission_id": submission_id,
		"total": total,
		"claims": results,
		**({"filed_for": employee_values.employee_name} if delegated else {}),
	}


def _generated_invoice_claim_context(claim):
	expense = claim["expenses"][0]
	return {
		"project": claim.get("project"),
		"reimbursement_source": claim.get("reimbursement_source"),
		"employee_advance": claim.get("employee_advance"),
		# Preserve the signature context of in-flight requests from older clients.
		**{key: claim[key] for key in LEGACY_EMERGENCY_FIELDS if key in claim},
		"expense": {
			"expense_date": expense.get("expense_date"),
			"account": expense.get("account"),
			**({"item_name": expense["item_name"]} if "item_name" in expense else {}),
			"description": expense.get("description"),
			"amount": expense.get("amount"),
		},
	}


@frappe.whitelist(methods=["POST"])
def submit_generated_invoice_expense_claim(claim_payload, invoice_payload, request_key=None):
	from volunteering.volunteering.expense_claim_requests import submit_once

	claim, invoice = frappe.parse_json(claim_payload), frappe.parse_json(invoice_payload)
	return submit_once("generated", request_key, {"claim": claim, "invoice": invoice},
		lambda: _submit_generated_invoice_expense_claim(claim, invoice))


def _submit_generated_invoice_expense_claim(claim_payload, invoice_payload):
	"""Generate one signed invoice and submit it as a one-item Expense Claim.

	The generated PDF never leaves the server in this combined workflow. It is
	attached privately to the claim and enters the same receipt-review workflow as
	an employee-uploaded invoice. Invoice numbering, vendor memory and claim
	creation share the request transaction, so a failed claim does not consume a
	number or remember a vendor.
	"""
	# Generating the attachment adds trusted fields. Keep the original request
	# immutable so a transaction retry retains the same signature/fingerprint.
	claim = deepcopy(frappe.parse_json(claim_payload))
	invoice = deepcopy(frappe.parse_json(invoice_payload))
	if not isinstance(claim, dict) or not isinstance(invoice, dict):
		frappe.throw(_("Claim and invoice details must be valid objects."))
	if cstr(claim.get("claimant")).strip():
		frappe.throw(_("Attach an existing invoice when filing for another employee."))
	expenses = claim.get("expenses")
	if not isinstance(expenses, list) or len(expenses) != 1 or not isinstance(expenses[0], dict):
		frappe.throw(_("A generated invoice must be submitted against exactly one expense item."))
	if not cstr(invoice.get("volunteer_signature_data")).strip():
		frappe.throw(_("Add the volunteer signature before submitting the generated invoice."))
	if cint(invoice.get("vendor_will_sign")) and not cstr(invoice.get("vendor_signature_data")).strip():
		frappe.throw(_("Ask the vendor to sign on screen, or turn off vendor signing."))
	if invoice.get("signature_context") != _generated_invoice_claim_context(claim):
		frappe.throw(_("Claim details changed after signing. Review them and sign the invoice again."))
	if invoice.get("invoice_date") and getdate(invoice["invoice_date"]) != getdate(
		expenses[0].get("expense_date")
	):
		frappe.throw(
			_("The generated invoice date must match the bill date on the claim. Correct the dates and sign again.")
		)

	from volunteering.volunteering.invoice_generator import generate_invoice_documents

	generated = generate_invoice_documents(invoice, output_format="pdf")
	expense = dict(expenses[0])
	claimed_amount = flt(expense.get("amount"), 2)
	invoice_amount = flt(generated.get("grand_total"), 2)
	if abs(claimed_amount - invoice_amount) >= 0.01:
		frappe.throw(
			_("The generated invoice total ({0}) must equal the expense amount ({1}).").format(
				invoice_amount, claimed_amount
			)
		)
	pdf = generated.get("pdf") or {}
	if not pdf.get("filename") or not pdf.get("content_base64"):
		frappe.throw(_("The signed invoice PDF could not be generated. Please try again."))

	expense["supplier_name"] = generated.get("supplier_name") or ""
	expense["invoice_number"] = generated["invoice_number"]
	# The date printed on the signed invoice determines the accounting year.
	expense["expense_date"] = getdate(invoice.get("invoice_date") or expense.get("expense_date"))
	expense["receipt_filename"] = pdf["filename"]
	expense["receipt_content"] = pdf["content_base64"]
	claim["expenses"] = [expense]
	result = submit_expense_claim(claim)
	result["generated_invoice_number"] = generated["invoice_number"]
	return result


def validate_expense_submission_integrity(doc, method=None):
	"""Keep bundle identity, approval floor and invoice accounting date trustworthy."""
	if not doc.get("expense_submission_id"):
		return
	previous = doc.get_doc_before_save()
	if not previous and not getattr(doc.flags, "expense_submission_creation", False):
		frappe.throw(_("Only the employee submission flow can create a linked invoice claim."))
	if previous and (
		doc.expense_submission_id != previous.get("expense_submission_id")
		or flt(doc.expense_submission_total, 2) != flt(previous.get("expense_submission_total"), 2)
	):
		frappe.throw(_("The original expense submission and its approval total cannot be changed."))
	if getdate(doc.posting_date) != _invoice_posting_date(doc.expenses, doc.company):
		frappe.throw(_("The claim posting date must be the date shown on its invoice."))


@frappe.whitelist(methods=["POST"])
def resubmit_expense_claim(name: str, payload):
	"""Correct an employee's returned/rejected claim and re-enter receipt review.

	Project, employee and reimbursement source stay server-controlled.  Employees
	may correct the item facts, amount/category and replace any receipt evidence.
	"""
	employee = _require_employee()
	doc = frappe.get_doc("Expense Claim", cstr(name).strip())
	if doc.employee != employee:
		frappe.throw(_("You can only correct your own expense claims."), frappe.PermissionError)
	require_home_project(doc.project)
	if doc.docstatus != 0 or doc.workflow_state not in ("Receipt Correction Required", "Rejected"):
		frappe.throw(_("This expense claim is not available for correction."))
	data = frappe.parse_json(payload)
	if not isinstance(data, dict) or set(data) - {"expenses", "correction_note"}:
		frappe.throw(_("The corrected expense claim contains unsupported fields."))
	items = data.get("expenses")
	if not isinstance(items, list) or len(items) != len(doc.expenses):
		frappe.throw(_("Correct every existing expense item; items cannot be added or removed here."))

	project = frappe.get_doc("Project", doc.project)
	if not any(row.user == frappe.session.user for row in project.get("project_participants") or []):
		frappe.throw(_("You must still be a listed member of this Project."), frappe.PermissionError)
	if project.company != doc.company:
		frappe.throw(_("The claim Project belongs to a different Company."))
	allowed_accounts = {row["value"] for row in _account_options(project)}
	current = {row.name: row for row in doc.expenses}
	receipt_urls = {row.get("receipt_attachment") for row in doc.expenses}
	shared_receipt = bool(doc.get("expense_submission_id")) or (
		len(doc.expenses) > 1 and len(receipt_urls) == 1 and all(receipt_urls)
	)
	replacements = []
	total = 0.0
	for index, item in enumerate(items):
		if not isinstance(item, dict):
			frappe.throw(_("Corrected expense item {0} is invalid.").format(index + 1))
		allowed = {
			"name",
			"expense_date",
			"account",
			"supplier_name",
			"invoice_number",
			"item_name",
			"description",
			"amount",
			"receipt_filename",
			"receipt_content",
		}
		if set(item) - allowed:
			frappe.throw(_("Corrected expense item {0} contains unsupported fields.").format(index + 1))
		row = current.get(cstr(item.get("name")))
		if not row:
			frappe.throw(_("The corrected expense items do not match this claim."))
		account = cstr(item.get("account")).strip()
		if account not in allowed_accounts:
			frappe.throw(
				_("Expense item {0} uses a category that is not available for this Project.").format(
					index + 1
				),
				frappe.PermissionError,
			)
		expense_date = getdate(item.get("expense_date") or row.expense_date)
		if expense_date > getdate(nowdate()):
			frappe.throw(_("Expense item {0} cannot use a future date.").format(index + 1))
		amount = flt(item.get("amount"), 2)
		if not math.isfinite(amount) or amount <= 0:
			frappe.throw(_("Enter a valid positive amount for expense item {0}.").format(index + 1))

		row.expense_date = expense_date
		row.project_expense_account = account
		row.item_name, row.description = _expense_item_text(item, row.get("item_name"))
		row.supplier_name = _text(item.get("supplier_name"), _("Supplier / payee"), 160)
		row.supplier_invoice_number = _text(item.get("invoice_number"), _("Receipt / invoice number"), 100)
		row.amount = amount
		row.sanctioned_amount = amount
		total += amount
		if item.get("receipt_filename") or item.get("receipt_content"):
			replacements.append((index, row, _receipt(item, index + 1), row.get("receipt_attachment")))
		elif not _receipt_file_exists(doc.name, row.get("receipt_attachment")):
			frappe.throw(_("Attach receipt evidence for expense item {0}.").format(index + 1))

	corrected_dates = {getdate(row.expense_date) for row in doc.expenses}
	if len(corrected_dates) == 1:
		doc.posting_date = _invoice_posting_date(doc.expenses, doc.company)
	if shared_receipt:
		if len(corrected_dates) != 1:
			frappe.throw(_("All items on this invoice must use its one invoice date."))
		if len(replacements) > 1:
			frappe.throw(_("Replace the shared invoice receipt only once for this claim."))
	doc.remark = " · ".join(dict.fromkeys(row.item_name or row.description for row in doc.expenses))[:500]
	if doc.get("advances"):
		advance_name = doc.advances[0].employee_advance
		doc.set("advances", [])
		remaining = None
		if doc.get("expense_submission_id"):
			other_names = frappe.get_all(
				"Expense Claim",
				filters={
					"expense_submission_id": doc.expense_submission_id,
					"name": ["!=", doc.name],
				},
				pluck="name",
			)
			allocated_elsewhere = sum(
				flt(row.allocated_amount)
				for other_name in other_names
				for row in frappe.get_doc("Expense Claim", other_name).advances
				if row.employee_advance == advance_name
			)
			remaining = max(
				flt(advance_residual_amount(frappe.get_doc("Employee Advance", advance_name)), 2)
				- allocated_elsewhere,
				0,
			)
		_attach_own_advance(doc, advance_name, employee, flt(total, 2), max_allocatable=remaining)
	doc.save()

	for index, row, file_data, old_url in replacements:
		file_doc = _attach_receipt(doc.name, index, file_data)
		if shared_receipt:
			for expense in doc.expenses:
				frappe.db.set_value(expense.doctype, expense.name, "receipt_attachment", file_doc.file_url)
		else:
			frappe.db.set_value(row.doctype, row.name, "receipt_attachment", file_doc.file_url)
		if not old_url or old_url == file_doc.file_url or frappe.db.exists(
			"Expense Claim Detail", {"parent": doc.name, "receipt_attachment": old_url}
		):
			continue
		old_file = frappe.db.get_value(
			"File",
			{
				"file_url": old_url,
				"attached_to_doctype": "Expense Claim",
				"attached_to_name": doc.name,
			},
			"name",
		)
		if old_file:
			frappe.delete_doc("File", old_file, ignore_permissions=True)
	doc.reload()
	if doc.workflow_state in ("Receipt Correction Required", "Rejected"):
		apply_workflow(doc, "Re-submit")
		doc.reload()
	note = _text(data.get("correction_note"), _("Correction note"), 500)
	if note:
		doc.add_comment("Comment", _("Employee correction: {0}").format(note))
	return {
		"name": doc.name,
		"workflow_state": doc.workflow_state,
		"receipt_review_status": doc.get("receipt_review_status"),
		"skips_manager_approval": skips_manager_approval(doc.employee),
		"total": flt(doc.total_claimed_amount, 2),
	}


def _receipt_file_exists(claim_name: str, file_url: str | None) -> bool:
	return bool(
		file_url
		and frappe.db.exists(
			"File",
			{
				"file_url": file_url,
				"attached_to_doctype": "Expense Claim",
				"attached_to_name": claim_name,
				"is_private": 1,
			},
		)
	)


def _require_employee() -> str:
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Log in as an employee to submit an expense claim."), frappe.PermissionError)
	employee = get_employee_for_user(user)
	if not employee or frappe.db.get_value("Employee", employee, "status") != "Active":
		frappe.throw(_("Your user must be linked to an active Employee record."), frappe.PermissionError)
	return employee


def _project_memberships(user: str) -> set[str]:
	return set(frappe.get_all(
		"Project Participant",
		filters={
			"user": user,
			"parenttype": "Project",
			"parentfield": "project_participants",
		},
		pluck="parent",
	))


def _claimable_projects(user: str, company=None, *, shared_with=None) -> list[dict]:
	projects = _project_memberships(user)
	if shared_with:
		projects &= _project_memberships(shared_with)
	if not projects:
		return []
	rows = frappe.get_all(
		"Project",
		filters={
			"name": ["in", sorted(projects)],
			"project_setup_version": [">", 0],
			"operational_status": "Active",
			"budget_status": ["!=", "Closed"],
			"is_archived": 0,
			**({"company": company} if company else {}),
		},
		fields=["name", "project_name", "company"],
		order_by="project_name asc",
	)
	return [
		{
			"value": row.name,
			"label": row.project_name or row.name,
			"description": row.name,
		}
		for row in rows
		if frappe.db.exists(
			"Project Account Budget",
			{
				"parent": row.name,
				"parenttype": "Project",
				"parentfield": "account_budgets",
				"is_active": 1,
			},
		)
	]


def _validate_claim_project(project: str | None, employee):
	project = cstr(project).strip()
	if not project:
		frappe.throw(_("Select a Project."))
	doc = frappe.get_doc("Project", project)
	user = employee.user_id
	members = {row.user for row in doc.get("project_participants") or []}
	if not cint(doc.get("project_setup_version")) or user not in members:
		frappe.throw(
			_("You must be a listed member of this Project to submit bills."), frappe.PermissionError
		)
	if _requires_shared_project(user) and frappe.session.user not in members:
		frappe.throw(
			_("You must be a listed member of this Project to file for another employee."),
			frappe.PermissionError,
		)
	if doc.operational_status != "Active":
		frappe.throw(_("New claims require an Active Project."))
	if doc.budget_status == "Closed" or cint(doc.get("is_archived")):
		frappe.throw(_("This Project is closed for new expense claims."))
	if doc.company != employee.company:
		frappe.throw(_("The selected Project belongs to a different Company."))
	return doc


def _account_options(project_doc) -> list[dict]:
	from volunteering.volunteering.project_expense_accounts import employee_options

	return employee_options(project_doc)


def _own_advances(employee: str, company: str) -> list[dict]:
	rows = frappe.get_all(
		"Employee Advance",
		filters={
			"employee": employee,
			"company": company,
			"docstatus": 1,
			"paid_amount": [">", 0],
			**home_project_filter("intended_project"),
		},
		fields=[
			"name",
			"purpose",
			"posting_date",
			"advance_amount",
			"paid_amount",
			"claimed_amount",
			"return_amount",
			"status",
			"currency",
			"intended_project",
		],
		order_by="posting_date desc, creation desc",
	)
	return [
		{
			"name": row.name,
			"purpose": row.purpose,
			"posting_date": row.posting_date,
			"residual": flt(advance_residual_amount(row)),
			"currency": row.currency,
		}
		for row in rows
		if advance_residual_amount(row) > 0
	]


def _normalise_expenses(expenses, allowed_accounts: set[str], shared_receipt=None):
	if not isinstance(expenses, list) or not expenses:
		frappe.throw(_("Add at least one expense item."))
	if len(expenses) > MAX_EXPENSES:
		frappe.throw(_("Add at most {0} expense items to one claim.").format(MAX_EXPENSES))
	rows = []
	attachments = []
	total = 0.0
	total_file_bytes = len(shared_receipt[1]) if shared_receipt else 0
	for index, item in enumerate(expenses):
		if not isinstance(item, dict):
			frappe.throw(_("Expense item {0} is invalid.").format(index + 1))
		allowed = {
			"expense_date",
			"account",
			"supplier_name",
			"invoice_number",
			"item_name",
			"description",
			"amount",
			"receipt_filename",
			"receipt_content",
		}
		if set(item) - allowed:
			frappe.throw(_("Expense item {0} contains unsupported fields.").format(index + 1))
		account = cstr(item.get("account")).strip()
		if account not in allowed_accounts:
			frappe.throw(
				_("Expense item {0} uses an account that is not available for this Project.").format(
					index + 1
				),
				frappe.PermissionError,
			)
		date = getdate(item.get("expense_date") or nowdate())
		if date > getdate(nowdate()):
			frappe.throw(_("Expense item {0} cannot use a future date.").format(index + 1))
		amount = flt(item.get("amount"), 2)
		if not math.isfinite(amount) or amount <= 0:
			frappe.throw(_("Enter a valid positive amount for expense item {0}.").format(index + 1))
		file_data = None if shared_receipt else _receipt(item, index + 1)
		if file_data:
			total_file_bytes += len(file_data[1])
		if total_file_bytes > MAX_TOTAL_FILE_BYTES:
			frappe.throw(_("The combined receipt files must be 25 MB or smaller."))
		item_name, description = _expense_item_text(item)
		rows.append(
			{
				"expense_date": date,
				"project_expense_account": account,
				"item_name": item_name,
				"description": description,
				"supplier_name": _text(item.get("supplier_name"), _("Supplier / payee"), 160),
				"supplier_invoice_number": _text(
					item.get("invoice_number"), _("Receipt / invoice number"), 100
				),
				"amount": amount,
				# Manager may reduce this later.  Initial equality lets advance
				# allocation and totals validate while the claim is still a draft.
				"sanctioned_amount": amount,
				"exchange_rate": 1,
			}
		)
		if file_data:
			attachments.append((index, file_data))
		total += amount
	if shared_receipt:
		attachments.append((0, shared_receipt))
	return rows, attachments, flt(total, 2)


def _receipt(item: dict, row_number: int) -> tuple[str, bytes]:
	filename = PurePath(cstr(item.get("receipt_filename")).strip()).name
	encoded = cstr(item.get("receipt_content")).strip()
	if not filename or not encoded:
		frappe.throw(_("Attach receipt evidence for expense item {0}.").format(row_number))
	if len(encoded) > 7_000_000:
		frappe.throw(_("Receipt for expense item {0} must be 5 MB or smaller.").format(row_number))
	try:
		content = base64.b64decode(encoded, validate=True)
	except ValueError, binascii.Error:
		frappe.throw(_("Receipt for expense item {0} is invalid.").format(row_number))
	if not content or len(content) > MAX_FILE_BYTES:
		frappe.throw(_("Receipt for expense item {0} must be 5 MB or smaller.").format(row_number))
	extension = PurePath(filename).suffix.lower()
	valid = (
		(extension == ".pdf" and content.startswith(b"%PDF-"))
		or (extension == ".png" and content.startswith(b"\x89PNG\r\n\x1a\n"))
		or (extension in (".jpg", ".jpeg") and content.startswith(b"\xff\xd8\xff"))
	)
	if not valid:
		frappe.throw(
			_("Receipt for expense item {0} must be a PDF, PNG or JPEG matching its extension.").format(
				row_number
			)
		)
	return filename, content


def _attach_receipt(claim_name: str, index: int, file_data: tuple[str, bytes]):
	filename, content = file_data
	return frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"item-{index + 1}-{filename}",
			"attached_to_doctype": "Expense Claim",
			"attached_to_name": claim_name,
			"content": content,
			"is_private": 1,
		}
	).insert(ignore_permissions=True)


def _attach_own_advance(
	doc, advance_name: str | None, employee: str, total: float, max_allocatable=None
):
	advance_name = cstr(advance_name).strip()
	if not advance_name:
		frappe.throw(_("Select the advance that these expenses should settle."))
	advance = frappe.get_doc("Employee Advance", advance_name)
	if not is_home_advance(advance):
		frappe.throw(_("This record is not available in Home."), frappe.PermissionError)
	if advance.employee != employee or advance.company != doc.company:
		frappe.throw(_("You can only settle your own advance."), frappe.PermissionError)
	if advance.docstatus != 1 or flt(advance.paid_amount) <= 0:
		frappe.throw(_("The selected advance has not been submitted and paid."))
	residual = advance_residual_amount(advance)
	if residual <= 0:
		frappe.throw(_("The selected advance has no unsettled amount."))
	if advance.currency and advance.currency != doc.currency:
		frappe.throw(_("The selected advance uses a different currency."))

	from hrms.hr.doctype.expense_claim.expense_claim import get_expense_claim_advances

	get_expense_claim_advances(doc, advance)
	remaining = min(total, max_allocatable) if max_allocatable is not None else total
	if remaining <= 0:
		doc.set("advances", [])
		return
	kept = []
	for row in doc.advances:
		available = max(flt(row.unclaimed_amount) - flt(row.return_amount), 0)
		row.allocated_amount = min(available, remaining)
		remaining -= row.allocated_amount
		if row.allocated_amount > 0:
			kept.append(row)
	doc.set("advances", kept)
	if not kept:
		frappe.throw(_("No paid balance is available on the selected advance."))


def _expense_item_text(item, existing_name=None):
	# Older clients send only a description. Keep that text available and keep
	# any item name already saved when an older client corrects a claim.
	item_name = (
		_text(item["item_name"], _("Item name"), 140, required=True)
		if "item_name" in item
		else existing_name or ""
	)
	description = _text(item.get("description"), _("Description"), 1000, required=not item_name)
	return item_name, description


def _text(value, label: str, maximum: int, required: bool = False) -> str:
	value = " ".join(cstr(value).strip().split())
	if required and not value:
		frappe.throw(_("{0} is required.").format(label))
	if len(value) > maximum:
		frappe.throw(_("{0} cannot exceed {1} characters.").format(label, maximum))
	return value
