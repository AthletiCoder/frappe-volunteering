"""Delete the Board / Department Head roles now that authority is Grade based.

Runs after `migrate_authority_to_grade` has copied board authority onto
Employee.grade. Heads are set on Department.department_head.
"""

from __future__ import annotations

import frappe

from volunteering.volunteering.authority import (
	LEGACY_BOARD_ROLES,
	LEGACY_ROLE_DEPT_HEAD,
	departments_headed_by,
	get_grade_for_user,
)

OBSOLETE_ROLES = sorted(LEGACY_BOARD_ROLES | {LEGACY_ROLE_DEPT_HEAD})

# Role names are stored as values in these (doctype, fieldname) pairs.
ROLE_REFERENCE_TABLES = (
	("Has Role", "role"),
	("DocPerm", "role"),
	("Custom DocPerm", "role"),
	("Workspace Role", "role"),
	("Workflow Document State", "allow_edit"),
	("Workflow Transition", "allowed"),
	("Notification Recipient", "role"),
	("Notification Recipient", "receiver_by_role"),
	("Desk Icon Role", "role"),
)


def execute():
	for role in OBSOLETE_ROLES:
		_record_holders(role)
		# Even without the Role record, a leftover assignment still grants authority.
		_drop_role_references(role)
		if frappe.db.exists("Role", role):
			frappe.delete_doc("Role", role, ignore_permissions=True, force=True)

	frappe.clear_cache()


def _record_holders(role):
	"""Leave a note on each person, so the change can be traced or undone."""
	for user in frappe.get_all("Has Role", {"role": role, "parenttype": "User"}, pluck="parent"):
		if not frappe.db.exists("User", user):
			continue
		if role == LEGACY_ROLE_DEPT_HEAD:
			now = f"Head of department: {', '.join(departments_headed_by(user)) or 'none set'}."
		else:
			now = f"Authority now comes from grade: {get_grade_for_user(user) or 'none set'}."
		frappe.get_doc("User", user).add_comment("Info", f"Obsolete role {role} removed. {now}")


def _drop_role_references(role):
	for doctype, fieldname in ROLE_REFERENCE_TABLES:
		# Some of these tables, or their role column, differ between Frappe versions.
		if not frappe.db.table_exists(doctype) or not frappe.db.has_column(doctype, fieldname):
			continue
		frappe.db.sql(f"DELETE FROM `tab{doctype}` WHERE `{fieldname}` = %s", (role,))

	if frappe.db.exists("DocType", "Volunteering Accounting Settings"):
		if frappe.db.get_single_value("Volunteering Accounting Settings", "budget_override_role") == role:
			frappe.db.set_single_value("Volunteering Accounting Settings", "budget_override_role", None)

	_strip_from_digest_roles(role)


def _strip_from_digest_roles(role):
	if not frappe.db.exists("DocType", "Daily Work Log Settings"):
		return

	raw = frappe.db.get_single_value("Daily Work Log Settings", "digest_recipient_roles")
	if not raw or role not in raw:
		return

	remaining = [
		line.strip()
		for line in raw.replace(",", "\n").split("\n")
		if line.strip() and line.strip() != role
	]
	frappe.db.set_single_value(
		"Daily Work Log Settings", "digest_recipient_roles", "\n".join(remaining)
	)
