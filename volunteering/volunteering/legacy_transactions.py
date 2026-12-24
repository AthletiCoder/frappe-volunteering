"""Capture historical transaction evidence for later accounting classification."""

import hashlib
import json
from datetime import date
from decimal import Decimal, InvalidOperation
from uuid import UUID

import frappe
from frappe import _
from frappe.utils import cint, cstr, nowdate

from volunteering.volunteering.chart_of_accounts_portal import SEVAMRITA_COMPANY
from volunteering.volunteering.supporting_documents import MAX_PROOF_BYTES, parse_proof_documents

DOCTYPE = "Historical Transaction"
ROUTE = "/volunteering/legacy-transactions"
ROLE = "Accounts Manager"
PAGE_SIZE = 30
MAX_TOTAL_BYTES = 15 * 1024 * 1024
FIELDS = ["name", "transaction_reference", "transaction_date", "amount", "currency", "creation", "modified"]


def can_access(user=None):
	user = user or frappe.session.user
	if user == "Administrator":
		# Frappe reports every role for Administrator, even without an assignment.
		return bool(frappe.db.exists("Has Role", {"parenttype": "User", "parent": user, "role": ROLE}))
	return ROLE in frappe.get_roles(user)


def require_access():
	if not can_access():
		frappe.throw(_("Only Accounts Managers can open Historical Transactions."), frappe.PermissionError)


def _with_bills(rows):
	if not rows:
		return rows
	by_name = {row.name: row for row in rows}
	for row in rows:
		row["bills"] = []
	for bill in frappe.get_all("File", filters={"attached_to_doctype": DOCTYPE,
		"attached_to_name": ["in", list(by_name)], "is_private": 1},
		fields=["name", "attached_to_name", "file_name", "file_url"], order_by="creation asc", limit_page_length=0):
		by_name[bill.attached_to_name]["bills"].append(bill)
	return rows


def _currency():
	currency = frappe.db.get_value("Company", SEVAMRITA_COMPANY, "default_currency")
	if not currency:
		frappe.throw(_("Set up Sevamrita Foundation before recording transactions."))
	return currency


@frappe.whitelist(methods=["POST"])
def get_workspace():
	require_access()
	return {"currency": _currency(), "today": nowdate(), "transactions": list_transactions(),
		"max_file_bytes": MAX_PROOF_BYTES, "max_total_bytes": MAX_TOTAL_BYTES}


@frappe.whitelist(methods=["POST"])
def list_transactions(before=None):
	require_access()
	filters = {"company": SEVAMRITA_COMPANY}
	if before:
		creation = frappe.db.get_value(DOCTYPE, {"name": before, **filters}, "creation")
		if not creation:
			frappe.throw(_("Reload the transaction list."))
		filters["creation"] = ["<", creation]
	rows = frappe.get_all(DOCTYPE, filters=filters, fields=FIELDS,
		order_by="creation desc, name desc", limit_page_length=PAGE_SIZE + 1)
	return {"rows": _with_bills(rows[:PAGE_SIZE]), "has_more": len(rows) > PAGE_SIZE}


def _parse_details(details, *, extra=()):
	data = frappe.parse_json(details)
	if not isinstance(data, dict) or set(data) - {"transaction_reference", "transaction_date", "amount", "attachments", *extra}:
		frappe.throw(_("Invalid transaction details."))
	reference = " ".join(cstr(data.get("transaction_reference")).split())
	if not reference or len(reference) > 140:
		frappe.throw(_("Enter a transaction reference of up to 140 characters."))
	try:
		transaction_date = date.fromisoformat(cstr(data.get("transaction_date")))
	except ValueError:
		frappe.throw(_("Enter a valid transaction date."))
	if transaction_date > date.fromisoformat(nowdate()):
		frappe.throw(_("Transaction date must not be in the future."))
	try:
		amount = Decimal(str(data.get("amount")))
	except (InvalidOperation, ValueError):
		frappe.throw(_("Enter a valid transaction amount."))
	if not amount.is_finite() or amount <= 0 or amount > Decimal("999999999999.99") or amount.as_tuple().exponent < -2:
		frappe.throw(_("Enter a positive amount with up to two decimal places."))
	bills = parse_proof_documents(data.get("attachments"), max_files=None)
	if sum(len(content) for _name, content in bills) > MAX_TOTAL_BYTES:
		frappe.throw(_("The combined bill attachments must be 15 MB or smaller."))
	values = {"transaction_reference": reference, "transaction_date": transaction_date, "amount": amount}
	return data, values, bills


def _lock_changes():
	# One change at a time, so two managers cannot save the same transaction together.
	frappe.db.get_value("DocType", DOCTYPE, "name", for_update=True)


