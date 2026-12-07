"""Personal Home approval history backed by the workflow audit trail."""

import frappe
from frappe import _
from frappe.utils import cint, flt

from volunteering.volunteering.chart_of_accounts_portal import SEVAMRITA_COMPANY
from volunteering.volunteering.home_cutover import home_project_filter, is_home_project

KINDS = {"expenses": "Expense Claim", "advances": "Employee Advance", "purchases": "Purchase Order"}
APPROVAL_STATES = {
	"Expense Claim": ("Pending Accounts Classification", "Approved"),
	"Employee Advance": ("Approved",),
	"Purchase Order": ("Approved",),
}
REVIEW_STATES = ("Pending Approval", "Pending Department Head", "Pending Accounts Review", "Pending Board Member", "Pending Board Chair")
AMOUNT_FIELDS = {"Expense Claim": "total_sanctioned_amount", "Employee Advance": "advance_amount", "Purchase Order": "grand_total"}


def record_expense_approval(doc, previous):
	# Expense Claim has versioning disabled in HRMS. Record the approval
	# transition so future history can identify its actor independently of routing.
	if (
		not doc.meta.track_changes and not frappe.flags.in_migrate
		and previous and previous.workflow_state in REVIEW_STATES and _in_home(doc)
	):
		frappe.get_doc({
			"doctype": "Version",
			"ref_doctype": doc.doctype,
			"docname": doc.name,
			"data": frappe.as_json({"changed": [["workflow_state", previous.workflow_state, doc.workflow_state]]}),
		}).insert(ignore_permissions=True)


def _workflow_approval_versions(doctype, user, name=None):
	filters = {"ref_doctype": doctype, "owner": user, "data": ["like", '%"workflow_state"%']}
	if name:
		filters["docname"] = name
	result = {}
	for row in frappe.get_all("Version", filters=filters, fields=["docname", "data", "creation"], order_by="creation asc"):
		try:
			data = frappe.parse_json(row.data)
		except (TypeError, ValueError):
			continue
		if isinstance(data, dict) and any(
			len(change) == 3 and change[0] == "workflow_state"
			and change[1] in REVIEW_STATES and change[2] in APPROVAL_STATES[doctype]
			for change in (data.get("changed") or [])
		):
			result[row.docname] = row.creation
	return result


def _workflow_approval_comments(doctype, user, name=None):
	# HRMS did not version historical Expense Claims. Frappe's built-in
	# workflow comment records the actor on the manager's transition. The
	# later Accounts 'Approved' comment is a different action.
	state = APPROVAL_STATES[doctype][0]
	filters = {
		"reference_doctype": doctype, "owner": user, "comment_type": "Workflow",
		"content": ["in", list({state, _(state, lang=frappe.get_cached_value("User", user, "language") or "en")})],
	}
	if name:
		filters["reference_name"] = name
	return {
		row.reference_name: row.creation
		for row in frappe.get_all("Comment", filters=filters, fields=["reference_name", "creation"], order_by="creation asc")
	}


def has_recorded_approval(user):
	"""Keep the history links available when an approver changes roles."""
	audit = frappe.qb.DocType("Comment")
	classified = "Pending Accounts Classification"
	return bool(
		frappe.qb.from_(audit).select(audit.name).where(
			(audit.owner == user) & (audit.comment_type == "Workflow")
			& (
				((audit.reference_doctype == "Expense Claim") & audit.content.isin([classified, _(classified)]))
				| (audit.reference_doctype.isin(["Employee Advance", "Purchase Order"]) & audit.content.isin(["Approved", _("Approved")]))
			)
		).limit(1).run()
	)


def _project_field(doctype):
	return "intended_project" if doctype == "Employee Advance" else "project"


def _in_home(doc):
	return is_home_project(doc.get(_project_field(doc.doctype))) and (
		doc.doctype != "Purchase Order"
		or (doc.company == SEVAMRITA_COMPANY and bool(doc.get("home_purchase_request_key")))
	)


def require_approval_history(doc):
	user = frappe.session.user
	if user and user != "Guest" and doc.doctype in APPROVAL_STATES and _in_home(doc):
		approved_on = _workflow_approval_versions(doc.doctype, user, doc.name).get(doc.name)
		if approved_on:
			return approved_on
		approved_on = _workflow_approval_comments(doc.doctype, user, doc.name).get(doc.name)
		# Workflow comments alone never extend a user's document permission.
		if approved_on and doc.has_permission("read", user=user):
			return approved_on
	frappe.throw(_("This request is outside your approval history."), frappe.PermissionError)


def _row(doctype, row, approved_on):
	if doctype == "Expense Claim":
		from volunteering.volunteering.expense_claim_portal import _claim_stage

		label, description, status = row.employee_name, row.remark, _claim_stage(row)
	elif doctype == "Employee Advance":
		label, description, status = row.employee_name, row.purpose, row.status or row.workflow_state
	else:
		label, description, status = row.supplier_name, "", row.status or row.workflow_state
	return {
		"name": row.name, "label": label or row.name, "description": description,
		"project": row.project_name or row.get(_project_field(doctype)),
		"status": _("Cancelled") if cint(row.docstatus) == 2 else status,
		"amount": flt(row.get(AMOUNT_FIELDS[doctype]), 2), "currency": row.currency or "INR",
		"approved_on": approved_on,
	}


@frappe.whitelist(methods=["POST"])
def get_my_approvals(kind: str):
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Log in to open your approval history."), frappe.PermissionError)
	doctype = KINDS.get(kind)
	if not doctype:
		frappe.throw(_("Choose an approval history section."))
	versions = _workflow_approval_versions(doctype, user)
	comments = _workflow_approval_comments(doctype, user)
	names = set(versions) | set(comments)
	if not names:
		return []
	project_field = _project_field(doctype)
	fields = ["name", project_field, "currency", "status", "workflow_state", "docstatus", AMOUNT_FIELDS[doctype]]
	filters = {"name": ["in", list(names)], **home_project_filter(project_field)}
	if doctype == "Purchase Order":
		fields.append("supplier_name")
		filters.update(company=SEVAMRITA_COMPANY, home_purchase_request_key=["is", "set"])
	else:
		fields.extend(["employee_name", "remark", "is_paid", "approval_status"] if doctype == "Expense Claim" else ["employee_name", "purpose"])
	rows = frappe.get_all(doctype, filters=filters, fields=fields)
	projects = {row.get(project_field) for row in rows}
	project_names = {
		row.name: row.project_name
		for row in frappe.get_all("Project", filters={"name": ["in", list(projects)]}, fields=["name", "project_name"])
	} if projects else {}
	results = []
	for row in rows:
		approved_on = versions.get(row.name)
		if not approved_on:
			if not frappe.has_permission(doctype, "read", doc=row.name, user=user):
				continue
			approved_on = comments[row.name]
		row.project_name = project_names.get(row.get(project_field))
		results.append(_row(doctype, row, approved_on))
	return sorted(results, key=lambda row: (row["approved_on"], row["name"]), reverse=True)
