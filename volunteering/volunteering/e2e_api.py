# Copyright (c) 2026, Vadiraj Tirtha Das and contributors
# For license information, please see license.txt

"""Whitelisted helpers for Playwright E2E (local / developer sites only)."""

from __future__ import annotations

import base64
from contextlib import contextmanager
from unittest.mock import patch

import frappe
from frappe import _
from frappe.model.workflow import apply_workflow
from frappe.utils import add_days, cint, flt, getdate, nowdate

from volunteering.volunteering.accounting_test_utils import (
	allow_project_expense_account,
	attach_test_receipt,
	get_or_create_department,
	get_or_create_expense_account,
	get_or_create_payable_account,
	get_or_create_project_with_cost_center,
	get_or_create_supplier,
	make_expense_claim,
	make_purchase_invoice,
	make_purchase_invoice_from_po,
	make_purchase_order,
	make_supplier_payment_entry,
	mute_accounting_test_emails,
	save_test_project,
)
from volunteering.volunteering.accounting_test_utils import (
	set_project_budget as configure_project_budget,
)
from volunteering.volunteering.attendance_service import process_daily_attendance
from volunteering.volunteering.e2e_seed import PERSONAS, list_e2e_personas, seed_e2e_personas
from volunteering.volunteering.test_utils import (
	ensure_leave_allocation,
	get_or_create_allocatable_leave_type,
)

E2E_PROJECT_NAME = "_E2E Test Project"
PRIVILEGE_LEAVE = "Privilege Leave"
LWP_LEAVE = "Leave Without Pay"

# User-facing doc actions must go through Playwright Desk UI (see e2e/tests).
_USER_ACTION_METHODS = frozenset(
	{
		"create_dwl",
		"mark_dwl_reviewed",
		"cancel_dwl",
		"create_wfh_request",
		"approve_wfh",
		"cancel_wfh",
		"create_leave_application",
		"set_leave_status",
		"create_regularization",
		"approve_regularization",
		"reject_regularization",
		"create_expense_claim",
		"create_employee_advance",
		"workflow_action",
		"escalate_document",
		"create_purchase_order",
		"create_purchase_invoice",
		"create_supplier_payment_entry",
		"mark_invoice_paid_outside",
		"create_manager_note",
	}
)


def _reject_user_action(method_name: str):
	"""Block direct RPC for actions that specs must perform in the browser."""
	if method_name in _USER_ACTION_METHODS and not frappe.local.form_dict.get("_e2e_allow_api_action"):
		frappe.throw(
			_(
				"E2E user action '{0}' must be performed via browser UI. Use Desk forms in Playwright specs."
			).format(method_name),
			frappe.ValidationError,
		)


def _guard_e2e():
	site = frappe.local.site or ""
	if not (frappe.conf.developer_mode or site.endswith(".local")):
		frappe.throw(_("E2E API is only available on local / developer sites."), frappe.PermissionError)
	mute_accounting_test_emails()


@contextmanager
def _bypass_leave_access_check():
	"""HRMS get_holidays → validate_leave_access ignores ignore_permissions."""
	with patch(
		"hrms.hr.doctype.leave_application.leave_application.validate_leave_access",
		lambda *args, **kwargs: None,
	):
		yield


def _employee_for_email(email: str) -> str | None:
	return frappe.db.get_value("Employee", {"user_id": email}, "name")


def _cast_employee(alias: str) -> str:
	spec = PERSONAS.get(alias)
	if not spec or spec.get("no_employee"):
		frappe.throw(_(f"Persona {alias} has no Employee"))
	emp = _employee_for_email(spec["email"])
	if not emp:
		frappe.throw(_(f"E2E persona {alias} not seeded — run seed_e2e_personas"))
	return emp


@contextmanager
def _skip_doc_perm_checks():
	from frappe.model.document import Document

	original = Document.check_permission

	def _allow(self, permtype="read", permlevel=None):
		return None

	Document.check_permission = _allow
	try:
		yield
	finally:
		Document.check_permission = original


@contextmanager
def _allow_account_read():
	"""ERPNext get_party_account checks Account DocPerm; E2E staff lack it."""
	import frappe.permissions as perms

	orig_perms = perms.has_permission

	def _has_permission(*args, **kwargs):
		doctype = kwargs.get("doctype")
		doc = kwargs.get("doc")
		if args:
			doctype = doctype or args[0]
		if len(args) > 2:
			doc = doc or args[2]
		if doctype == "Account" or getattr(doc, "doctype", None) == "Account":
			return True
		return orig_perms(*args, **kwargs)

	perms.has_permission = _has_permission
	try:
		yield
	finally:
		perms.has_permission = orig_perms


@contextmanager
def _allow_buying_read():
	"""Map PO → PI / PE checks source-doc read; E2E Accounts may lack Purchase User."""
	import frappe.permissions as perms

	orig_perms = perms.has_permission
	allowed = {"Account", "Purchase Order", "Purchase Invoice", "Payment Entry"}

	def _has_permission(*args, **kwargs):
		doctype = kwargs.get("doctype")
		doc = kwargs.get("doc")
		if args:
			doctype = doctype or args[0]
		if len(args) > 2:
			doc = doc or args[2]
		if doctype in allowed or getattr(doc, "doctype", None) in allowed:
			return True
		return orig_perms(*args, **kwargs)

	perms.has_permission = _has_permission
	try:
		yield
	finally:
		perms.has_permission = orig_perms


def _apply_workflow(doc, action):
	"""Apply a workflow action as the session user.

	Skip Document.check_permission so managers/Accounts can Submit/Approve
	reportee docs. Validate methods (grade limits, spend controls) still run.
	"""
	doc.flags.ignore_permissions = True
	with _skip_doc_perm_checks(), _allow_account_read():
		apply_workflow(doc, action)


def _exc_message(exc: BaseException) -> str:
	msg = str(exc).strip()
	if msg:
		return msg
	if frappe.message_log:
		last = frappe.message_log[-1]
		if isinstance(last, dict):
			return str(last.get("message") or last)
		return str(last)
	return type(exc).__name__


def _strip_rpc_kwargs(kwargs: dict) -> dict:
	"""Frappe RPC injects cmd / _ into **kwargs wrappers."""
	skip = {
		"cmd",
		"method",
		"_",
		"csrf_token",
		"ignore_permissions",
		"ignore_links",
		"ignore_mandatory",
	}
	return {k: v for k, v in kwargs.items() if k not in skip}