def _duplicates(values, exclude=None):
	"""Saved entries with the same reference (ignoring case), date and amount."""
	filters = {"company": SEVAMRITA_COMPANY, **values}
	if exclude:
		filters["name"] = ["!=", exclude]
	# A locking read sees entries committed while this request waited for its turn.
	return _with_bills(frappe.db.get_values(DOCTYPE, filters, FIELDS, as_dict=True, for_update=True, order_by="creation desc"))


def _attach(name, bills):
	for filename, content in bills:
		file = frappe.get_doc({"doctype": "File", "file_name": filename, "content": content,
			"is_private": 1, "attached_to_doctype": DOCTYPE, "attached_to_name": name})
		file.flags.historical_transaction_attachment = True
		file.insert(ignore_permissions=True)


def _remove_bills(names):
	for name in names:
		file = frappe.get_doc("File", name)
		file.flags.historical_transaction_attachment = True
		file.delete(ignore_permissions=True)


def _saved(name):
	row = frappe.db.get_value(DOCTYPE, name, FIELDS, as_dict=True)
	return {"transaction": _with_bills([row])[0], "duplicates": []}


def _locked(name, expected_modified):
	name = cstr(name).strip()
	if frappe.db.get_value(DOCTYPE, name, "company", for_update=True) != SEVAMRITA_COMPANY:
		frappe.throw(_("This transaction no longer exists. Reload the page."))
	doc = frappe.get_doc(DOCTYPE, name, for_update=True)
	if cstr(doc.modified) != cstr(expected_modified):
		frappe.throw(_("This transaction was changed by someone else. Reload the page and try again."), frappe.TimestampMismatchError)
	return doc


@frappe.whitelist(methods=["POST"])
def save_transaction(details, request_id, allow_duplicate=0):
	"""Save a new entry, or return matching entries unsaved until the manager confirms."""
	require_access()
	_data, values, bills = _parse_details(details)
	try:
		key = UUID(cstr(request_id)).hex
	except ValueError:
		frappe.throw(_("Invalid submission reference. Reload the form."))
	name = hashlib.sha256(f"{frappe.session.user}:{key}".encode()).hexdigest()
	fingerprint = hashlib.sha256(json.dumps([values["transaction_reference"], str(values["transaction_date"]),
		str(values["amount"].quantize(Decimal("0.01"))),
		[(filename, hashlib.sha256(content).hexdigest()) for filename, content in bills]]).encode()).hexdigest()
	currency = _currency()

	_lock_changes()
	# A retry after a lost response returns the entry it already saved.
	stored = frappe.db.get_value(DOCTYPE, name, "fingerprint", for_update=True)
	if stored:
		if stored != fingerprint:
			frappe.throw(_("This submission was already saved with different details. Check the saved transactions."))
		return _saved(name)
	if not cint(allow_duplicate) and (matches := _duplicates(values)):
		return {"transaction": None, "duplicates": matches}

	doc = frappe.get_doc({"doctype": DOCTYPE, "company": SEVAMRITA_COMPANY, **values,
		"currency": currency, "fingerprint": fingerprint})
	doc.insert(ignore_permissions=True, set_name=name)
	_attach(doc.name, bills)
	return _saved(doc.name)


@frappe.whitelist(methods=["POST"])
def update_transaction(name, expected_modified, details, allow_duplicate=0):
	"""Correct an entry's details and add or remove its bills. Field changes stay in the version history."""
	require_access()
	data, values, bills = _parse_details(details, extra=("removed_bills",))
	removed = data.get("removed_bills") or []
	if not isinstance(removed, list) or not all(isinstance(bill, str) for bill in removed):
		frappe.throw(_("Invalid transaction details."))
	_lock_changes()
	doc = _locked(name, expected_modified)
	attached = {bill.name for bill in _with_bills([frappe._dict(name=doc.name)])[0]["bills"]}
	if set(removed) - attached:
		frappe.throw(_("A bill was already removed. Reload the page and try again."))
	identity_changed = (doc.transaction_reference.casefold() != values["transaction_reference"].casefold()
		or cstr(doc.transaction_date) != cstr(values["transaction_date"])
		or Decimal(str(doc.amount)) != values["amount"])
	if identity_changed and not cint(allow_duplicate) and (matches := _duplicates(values, exclude=doc.name)):
		return {"transaction": None, "duplicates": matches}

	doc.update(values)
	doc.save(ignore_permissions=True, ignore_version=False)
	_attach(doc.name, bills)
	# The File controller defers physical removal until this change commits.
	_remove_bills(dict.fromkeys(removed))
	return _saved(doc.name)


@frappe.whitelist(methods=["POST"])
def delete_transaction(name, expected_modified):
	require_access()
	_lock_changes()
	doc = _locked(name, expected_modified)
	_remove_bills([bill.name for bill in _with_bills([frappe._dict(name=doc.name)])[0]["bills"]])
	doc.delete(ignore_permissions=True)
	return {"name": doc.name, "deleted": True}
