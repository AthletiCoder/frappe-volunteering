"""Independent supplier bill and advance approvals on an approved order."""

from contextvars import ContextVar
from hashlib import sha256

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, now_datetime

from volunteering.volunteering.approval_routing import (
	get_fallback_board_approver,
	user_can_approve_amount,
	walk_approval_chain,
)
from volunteering.volunteering.home_cutover import home_project_filter, is_home_project
from volunteering.volunteering.supporting_documents import parse_proof_documents

DOCTYPE = "Supplier Payment Request"
REVIEW_REQUIRED = "home_supplier_payment_review_required"
BILL, ADVANCE = "Supplier Bill", "Supplier Advance"
MANAGER, ACCOUNTS = "Pending Manager Approval", "Pending Accounts"
PENDING = (MANAGER, ACCOUNTS)
writing_bill = ContextVar("writing_supplier_bill", default=False)
FIELDS = [
	"name", "purchase_order", "kind", "status", "approver", "amount", "reason", "bill_no", "bill_date",
	"bill_file", "approved_by", "approved_on", "review_note", "result_name", "owner", "creation", "modified",
]


def _enabled():
	return frappe.db.exists("DocType", DOCTYPE)


def _is_accounts(user):
	return user == "Administrator" or bool({"Accounts Manager", "Accounts User"} & set(frappe.get_roles(user)))


def has_permission(doc, user=None, ptype=None, **kwargs):
	user = user or frappe.session.user
	return bool(user and user != "Guest" and ptype in ("read", "select") and (
		user in (doc.owner, doc.approver, doc.approved_by) or _is_accounts(user)
	))


def permission_query(user=None):
	user = user or frappe.session.user
	if user == "Guest":
		return "1=0"
	if _is_accounts(user):
		return ""
	escaped = frappe.db.escape(user)
	return f"{escaped} in (`tabSupplier Payment Request`.owner, `tabSupplier Payment Request`.approver, `tabSupplier Payment Request`.approved_by)"


def validate_review_flag(order, method=None):
	previous = order.get_doc_before_save()
	if previous and cint(previous.get(REVIEW_REQUIRED)) != cint(order.get(REVIEW_REQUIRED)):
		frappe.throw(_("The supplier payment workflow for an existing order cannot be changed."), frappe.PermissionError)


def _reviewer(employee, amount, exclude, after=None):
	for user, _employee, _grade, _authority in walk_approval_chain(employee, amount, start_after_employee=after):
		if user and user not in exclude and frappe.db.get_value("User", user, "enabled"):
			return user
	return get_fallback_board_approver(exclude)


def _active(order, kind, lock=False):
	if not _enabled():
		return []
	return frappe.db.get_values(
		DOCTYPE, {"purchase_order": order, "kind": kind, "status": ["in", PENDING]},
		["name", "amount"], as_dict=True, for_update=lock,
	)


def advance_remaining(order, exclude_pending=False, lock=False):
	"""Work against the unbilled order balance and the ERP order's unapplied advances."""
	unbilled = flt(order.grand_total) * max(0, 1 - flt(order.per_billed) / 100)
	reserved = 0 if exclude_pending else sum(flt(row.amount) for row in _active(order.name, ADVANCE, lock=lock))
	return max(0, flt(unbilled - flt(order.advance_paid) - reserved, 2))


def _bill_file(row):
	if not row.bill_file:
		return None
	return frappe.db.get_value("File", {
		"name": row.bill_file, "attached_to_doctype": DOCTYPE, "attached_to_name": row.name, "is_private": 1,
	}, ["file_name", "file_url"], as_dict=True)


def _serialize(row, order):
	user = frappe.session.user
	return {
		**{field: row.get(field) for field in FIELDS if field != "bill_file"},
		"file": _bill_file(row),
		"project": order.project,
		"supplier_name": order.supplier_name,
		"currency": order.currency,
		"can_approve": row.status == MANAGER and row.approver == user
		and user != row.owner and user_can_approve_amount(user, row.amount, "Purchase Order"),
	}


def list_for_order(order):
	if not _enabled():
		return []
	return [
		_serialize(row, order)
		for row in frappe.get_all(DOCTYPE, filters={"purchase_order": order.name}, fields=FIELDS, order_by="creation desc")
		if has_permission(row, ptype="read")
	]