def _configure_e2e_project(project: str) -> str:
	"""Make the shared browser fixture a current, governed project.

	The historical suite used a legacy Project while newer portal tests used a
	separate accounting Project.  That made link fields and employee-safe expense
	labels disagree.  All browser tests now use this one project and its explicit
	membership; no production permissions are broadened.
	"""
	doc = frappe.get_doc("Project", project)
	doc.project_name = E2E_PROJECT_NAME
	doc.company = doc.company or frappe.db.get_value("Company", {}, "name")
	accounting_project = get_or_create_project_with_cost_center()
	doc.cost_center = doc.cost_center or frappe.db.get_value("Project", accounting_project, "cost_center")
	doc.project_setup_version = 1
	doc.project_purpose = "Shared local browser-test project"
	doc.project_owner = PERSONAS["manager"]["email"]
	doc.operational_status = "Active"
	doc.budget_status = "Active"
	doc.is_archived = 0
	doc.set(
		"project_participants",
		[
			{
				"user": PERSONAS[alias]["email"],
				"access_level": "Financial" if alias in ("manager", "accounts") else "Basic",
			}
			for alias in (
				"employee",
				"employee_b",
				"expense_filer",
				"associate",
				"manager",
				"director",
				"chair",
				"hr",
				"accounts",
				"receipt_reviewer",
				"unpaid",
				"coordinator",
			)
		],
	)
	save_test_project(doc)
	return doc.name


def _ensure_e2e_project_proposal(project: str) -> None:
	"""Record that the canonical test project passed project-manager review."""
	if frappe.db.exists("Project Proposal", {"project": project, "proposal_status": "Approved"}):
		return
	from volunteering.volunteering.project_proposals import mutation

	with mutation():
		frappe.get_doc(
			{
				"doctype": "Project Proposal",
				"title": E2E_PROJECT_NAME,
				"request_kind": "New Project",
				"project": project,
				"proposed_by": PERSONAS["employee"]["email"],
				"proposal_status": "Approved",
				"request_reason": "Canonical local E2E fixture",
				"proposal_data": "{}",
				"decided_by": PERSONAS["manager"]["email"],
			}
		).insert(ignore_permissions=True)


def _ensure_e2e_approved_bank(alias: str, sequence: int) -> None:
	"""Prepare the bank prerequisite for advance tests through real services."""
	from volunteering.volunteering.employee_bank_accounts import (
		get_approved_bank_details,
		review_bank_account_request,
		submit_bank_account_request,
	)

	employee = _cast_employee(alias)
	if get_approved_bank_details(employee, reveal=False):
		return
	previous_user = frappe.session.user
	try:
		pending = frappe.db.get_value(
			"Employee Bank Account Request",
			{"employee": employee, "request_status": "Pending Approval"},
			"name",
		)
		if not pending:
			frappe.set_user(PERSONAS[alias]["email"])
			created = submit_bank_account_request(
				{
					"account_holder_name": PERSONAS[alias]["employee_name"],
					"bank_name": "E2E Local Bank",
					"branch": "Local test branch",
					"account_type": "Savings",
					"account_number": f"900000000{sequence:03d}",
					"account_number_confirmation": f"900000000{sequence:03d}",
					"ifsc": "TEST0000001",
					"ownership_confirmed": 1,
					"proof_filename": "e2e-bank-proof.png",
					"proof_content": base64.b64encode(
						base64.b64decode(
							"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9ZlVAAAAAASUVORK5CYII="
						)
					).decode(),
				}
			)
			pending = created["name"]
		frappe.set_user(PERSONAS["accounts"]["email"])
		doc = frappe.get_doc("Employee Bank Account Request", pending)
		review_bank_account_request(pending, "approve", str(doc.modified), "Canonical E2E fixture")
	finally:
		frappe.set_user(previous_user)


@frappe.whitelist()
def get_masters():
	"""Desk link-field values for UI tests (setup-only)."""
	_guard_e2e()
	from volunteering.volunteering.accounting_test_utils import get_or_create_purchase_item

	project = frappe.db.get_value("Project", {"project_name": E2E_PROJECT_NAME}, "name")
	if not project:
		frappe.throw(_("E2E project not found — run ensure_fixtures / globalSetup first."))
	company = frappe.db.get_value("Project", project, "company")
	expense_account = get_or_create_expense_account(company)
	allow_project_expense_account(
		project,
		expense_account,
		label="General project expense",
	)
	return {
		"project": project,
		"project_name": frappe.db.get_value("Project", project, "project_name") or project,
		"supplier": get_or_create_supplier(),
		"supplier_name": "_Test Accounting Supplier",
		"item_code": get_or_create_purchase_item(),
		"expense_account": expense_account,
	}


@frappe.whitelist()
def attach_claim_receipt(name):
	"""Attach a test receipt to a draft Expense Claim (setup-only)."""
	_guard_e2e()
	claim = frappe.get_doc("Expense Claim", name)
	attach_test_receipt(claim)
	frappe.db.commit()
	return True


@frappe.whitelist()
def get_cast():
	_guard_e2e()
	return list_e2e_personas()


@frappe.whitelist()
def get_fixtures():
	_guard_e2e()
	project = frappe.db.get_value("Project", {"project_name": E2E_PROJECT_NAME}, "name")
	if not project:
		frappe.throw(_("E2E project not found — run ensure_fixtures / globalSetup first."))
	dept = get_or_create_department("E2E Operations")
	return {"project": project, "department": dept}


