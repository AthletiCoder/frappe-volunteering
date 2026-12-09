"""Keep new supplier details on the purchase until the order is approved."""

import re
from html import escape

import frappe
from frappe import _
from frappe.utils import cstr

DETAILS_FIELD = "home_purchase_supplier_details"
PAN_FIELD = "home_purchase_supplier_pan"
STAGING_SUPPLIER = "Home Purchase - Supplier Pending Approval"
DETAIL_FIELDS = ("name", "phone", "address", "pan", "gstin")
PAN_PATTERN = re.compile(r"[A-Z]{5}[0-9]{4}[A-Z]")


def normalise_details(raw):
	if not isinstance(raw, dict) or set(raw) - set(DETAIL_FIELDS) or any(
		value is not None and not isinstance(value, str) for value in raw.values()
	):
		frappe.throw(_("Enter valid supplier details."))
	details = {field: cstr(raw.get(field)).strip() for field in DETAIL_FIELDS}
	if any(not details[field] for field in ("name", "address", "pan")):
		frappe.throw(_("Enter supplier name, address and PAN."))
	for field, maximum in (("name", 140), ("phone", 40), ("address", 1000), ("gstin", 15)):
		if len(details[field]) > maximum:
			frappe.throw(_("The supplier {0} is too long.").format(field.upper() if field == "gstin" else field))
	details["pan"] = details["pan"].upper()
	details["gstin"] = details["gstin"].upper()
	if not PAN_PATTERN.fullmatch(details["pan"]):
		frappe.throw(_("Enter a PAN with five letters, four digits and a final letter."))
	if details["gstin"] and (
		not re.fullmatch(r"[0-9]{2}[A-Z0-9]{13}", details["gstin"])
		or details["gstin"][2:12] != details["pan"]
	):
		frappe.throw(_("Enter a 15-character GSTIN that matches the supplier's PAN."))
	if details["name"].casefold() == STAGING_SUPPLIER.casefold():
		frappe.throw(_("Enter the actual supplier name."))
	return details


def matching_suppliers(pan, name="", *, lock=False):
	"""Include PANs from standard/regional fields and earlier Home registrations."""
	pan = cstr(pan).strip().upper()
	if not PAN_PATTERN.fullmatch(pan):
		return []
	supplier = frappe.qb.DocType("Supplier")
	match = (
		(supplier[PAN_FIELD] == pan)
		| (supplier.tax_id == pan)
		| supplier.tax_id.like(f"__{pan}___")
		| supplier.supplier_details.like(f"PAN: {pan}<%")
	)
	if frappe.db.has_column("Supplier", "pan"):
		match |= supplier.pan == pan
	if name:
		match |= supplier.supplier_name == name
	query = (
		frappe.qb.from_(supplier)
		.select(supplier.name, supplier.supplier_name, supplier.disabled, supplier.tax_id)
		.where(match & (supplier.supplier_name != STAGING_SUPPLIER))
		.orderby(supplier.supplier_name, supplier.name)
	)
	if lock:
		query = query.for_update()
	return query.run(as_dict=True)


def _duplicate_supplier(rows):
	if not rows:
		return
	enabled = [row.supplier_name for row in rows if not row.disabled]
	if enabled:
		frappe.throw(_("A supplier with this PAN or name already exists. Select {0} from the supplier list.").format(
			", ".join(escape(name) for name in enabled[:5])
		))
	frappe.throw(_("The matching supplier record is disabled. Ask Accounts to review it."))


def _insert_supplier(name, details=None):
	doc = frappe.get_doc({
		"doctype": "Supplier", "supplier_name": name, "supplier_type": "Company",
		"supplier_group": frappe.db.get_value("Supplier Group", {"is_group": 0}, "name"),
	})
	if details:
		doc.set(PAN_FIELD, details["pan"])
		doc.tax_id = details["gstin"]
		doc.supplier_details = "<br>".join(
			f"{label}: {escape(details[field])}"
			for field, label in (("pan", "PAN"), ("phone", "Phone"), ("address", "Address"))
			if details[field]
		)
		if doc.meta.has_field("pan"):
			doc.pan = details["pan"]
	else:
		doc.supplier_details = _("Reserved for unapproved Home purchase orders.")
	doc.insert(ignore_permissions=True)
	return doc.name


def pending_supplier(company, details):
	frappe.db.get_value("Company", company, "name", for_update=True)
	_duplicate_supplier(matching_suppliers(details["pan"], details["name"], lock=True))
	return frappe.db.get_value("Supplier", {"supplier_name": STAGING_SUPPLIER}, "name", for_update=True) or _insert_supplier(STAGING_SUPPLIER)


def register_supplier(company, details, *, approve=False):
	frappe.db.get_value("Company", company, "name", for_update=True)
	by_pan = matching_suppliers(details["pan"], lock=True)
	if approve and len(by_pan) == 1:
		existing = by_pan[0]
		same_identity = (
			existing.supplier_name.casefold() == details["name"].casefold()
			and (not details["gstin"] or details["gstin"] == existing.tax_id)
		)
		if not existing.disabled and same_identity:
			return existing.name
	_duplicate_supplier(by_pan or matching_suppliers(details["pan"], details["name"], lock=True))
	return _insert_supplier(details["name"], details)


def validate_pending_supplier(doc, method=None):
	proposed = doc.get(DETAILS_FIELD)
	staging = doc.supplier and frappe.get_cached_value("Supplier", doc.supplier, "supplier_name") == STAGING_SUPPLIER
	if proposed or staging:
		if doc.docstatus == 1:
			frappe.throw(_("Approve this order from Home → Purchase approvals to register the proposed supplier."))
		if not (doc.get("home_purchase_request_key") and proposed and staging):
			frappe.throw(_("Choose a registered supplier. The reserved record is only for supplier proposals from Home."))