def workspace_requests(view, project=None):
	if view not in ("approvals", "accounts") or not _enabled():
		return []
	from volunteering.volunteering.vendor_purchases import KEY, SEVAMRITA_COMPANY

	user = frappe.session.user
	if view == "accounts" and not _is_accounts(user):
		frappe.throw(_("Accounts access is required."), frappe.PermissionError)
	filters = {"status": ACCOUNTS if view == "accounts" else MANAGER}
	if view == "approvals":
		filters["approver"] = user
		filters["owner"] = ["!=", user]
	rows = frappe.get_all(DOCTYPE, filters=filters, fields=FIELDS, order_by="creation asc")
	if not rows:
		return []
	order_filters = {
		"name": ["in", list({row.purchase_order for row in rows})],
		"company": SEVAMRITA_COMPANY, KEY: ["is", "set"],
		"docstatus": 1, "workflow_state": "Approved",
		"status": ["not in", ["Cancelled", "Closed", "On Hold"]],
		**(dict(project=project) if project else home_project_filter()),
	}
	orders = {
		order.name: order for order in frappe.get_all(
			"Purchase Order", filters=order_filters, fields=["name", "project", "supplier_name", "currency"],
		)
	}
	return [_serialize(row, orders[row.purchase_order]) for row in rows if row.purchase_order in orders]


@frappe.whitelist(methods=["POST"])
def submit_purchase_followup(name, details):
	from volunteering.volunteering import vendor_purchases as purchasing

	order = purchasing._order(name, lock=True)
	purchasing._approved(order)
	user = frappe.session.user
	employee = purchasing._employee()
	if order.owner != user or not employee:
		frappe.throw(_("Only the original purchase requester can submit a supplier bill or advance."), frappe.PermissionError)
	if not _enabled():
		frappe.throw(_("Complete the site migration before submitting a supplier payment request."))
	data = purchasing._data(details, {"request_key", "kind", "amount", "reason", "bill_no", "bill_date", "proof"})
	key = purchasing._key(data.get("request_key"))
	kind = data.get("kind")
	if kind not in (BILL, ADVANCE):
		frappe.throw(_("Choose a supplier bill or advance."))
	if frappe.db.get_value(DOCTYPE, key, for_update=True):
		existing = frappe.get_doc(DOCTYPE, key, for_update=True)
		if existing.owner != user or existing.purchase_order != name or existing.kind != kind:
			frappe.throw(_("This request key belongs to another request."), frappe.PermissionError)
		return _serialize(existing, order)

	amount = float(purchasing._tax_money(data.get("amount"), _("Request")))
	if amount <= 0 or amount > flt(order.grand_total, 2):
		frappe.throw(_("Enter a positive amount within the purchase order total."))
	reason = cstr(data.get("reason")).strip()
	if len(reason) > 1000:
		frappe.throw(_("Enter a note of up to 1,000 characters."))
	approver = _reviewer(employee, amount, {user})
	if not approver:
		frappe.throw(_("No reporting approver is available for this request."))
	filename = content = None
	values = {
		"doctype": DOCTYPE, "request_key": key, "purchase_order": name,
		"kind": kind, "amount": amount, "reason": reason, "status": MANAGER, "approver": approver,
	}
	if kind == ADVANCE:
		if not reason or data.get("proof") or data.get("bill_no") or data.get("bill_date"):
			frappe.throw(_("Enter the reason for the supplier advance."))
		if amount > advance_remaining(order, lock=True):
			frappe.throw(_("The advance exceeds the remaining unbilled amount available to request."))
	else:
		if flt(order.per_billed) >= 100:
			frappe.throw(_("This purchase order has already been fully billed."))
		if not data.get("proof"):
			frappe.throw(_("Attach the supplier's bill."))
		[(filename, content)] = parse_proof_documents([data["proof"]])
		bill_no = cstr(data.get("bill_no")).strip()
		if len(bill_no) > 140:
			frappe.throw(_("Enter an invoice number of up to 140 characters."))
		duplicate = {"purchase_order": name, "kind": BILL, "status": ["!=", "Rejected"]}
		if bill_no and frappe.db.get_value(DOCTYPE, {**duplicate, "bill_no": bill_no}, for_update=True):
			frappe.throw(_("This supplier bill was already submitted for the order."))
		values.update(
			bill_no=bill_no,
			bill_date=purchasing._date(data["bill_date"], "Invoice date") if data.get("bill_date") else None,
		)
	request = frappe.get_doc(values).insert(ignore_permissions=True)
	if content is not None:
		token = writing_bill.set(True)
		try:
			file = frappe.get_doc({
				"doctype": "File", "file_name": filename, "content": content, "is_private": 1,
				"attached_to_doctype": DOCTYPE, "attached_to_name": request.name,
			}).insert(ignore_permissions=True)
		finally:
			writing_bill.reset(token)
		# Frappe can normalize uploads before storage. Hash the document the reviewer can open.
		stored_file = frappe.get_doc("File", file.name)
		bill_hash = sha256(stored_file.get_content(encodings=[])).hexdigest()
		if frappe.db.get_value(DOCTYPE, {**duplicate, "bill_hash": bill_hash}, for_update=True):
			frappe.throw(_("This supplier bill was already submitted for the order."))
		request.db_set({"bill_file": file.name, "bill_hash": bill_hash})
	return _serialize(request, order)


