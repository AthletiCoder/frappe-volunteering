"""Read-only Accounts oversight for spending on governed Home projects."""

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt

from volunteering.volunteering.approval_routing import get_approval_band_for_user
from volunteering.volunteering.home_cutover import require_home_project


def can_review_project_finance():
	user = frappe.session.user
	return user == "Administrator" or "Accounts Manager" in frappe.get_roles(user)


def require_project_review(project):
	if not can_review_project_finance():
		frappe.throw(_("Only Accounts Managers can review all project spending."), frappe.PermissionError)
	require_home_project(project)
	frappe.get_doc("Project", project).check_permission("read")


def require_review_record(doc, project):
	if doc.project != project or (
		not cint(doc.docstatus) and doc.get("workflow_state") in (None, "", "Draft")
	):
		frappe.throw(_("This submission is not in this project's spending register."), frappe.PermissionError)


def _approver(row, cache, fallback):
	user = row.get("pending_approver") or row.get("expense_approver")
	if not user:
		return fallback
	if user not in cache:
		name = frappe.get_cached_value("User", user, "full_name") or user
		grade = get_approval_band_for_user(user)
		cache[user] = f"{name} · {grade}" if grade else name
	return cache[user]


def claim_review_status(row, cache):
	from volunteering.volunteering.expense_claim_portal import _claim_stage

	stage = _claim_stage(row)
	if stage == "Draft" and cstr(row.get("workflow_state")).startswith("Pending "):
		stage = row.workflow_state
	waiting = {
		"Receipt review": _("Receipt reviewers"),
		"Needs correction": _("Claimant · receipt correction"),
		"Accounts classification": _("Accounts · ledger assignment"),
		"Approved / unpaid": _("Accounts · reimbursement or advance settlement"),
	}.get(stage, "")
	if stage == "Manager approval" or stage.startswith("Pending "):
		waiting = _approver(row, cache, _("Approval queue"))
	return stage, waiting


def purchase_review_status(row, cache, outstanding):
	state = cstr(row.get("workflow_state"))
	status = cstr(row.get("status"))
	if cint(row.docstatus) == 2 or status == "Cancelled":
		return _("Cancelled"), ""
	if state == "Rejected" or status in ("Closed", "Stopped"):
		return state if state == "Rejected" else status, ""
	if not cint(row.docstatus):
		return state, _approver(row, cache, _("Approval queue"))
	if status == "On Hold":
		return status, ""
	if flt(row.per_received) > flt(row.per_billed):
		waiting = _("Accounts · supplier bill")
		if outstanding > 0:
			waiting = _("Accounts · supplier bill and payment")
		return _("Awaiting bill"), waiting
	if flt(row.per_received) < 100:
		waiting = _("Requester or Accounts · delivery")
		if outstanding > 0:
			waiting = _("Delivery and Accounts payment")
		return _("Awaiting delivery"), waiting
	if outstanding > 0:
		return _("Awaiting payment"), _("Accounts · supplier payment")
	return _("Complete"), ""


def _submitted(doctype, project, fields):
	return frappe.get_all(
		doctype,
		filters={"project": project},
		or_filters=[["docstatus", ">", 0], ["workflow_state", "not in", ["", "Draft"]]],
		fields=fields,
		order_by="creation desc, name desc",
		limit_page_length=0,
	)


def _purchase_balances(orders):
	if not orders:
		return {}
	rows = frappe.db.sql(
		"""select orders.purchase_order, sum(invoice.outstanding_amount) as outstanding
		from (select distinct purchase_order, parent from `tabPurchase Invoice Item`
			where purchase_order in %(names)s and docstatus = 1) orders
		join `tabPurchase Invoice` invoice on invoice.name = orders.parent and invoice.docstatus = 1
		group by orders.purchase_order""",
		{"names": tuple(row.name for row in orders)},
		as_dict=True,
	)
	return {row.purchase_order: flt(row.outstanding) for row in rows}


@frappe.whitelist(methods=["POST"])
def get_spending(project: str):
	require_project_review(project)
	from volunteering.volunteering.budget_service import get_budget_snapshot
	from volunteering.volunteering.expense_claim_portal import _claim_summary
	from volunteering.volunteering.purchase_supplier import DETAILS_FIELD

	approvers = {}
	claims = _submitted("Expense Claim", project, [
		"name", "project", "employee_name", "posting_date", "creation", "modified", "remark",
		"docstatus", "workflow_state", "approval_status", "receipt_review_status", "status", "is_paid",
		"total_claimed_amount", "total_sanctioned_amount", "total_amount_reimbursed",
		"expense_submission_id", "expense_submission_total", "currency", "pending_approver", "expense_approver",
	])
	expenses = []
	for row in claims:
		claim = _claim_summary(row)
		claim["stage"], claim["pending_with"] = claim_review_status(row, approvers)
		expenses.append(claim)
	orders = _submitted("Purchase Order", project, [
		"name", "supplier_name", "grand_total", "currency", "transaction_date", "status",
		"docstatus", "workflow_state", "per_received", "per_billed", "pending_approver", DETAILS_FIELD,
	])
	balances = _purchase_balances(orders)
	for row in orders:
		proposed = frappe.parse_json(row.pop(DETAILS_FIELD, None) or "null")
		if proposed:
			row.supplier_name = proposed["name"]
		row.outstanding_amount = balances.get(row.name, 0)
		row.stage, row.pending_with = purchase_review_status(row, approvers, row.outstanding_amount)
		row.pop("pending_approver", None)
	return {"claims": expenses, "orders": orders, "ledger_budget": get_budget_snapshot(project)["accounts"]}
