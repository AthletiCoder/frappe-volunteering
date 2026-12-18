"""Home UI service for Expense Claim and employee advance approval limits."""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation

import frappe
from frappe import _
from frappe.utils import cstr, flt

from volunteering.volunteering.authority import BOARD_OF_DIRECTORS
from volunteering.volunteering.doctype.volunteering_accounting_settings.volunteering_accounting_settings import (
	advance_approval_amount,
)
from volunteering.volunteering.supporting_documents import parse_proof_documents

LIMITS_DOCTYPE = "Approval and Advance Limits"
REVISION_DOCTYPE = "Expense Claim Limit Revision"
MANAGER_ROLES = frozenset({"Accounts Manager", "HR Manager"})


def can_manage_expense_approval_limits(user=None):
	user = user or frappe.session.user
	return user == "Administrator" or bool(MANAGER_ROLES.intersection(frappe.get_roles(user)))


def _require_limits_manager():
	if not can_manage_expense_approval_limits():
		frappe.throw(
			_("Only HR Managers, Accounts Managers and Administrator may configure these approval limits."),
			frappe.PermissionError,
		)


def _history():
	revisions = frappe.get_all(
		REVISION_DOCTYPE, fields=["name", "creation", "owner", "changes"], order_by="creation desc, name desc", limit=50,
	)
	if not revisions:
		return []
	files = frappe.get_all(
		"File",
		filters={
			"attached_to_doctype": REVISION_DOCTYPE, "attached_to_name": ["in", [row.name for row in revisions]],
			"is_private": 1, "is_folder": 0,
		},
		fields=["attached_to_name", "name", "file_name", "file_url"],
		order_by="creation asc",
	)
	by_revision = {}
	for file in files:
		by_revision.setdefault(file.attached_to_name, []).append({
			"name": file.name, "file_name": file.file_name, "file_url": file.file_url,
		})
	for revision in revisions:
		revision["changes"] = frappe.parse_json(revision.changes)
		revision["attachments"] = by_revision.get(revision.name, [])
	return revisions


def _payload(doc):
	return {
		"can_edit": True,
		"currency": frappe.defaults.get_global_default("currency") or "INR",
		"modified": cstr(doc.modified),
		"history": _history(),
		"rows": [
			{
				"grade": row.designation,
				"expense_claim_limit": flt(row.max_expense_claim_amount, 2),
				"advance_approval_limit": flt(advance_approval_amount(row), 2),
				"allow_delegated_claim_approval": bool(row.get("allow_delegated_claim_approval")),
				"unlimited": row.designation == BOARD_OF_DIRECTORS,
			}
			for row in doc.get("designation_limits") or []
			if row.designation
		],
	}


@frappe.whitelist()
def get_expense_approval_limits():
	_require_limits_manager()
	return _payload(frappe.get_single(LIMITS_DOCTYPE))


@frappe.whitelist(methods=["POST"])
def save_expense_approval_limits(rows, attachments=None, expected_modified=None, advance_limits=None):
	_require_limits_manager()
	if isinstance(rows, str):
		try:
			rows = json.loads(rows)
		except TypeError, ValueError:
			frappe.throw(_("The Expense Claim limits are invalid."))
	if not isinstance(rows, list):
		frappe.throw(_("The Expense Claim limits are invalid."))
	if isinstance(advance_limits, str):
		try:
			advance_limits = json.loads(advance_limits)
		except ValueError:
			frappe.throw(_("The advance approval limits are invalid."))
	if advance_limits is None:
		advance_limits = {}
	documents = parse_proof_documents(frappe.parse_json(attachments))

	doc = frappe.get_doc(LIMITS_DOCTYPE, LIMITS_DOCTYPE, for_update=True)
	if expected_modified is not None and cstr(expected_modified) != cstr(doc.modified):
		frappe.throw(_("The approval limits changed while you were editing. Reload the page before saving."))
	by_grade = {row.designation: row for row in doc.get("designation_limits") or []}
	if not isinstance(advance_limits, dict) or set(advance_limits) - (by_grade.keys() - {BOARD_OF_DIRECTORS}):
		frappe.throw(_("Choose a configured grade with a finite advance approval limit."))
	seen = set()
	changes = []
	for item in rows:
		if not isinstance(item, dict):
			frappe.throw(_("Every Expense Claim limit must identify a grade and amount."))
		grade = str(item.get("grade") or "").strip()
		if not grade or grade in seen or grade not in by_grade:
			frappe.throw(_("Choose each configured Employee Grade exactly once."))
		seen.add(grade)
		row = by_grade[grade]
		change = {"grade": grade}
		if "allow_delegated_claim_approval" in item:
			allow = item["allow_delegated_claim_approval"]
			if not isinstance(allow, bool):
				frappe.throw(_("Choose whether {0} can approve claims filed for others.").format(grade))
			was_allowed = bool(row.get("allow_delegated_claim_approval"))
			if allow != was_allowed:
				change["delegated_approval"] = {"previous": was_allowed, "new": allow}
				row.allow_delegated_claim_approval = int(allow)
		if grade != BOARD_OF_DIRECTORS:
			amount = _limit_amount(item.get("expense_claim_limit"), _("Expense Claim limit"), grade)
			previous = flt(row.max_expense_claim_amount, 2)
			if amount != previous:
				change.update(previous=previous, new=amount)
				row.max_expense_claim_amount = amount
		if grade in advance_limits:
			amount = _limit_amount(advance_limits[grade], _("advance approval limit"), grade)
			previous = flt(advance_approval_amount(row), 2)
			if amount != previous:
				change["advance_approval"] = {"previous": previous, "new": amount}
				row.use_advance_approval_limit = 1
				row.max_advance_approval_amount = amount
		if len(change) > 1:
			changes.append(change)

	if seen != set(by_grade):
		frappe.throw(_("Submit a limit for every configured Employee Grade."))

	if not changes:
		if documents:
			frappe.throw(_("Change at least one approval setting before attaching supporting documents."))
		return _payload(doc)

	doc.save(ignore_permissions=True)
	revision = frappe.get_doc({"doctype": REVISION_DOCTYPE, "changes": json.dumps(changes)}).insert(
		ignore_permissions=True
	)
	for name, content in documents:
		file = frappe.get_doc({
			"doctype": "File",
			"file_name": name,
			"content": content,
			"is_private": 1,
			"attached_to_doctype": REVISION_DOCTYPE,
			"attached_to_name": revision.name,
		})
		file.flags.approval_limit_attachment = True
		file.insert(ignore_permissions=True)
	frappe.clear_cache(doctype=LIMITS_DOCTYPE)
	return _payload(doc)


def _limit_amount(raw, label, grade):
	message = _("Enter a valid non-negative {0} for {1}, with up to two decimal places.").format(label, grade)
	try:
		amount = Decimal(str(raw))
	except InvalidOperation:
		frappe.throw(message)
	if not amount.is_finite() or not 0 <= amount <= Decimal("999999999999.99") or amount.as_tuple().exponent < -2:
		frappe.throw(message)
	return float(amount)