@frappe.whitelist(methods=["POST"])
def review_purchase_followup(name, action, modified, note=""):
	from volunteering.volunteering.vendor_purchases import KEY, SEVAMRITA_COMPANY, _approved

	user = frappe.session.user
	request = frappe.get_doc(DOCTYPE, name, for_update=True)
	if user == "Guest" or request.status != MANAGER or request.approver != user or request.owner == user:
		frappe.throw(_("Only the currently assigned manager can decide this request."), frappe.PermissionError)
	if cstr(request.modified) != cstr(modified):
		frappe.throw(_("The request changed. Reload before reviewing it."), frappe.TimestampMismatchError)
	order = frappe.get_doc("Purchase Order", request.purchase_order)
	_approved(order)
	if order.company != SEVAMRITA_COMPANY or order.owner != request.owner or not order.get(KEY) or not is_home_project(order.project):
		frappe.throw(_("This supplier request is outside Home."), frappe.PermissionError)
	note = cstr(note).strip()
	if action not in ("approve", "reject", "escalate") or len(note) > 1000 or (action != "approve" and not note):
		frappe.throw(_("Choose a review action and enter a note for a rejection or escalation."))
	can_approve = user_can_approve_amount(user, request.amount, "Purchase Order")
	request.review_note = note
	if action == "approve":
		if not can_approve:
			frappe.throw(_("Escalate this request to a manager with sufficient approval authority."), frappe.PermissionError)
		if request.kind == BILL and not _bill_file(request):
			frappe.throw(_("The supplier bill is missing. Reject the request so the requester can upload it again."))
		request.status = ACCOUNTS
		request.approved_by = user
		request.approved_on = now_datetime()
	elif action == "reject":
		request.status = "Rejected"
	else:
		if can_approve:
			frappe.throw(_("Decide the request at your approval level."))
		employee = frappe.db.get_value("Employee", {"user_id": request.owner}, "name")
		current = frappe.db.get_value("Employee", {"user_id": user}, "name")
		request.approver = _reviewer(employee, request.amount, {user, request.owner}, after=current)
		if not request.approver:
			frappe.throw(_("No higher reviewer is available."))
	request.save(ignore_permissions=True)
	return _serialize(request, order)


def require_approved(order, kind, name):
	if not name:
		if cint(order.get(REVIEW_REQUIRED)) or _active(order.name, kind, lock=True):
			frappe.throw(_("This action requires an approved supplier request."), frappe.PermissionError)
		return None
	request = frappe.get_doc(DOCTYPE, name, for_update=True)
	if request.purchase_order != order.name or request.kind != kind or request.status != ACCOUNTS or not request.approved_by:
		frappe.throw(_("Choose a manager-approved supplier request for this purchase."), frappe.PermissionError)
	return request


@frappe.whitelist(methods=["POST"])
def return_supplier_request(name, modified, note):
	from volunteering.volunteering.vendor_purchases import _order, _require_accounts

	_require_accounts()
	request = frappe.get_doc(DOCTYPE, name, for_update=True)
	order = _order(request.purchase_order)
	if request.status != ACCOUNTS or cstr(request.modified) != cstr(modified):
		frappe.throw(_("This request changed. Reload the order before continuing."), frappe.TimestampMismatchError)
	note = cstr(note).strip()
	if not note or len(note) > 1000:
		frappe.throw(_("Enter a reason of up to 1,000 characters."))
	request.update({"status": "Rejected", "review_note": note})
	request.save(ignore_permissions=True)
	return _serialize(request, order)


def bill_source(request):
	if not _bill_file(request):
		frappe.throw(_("The approved supplier bill file is missing."))
	file = frappe.get_doc("File", request.bill_file)
	content = file.get_content(encodings=[])
	if sha256(content).hexdigest() != request.bill_hash:
		frappe.throw(_("The supplier bill file changed after submission. Return the request for a new upload."))
	return file


def complete(request, result, actor):
	if request:
		request.update({
			"status": "Processed", "result_name": result, "processed_on": now_datetime(), "processed_by": actor,
		})
		request.save(ignore_permissions=True)