@frappe.whitelist()
def ensure_fixtures():
	_guard_e2e()
	mute_accounting_test_emails()
	seed_e2e_personas()
	project = frappe.db.get_value("Project", {"project_name": E2E_PROJECT_NAME}, "name")
	if not project:
		project = get_or_create_project_with_cost_center()
		if not frappe.db.exists("Project", {"project_name": E2E_PROJECT_NAME}):
			frappe.db.set_value("Project", project, "project_name", E2E_PROJECT_NAME)
	project = _configure_e2e_project(project)
	_ensure_e2e_project_proposal(project)
	for sequence, alias in enumerate(("employee", "manager", "accounts"), start=1):
		_ensure_e2e_approved_bank(alias, sequence)
	company = frappe.db.get_value("Project", project, "company")
	allow_project_expense_account(
		project,
		get_or_create_expense_account(company),
		label="General project expense",
	)
	dept = get_or_create_department("E2E Operations")
	for alias in ("employee", "employee_b", "associate", "manager", "director", "chair"):
		emp = _cast_employee(alias)
		ensure_leave_allocation(emp, get_or_create_allocatable_leave_type(PRIVILEGE_LEAVE))
	# Leave Without Pay never receives an allocation. Treating it as paid leave
	# corrupts the shared master and blocks HR policy synchronisation afterwards.
	frappe.db.set_single_value("Daily Work Log Settings", "backdate_limit_days", 14)
	frappe.db.set_single_value("Daily Work Log Settings", "present_hours_threshold", 6)
	try:
		from volunteering.volunteering.doctype.approval_and_advance_limits.approval_and_advance_limits import (
			reset_to_defaults,
		)

		reset_to_defaults()
	except Exception:
		pass
	from volunteering.volunteering.leave_setup import assign_leave_policy_to_employee

	for alias in ("employee", "employee_b", "associate", "manager", "director", "chair"):
		try:
			assign_leave_policy_to_employee(_cast_employee(alias))
		except Exception:
			pass
	unpaid = _cast_employee("unpaid")
	for name in frappe.get_all("Leave Policy Assignment", filters={"employee": unpaid}, pluck="name"):
		try:
			doc = frappe.get_doc("Leave Policy Assignment", name)
			if doc.docstatus == 1:
				doc.cancel()
			frappe.delete_doc("Leave Policy Assignment", name, force=1)
		except Exception:
			pass
	frappe.db.commit()
	return {"project": project, "department": dept}


@frappe.whitelist()
def cleanup_day(employee, date):
	_guard_e2e()
	date = getdate(date)
	date_range = {"from_date": ["<=", date], "to_date": [">=", date]}
	for doctype, filters in (
		("Daily Work Log", {"employee": employee, "date": date}),
		("Attendance", {"employee": employee, "attendance_date": date}),
		(
			"Attendance Request",
			{"employee": employee, **date_range},
		),
		(
			"Attendance Regularization Request",
			{"employee": employee, "attendance_date": date},
		),
		(
			"Leave Application",
			{"employee": employee, **date_range},
		),
	):
		for name in frappe.get_all(doctype, filters=filters, pluck="name"):
			try:
				doc = frappe.get_doc(doctype, name)
				if doc.docstatus == 1:
					doc.cancel()
				frappe.delete_doc(doctype, name, force=1)
			except Exception:
				pass
	frappe.db.commit()
	return True


@frappe.whitelist()
def cleanup_leave_span(employee, from_date, to_date):
	"""Cancel overlapping leave in one RPC instead of one HTTP call per day."""
	_guard_e2e()
	from_date, to_date = getdate(from_date), getdate(to_date)
	names = frappe.get_all(
		"Leave Application",
		filters={
			"employee": employee,
			"from_date": ["<=", to_date],
			"to_date": [">=", from_date],
		},
		pluck="name",
	)
	for name in names:
		try:
			doc = frappe.get_doc("Leave Application", name)
			if doc.docstatus == 1:
				doc.flags.ignore_permissions = True
				doc.cancel()
			frappe.delete_doc("Leave Application", name, force=1)
		except Exception:
			pass
	frappe.db.commit()
	return True


@frappe.whitelist()
def cleanup_employee_advances(employee):
	"""Remove fictional advances and their accounting documents for isolated E2E runs."""
	_guard_e2e()
	names = frappe.get_all("Employee Advance", filters={"employee": employee}, pluck="name")
	for name in names:
		try:
			# Cancel returns before disbursements so HRMS recomputes return/paid totals
			# in a valid order. Force-deleting only the advance leaves submitted
			# Advance Payment Ledger rows behind and can poison a reused test name.
			journal_entries = frappe.get_all(
				"Journal Entry Account",
				filters={"reference_type": "Employee Advance", "reference_name": name},
				pluck="parent",
			)
			payment_entries = frappe.get_all(
				"Payment Entry Reference",
				filters={"reference_doctype": "Employee Advance", "reference_name": name},
				pluck="parent",
			)
			for doctype, linked_names in (
				("Journal Entry", list(dict.fromkeys(journal_entries))),
				("Payment Entry", list(dict.fromkeys(payment_entries))),
			):
				for linked_name in linked_names:
					linked = frappe.get_doc(doctype, linked_name)
					if linked.docstatus == 1:
						linked.flags.ignore_permissions = True
						with _skip_doc_perm_checks():
							linked.cancel()
					frappe.delete_doc(doctype, linked_name, force=1, ignore_permissions=True)
			doc = frappe.get_doc("Employee Advance", name)
			if doc.docstatus == 1:
				doc.flags.ignore_permissions = True
				with _skip_doc_perm_checks():
					doc.cancel()
			frappe.delete_doc("Employee Advance", name, force=1, ignore_permissions=True)
		except Exception:
			pass
	frappe.db.commit()
	return True


@frappe.whitelist()
def cleanup_expense_claims(employee):
	_guard_e2e()
	names = frappe.get_all("Expense Claim", filters={"employee": employee}, pluck="name")
	for name in names:
		try:
			doc = frappe.get_doc("Expense Claim", name)
			if doc.docstatus == 1:
				doc.flags.ignore_permissions = True
				with _skip_doc_perm_checks():
					doc.cancel()
			frappe.delete_doc("Expense Claim", name, force=1, ignore_permissions=True)
		except Exception:
			pass
	frappe.db.commit()
	return True


@frappe.whitelist()
def cleanup_expense_claims_for_project(project):
	"""Remove all expense claims on a project so Project budget E2E starts clean."""
	_guard_e2e()
	names = frappe.get_all("Expense Claim", filters={"project": project}, pluck="name")
	for name in names:
		try:
			doc = frappe.get_doc("Expense Claim", name)
			if doc.docstatus == 1:
				doc.flags.ignore_permissions = True
				with _skip_doc_perm_checks():
					doc.cancel()
			frappe.delete_doc("Expense Claim", name, force=1, ignore_permissions=True)
		except Exception:
			pass
	frappe.db.commit()
	return True


@frappe.whitelist()
def cleanup_purchase_orders_for_project(project):
	"""Remove POs on a project so vendor/budget E2E starts clean."""
	_guard_e2e()
	pi_names = frappe.get_all("Purchase Invoice", filters={"project": project}, pluck="name")
	for name in pi_names:
		try:
			doc = frappe.get_doc("Purchase Invoice", name)
			if doc.docstatus == 1:
				doc.flags.ignore_permissions = True
				with _skip_doc_perm_checks():
					doc.cancel()
			frappe.delete_doc("Purchase Invoice", name, force=1, ignore_permissions=True)
		except Exception:
			pass
	names = frappe.get_all("Purchase Order", filters={"project": project}, pluck="name")
	for name in names:
		try:
			doc = frappe.get_doc("Purchase Order", name)
			if doc.docstatus == 1:
				doc.flags.ignore_permissions = True
				with _skip_doc_perm_checks():
					doc.cancel()
			frappe.delete_doc("Purchase Order", name, force=1, ignore_permissions=True)
		except Exception:
			pass
	frappe.db.commit()
	return True


