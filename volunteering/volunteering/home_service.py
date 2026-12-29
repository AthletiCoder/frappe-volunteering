# Copyright (c) 2026, Vadiraj Tirtha Das and contributors
# For license information, please see license.txt

"""Role-aware Home payload for the volunteering SPA."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt, format_datetime, formatdate

from volunteering.volunteering.authority import get_employee_for_user, get_grade_for_user, user_has_board_of_directors
from volunteering.volunteering.desk_routes import desk_route
from volunteering.volunteering.employee_advance_controls import (
	SETTLED_STATUSES,
	advance_residual_amount,
)
from volunteering.volunteering.expense_claim_portal import can_file_expense_claim_for_others
from volunteering.volunteering.employee_requirements import LEAVE_OFF_MESSAGE, leave_applies
from volunteering.volunteering.home_access import classify_home_access
from volunteering.volunteering.home_cutover import home_project_filter, is_home_advance, is_home_project
from volunteering.volunteering.portal_app import current_build
from volunteering.volunteering.salary_payments_portal import ROUTE as SALARY_PAYMENTS_ROUTE, salaries_to_pay
from volunteering.volunteering.legacy_transactions import ROUTE as LEGACY_TRANSACTIONS_ROUTE, can_access as can_open_legacy
from volunteering.volunteering.workspace_setup import get_latest_ngo_event

HOME_URL = "/volunteering/home"
TODOS_URL = "/volunteering/todos"
ADVANCES_URL = "/volunteering/advances"
TEAM_URL = "/volunteering/team"
BUDGET_HEALTH_URL = "/volunteering/budget-health"
INBOX_CAP = 12
HELP_URL = "/help"

PERSONA_GREETING = {
	"employee": _("What do you need to do?"),
	"manager": _("Needs you first, then your own work."),
	"accounts": _("Pay and reconcile. Self-service is below."),
	"hr": _("People ops first."),
	"coordinator": _("Campaign snapshot, then your own work."),
	"admin": _("Organisation home."),
	"volunteer": _("No staff actions are assigned to your account."),
}


@frappe.whitelist()
def get_home_payload():
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Log in to open Home."), frappe.PermissionError)

	roles = frappe.get_roles(user)
	from volunteering.volunteering.collaboration_access import has_web_chat_access
	employee = get_employee_for_user(user)
	grade = get_grade_for_user(user)
	flags = classify_home_access(roles, bool(employee), grade)
	flags["show_chat"] = has_web_chat_access(user)
	# Administrator is the Frappe superuser even when its effective role list is
	# unusual. Keep the two management areas independently permissioned.
	flags["show_hr_management"] = user == "Administrator" or bool(
		{"HR Manager", "HR User"}.intersection(roles)
	)
	flags["show_system_management"] = user == "Administrator" or "System Manager" in roles
	flags["show_projects"] = flags["allowed"] and bool(frappe.has_permission("Project", "read"))
	from volunteering.volunteering.project_workspace import can_propose_project, is_project_manager

	flags["can_create_projects"] = flags["allowed"] and can_propose_project()
	flags["can_review_projects"] = flags["allowed"] and is_project_manager()
	flags["show_member_projects"] = _show_member_projects(
		user, employee, roles, flags["can_review_projects"]
	)
	flags["can_file_expense_claim_for_others"] = bool(
		flags["allowed"]
		and employee
		and can_file_expense_claim_for_others()
		and frappe.db.get_value("Employee", employee, "status") == "Active"
	)
	flags["has_team"] = bool(
		flags["allowed"]
		and employee
		and frappe.db.exists("Employee", {"reports_to": employee, "status": "Active"})
	)
	from volunteering.volunteering.approval_history import has_recorded_approval

	flags["show_approval_history"] = bool(
		flags["allowed"] and (
			flags["has_team"] or "Expense Approver" in roles or user_has_board_of_directors(user)
			or user == "Administrator" or has_recorded_approval(user)
		)
	)
	from volunteering.volunteering.hr_policy import is_policy_manager
	flags["show_approver_inbox"] = flags["show_approver_inbox"] or flags["has_team"] or is_policy_manager(user)
	full_name = frappe.db.get_value("User", user, "full_name") or user

	if not flags["allowed"]:
		return {
			"allowed": False,
			"persona": flags["persona"],
			"full_name": full_name,
			"portal_build": current_build(),
			"greeting": PERSONA_GREETING["volunteer"],
			"help_url": HELP_URL,
			"nav": {
				"home": True,
				"advances": False,
				"team": False,
				"volunteering": False,
				"budget_health": False,
			},
			"inbox": [],
			"waiting": [],
			"waiting_count": 0,
			"resume": [],
			"todos": [],
			"todo_count": 0,
			"accounts_queues": [],
			"actions": {
				"time": [],
				"money": [],
				"team": [],
				"projects": [],
				"accounts": [],
				"organisation": [],
				"hr_management": [],
				"system_management": [],
			"purchasing": [],
			},
			"status": [],
			"member_projects": [],
			"programs": None,
			"people": [],
			"admin": [],
			"flags": flags,
		}

	inbox = _approver_inbox(user, employee) if flags["show_approver_inbox"] else []
	accounts_queues = _accounts_queues() if flags["show_accounts"] else []
	# Screens stay the same when HR turns leave off; the client explains it on use.
	flags["leave_applicable"] = leave_applies(employee)
	flags["leave_off_message"] = "" if flags["leave_applicable"] else _(LEAVE_OFF_MESSAGE)
	pending = _own_pending(employee)
	status = _status_rows(pending)
	waiting = _compose_waiting(inbox, accounts_queues)
	if flags["show_chat"]:
		from volunteering.volunteering.collaboration import get_home_summary
		summary = get_home_summary()
		if summary["due"]:
			waiting.append({"doctype": "Collaboration Item", "title": _("Your collaboration work"),
				"subtitle": _("{0} actions need attention").format(summary["due"]),
				"route": "/volunteering/collaboration?view=work", "bucket": "review"})
		if summary["unread"]:
			waiting.append({"doctype": "Collaboration Entry", "title": _("Unread conversations"),
				"subtitle": _("{0} unread updates").format(summary["unread"]),
				"route": "/volunteering/collaboration", "bucket": "review"})
	resume = _employee_draft_todos(employee)
	# Legacy alias: todos = waiting only (no status aggregates / drafts).
	todos = waiting
	payload = {
		"allowed": True,
		"persona": flags["persona"],
		"full_name": full_name,
		"portal_build": current_build(),
		"employee": employee,
		"greeting": PERSONA_GREETING.get(flags["persona"], PERSONA_GREETING["employee"]),
		"help_url": HELP_URL,
		"nav": {
			"home": True,
			"advances": flags["show_advances"],
			"team": flags["has_team"],
			"volunteering": flags["show_programs"],
			"budget_health": flags["show_budget_health"],
			"projects": flags["show_projects"],
		},
		"inbox": inbox,
		"waiting": waiting,
		"waiting_count": len(waiting),
		"resume": resume,
		"todos": todos,
		"todo_count": len(waiting),
		"accounts_queues": accounts_queues,
		"actions": {
			"time": _time_actions(pending) if flags["show_time"] else [],
			"money": _money_actions(pending) if flags["show_money"] else [],
			"team": _team_actions(include_team=flags["has_team"]) if flags["has_team"] or flags["show_hr_management"] or flags["show_system_management"] else [],
			"projects": _project_actions(flags),
			"accounts": _accounts_actions(user),
			"organisation": _organisation_actions(),
			"hr_management": _hr_management_actions(roles, flags["show_hr_management"]),
			"system_management": (_system_management_actions() if flags["show_system_management"] else []),
			"purchasing": _purchasing_actions(user, employee),
			"collaboration": ([{"id": "chat", "label": _("Chat & workspaces"),
				"hint": _("Conversations, shared tasks, events, lists and progress."),
				"route": "/volunteering/collaboration"}, {"id": "collaboration_work", "label": _("My collaboration work"),
				"hint": _("Your actions and upcoming events across workspaces."),
				"route": "/volunteering/collaboration?view=work"}] if flags["show_chat"] else []),
		},
		"status": status,
		"member_projects": _member_project_cards(user, employee) if flags["show_member_projects"] else [],
		"programs": _programs_block() if flags["show_programs"] else None,
		"people": _people_links() if flags["show_people"] else [],
		"admin": _admin_links() if flags["show_admin"] else [],
		"flags": flags,
	}
	return payload


def _show_member_projects(user, employee, roles, can_review_projects):
	"""Personal active projects come first for every linked employee, at every level."""
	return bool(employee)


def _member_project_cards(user, employee):
	"""Basic details of active, spendable member projects; never financial data."""
	company = frappe.db.get_value("Employee", employee, "company")
	project_names = frappe.get_all(
		"Project Participant",
		filters={"user": user, "parenttype": "Project", "parentfield": "project_participants"},
		pluck="parent",
		limit_page_length=0,
	)
	if not company or not project_names:
		return []
	projects = frappe.get_list(
		"Project",
		filters={
			"name": ["in", list(set(project_names))],
			"company": company,
			"project_setup_version": [">", 0],
			"is_archived": 0,
			"operational_status": "Active",
		},
		fields=[
			"name", "project_name", "project_purpose", "project_type", "operational_status",
			"expected_start_date", "expected_end_date",
		],
		limit_page_length=0,
	)
	if not projects:
		return []
	project_ids = [project.name for project in projects]
	# Budget status is a finance-level field; use it only to decide whether the
	# action is available. Do not include it in the employee-facing response.
	budget_statuses = {
		row.name: row.budget_status
		for row in frappe.get_all(
			"Project", filters={"name": ["in", project_ids]},
			fields=["name", "budget_status"], limit_page_length=0,
		)
	}
	active_labels = set(
		frappe.get_all(
			"Project Account Budget",
			filters={
				"parent": ["in", project_ids],
				"parenttype": "Project",
				"parentfield": "account_budgets",
				"is_active": 1,
			},
			pluck="parent",
			limit_page_length=0,
		)
	)
	cards = []
	can_place_purchase_order = not user_has_board_of_directors(user)
	for project in projects:
		if project.operational_status != "Active" or budget_statuses.get(project.name) == "Closed":
			continue
		cards.append(
			{
				"name": project.name,
				"project_name": project.project_name or project.name,
				"purpose": project.project_purpose or "",
				"project_type": project.project_type or "",
				"status": project.operational_status or "Planned",
				"starts_on": project.expected_start_date,
				"ends_on": project.expected_end_date,
				"can_submit_expense": project.name in active_labels,
				"can_request_advance": True,
				"can_place_purchase_order": can_place_purchase_order,
			}
		)
	return sorted(cards, key=lambda card: card["project_name"].casefold())


def _hr_management_actions(roles, show_employees=True):
	from volunteering.volunteering.hr_policy import is_policy_manager
	from volunteering.volunteering.hr_resources import is_payroll_manager
	from volunteering.volunteering.people_management import can_manage_employee_settings

	actions = [
		{
			"id": "manage_employees",
			"label": _("Employees"),
			"hint": _("Add employees and maintain reporting, grade and employment details."),
			"route": "/volunteering/hr-management",
		}
	] if show_employees else []
	if can_manage_employee_settings():
		actions.append({
			"id": "employee_settings",
			"label": _("Departments, grades and designations"),
			"hint": _("Manage departments, designations, grades and employment types."),
			"route": "/volunteering/hr-management/employee-settings",
		})
	if is_payroll_manager():
		actions.append({
			"id": "payroll", "label": _("Payroll"),
			"hint": _("Manage payroll profiles, preview calculations and map deductions to ledgers."),
			"route": "/volunteering/hr-management/payroll",
		})
	if is_policy_manager():
		actions.append({
			"id": "hr_attendance", "label": _("Attendance calendar"),
			"hint": _("See employees’ attendance and work logs and correct attendance from the calendar."),
			"route": "/volunteering/hr-management/attendance",
		})
		actions.append({
			"id": "leave_taken", "label": _("Leave taken"),
			"hint": _("See how many days of leave an employee took in a date range."),
			"route": "/volunteering/hr-management/leave-taken",
		})
	if show_employees and is_policy_manager(): actions.append({"id": "hr_policy", "label": _("HR policy and leave balances"), "hint": _("Publish dated rules and authorise reasoned adjustments."), "route": "/volunteering/time-leave?view=policy"})
	if "HR Manager" in roles:
		actions.append({
			"id": "employee_bank_details", "label": _("Employee bank details"),
			"hint": _("Enter an employee's reimbursement bank details with proof. They take effect at once."),
			"route": "/volunteering/bank-account?enter=1",
		})
		actions.append(_expense_claim_limits_action())
	return actions


def _expense_claim_limits_action():
	return {
		"id": "expense_approval_limits",
		"label": _("Expense and advance limits"),
		"hint": _("Set limits by grade and review past changes and supporting documents."),
		"route": "/volunteering/expense-approval-limits",
	}


def _system_management_actions():
	return [
		{"id": "hr_policy", "label": _("HR policy and leave balances"), "hint": _("Publish dated rules and authorise reasoned adjustments."), "route": "/volunteering/time-leave?view=policy"},
		{
			"id": "manage_users",
			"label": _("Users and roles"),
			"hint": _("Create login accounts, enable or disable access, and assign roles."),
			"route": "/volunteering/system-management",
		},
		{
			"id": "fiscal_years",
			"label": _("Fiscal years"),
			"hint": _("Keep prior and current accounting years available for posting."),
			"route": "/volunteering/fiscal-years",
		},
	]


def _organisation_actions():
	return [
		{
			"id": "office_addresses",
			"label": _("Office addresses"),
			"hint": _("View Sevamrita's current office, billing and correspondence addresses."),
			"route": "/volunteering/office-addresses",
		}
	]


def _team_actions(include_team=True):
	actions = []
	if include_team:
		actions.append({
			"id": "my_team",
			"label": _("My team"),
			"hint": _("Direct reports, attendance context and advance status."),
			"route": TEAM_URL,
		})
	from volunteering.volunteering.hr_policy import is_policy_manager
	if include_team or is_policy_manager():
		actions.append({
			"id": "time_leave_review", "label": _("Leave and attendance requests"),
			"hint": _("Review leave, weekly-off swaps, compensatory credit and attendance requests."),
			"route": "/volunteering/time-leave?view=team",
		})
	actions.append({
		"id": "work_log_review",
		"label": _("Work log review"),
		"hint": _("Review daily work from your team."),
		"route": "/volunteering/work-logs?view=team",
	})
	return actions


def _purchasing_actions(user, employee):
	from volunteering.volunteering.purchase_followups import DOCTYPE, MANAGER

	roles = set(frappe.get_roles(user))
	links = []
	if employee or user == "Administrator":
		links.append({"id": "my_purchase_requests", "label": _("My purchase requests"), "hint": _("Raise a purchase request and track only the orders you submitted."), "route": "/volunteering/vendor-purchases"})
		can_review = user == "Administrator" or "Expense Approver" in roles or user_has_board_of_directors(user) or bool(
			frappe.db.exists("Employee", {"reports_to": employee, "status": "Active"}) if employee else False
		) or bool(frappe.db.exists("Purchase Order", {"pending_approver": user, "workflow_state": "Pending Approval", "home_purchase_request_key": ["is", "set"]})) or bool(
			frappe.db.exists("DocType", DOCTYPE) and frappe.db.exists(DOCTYPE, {"approver": user, "status": MANAGER})
		)
		if can_review:
			links.append({"id": "purchase_approvals", "label": _("Purchase approvals"), "hint": _("Review assigned orders, supplier bills and advance requests."), "route": "/volunteering/purchase-approvals"})
	if user == "Administrator" or {"Accounts User", "Accounts Manager"}.intersection(roles):
		links.append({"id": "approved_purchases", "label": _("Approved purchases — Accounts"), "hint": _("Process approved orders, supplier advances, deliveries, bills and payments."), "route": "/volunteering/purchase-accounts"})
	return links


def _accounts_actions(user):
	roles = set(frappe.get_roles(user))
	is_manager = user == "Administrator" or "Accounts Manager" in roles
	if not is_manager and "Accounts User" not in roles:
		return []
	links = [
		{
			"id": "advance_disbursement",
			"label": _("Disburse approved advances"),
			"hint": _("Review approved requests and record their Payment Entries."),
			"route": "/volunteering/advance-workflow?view=disbursement",
		},
		{
			"id": "advance_returns",
			"label": _("Record unused advance returns"),
			"hint": _("After receiving the funds, settle the unused balance against the advance."),
			"route": "/volunteering/advance-workflow?view=return",
		},
		{
			"id": "chart_of_accounts",
			"label": _("Chart of Accounts"),
			"hint": _("View each account's dated ledger; Accounts Managers can also manage the chart."),
			"route": "/volunteering/chart-of-accounts",
		},
		{
			"id": "payment_setup",
			"label": _("Payment modes and bank accounts"),
			"hint": _("Payment modes, the cash limit and the organisation's own bank accounts."),
			"route": "/volunteering/payment-setup",
		},
	]
	if not is_manager:
		return links
	manager_links = [
		*links,
		{
			"id": "donations",
			"label": _("Register donations"),
			"hint": _("Save donors, post received donations and issue signed acknowledgement receipts."),
			"route": "/volunteering/donations",
		},
		{
			"id": "salary_payments",
			"label": _("Salary payments"),
			"hint": _("See the salaries still to be paid and record each payment."),
			"route": SALARY_PAYMENTS_ROUTE,
		},
		_expense_claim_limits_action(),
		{
			"id": "opening_balances",
			"label": _("Opening balances"),
			"hint": _("Record each ledger's starting amount at the beginning of the financial year."),
			"route": "/volunteering/opening-balances",
		},
		{
			"id": "bank_account",
			"label": _("Employee bank accounts"),
			"hint": _("See every employee's bank details and approve, return or reject new ones."),
			"route": "/volunteering/bank-account?queue=1",
		},
		{
			"id": "project_account_mapping",
			"label": _("Map project expense labels"),
			"hint": _("Assign ledger accounts to the labels and budgets approved by Projects Managers."),
			"route": "/volunteering/project-account-mapping",
		},
	]
	if can_open_legacy(user):
		manager_links.append({
			"id": "legacy_transactions",
			"label": _("Historical transactions"),
			"hint": _("Record past expenditures and their bills."),
			"route": LEGACY_TRANSACTIONS_ROUTE,
		})
	return manager_links


def _project_actions(flags):
	if not flags.get("show_projects"):
		return []
	links = [
		{
			"id": "approved_projects",
			"label": _("Approved projects"),
			"hint": _("View approved projects and filter them by their current status."),
			"route": "/volunteering/projects?view=approved",
		}
	]
	if flags.get("can_create_projects"):
		links = [
			{
				"id": "create_project",
				"label": _("Propose a project"),
				"hint": _("Prepare scope, membership and budgets for one Projects Manager to approve."),
				"route": "/volunteering/projects?new=1",
			},
			links[0],
			{
				"id": "my_project_requests",
				"label": _("Your proposals and change requests"),
				"hint": _("Continue drafts and track proposals or changes you submitted."),
				"route": "/volunteering/projects?view=mine",
			},
		]
	if flags.get("can_review_projects"):
		links.append(
			{
				"id": "review_project_proposals",
				"label": _("Review pending proposals"),
				"hint": _("Open the dedicated queue of project requests awaiting review."),
				"route": "/volunteering/project-proposals/review",
			}
		)
	return links


def _compose_waiting(inbox, accounts_queues):
	"""Decisions and pay queues only — Home triage, oldest review first."""
	waiting = []
	for item in inbox or []:
		waiting.append({**item, "bucket": "review"})
	waiting.sort(key=lambda row: row.get("modified") or row.get("raised_at") or "")
	for queue in accounts_queues or []:
		count = queue.get("count") or 0
		if not count:
			continue
		waiting.append(
			{
				"id": f"queue::{queue['id']}",
				"kind": _("Pay"),
				"title": queue["label"],
				"subtitle": _("{0} waiting").format(count),
				"route": queue["route"],
				"count": count,
				"bucket": "pay",
				"modified": "",
			}
		)
	return waiting


def _compose_todos(inbox, accounts_queues, status=None, employee=None):
	"""Deprecated combiner kept for callers; prefer _compose_waiting + drafts."""
	todos = _compose_waiting(inbox, accounts_queues)
	todos.extend(_employee_draft_todos(employee))
	for row in status or []:
		count = row.get("count") or 0
		if not count:
			continue
		todos.append(
			{
				"id": f"status::{row['id']}",
				"kind": _("Yours"),
				"title": row["label"],
				"subtitle": _("{0} open").format(count),
				"route": row["route"],
				"count": count,
				"bucket": "yours",
				"modified": "",
			}
		)
	return todos


RESUMABLE_STATES = ("Draft", "Receipt Correction Required")


def _date_label(value):
	return formatdate(value, "d MMM yyyy") if value else ""


def _date_range(start, end):
	"""'15 Sep 2026' for one day, '15 Sep 2026 – 17 Sep 2026' for a span."""
	if not end or str(end) == str(start):
		return _date_label(start)
	return f"{_date_label(start)} – {_date_label(end)}"


def _employee_draft_todos(employee):
	"""Individual draft advances / claims with raised-on timestamp."""
	if not employee:
		return []
	todos = []
	for doctype, kind, amount_field in (
		("Employee Advance", _("Advance"), "advance_amount"),
		("Expense Claim", _("Claim"), "total_claimed_amount"),
	):
		if not frappe.db.exists("DocType", doctype):
			continue
		fields = ["name", "creation", "modified", amount_field]
		fields.append("intended_project" if doctype == "Employee Advance" else "project")
		has_workflow = frappe.db.has_column(doctype, "workflow_state")
		if has_workflow:
			fields.append("workflow_state")
		rows = frappe.get_all(
			doctype,
			filters={
				"employee": employee, "docstatus": 0,
				**home_project_filter("intended_project" if doctype == "Employee Advance" else "project"),
			},
			# docstatus 0 also covers records already in review; only the ones
			# waiting on the employee belong in "Resume drafts".
			or_filters=(
				[
					[doctype, "workflow_state", "in", RESUMABLE_STATES],
					[doctype, "workflow_state", "is", "not set"],
				]
				if has_workflow
				else None
			),
			fields=fields,
			order_by="modified desc",
			limit=8,
		)
		for row in rows:
			if row.get("workflow_state") not in (None, "", *RESUMABLE_STATES):
				continue
			if not (
				is_home_advance(row)
				if doctype == "Employee Advance"
				else is_home_project(row.project)
			):
				continue
			amount = row.get(amount_field)
			subtitle_parts = [format_datetime(row.creation, "dd MMM yyyy, HH:mm")]
			if amount:
				subtitle_parts.append(frappe.format_value(flt(amount), "Currency"))
			state = row.get("workflow_state")
			if state and state != "Draft":
				subtitle_parts.append(state)
			todos.append(
				{
					"id": f"{doctype}::{row.name}",
					"kind": kind,
					"title": row.name,
					"subtitle": " · ".join(subtitle_parts),
					"route": (
						f"/volunteering/advances/{row.name}"
						if doctype == "Employee Advance"
						else f"/volunteering/expense-claims?claim={row.name}"
					),
					"bucket": "resume",
					"modified": str(row.modified or ""),
					"raised_at": str(row.creation or ""),
				}
			)
	return todos


def _own_pending(employee):
	pending = {
		"log_work": 0,
		"wfh": 0,
		"leave": 0,
		"fix_attendance": 0,
		"advance": 0,
		"claim": 0,
	}
	if employee:
		pending["leave"] = _safe_count(
			"Leave Application",
			{"employee": employee, "status": "Open", "docstatus": 0},
		)
		pending["wfh"] = _safe_count(
			"Attendance Request",
			{"employee": employee, "docstatus": 0},
		)
		pending["fix_attendance"] = _safe_count(
			"Attendance Regularization Request",
			{"employee": employee, "docstatus": 0},
		)
		pending["claim"] = _safe_count(
			"Expense Claim",
			{"employee": employee, "docstatus": 0, "workflow_state": ["!=", "Withdrawn"]},
		)
		pending["advance"] = _safe_count(
			"Employee Advance",
			{"employee": employee, "docstatus": 0},
		)
		pending["log_work"] = _safe_count(
			"Daily Work Log",
			{"employee": employee, "docstatus": 0},
		)
	return pending


def _with_history(action, list_route, list_label, pending_key, pending):
	action["list_route"] = list_route
	action["list_label"] = list_label
	action["pending"] = (pending or {}).get(pending_key) or 0
	return action


def _time_actions(pending=None):
	pending = pending or {}
	label = _("Time and leave")
	actions = [
		{
			"id": "log_work",
			"label": _("Track work"),
			"hint": _("Choose a date to log work or view an entry."),
			"route": "/volunteering/work-logs",
			"pending": pending.get("log_work") or 0,
		},
		_with_history(
			{
				"id": "wfh",
				"label": _("Request WFH"),
				"hint": _("Before you stay home"),
				"route": "/volunteering/time-leave?type=WFH",
			},
			"/volunteering/time-leave",
			label,
			"wfh",
			pending,
		),
		_with_history(
			{
				"id": "leave",
				"label": _("Apply for leave"),
				"hint": _("Normal or emergency"),
				"route": "/volunteering/time-leave?type=Privilege%20Leave",
			},
			"/volunteering/time-leave",
			label,
			"leave",
			pending,
		),
		_with_history(
			{
				"id": "fix_attendance",
				"label": _("Fix attendance"),
				"hint": _("Wrong Present / Absent day"),
				"route": "/volunteering/time-leave?type=Attendance%20Correction",
			},
			"/volunteering/time-leave",
			label,
			"fix_attendance",
			pending,
		),
	]
	return actions


def _money_actions(pending=None):
	pending = pending or {}
	return [
		_with_history(
			{
				"id": "advance",
				"label": _("Request an advance"),
				"hint": _("Get money from the organisation before you spend."),
				"route": "/volunteering/advances?new=1",
			},
			"/volunteering/advances",
			_("Previous advances"),
			"advance",
			pending,
		),
		_with_history(
			{
				"id": "claim",
				"label": _("Submit an Expense"),
				"hint": _("Record what you spent and settle your advance or get reimbursed."),
				"route": "/volunteering/expense-claim",
			},
			"/volunteering/expense-claims",
			_("Previous claims"),
			"claim",
			pending,
		),
		{
			"id": "invoice_generator",
			"label": _("Prepare an invoice"),
			"hint": _("Prepare a GST or non-GST document for supplier or volunteer signature"),
			"route": "/volunteering/invoice-generator",
		},
		{
			"id": "invoice_expense_claim",
			"label": _("Prepare invoice and submit expense"),
			"hint": _("Create or attach an invoice and send the expense for review in one flow"),
			"route": "/volunteering/invoice-expense-claim",
		},
		{
			"id": "bank_account",
			"label": _("My reimbursement bank account"),
			"hint": _("Submit or replace bank details for Accounts Manager approval"),
			"route": "/volunteering/bank-account",
		},
		{
			"id": "how_to_spend",
			"label": _("How to spend"),
			"hint": _("Pick one path"),
			"route": "/help/accounts/how-to-spend",
		},
	]


def _status_rows(pending):
	rows = []
	mapping = (
		("leave", "open_leave", _("Open leave"), desk_route("Leave Application")),
		("wfh", "open_wfh", _("Open WFH"), desk_route("Attendance Request")),
		(
			"fix_attendance",
			"open_arr",
			_("Attendance fixes"),
			desk_route("Attendance Regularization Request"),
		),
	)
	for key, row_id, label, route in mapping:
		count = (pending or {}).get(key) or 0
		if not count:
			continue
		rows.append({"id": row_id, "label": label, "count": count, "route": route})
	return rows


def _approver_inbox(user, employee):
	items = []
	if "Expense Receipt Reviewer" in frappe.get_roles(user):
		items.extend(_receipt_review_inbox(employee))
	items.extend(_leave_inbox(user, employee))
	if frappe.db.exists("DocType", "Staff Time Request"):
		from volunteering.volunteering.hr_policy import is_policy_manager
		filters = {"status": "Open"}
		if not is_policy_manager(user): filters["approver"] = user
		if employee: filters["employee"] = ["!=", employee]
		for row in frappe.get_all("Staff Time Request", filters=filters, fields=["name", "employee_name", "request_type", "from_date", "modified"], limit=INBOX_CAP):
			items.append({"id": f"Staff Time Request::{row.name}", "kind": _("Time and leave"), "title": row.employee_name,
				"subtitle": f"{row.request_type} · {_date_label(row.from_date)}", "route": "/volunteering/time-leave?view=team", "modified": str(row.modified)})
	items.extend(_wfh_inbox(employee))
	from volunteering.volunteering import leave_payouts, statutory_forms
	items.extend(leave_payouts.waiting_for_hr(user))
	items.extend(statutory_forms.waiting_for_hr(user))
	items.extend(_pending_approver_inbox("Expense Claim", _("Claim"), user))
	items.extend(_pending_approver_inbox("Employee Advance", _("Advance"), user))
	items.extend(_pending_approver_inbox("Purchase Order", _("Purchase order"), user))
	from volunteering.volunteering.purchase_followups import workspace_requests

	items.extend({
		"id": f"Supplier Payment Request::{row['name']}", "kind": _(row["kind"]),
		"title": row["supplier_name"] or row["purchase_order"],
		"subtitle": row["purchase_order"], "route": "/volunteering/purchase-approvals",
		"modified": str(row["modified"]),
	} for row in workspace_requests("approvals"))
	items.sort(key=lambda row: row.get("modified") or "", reverse=True)
	return items[:INBOX_CAP]


def _receipt_review_inbox(reviewer_employee):
	filters = {"workflow_state": "Pending Receipt Review", "docstatus": 0, "owner": ["!=", frappe.session.user]}
	if reviewer_employee:
		filters["employee"] = ["!=", reviewer_employee]
	rows = frappe.get_all(
		"Expense Claim",
		filters={**filters, **home_project_filter()},
		fields=["name", "employee_name", "total_claimed_amount", "creation", "modified", "project"],
		order_by="modified desc",
		limit=INBOX_CAP,
	)
	return [
		{
			"id": f"Expense Claim::{row.name}",
			"kind": _("Receipt review"),
			"title": row.employee_name or row.name,
			"subtitle": " · ".join(
				[
					format_datetime(row.creation, "dd MMM yyyy, HH:mm"),
					row.name,
					frappe.format_value(flt(row.total_claimed_amount), "Currency"),
				]
			),
			"route": f"/volunteering/expense-claim-workflow?claim={row.name}",
			"bucket": "review",
			"modified": str(row.modified or ""),
			"raised_at": str(row.creation or ""),
		}
		for row in rows
		if is_home_project(row.project)
	]


def _leave_inbox(user, employee):
	if not frappe.db.exists("DocType", "Leave Application"):
		return []
	filters = {
		"leave_approver": user,
		"status": "Open",
		"docstatus": 0,
	}
	if employee:
		filters["employee"] = ["!=", employee]
	rows = frappe.get_all(
		"Leave Application",
		filters=filters,
		fields=["name", "employee_name", "from_date", "to_date", "modified", "leave_type"],
		order_by="modified desc",
		limit=INBOX_CAP,
	)
	out = []
	for row in rows:
		out.append(
			{
				"id": f"Leave Application::{row.name}",
				"kind": "Leave",
				"title": row.employee_name or row.name,
				"subtitle": " · ".join(filter(None, [row.leave_type, _date_range(row.from_date, row.to_date)])),
				"route": "/volunteering/time-leave?view=team",
				"modified": str(row.modified or ""),
			}
		)
	return out


def _wfh_inbox(employee):
	if not frappe.db.exists("DocType", "Attendance Request"):
		return []
	filters = {"docstatus": 0}
	from volunteering.volunteering.hr_policy import is_policy_manager
	if is_policy_manager():
		if employee: filters["employee"] = ["!=", employee]
	else:
		reports = frappe.get_all("Employee", filters={"reports_to": employee or "__none__"}, pluck="name")
		filters["employee"] = ["in", reports or ["__none__"]]
	rows = frappe.get_all(
		"Attendance Request",
		filters=filters,
		fields=["name", "employee_name", "from_date", "to_date", "modified", "reason"],
		order_by="modified desc",
		limit=INBOX_CAP,
	)
	out = []
	for row in rows:
		out.append(
			{
				"id": f"Attendance Request::{row.name}",
				"kind": "WFH",
				"title": row.employee_name or row.name,
				"subtitle": _date_range(row.from_date, row.to_date),
				"route": f"/desk/attendance-request/{row.name}",
				"modified": str(row.modified or ""),
			}
		)
	return out


def _pending_approver_inbox(doctype, kind, user):
	if not frappe.db.exists("DocType", doctype):
		return []
	if not frappe.db.has_column(doctype, "pending_approver"):
		return []
	fields = ["name", "modified", "creation"]
	if frappe.db.has_column(doctype, "employee_name"):
		fields.append("employee_name")
	if frappe.db.has_column(doctype, "supplier_name"):
		fields.append("supplier_name")
	if frappe.db.has_column(doctype, "total_claimed_amount"):
		fields.append("total_claimed_amount")
	if frappe.db.has_column(doctype, "grand_total"):
		fields.append("grand_total")
	if frappe.db.has_column(doctype, "advance_amount"):
		fields.append("advance_amount")
	if doctype == "Employee Advance":
		fields.append("intended_project")
	elif doctype in ("Expense Claim", "Purchase Order"):
		fields.append("project")
	filters = {"pending_approver": user, "docstatus": 0}
	if doctype == "Expense Claim":
		filters["workflow_state"] = "Pending Approval"
	if doctype in ("Expense Claim", "Purchase Order"):
		filters.update(home_project_filter())
		if doctype == "Purchase Order":
			filters["home_purchase_request_key"] = ["is", "set"]
	elif doctype == "Employee Advance":
		filters.update(home_project_filter("intended_project"))
	rows = frappe.get_all(
		doctype,
		filters=filters,
		fields=fields,
		order_by="modified desc",
		limit=INBOX_CAP,
	)
	out = []
	for row in rows:
		if doctype == "Employee Advance" and not is_home_advance(row):
			continue
		if doctype in ("Expense Claim", "Purchase Order") and not is_home_project(row.project):
			continue
		amount = row.get("grand_total") or row.get("total_claimed_amount") or row.get("advance_amount")
		who = row.get("employee_name") or row.get("supplier_name") or row.name
		subtitle_parts = [format_datetime(row.creation, "dd MMM yyyy, HH:mm"), row.name]
		if amount:
			subtitle_parts.append(frappe.format_value(flt(amount), "Currency"))
		out.append(
			{
				"id": f"{doctype}::{row.name}",
				"kind": kind,
				"title": who,
				"subtitle": " · ".join(subtitle_parts),
				"route": (
					f"/volunteering/expense-claim-workflow?claim={row.name}"
					if doctype == "Expense Claim"
					else f"/volunteering/advance-workflow?advance={row.name}"
					if doctype == "Employee Advance"
					else f"/volunteering/purchase-approvals?order={row.name}"
					if doctype == "Purchase Order"
					else desk_route(doctype, row.name)
				),
				"bucket": "review",
				"modified": str(row.modified or ""),
				"raised_at": str(row.creation or ""),
			}
		)
	return out


def _accounts_queues():
	queues = []
	if "Accounts Manager" in frappe.get_roles():
		classification = _safe_count(
			"Expense Claim", {"docstatus": 0, "workflow_state": "Pending Accounts Classification"}
		)
		if classification:
			queues.append(
				{
					"id": "claim_classification",
					"label": _("Claims awaiting account classification"),
					"count": classification,
					"route": "/volunteering/expense-claim-workflow?view=classification",
				}
			)
		bank_requests = _safe_count("Employee Bank Account Request", {"request_status": "Pending Approval"})
		if bank_requests:
			queues.append(
				{
					"id": "bank_accounts",
					"label": _("Bank details to approve"),
					"count": bank_requests,
					"route": "/volunteering/bank-account?queue=1",
				}
			)
		salaries = salaries_to_pay()
		if salaries:
			queues.append({"id": "salary_pay", "label": _("Salaries to pay"), "count": salaries, "route": SALARY_PAYMENTS_ROUTE})
	reimburse = _safe_count(
		"Expense Claim",
		{"docstatus": 1, "approval_status": "Approved", "status": "Unpaid"},
	)
	residual = _residual_advance_count()
	advance_disburse = sum(
		1
		for row in frappe.get_all(
			"Employee Advance",
			filters={
				"docstatus": 1, "workflow_state": "Approved",
				**home_project_filter("intended_project"),
			},
			fields=["advance_amount", "paid_amount", "intended_project"],
			limit=500,
		)
		if is_home_advance(row) and flt(row.advance_amount) - flt(row.paid_amount) > 0
	)
	if advance_disburse:
		queues.append(
			{
				"id": "advance_disburse",
				"label": _("Advances to disburse"),
				"count": advance_disburse,
				"route": "/volunteering/advance-workflow?view=disbursement",
			}
		)
	if reimburse:
		queues.append(
			{
				"id": "reimburse",
				"label": _("Claims to reimburse"),
				"count": reimburse,
				"route": "/volunteering/expense-claim-workflow?view=reimbursement",
			}
		)
	vendor_payments = _safe_count("Purchase Invoice", {
		"docstatus": 1, "outstanding_amount": [">", 0],
		"home_purchase_request_key": ["is", "set"], **home_project_filter(),
	})
	if vendor_payments:
		queues.append({
			"id": "vendor_pay", "label": _("Supplier bills to pay"),
			"count": vendor_payments, "route": "/volunteering/purchase-accounts?view=payments",
		})
	from volunteering.volunteering.purchase_followups import workspace_requests

	if frappe.session.user == "Administrator" or {"Accounts User", "Accounts Manager"} & set(frappe.get_roles()):
		supplier_requests = workspace_requests("accounts")
		if supplier_requests:
			queues.append({
				"id": "supplier_requests", "label": _("Approved supplier bills and advances"),
				"count": len(supplier_requests), "route": "/volunteering/purchase-accounts",
			})
	if residual:
		queues.append(
			{
				"id": "residual",
				"label": _("Advances with leftover"),
				"count": residual,
				"route": "/volunteering/advance-workflow?view=return",
			}
		)
	return queues


def _residual_advance_count():
	if not frappe.db.exists("DocType", "Employee Advance"):
		return 0
	rows = frappe.get_all(
		"Employee Advance",
		filters={
			"docstatus": 1, "status": ["not in", list(SETTLED_STATUSES)],
			**home_project_filter("intended_project"),
		},
		fields=[
			"name", "advance_amount", "paid_amount", "claimed_amount", "return_amount", "status",
			"intended_project",
		],
		limit=200,
	)
	return sum(
		1 for row in rows
		if is_home_advance(row) and flt(row.paid_amount) > 0 and advance_residual_amount(row) > 0
	)


def _programs_block():
	event = get_latest_ngo_event()
	registrations = 0
	if event and frappe.db.exists("DocType", "Participation"):
		registrations = _safe_count("Participation", {"event": event})
	return {
		"event": event,
		"registrations": registrations,
		"workspace_route": "/volunteering/campaign-dashboard",
		"report_route": "/desk/query-report/Generic%20Event%20Participation%20Report",
	}


def _people_links():
	return [
		{
			"id": "regularization",
			"label": _("Older attendance fixes"),
			"route": "/desk/attendance-regularization-request",
		},
		{
			"id": "hr_accountability",
			"label": _("HR reports"),
			"route": "/desk/hr-accountability",
		},
	]


def _admin_links():
	return [
		{
			"id": "limits",
			"label": _("Approval & Advance Limits"),
			"route": "/desk/approval-and-advance-limits",
		},
		{
			"id": "acct_settings",
			"label": _("Accounting Settings"),
			"route": "/desk/volunteering-accounting-settings",
		},
	]


def _safe_count(doctype, filters):
	if not frappe.db.exists("DocType", doctype):
		return 0
	try:
		project_field = {
			"Employee Advance": "intended_project",
			"Expense Claim": "project",
			"Purchase Order": "project",
			"Purchase Invoice": "project",
		}.get(doctype)
		if project_field:
			filters = {**filters, **home_project_filter(project_field)}
		return frappe.db.count(doctype, filters) or 0
	except Exception:
		return 0


def moved_to_home_workspace_content(old_title):
	"""Frappe Workspace content: one Home shortcut, no duplicated cards."""
	import json

	return json.dumps(
		[
			{
				"id": "home-moved-header",
				"type": "header",
				"data": {"text": f'<span class="h4">{old_title}</span>', "col": 12},
			},
			{
				"id": "home-moved-intro",
				"type": "paragraph",
				"data": {
					"text": (
						"This hub moved to <a href='/volunteering/home'>Home</a>. "
						"Open Home for tasks, approvals, and accounts queues."
					),
					"col": 12,
				},
			},
			{
				"id": "home-moved-shortcut",
				"type": "shortcut",
				"data": {"shortcut_name": "Home", "col": 4},
			},
		]
	)


def home_workspace_shortcut():
	return spa_workspace_shortcut("Home", HOME_URL, "Blue")


def spa_workspace_shortcut(label, url, color="Blue"):
	return {
		"type": "URL",
		"label": label,
		"url": url,
		"color": color,
		"doc_view": "",
	}


def spa_workspace_shortcuts():
	return [
		spa_workspace_shortcut("Home", HOME_URL, "Blue"),
		spa_workspace_shortcut("To-do", TODOS_URL, "Orange"),
		spa_workspace_shortcut("Advance Portal", ADVANCES_URL, "Green"),
		spa_workspace_shortcut("Budget Health", BUDGET_HEALTH_URL, "Yellow"),
	]


def home_sidebar_item(icon="home"):
	return {
		"type": "Link",
		"label": "Home",
		"link_to": HOME_URL,
		"link_type": "URL",
		"icon": icon,
		"child": 0,
		"collapsible": 0,
		"indent": 0,
		"keep_closed": 0,
		"show_arrow": 0,
	}


def apply_moved_to_home_workspace(workspace_doc, old_title):
	"""Replace a Desk hub with a single Home shortcut."""
	workspace_doc.set("shortcuts", [])
	workspace_doc.set("links", [])
	workspace_doc.append("shortcuts", home_workspace_shortcut())
	workspace_doc.content = moved_to_home_workspace_content(old_title)
	workspace_doc.flags.ignore_links = True
	workspace_doc.flags.ignore_permissions = True
	workspace_doc.flags.ignore_validate = True
	workspace_doc.save(ignore_permissions=True)


def ensure_home_sidebar(sidebar_name, icon, legacy_names=()):
	item = home_sidebar_item(icon)
	for legacy in legacy_names:
		if legacy != sidebar_name and frappe.db.exists("Workspace Sidebar", legacy):
			frappe.delete_doc("Workspace Sidebar", legacy, force=True, ignore_permissions=True)

	if frappe.db.exists("Workspace Sidebar", sidebar_name):
		sidebar = frappe.get_doc("Workspace Sidebar", sidebar_name)
		sidebar.items = []
		sidebar.append("items", item)
		sidebar.header_icon = icon
		sidebar.flags.ignore_links = True
		sidebar.save(ignore_permissions=True)
		return

	frappe.get_doc(
		{
			"doctype": "Workspace Sidebar",
			"title": sidebar_name,
			"header_icon": icon,
			"items": [item],
		}
	).insert(ignore_permissions=True)