@frappe.whitelist()
def has_doctype_permission(doctype, ptype="read"):
	_guard_e2e()
	if not frappe.db.exists("DocType", doctype):
		page_name = frappe.db.get_value("Page", {"name": doctype}) or frappe.db.get_value(
			"Page", {"page_name": doctype}
		)
		if not page_name:
			# ERPNext Bank Reconciliation Tool is a workspace/page slug.
			slug = doctype.lower().replace(" ", "-")
			page_name = frappe.db.get_value("Page", slug) or frappe.db.exists("Page", slug)
		if page_name:
			return True
		return bool(frappe.db.exists("DocType", "Bank Transaction")) and bool(
			frappe.has_permission("Bank Transaction", ptype)
		)
	return bool(frappe.has_permission(doctype, ptype))


@frappe.whitelist()
def run_query_report(report_name, filters=None):
	_guard_e2e()
	from frappe.desk.query_report import run

	if isinstance(filters, str):
		filters = frappe.parse_json(filters) or {}
	filters = filters or {}
	if report_name == "General Ledger" and not filters.get("company"):
		filters["company"] = frappe.db.get_value("Company", {}, "name")
		filters.setdefault("from_date", nowdate())
		filters.setdefault("to_date", nowdate())
	result = run(report_name, filters=filters)
	return {
		"columns": result.get("columns") if isinstance(result, dict) else None,
		"ok": True,
		"report": report_name,
	}


@frappe.whitelist()
def get_attendance_status(employee, date):
	_guard_e2e()
	return frappe.db.get_value(
		"Attendance",
		{"employee": employee, "attendance_date": getdate(date)},
		["name", "status", "leave_type"],
		as_dict=True,
	)


@frappe.whitelist()
def create_dwl(
	employee=None,
	date=None,
	hours=6,
	project=None,
	submit=0,
	is_wfh=0,
	include_project=1,
	description="E2E daily work log task description here",
):
	_reject_user_action("create_dwl")
	_guard_e2e()
	employee = employee or _cast_employee("employee")
	user = frappe.session.user
	if user not in ("Administrator",) and not set(frappe.get_roles(user)).intersection(
		{"HR Manager", "HR User", "System Manager"}
	):
		session_emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
		if session_emp and employee != session_emp:
			frappe.throw(_("You can only create Daily Work Logs for yourself."))
	date = getdate(date or nowdate())
	project = project or get_or_create_project_with_cost_center()
	item = {
		"task_title": "E2E Task",
		"description": description,
		"time_spent_hours": flt(hours),
	}
	if cint(include_project):
		item["project"] = project
	doc = frappe.get_doc(
		{
			"doctype": "Daily Work Log",
			"employee": employee,
			"date": date,
			"is_wfh": cint(is_wfh),
			"items": [item],
		}
	)
	doc.insert(ignore_permissions=True)
	if cint(submit):
		doc.submit()
	frappe.db.commit()
	return {"name": doc.name, "docstatus": doc.docstatus, "status": doc.status}


@frappe.whitelist()
def mark_dwl_reviewed(name, manager_remarks="Reviewed in E2E"):
	_reject_user_action("mark_dwl_reviewed")
	_guard_e2e()
	doc = frappe.get_doc("Daily Work Log", name)
	doc.mark_as_reviewed(manager_remarks)
	frappe.db.commit()
	return doc.status


@frappe.whitelist()
def cancel_dwl(name):
	_reject_user_action("cancel_dwl")
	_guard_e2e()
	doc = frappe.get_doc("Daily Work Log", name)
	if doc.docstatus == 1:
		doc.flags.ignore_permissions = True
		doc.cancel()
	frappe.db.commit()
	return doc.docstatus


@frappe.whitelist()
def trigger_attendance_job(attendance_date=None):
	_guard_e2e()
	from volunteering.volunteering.doctype.daily_work_log_settings.daily_work_log_settings import (
		trigger_attendance_job as _trigger,
	)

	return _trigger(attendance_date=attendance_date)


@frappe.whitelist()
def create_wfh_request(employee=None, date=None, submit=1):
	_reject_user_action("create_wfh_request")
	_guard_e2e()
	employee = employee or _cast_employee("employee")
	date = getdate(date or nowdate())
	doc = frappe.get_doc(
		{
			"doctype": "Attendance Request",
			"employee": employee,
			"from_date": date,
			"to_date": date,
			"half_day": 0,
			"reason": "Work From Home",
			"explanation": "E2E WFH request",
		}
	)
	doc.insert(ignore_permissions=True)
	if cint(submit):
		doc.submit()
	frappe.db.commit()
	return {"name": doc.name, "docstatus": doc.docstatus}


@frappe.whitelist()
def approve_wfh(name):
	_reject_user_action("approve_wfh")
	_guard_e2e()
	doc = frappe.get_doc("Attendance Request", name)
	employee_user = frappe.db.get_value("Employee", doc.employee, "user_id")
	if employee_user and frappe.session.user == employee_user:
		frappe.throw(_("Employees cannot approve their own attendance requests."))
	user = frappe.session.user
	if user != "Administrator" and not set(frappe.get_roles(user)).intersection(
		{"HR Manager", "HR User", "System Manager"}
	):
		manager_emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
		if frappe.db.get_value("Employee", doc.employee, "reports_to") != manager_emp:
			frappe.throw(_("Only the reporting manager can approve this attendance request."))
	if doc.docstatus == 0:
		doc.flags.ignore_permissions = True
		doc.submit()
	else:
		doc.db_set("workflow_state", "Approved")
	doc.add_comment("Info", "Approved in E2E")
	frappe.db.commit()
	return {"name": doc.name, "docstatus": doc.docstatus}


@frappe.whitelist()
def create_leave_application(
	employee=None,
	category="Normal",
	from_date=None,
	to_date=None,
	leave_type=None,
	leave_approver=None,
	submit=0,
):
	_reject_user_action("create_leave_application")
	_guard_e2e()
	employee = employee or _cast_employee("employee")
	from_date = getdate(from_date or add_days(nowdate(), 5))
	to_date = getdate(to_date or from_date)
	leave_type = leave_type or PRIVILEGE_LEAVE
	doc = frappe.get_doc(
		{
			"doctype": "Leave Application",
			"employee": employee,
			"leave_type": leave_type,
			"leave_category": category,
			"from_date": from_date,
			"to_date": to_date,
			"description": "E2E leave application",
			"leave_approver": leave_approver,
			"status": "Open",
		}
	)
	with _bypass_leave_access_check():
		doc.insert(ignore_permissions=True)
	frappe.db.commit()
	return {"name": doc.name, "status": doc.status}


@frappe.whitelist()
def set_leave_status(name, status):
	_reject_user_action("set_leave_status")
	_guard_e2e()
	doc = frappe.get_doc("Leave Application", name)
	session_emp = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name")
	if session_emp and session_emp == doc.employee:
		doc.status = status
		doc.save()
		if doc.docstatus == 0:
			doc.submit()
		frappe.db.commit()
		return doc.status

	with _bypass_leave_access_check():
		doc.status = status
		doc.flags.ignore_permissions = True
		doc.save(ignore_permissions=True)
		if doc.docstatus == 0:
			doc.submit()
	frappe.db.commit()
	return doc.status


@frappe.whitelist()
def create_expense_claim(
	employee=None,
	amount=1500,
	submit=0,
	vendor_override_reason=None,
	budget_override_reason=None,
	include_project=1,
):
	_reject_user_action("create_expense_claim")
	_guard_e2e()
	employee = employee or _cast_employee("employee")
	project = get_or_create_project_with_cost_center() if cint(include_project) else None
	claim = make_expense_claim(
		employee,
		project,
		amount=flt(amount),
		vendor_override_reason=vendor_override_reason,
		budget_override_reason=budget_override_reason,
	)
	if cint(submit):
		_apply_workflow(claim, "Submit")
		claim.reload()
	frappe.db.commit()
	return {
		"name": claim.name,
		"workflow_state": claim.get("workflow_state"),
		"pending_approver": claim.get("pending_approver"),
	}


@frappe.whitelist()
def workflow_action(doctype, name, action):
	_reject_user_action("workflow_action")
	_guard_e2e()
	doc = frappe.get_doc(doctype, name)
	_apply_workflow(doc, action)
	doc.reload()
	frappe.db.commit()
	return {
		"name": doc.name,
		"workflow_state": doc.get("workflow_state"),
		"docstatus": doc.docstatus,
		"pending_approver": doc.get("pending_approver"),
	}


@frappe.whitelist()
def escalate_document(doctype, name, escalation_reason="E2E escalation"):
	_reject_user_action("escalate_document")
	_guard_e2e()
	from volunteering.volunteering.approval_routing import escalate_document as _escalate

	_escalate(doctype, name, escalation_reason=escalation_reason)
	doc = frappe.get_doc(doctype, name)
	frappe.db.commit()
	return {
		"name": doc.name,
		"workflow_state": doc.get("workflow_state"),
		"pending_approver": doc.get("pending_approver"),
	}


@frappe.whitelist()
def get_approver_flags(doctype, name):
	_guard_e2e()
	from volunteering.volunteering.approval_routing import get_approver_action_flags

	return get_approver_action_flags(doctype, name)


@frappe.whitelist()
def seed_receipt_review(name, decision="verify", notes="E2E receipt review"):
	"""Exercise the real receipt-review service as the dedicated E2E reviewer."""
	_guard_e2e()
	from volunteering.volunteering.receipt_review import review_receipts

	previous_user = frappe.session.user
	try:
		frappe.set_user(PERSONAS["receipt_reviewer"]["email"])
		result = review_receipts(
			name,
			decision,
			notes,
		)
	finally:
		frappe.set_user(previous_user)
	frappe.db.commit()
	return result


@frappe.whitelist()
def create_employee_advance(employee=None, amount=2000, submit=0):
	_reject_user_action("create_employee_advance")
	_guard_e2e()
	employee = employee or _cast_employee("employee")
	company = frappe.db.get_value("Employee", employee, "company")
	doc = frappe.get_doc(
		{
			"doctype": "Employee Advance",
			"employee": employee,
			"company": company,
			"purpose": "E2E advance",
			"advance_amount": flt(amount),
			"posting_date": nowdate(),
		}
	)
	doc.flags.ignore_advance_eligibility = True
	doc.insert(ignore_permissions=True)
	if cint(submit):
		_apply_workflow(doc, "Submit")
		doc.reload()
	frappe.db.commit()
	return {"name": doc.name, "workflow_state": doc.get("workflow_state")}


@frappe.whitelist()
def set_advance_settlement(name, paid_amount=0, claimed_amount=0, status="Paid"):
	"""E2E-only: mark an advance paid/claimed without Payment Entry."""
	_guard_e2e()
	values = {
		"paid_amount": flt(paid_amount),
		"status": status,
	}
	if claimed_amount is not None:
		values["claimed_amount"] = flt(claimed_amount)
	frappe.db.set_value("Employee Advance", name, values, update_modified=False)
	frappe.db.commit()
	return True


@frappe.whitelist()
def seed_manager_paid_advance(employee=None, paid_amount=5000):
	"""E2E fixture: submitted, paid Employee Advance for manager-float tests."""
	_guard_e2e()
	employee = employee or _cast_employee("manager")
	paid_amount = flt(paid_amount)
	cleanup_employee_advances(employee)
	company = frappe.db.get_value("Employee", employee, "company")
	project = frappe.db.get_value("Project", {"project_name": E2E_PROJECT_NAME}, "name")
	doc = frappe.get_doc(
		{
			"doctype": "Employee Advance",
			"employee": employee,
			"company": company,
			"purpose": "E2E manager float fixture",
			"advance_amount": paid_amount,
			"posting_date": nowdate(),
			"intended_project": project,
			"advance_use": "Team expenses",
		}
	)
	doc.flags.ignore_advance_eligibility = True
	doc.insert(ignore_permissions=True)
	_apply_workflow(doc, "Submit")
	doc.reload()
	previous_user = frappe.session.user
	try:
		frappe.set_user(PERSONAS["director"]["email"])
		_apply_workflow(doc, "Approve")
		doc.reload()
	finally:
		frappe.set_user(previous_user)
	frappe.db.set_value(
		"Employee Advance",
		doc.name,
		{
			"paid_amount": flt(paid_amount),
			"claimed_amount": 0,
			"status": "Paid",
		},
		update_modified=False,
	)
	frappe.db.commit()
	return {"name": doc.name, "paid_amount": flt(paid_amount)}


@frappe.whitelist()
def seed_employee_paid_advance(employee=None, paid_amount=1500):
	"""E2E fixture: employee's own paid advance with open residual (no Payment Entry)."""
	_guard_e2e()
	employee = employee or _cast_employee("employee")
	paid_amount = flt(paid_amount)
	cleanup_employee_advances(employee)
	company = frappe.db.get_value("Employee", employee, "company")
	# Only Home advances block a manager-advance claim on a Home project.
	project = frappe.db.get_value("Project", {"project_name": E2E_PROJECT_NAME}, "name")
	doc = frappe.get_doc(
		{
			"doctype": "Employee Advance",
			"employee": employee,
			"company": company,
			"purpose": "E2E employee float fixture",
			"advance_amount": paid_amount,
			"posting_date": nowdate(),
			"intended_project": project,
		}
	)
	doc.flags.ignore_advance_eligibility = True
	doc.insert(ignore_permissions=True)
	frappe.db.set_value(
		"Employee Advance",
		doc.name,
		{
			"docstatus": 1,
			"workflow_state": "Approved",
			"paid_amount": flt(paid_amount),
			"claimed_amount": 0,
			"status": "Paid",
		},
		update_modified=False,
	)
	frappe.db.commit()
	return {"name": doc.name, "paid_amount": flt(paid_amount)}


@frappe.whitelist()
def seed_leave_application(
	employee=None,
	category="Normal",
	from_date=None,
	to_date=None,
	leave_type=None,
	leave_approver=None,
	submit=0,
):
	"""E2E fixture: create Leave Application (Open draft; approver submits separately)."""
	_guard_e2e()
	employee = employee or _cast_employee("employee")
	from_date = getdate(from_date or add_days(nowdate(), 5))
	to_date = getdate(to_date or from_date)
	leave_type = leave_type or PRIVILEGE_LEAVE
	doc = frappe.get_doc(
		{
			"doctype": "Leave Application",
			"employee": employee,
			"leave_type": leave_type,
			"leave_category": category,
			"from_date": from_date,
			"to_date": to_date,
			"description": "E2E leave application",
			"leave_approver": leave_approver,
			"status": "Open",
		}
	)
	with _bypass_leave_access_check():
		doc.insert(ignore_permissions=True)
	frappe.db.commit()
	return {"name": doc.name, "status": doc.status, "docstatus": doc.docstatus}


@frappe.whitelist()
def seed_set_leave_status(name, status):
	"""E2E fixture: set leave status and submit."""
	_guard_e2e()
	doc = frappe.get_doc("Leave Application", name)
	with _bypass_leave_access_check():
		doc.status = status
		doc.flags.ignore_permissions = True
		doc.save(ignore_permissions=True)
		if doc.docstatus == 0:
			doc.submit()
	frappe.db.commit()
	return {"name": doc.name, "status": doc.status, "docstatus": doc.docstatus}


@frappe.whitelist()
def seed_cancel_wfh(name):
	"""E2E fixture: cancel submitted Attendance Request (manager/HR)."""
	_guard_e2e()
	from volunteering.volunteering.attendance_request_permissions import (
		before_cancel_attendance_request,
	)

	doc = frappe.get_doc("Attendance Request", name)
	if doc.docstatus == 1:
		before_cancel_attendance_request(doc)
		doc.flags.ignore_permissions = True
		frappe.flags.ignore_permissions = True
		try:
			doc.cancel()
		finally:
			frappe.flags.ignore_permissions = False
	frappe.db.commit()
	return {"name": doc.name, "docstatus": doc.docstatus}


@frappe.whitelist()
def try_submit_attendance_request(name):
	"""E2E fixture: attempt submit; returns ok/error instead of raising."""
	_guard_e2e()
	try:
		doc = frappe.get_doc("Attendance Request", name)
		if doc.docstatus == 0:
			doc.submit()
		frappe.db.commit()
		return {"ok": True, "data": {"name": doc.name, "docstatus": doc.docstatus}}
	except Exception as exc:
		frappe.db.rollback()
		return {"ok": False, "error": _exc_message(exc)}


@frappe.whitelist()
def seed_submit_attendance_request(name):
	"""E2E fixture: submit a saved Attendance Request (manager approval)."""
	_guard_e2e()
	doc = frappe.get_doc("Attendance Request", name)
	if doc.docstatus == 0:
		doc.submit()
	frappe.db.commit()
	return {"name": doc.name, "docstatus": doc.docstatus}


@frappe.whitelist()
def seed_approve_regularization(name):
	"""E2E fixture: approve Attendance Regularization Request."""
	_guard_e2e()
	doc = frappe.get_doc("Attendance Regularization Request", name)
	doc.approve_request()
	frappe.db.commit()
	return {"name": doc.name, "status": doc.status}


@frappe.whitelist()
def seed_reject_regularization(name):
	"""E2E fixture: reject Attendance Regularization Request."""
	_guard_e2e()
	doc = frappe.get_doc("Attendance Regularization Request", name)
	doc.reject_request()
	frappe.db.commit()
	return {"name": doc.name, "status": doc.status}


@frappe.whitelist()
def seed_manager_note(employee, note_type="Appreciation", content="E2E note"):
	"""E2E fixture: create Manager Note."""
	_guard_e2e()
	doc = frappe.get_doc(
		{
			"doctype": "Manager Note",
			"employee": employee,
			"note_type": note_type,
			"content": content,
		}
	)
	doc.insert(ignore_permissions=True)
	frappe.db.commit()
	return {"name": doc.name, "note_type": doc.note_type}


@frappe.whitelist()
def seed_mark_dwl_reviewed(name, manager_remarks="Reviewed in E2E"):
	"""E2E fixture: manager marks Daily Work Log reviewed."""
	_guard_e2e()
	doc = frappe.get_doc("Daily Work Log", name)
	doc.mark_as_reviewed(manager_remarks)
	frappe.db.commit()
	return {"name": doc.name, "status": doc.status}


@frappe.whitelist()
def seed_cancel_dwl(name):
	"""E2E fixture: cancel submitted Daily Work Log."""
	_guard_e2e()
	doc = frappe.get_doc("Daily Work Log", name)
	if doc.docstatus == 1:
		doc.flags.ignore_permissions = True
		doc.cancel()
	frappe.db.commit()
	return {"name": doc.name, "docstatus": doc.docstatus}


@frappe.whitelist()
def seed_expense_claim(
	employee=None,
	amount=1500,
	reimbursement_source=None,
	submit=1,
):
	"""E2E fixture: expense claim with optional manager-float reimbursement source."""
	_guard_e2e()
	employee = employee or _cast_employee("employee")
	project = frappe.db.get_value("Project", {"project_name": E2E_PROJECT_NAME}, "name")
	if not project:
		frappe.throw(_("E2E project not found — run ensure_fixtures / globalSetup first."))
	claim = make_expense_claim(employee, project, amount=flt(amount))
	if reimbursement_source:
		claim.reimbursement_source = reimbursement_source
	elif frappe.db.has_column("Expense Claim", "reimbursement_source"):
		claim.reimbursement_source = "Out of Pocket"
	if claim.get("reimbursement_source") == "Manager Advance":
		from volunteering.volunteering.manager_float_service import sync_manager_float_holder

		sync_manager_float_holder(claim)
	claim.save(ignore_permissions=True)
	if cint(submit):
		_apply_workflow(claim, "Submit")
		claim.reload()
	frappe.db.commit()
	return {
		"name": claim.name,
		"workflow_state": claim.get("workflow_state"),
		"pending_approver": claim.get("pending_approver"),
		"reimbursement_source": claim.get("reimbursement_source"),
		"manager_float_holder": claim.get("manager_float_holder"),
	}


@frappe.whitelist()
def seed_workflow_action(doctype, name, action, budget_override_reason=None, as_user=None):
	"""E2E fixture: apply workflow (e.g. Approve) as pending approver."""
	_guard_e2e()
	doc = frappe.get_doc(doctype, name)
	if budget_override_reason and doctype == "Expense Claim":
		doc.budget_override_reason = budget_override_reason
		doc.save(ignore_permissions=True)

	actor = as_user or doc.get("pending_approver")
	if not actor:
		frappe.throw(_("No pending approver on {0} {1}.").format(doctype, name))
	if not frappe.db.exists("User", actor):
		frappe.throw(_("Pending approver {0} is not a User.").format(actor))
	prev_user = frappe.session.user
	if actor:
		frappe.set_user(actor)
	try:
		doc = frappe.get_doc(doctype, name)
		if budget_override_reason and doctype == "Expense Claim":
			doc.budget_override_reason = budget_override_reason
		_apply_workflow(doc, action)
		doc.reload()
		frappe.db.commit()
	finally:
		frappe.set_user(prev_user)
	return {
		"name": doc.name,
		"workflow_state": doc.get("workflow_state"),
		"docstatus": doc.docstatus,
		"manager_float_advance": doc.get("manager_float_advance"),
		"total_amount_reimbursed": flt(doc.get("total_amount_reimbursed")),
	}


@frappe.whitelist()
def seed_escalate_document(doctype, name, escalation_reason=None, as_user=None):
	"""E2E fixture: escalate as pending approver (e.g. manager without float)."""
	_guard_e2e()
	doc = frappe.get_doc(doctype, name)
	actor = as_user or doc.get("pending_approver")
	if not actor:
		frappe.throw(_("No pending approver on {0} {1}.").format(doctype, name))
	if not frappe.db.exists("User", actor):
		frappe.throw(_("Pending approver {0} is not a User.").format(actor))
	reason = (escalation_reason or "E2E escalation").strip()
	prev_user = frappe.session.user
	frappe.set_user(actor)
	try:
		from volunteering.volunteering.approval_routing import escalate_document

		escalate_document(doctype, name, escalation_reason=reason)
		doc.reload()
		frappe.db.commit()
	finally:
		frappe.set_user(prev_user)
	return {
		"name": doc.name,
		"workflow_state": doc.get("workflow_state"),
		"pending_approver": doc.get("pending_approver"),
	}


@frappe.whitelist()
def create_purchase_order(amount=1500, submit=0):
	_reject_user_action("create_purchase_order")
	_guard_e2e()
	project = get_or_create_project_with_cost_center()
	with _allow_account_read():
		po = make_purchase_order(project, amount=flt(amount))
	if cint(submit):
		_apply_workflow(po, "Submit")
		po.reload()
	frappe.db.commit()
	return {"name": po.name, "workflow_state": po.get("workflow_state")}


@frappe.whitelist()
def create_purchase_invoice(po_name=None, amount=1500, submit=0):
	"""Create a PI. Omit po_name to hit the 'must link PO' rule on submit."""
	_reject_user_action("create_purchase_invoice")
	_guard_e2e()
	project = get_or_create_project_with_cost_center()
	with _skip_doc_perm_checks(), _allow_buying_read():
		if po_name:
			pi = make_purchase_invoice_from_po(po_name)
		else:
			pi = make_purchase_invoice(project, amount=flt(amount), purchase_order=None)
	if cint(submit):
		_apply_workflow(pi, "Submit")
		pi.reload()
	frappe.db.commit()
	return {
		"name": pi.name,
		"workflow_state": pi.get("workflow_state"),
		"docstatus": pi.docstatus,
		"outstanding_amount": flt(pi.get("outstanding_amount")),
	}


@frappe.whitelist()
def try_create_purchase_invoice(**kwargs):
	_guard_e2e()
	try:
		return {"ok": True, "data": create_purchase_invoice(**_strip_rpc_kwargs(kwargs))}
	except Exception as exc:
		frappe.db.rollback()
		return {"ok": False, "error": _exc_message(exc)}


@frappe.whitelist()
def create_supplier_payment_entry(reference_doctype, reference_name, submit=0):
	_reject_user_action("create_supplier_payment_entry")
	_guard_e2e()
	roles = set(frappe.get_roles())
	if not roles.intersection({"Accounts Manager", "Accounts User", "System Manager"}):
		frappe.throw(
			_("Only Accounts can create vendor Payment Entries."),
			frappe.PermissionError,
		)
	with _skip_doc_perm_checks(), _allow_buying_read():
		pe = make_supplier_payment_entry(reference_doctype, reference_name)
	if cint(submit):
		pe.flags.ignore_permissions = True
		with _skip_doc_perm_checks(), _allow_buying_read():
			pe.submit()
		pe.reload()
	frappe.db.commit()
	return {
		"name": pe.name,
		"docstatus": pe.docstatus,
		"party_type": pe.party_type,
		"paid_amount": flt(pe.paid_amount),
	}


@frappe.whitelist()
def try_create_supplier_payment_entry(**kwargs):
	_guard_e2e()
	try:
		return {
			"ok": True,
			"data": create_supplier_payment_entry(**_strip_rpc_kwargs(kwargs)),
		}
	except Exception as exc:
		frappe.db.rollback()
		return {"ok": False, "error": _exc_message(exc)}


@frappe.whitelist()
def mark_invoice_paid_outside(name, remarks="E2E paid outside"):
	_reject_user_action("mark_invoice_paid_outside")
	_guard_e2e()
	from volunteering.volunteering.reimbursement_controls import (
		mark_purchase_invoice_paid_outside,
	)

	roles = set(frappe.get_roles())
	if not roles.intersection({"Accounts Manager", "Accounts User", "System Manager"}):
		frappe.throw(_("Only Accounts can mark invoices paid outside the system."), frappe.PermissionError)

	with _skip_doc_perm_checks(), _allow_buying_read():
		pe_name = mark_purchase_invoice_paid_outside(name, remarks=remarks)
	frappe.db.commit()
	return {"payment_entry": pe_name}


@frappe.whitelist()
def try_mark_invoice_paid_outside(**kwargs):
	_guard_e2e()
	try:
		return {"ok": True, "data": mark_invoice_paid_outside(**_strip_rpc_kwargs(kwargs))}
	except Exception as exc:
		frappe.db.rollback()
		return {"ok": False, "error": _exc_message(exc)}


@frappe.whitelist()
def set_single_setting(doctype, field, value):
	_guard_e2e()
	frappe.db.set_single_value(doctype, field, value)
	frappe.db.commit()
	return True


@frappe.whitelist()
def get_doc_field(doctype, name, field):
	_guard_e2e()
	return frappe.db.get_value(doctype, name, field)


@frappe.whitelist()
def set_employee_field(employee, field, value):
	_guard_e2e()
	frappe.db.set_value("Employee", employee, field, value)
	frappe.db.commit()
	return True


@frappe.whitelist()
def create_manager_note(employee, note_type="Appreciation", content="E2E note"):
	_reject_user_action("create_manager_note")
	_guard_e2e()
	doc = frappe.get_doc(
		{
			"doctype": "Manager Note",
			"employee": employee,
			"note_type": note_type,
			"content": content,
		}
	)
	doc.insert(ignore_permissions=True)
	frappe.db.commit()
	return doc.name


@frappe.whitelist()
def set_employee_reports_to(employee, reports_to):
	_guard_e2e()
	doc = frappe.get_doc("Employee", employee)
	doc.reports_to = reports_to or None
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	return frappe.db.get_value("Employee", employee, "leave_approver")


@frappe.whitelist()
def create_regularization(employee, attendance_date, requested_status="Present", reason="E2E regularization"):
	_reject_user_action("create_regularization")
	_guard_e2e()
	doc = frappe.get_doc(
		{
			"doctype": "Attendance Regularization Request",
			"employee": employee,
			"attendance_date": getdate(attendance_date),
			"requested_status": requested_status,
			"reason": reason,
			"status": "Open",
		}
	)
	doc.insert(ignore_permissions=True)
	frappe.db.commit()
	return {"name": doc.name, "status": doc.status}


@frappe.whitelist()
def approve_regularization(name):
	_reject_user_action("approve_regularization")
	_guard_e2e()
	doc = frappe.get_doc("Attendance Regularization Request", name)
	doc.approve_request()
	frappe.db.commit()
	return doc.status


@frappe.whitelist()
def reject_regularization(name):
	_reject_user_action("reject_regularization")
	_guard_e2e()
	doc = frappe.get_doc("Attendance Regularization Request", name)
	doc.reject_request()
	frappe.db.commit()
	return doc.status


@frappe.whitelist()
def cancel_wfh(name):
	_reject_user_action("cancel_wfh")
	_guard_e2e()
	from volunteering.volunteering.attendance_request_permissions import (
		before_cancel_attendance_request,
	)

	doc = frappe.get_doc("Attendance Request", name)
	if doc.docstatus == 1:
		before_cancel_attendance_request(doc)
		doc.flags.ignore_permissions = True
		frappe.flags.ignore_permissions = True
		try:
			doc.cancel()
		finally:
			frappe.flags.ignore_permissions = False
	frappe.db.commit()
	return doc.docstatus


@frappe.whitelist()
def try_create_dwl(**kwargs):
	"""Same as create_dwl but returns {ok, error} instead of throwing."""
	_guard_e2e()
	try:
		return {"ok": True, "data": create_dwl(**_strip_rpc_kwargs(kwargs))}
	except Exception as exc:
		frappe.db.rollback()
		return {"ok": False, "error": _exc_message(exc)}


@frappe.whitelist()
def try_create_leave(**kwargs):
	_guard_e2e()
	try:
		return {"ok": True, "data": create_leave_application(**_strip_rpc_kwargs(kwargs))}
	except Exception as exc:
		frappe.db.rollback()
		return {"ok": False, "error": _exc_message(exc)}


@frappe.whitelist()
def try_create_advance(**kwargs):
	_guard_e2e()
	try:
		return {"ok": True, "data": create_employee_advance(**_strip_rpc_kwargs(kwargs))}
	except Exception as exc:
		frappe.db.rollback()
		return {"ok": False, "error": _exc_message(exc)}


@frappe.whitelist()
def try_create_expense_claim(**kwargs):
	_guard_e2e()
	try:
		return {"ok": True, "data": create_expense_claim(**_strip_rpc_kwargs(kwargs))}
	except Exception as exc:
		frappe.db.rollback()
		return {"ok": False, "error": _exc_message(exc)}


@frappe.whitelist()
def try_seed_expense_claim(**kwargs):
	"""E2E fixture: seed_expense_claim that returns ok/error instead of raising."""
	_guard_e2e()
	try:
		return {"ok": True, "data": seed_expense_claim(**_strip_rpc_kwargs(kwargs))}
	except Exception as exc:
		frappe.db.rollback()
		return {"ok": False, "error": _exc_message(exc)}


@frappe.whitelist()
def try_workflow_action(doctype, name, action):
	_guard_e2e()
	try:
		return {"ok": True, "data": workflow_action(doctype, name, action)}
	except Exception as exc:
		frappe.db.rollback()
		return {"ok": False, "error": _exc_message(exc)}


@frappe.whitelist()
def preview_work_log_digest():
	_guard_e2e()
	from volunteering.volunteering.api.attendance_digest import preview_work_log_digest

	return preview_work_log_digest()


@frappe.whitelist()
def set_project_budget(
	project,
	allocated_amount,
	department=None,
	project_control="Warn Only",
	account_control="No Control",
	account_budgets=None,
):
	_guard_e2e()
	account_budgets = frappe.parse_json(account_budgets) if account_budgets else None
	configure_project_budget(
		project,
		flt(allocated_amount),
		project_control=project_control,
		account_control=account_control,
		account_budgets=account_budgets,
	)
	frappe.db.commit()
	return True
