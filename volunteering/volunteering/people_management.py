# Copyright (c) 2026, Vadiraj Tirtha Das and contributors
# For license information, please see license.txt

"""Narrow, role-separated people administration for the staff portal.

HR roles manage Employee records. System Managers manage login accounts and
access roles. The APIs deliberately expose only the fields used by these two
workflows instead of serialising the very large User and Employee documents.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

import frappe
from frappe import _
from frappe.permissions import AUTOMATIC_ROLES
from frappe.utils import cint, cstr, getdate, now_datetime, validate_email_address

from volunteering.volunteering.employee_designations import ADDITIONAL_DESIGNATIONS_FIELD, additional_designations_by_employee
from volunteering.volunteering.employment_type import UNPAID_EMPLOYMENT_TYPE, is_unpaid_employment_type
from volunteering.volunteering.employee_requirements import requirement_changes, requirements_on, save_requirements

SEVAMRITA_COMPANY = "Sevamrita Foundation"
HR_ROLES = frozenset({"HR Manager", "HR User"})
SYSTEM_ROLE = "System Manager"
STANDARD_USERS = frozenset({"Administrator", "Guest"})
EMPLOYEE_STATUSES = frozenset({"Active", "Inactive", "Suspended", "Left"})
USER_TYPES = frozenset({"System User", "Website User"})
EMPLOYEE_OPTION_TYPES = {
	"departments": ("Department", "department_name", "department"),
	"designations": ("Designation", "designation_name", "designation"),
	"grades": ("Employee Grade", "name", "grade"),
	"employment_types": ("Employment Type", "employee_type_name", "employment_type"),
}


def can_manage_employees(user=None):
	user = user or frappe.session.user
	return user == "Administrator" or bool(HR_ROLES.intersection(frappe.get_roles(user)))


def can_manage_employee_settings(user=None):
	user = user or frappe.session.user
	return user == "Administrator" or "HR Manager" in frappe.get_roles(user)


def can_manage_users(user=None):
	user = user or frappe.session.user
	return user == "Administrator" or SYSTEM_ROLE in frappe.get_roles(user)


def _require_employee_manager():
	if not can_manage_employees():
		frappe.throw(
			_("Only an HR Manager, HR User or Administrator may manage employees."),
			frappe.PermissionError,
		)


def _require_user_manager():
	if not can_manage_users():
		frappe.throw(
			_("Only a System Manager or Administrator may manage user accounts and roles."),
			frappe.PermissionError,
		)


def _company():
	if frappe.db.exists("Company", SEVAMRITA_COMPANY):
		return SEVAMRITA_COMPANY
	frappe.throw(_("Set up Sevamrita Foundation before managing employees."))


def _text(value, maximum, label=None, required=False):
	value = cstr(value).strip()
	if required and not value:
		frappe.throw(_("{0} is required.").format(label or _("Value")))
	if len(value) > maximum:
		frappe.throw(_("{0} is too long (maximum {1} characters).").format(label or _("Value"), maximum))
	return value


def _check_modified(doc, expected_modified, label):
	if expected_modified and str(doc.modified) != str(expected_modified):
		frappe.throw(_("This {0} changed after you opened it. Refresh and try again.").format(label))


def _names(doctype, filters=None):
	if not frappe.db.exists("DocType", doctype):
		return []
	return frappe.get_all(doctype, filters=filters or {}, pluck="name", order_by="name", limit=1000)


def _employee_fields():
	meta = frappe.get_meta("Employee")
	fields = [
		"name",
		"modified",
		"employee_name",
		"first_name",
		"middle_name",
		"last_name",
		"status",
		"gender",
		"date_of_birth",
		"date_of_joining",
		"relieving_date",
		"user_id",
		"department",
		"designation",
		"employment_type",
		"reports_to",
		"cell_number",
		"company_email",
		"personal_email",
	]
	if meta.has_field("grade"):
		fields.append("grade")
	return [field for field in fields if field in {"name", "modified"} or meta.has_field(field)]


def _employee_row(row):
	result = {field: row.get(field) for field in _employee_fields()}
	if can_manage_employee_settings():
		result.update(requirements_on(row.name))
	result["additional_designations"] = [item.designation for item in row.get(ADDITIONAL_DESIGNATIONS_FIELD) or []]
	manager = result.get("reports_to")
	result["reporting_manager_name"] = (
		frappe.db.get_value("Employee", manager, "employee_name") if manager else ""
	)
	return result


def _employee_options():
	company = _company()
	employees = frappe.get_all(
		"Employee",
		filters={"company": company} if company else {},
		fields=["name", "employee_name", "status", "user_id"],
		order_by="employee_name, name",
		limit=1000,
	)
	linked_users = set(
		frappe.get_all("Employee", filters={"user_id": ["is", "set"]}, pluck="user_id", limit=10000)
	)
	users = frappe.get_all(
		"User",
		filters={"enabled": 1, "name": ["not in", list(STANDARD_USERS)]},
		fields=["name", "full_name", "user_type"],
		order_by="full_name, name",
		limit=1000,
	)
	return {
		"company": company,
		"genders": _names("Gender"),
		"departments": _names("Department", {"company": company}) if company else _names("Department"),
		"designations": _names("Designation"),
		"supports_additional_designations": frappe.get_meta("Employee").has_field(ADDITIONAL_DESIGNATIONS_FIELD),
		"grades": _names("Employee Grade"),
		"employment_types": _names("Employment Type"),
		"reporting_managers": employees,
		# An already-linked user remains available while editing that employee;
		# the server still prevents linking it to a second Employee.
		"users": [{**row, "linked": row.name in linked_users} for row in users],
		"statuses": sorted(EMPLOYEE_STATUSES),
	}


@frappe.whitelist(methods=["POST"])
def get_hr_management_workspace():
	_require_employee_manager()
	company = _company()
	fields = [
		"name",
		"employee_name",
		"status",
		"user_id",
		"department",
		"designation",
		"reports_to",
		"date_of_joining",
		"modified",
	]
	meta = frappe.get_meta("Employee")
	fields.extend(field for field in ("grade", "employment_type") if meta.has_field(field))
	employees = frappe.get_all(
		"Employee",
		filters={"company": company} if company else {},
		fields=fields,
		order_by="employee_name, name",
		limit=1000,
	)
	additional = additional_designations_by_employee(row.name for row in employees)
	return {
		"can_manage": True,
		"can_manage_employee_settings": can_manage_employee_settings(),
		"employees": [
			{
				**employee,
				"is_unpaid": is_unpaid_employment_type(employee.get("employment_type")),
				"additional_designations": additional.get(employee.name, []),
			}
			for employee in employees
		],
		"options": _employee_options(),
	}


@frappe.whitelist(methods=["POST"])
def get_managed_employee(name):
	_require_employee_manager()
	doc = frappe.get_doc("Employee", cstr(name).strip())
	if doc.company != _company():
		frappe.throw(_("This employee is outside Sevamrita Foundation."), frappe.PermissionError)
	return _employee_row(doc)


def _employee_values(details):
	raw = frappe.parse_json(details) if isinstance(details, str) else details
	if not isinstance(raw, dict):
		frappe.throw(_("Employee details must be a valid object."))
	status = _text(raw.get("status") or "Active", 20, _("Status"), required=True)
	if status not in EMPLOYEE_STATUSES:
		frappe.throw(_("Choose a valid employee status."))
	values = {
		"first_name": _text(raw.get("first_name"), 140, _("First name"), required=True),
		"middle_name": _text(raw.get("middle_name"), 140, _("Middle name")),
		"last_name": _text(raw.get("last_name"), 140, _("Last name")),
		"status": status,
		"gender": _text(raw.get("gender"), 140, _("Gender"), required=True),
		"date_of_birth": getdate(raw.get("date_of_birth")) if raw.get("date_of_birth") else None,
		"date_of_joining": getdate(raw.get("date_of_joining")) if raw.get("date_of_joining") else None,
		"relieving_date": getdate(raw.get("relieving_date")) if raw.get("relieving_date") else None,
		"user_id": _text(raw.get("user_id"), 140, _("User ID")),
		"department": _text(raw.get("department"), 140, _("Department")),
		"designation": _text(raw.get("designation"), 140, _("Designation")),
		"employment_type": _text(raw.get("employment_type"), 140, _("Employment type")),
		"reports_to": _text(raw.get("reports_to"), 140, _("Reports to")),
		"cell_number": _text(raw.get("cell_number"), 40, _("Mobile")),
		"company_email": _text(raw.get("company_email"), 140, _("Company email")),
		"personal_email": _text(raw.get("personal_email"), 140, _("Personal email")),
	}
	if not values["date_of_birth"]:
		frappe.throw(_("Date of birth is required."))
	if not values["date_of_joining"]:
		frappe.throw(_("Date of joining is required."))
	if status == "Left" and not values["relieving_date"]:
		frappe.throw(_("Relieving date is required when the employee status is Left."))
	for field in ("company_email", "personal_email"):
		if values[field]:
			validate_email_address(values[field], throw=True)
	if values["user_id"]:
		if values["user_id"] in STANDARD_USERS or not frappe.db.exists("User", values["user_id"]):
			frappe.throw(_("Choose an existing non-standard User account."))
	if frappe.get_meta("Employee").has_field("grade"):
		values["grade"] = _text(raw.get("grade"), 140, _("Grade"))
	if "additional_designations" in raw:
		titles = raw["additional_designations"]
		if not isinstance(titles, list) or any(not isinstance(title, str) for title in titles):
			frappe.throw(_("Choose additional designations from the list."))
		if frappe.get_meta("Employee").has_field(ADDITIONAL_DESIGNATIONS_FIELD):
			values[ADDITIONAL_DESIGNATIONS_FIELD] = [
				{"designation": _text(title, 140, _("Designation"), required=True)} for title in titles
			]
		elif titles:
			frappe.throw(_("Additional designations are unavailable until the site is updated."))
	return values


@frappe.whitelist(methods=["POST"])
def save_managed_employee(details, name=None, expected_modified=None):
	_require_employee_manager()
	company = _company()
	if not company:
		frappe.throw(_("Set up Sevamrita Foundation before adding employees."))
	details = frappe.parse_json(details)
	values = _employee_values(details)
	requirements = requirement_changes(details)
	if name:
		doc = frappe.get_doc("Employee", cstr(name).strip(), for_update=True)
		if doc.company != company:
			frappe.throw(_("This employee is outside Sevamrita Foundation."), frappe.PermissionError)
		_check_modified(doc, expected_modified, _("employee"))
	else:
		doc = frappe.new_doc("Employee")
		doc.company = company
	if values.get("reports_to") and values["reports_to"] == doc.name:
		frappe.throw(_("An employee cannot report to themselves."))
	if values.get("user_id"):
		other = frappe.db.get_value("Employee", {"user_id": values["user_id"]}, "name")
		if other and other != doc.name:
			frappe.throw(_("That User account is already linked to employee {0}.").format(other))
	for field, value in values.items():
		if frappe.get_meta("Employee").has_field(field):
			doc.set(field, value)
	doc.flags.ignore_permissions = True
	doc.save()
	save_requirements(doc.name, requirements)
	return {"employee": _employee_row(doc), "workspace": get_hr_management_workspace()}


def _require_employee_settings_manager():
	if not can_manage_employee_settings():
		frappe.throw(_("Only an HR Manager or Administrator can manage employee settings."), frappe.PermissionError)


def _employee_option_protection(doctype, row, label):
	from volunteering.volunteering.accounting_setup import DEFAULT_DESIGNATIONS, DEFAULT_GRADES, DEPARTMENT_NAMES

	if doctype == "Department":
		return label in DEPARTMENT_NAMES or (cint(row.is_group) and not row.parent_department)
	if doctype == "Designation":
		return label in DEFAULT_DESIGNATIONS
	if doctype == "Employee Grade":
		return label in DEFAULT_GRADES
	return label == UNPAID_EMPLOYMENT_TYPE


def _employee_option_rows(kind, company):
	doctype, label_field, employee_field = EMPLOYEE_OPTION_TYPES[kind]
	fields = ["name", "modified"]
	if label_field != "name":
		fields.append(label_field)
	filters = {}
	if doctype == "Department":
		fields.extend(("is_group", "parent_department"))
		filters["company"] = company
	employees = frappe.get_all("Employee", fields=["name", employee_field])
	additional = additional_designations_by_employee(row.name for row in employees) if doctype == "Designation" else {}
	counts = Counter()
	for row in employees:
		counts.update({row.get(employee_field), *additional.get(row.name, [])})
	return [
		{
			"name": row.name,
			"label": row.get(label_field),
			"modified": str(row.modified),
			"employee_count": counts[row.name],
			"built_in": bool(_employee_option_protection(doctype, row, row.get(label_field))),
			"is_unpaid": doctype == "Employment Type" and is_unpaid_employment_type(row.name),
		}
		for row in frappe.get_all(doctype, filters=filters, fields=fields, order_by=label_field)
	]


@frappe.whitelist(methods=["POST"])
def get_employee_settings():
	_require_employee_settings_manager()
	company = _company()
	return {kind: _employee_option_rows(kind, company) for kind in EMPLOYEE_OPTION_TYPES}


def _validate_employee_option_rename(doc, label_field, label):
	old_label = doc.get(label_field)
	if _employee_option_protection(doc.doctype, doc, old_label):
		frappe.throw(_("This option is used by ERP defaults and cannot be renamed."))
	if doc.doctype == "Employment Type" and is_unpaid_employment_type(old_label) != is_unpaid_employment_type(label):
		frappe.throw(_("Create a separate employment type to change between paid and unpaid."))
	if doc.doctype in ("Designation", "Employee Grade"):
		from volunteering.volunteering.doctype.volunteering_accounting_settings.volunteering_accounting_settings import (
			get_grade_limit_map,
		)

		limits = get_grade_limit_map()
		if any(name in limits for name in (old_label, label)) and frappe.db.exists(
			"Employee", {"designation": ["in", [old_label, label]], "grade": ["is", "not set"]}
		):
			frappe.throw(_("Assign an employee grade to staff using this designation before renaming it."))


@frappe.whitelist(methods=["POST"])
def save_employee_option(kind, label, name=None, expected_modified=None):
	_require_employee_settings_manager()
	if not isinstance(kind, str) or kind not in EMPLOYEE_OPTION_TYPES:
		frappe.throw(_("Choose an employee settings list."))
	doctype, label_field, _employee_field = EMPLOYEE_OPTION_TYPES[kind]
	company = _company()
	target = label = _text(label, 140, _("Name"), required=True)
	if doctype == "Department":
		from erpnext.setup.doctype.department.department import get_abbreviated_name

		target = get_abbreviated_name(label, company)
		_text(target, 140, _("Department name"))
	if doctype == "Employee Grade":
		# Serialize grade changes with the approval limits editor.
		from volunteering.volunteering.expense_approval_limits_portal import LIMITS_DOCTYPE

		limits = frappe.get_doc(LIMITS_DOCTYPE, LIMITS_DOCTYPE, for_update=True)

	if name:
		doc = frappe.get_doc(doctype, _text(name, 140), for_update=True)
		if doctype == "Department" and doc.company != company:
			frappe.throw(_("Choose a Sevamrita department."), frappe.PermissionError)
		if not expected_modified or str(doc.modified) != cstr(expected_modified):
			frappe.throw(_("This option changed after you opened it. Reload and try again."))
		if label != doc.get(label_field):
			_validate_employee_option_rename(doc, label_field, label)
			new_name = frappe.rename_doc(doctype, doc.name, target, show_alert=False)
			values = {"modified": now_datetime()}
			if doctype == "Department":
				values[label_field] = label
			frappe.db.set_value(doctype, new_name, values)
			if doctype == "Employee Grade":
				# Rename updates the grade links but does not bump the parent version.
				frappe.db.set_single_value(LIMITS_DOCTYPE, "modified", now_datetime())
	else:
		values = {label_field: label}
		if doctype == "Department":
			values["company"] = company
		if doctype == "Employee Grade":
			values = {"__newname": label}
		doc = frappe.get_doc({"doctype": doctype, **values}).insert()
		if doctype == "Employee Grade":
			limits.append("designation_limits", {
				"designation": doc.name,
				"max_approve_amount": 0,
				"max_expense_claim_amount": 0,
			})
			limits.save(ignore_permissions=True)
	return _employee_option_rows(kind, company)


def _available_roles():
	return frappe.get_all(
		"Role",
		filters={"disabled": 0, "name": ["not in", list(AUTOMATIC_ROLES)]},
		fields=["name", "desk_access"],
		order_by="name",
		limit=1000,
	)


def _role_profiles():
	if not frappe.db.exists("DocType", "Role Profile"):
		return []
	result = []
	for name in _names("Role Profile"):
		doc = frappe.get_doc("Role Profile", name)
		result.append({"name": name, "roles": sorted({row.role for row in doc.roles})})
	return result


def _user_row(row):
	employee = frappe.db.get_value(
		"Employee", {"user_id": row.name}, ["name", "employee_name", "status"], as_dict=True
	)
	return {
		"name": row.name,
		"full_name": row.full_name,
		"enabled": cint(row.enabled),
		"user_type": row.user_type,
		"modified": row.modified,
		"employee": employee,
	}


def _user_detail(doc):
	row = _user_row(doc)
	row.update(
		{
			"first_name": doc.first_name,
			"middle_name": doc.middle_name,
			"last_name": doc.last_name,
			"roles": sorted({item.role for item in doc.roles if item.role not in AUTOMATIC_ROLES}),
			"role_profiles": sorted({item.role_profile for item in (doc.get("role_profiles") or [])}),
		}
	)
	return row


@frappe.whitelist(methods=["POST"])
def get_system_management_workspace():
	_require_user_manager()
	rows = frappe.get_all(
		"User",
		filters={"name": ["not in", list(STANDARD_USERS)]},
		fields=["name", "full_name", "enabled", "user_type", "modified"],
		order_by="full_name, name",
		limit=1000,
	)
	return {
		"can_manage": True,
		"users": [_user_row(row) for row in rows],
		"roles": _available_roles(),
		"role_profiles": _role_profiles(),
		"user_types": sorted(USER_TYPES),
	}


@frappe.whitelist(methods=["POST"])
def get_managed_user(name):
	_require_user_manager()
	name = cstr(name).strip()
	if name in STANDARD_USERS:
		frappe.throw(_("Standard system users are not editable from this portal."), frappe.PermissionError)
	return _user_detail(frappe.get_doc("User", name))


def _selected_names(values: Iterable | str | None):
	if isinstance(values, str):
		values = frappe.parse_json(values)
	if not isinstance(values, (list, tuple, set)):
		return []
	selected = set()
	for value in values:
		value = _text(value, 140)
		if value:
			selected.add(value)
	return sorted(selected)


def _validate_access_selection(raw):
	mode = cstr(raw.get("role_mode") or "roles").strip()
	if mode not in {"roles", "profiles"}:
		frappe.throw(_("Choose direct roles or role profiles."))
	roles = _selected_names(raw.get("roles"))
	profiles = _selected_names(raw.get("role_profiles"))
	allowed_roles = {row.name for row in _available_roles()}
	allowed_profiles = set(_names("Role Profile"))
	if set(roles) - allowed_roles:
		frappe.throw(_("One or more selected roles are unavailable."))
	if set(profiles) - allowed_profiles:
		frappe.throw(_("One or more selected role profiles are unavailable."))
	return mode, roles, profiles


def _effective_roles(mode, roles, profiles):
	if mode == "roles":
		return set(roles)
	result = set()
	for profile in profiles:
		result.update(row.role for row in frappe.get_doc("Role Profile", profile).roles)
	return result


@frappe.whitelist(methods=["POST"])
def save_managed_user(details, name=None, expected_modified=None):
	_require_user_manager()
	raw = frappe.parse_json(details) if isinstance(details, str) else details
	if not isinstance(raw, dict):
		frappe.throw(_("User details must be a valid object."))
	first_name = _text(raw.get("first_name"), 140, _("First name"), required=True)
	middle_name = _text(raw.get("middle_name"), 140, _("Middle name"))
	last_name = _text(raw.get("last_name"), 140, _("Last name"))
	enabled = cint(raw.get("enabled"))
	requested_type = _text(raw.get("user_type") or "System User", 40, _("User type"), required=True)
	if requested_type not in USER_TYPES:
		frappe.throw(_("Choose System User or Website User."))
	mode, roles, profiles = _validate_access_selection(raw)
	effective_roles = _effective_roles(mode, roles, profiles)

	if name:
		name = cstr(name).strip()
		if name in STANDARD_USERS:
			frappe.throw(
				_("Standard system users are not editable from this portal."), frappe.PermissionError
			)
		doc = frappe.get_doc("User", name)
		_check_modified(doc, expected_modified, _("user"))
	else:
		email = _text(raw.get("email"), 140, _("Email"), required=True).lower()
		validate_email_address(email, throw=True)
		if email in STANDARD_USERS or frappe.db.exists("User", email):
			frappe.throw(_("A User with that email already exists."))
		doc = frappe.new_doc("User")
		doc.email = email
		doc.send_welcome_email = cint(raw.get("send_welcome_email"))

	# ERPNext derives the Employee role from an Employee → User link. A direct
	# role edit must not silently remove that access. A Role Profile must contain
	# Employee itself because Frappe replaces the User's roles from the profile.
	linked_employee = frappe.db.exists("Employee", {"user_id": doc.name}) if doc.name else None
	if linked_employee and "Employee" not in effective_roles:
		if mode == "profiles":
			frappe.throw(_("A linked employee needs a Role Profile that includes the Employee role."))
		roles = sorted({*roles, "Employee"})
		effective_roles.add("Employee")

	if doc.name == frappe.session.user:
		if not enabled:
			frappe.throw(_("You cannot disable your own account."))
		if SYSTEM_ROLE in frappe.get_roles(frappe.session.user) and SYSTEM_ROLE not in effective_roles:
			frappe.throw(_("You cannot remove your own System Manager access."))

	doc.first_name = first_name
	doc.middle_name = middle_name
	doc.last_name = last_name
	doc.enabled = enabled
	doc.user_type = requested_type
	doc.set("roles", [])
	doc.set("role_profiles", [])
	if mode == "profiles":
		for profile in profiles:
			doc.append("role_profiles", {"role_profile": profile})
	else:
		for role in roles:
			doc.append("roles", {"role": role})
	doc.flags.ignore_permissions = True
	doc.save()
	# Other installed apps may add roles in after_insert hooks. Reload so the
	# editor reflects the actual stored access rather than its pre-hook state.
	return {
		"user": _user_detail(frappe.get_doc("User", doc.name)),
		"workspace": get_system_management_workspace(),
	}


@frappe.whitelist(methods=["POST"])
def send_managed_user_password_reset(name, expected_modified=None):
	"""Email Frappe's one-time password-reset link without exposing it to staff."""
	_require_user_manager()
	name = _text(name, 140, _("User"), required=True)
	if name in STANDARD_USERS:
		frappe.throw(_("Standard system users cannot be reset from this portal."), frappe.PermissionError)
	# Keep the version check and reset in one locked transaction. The editor may
	# retain unsaved changes, so it must not adopt a concurrent admin's version.
	doc = frappe.get_doc("User", name, for_update=True)
	_check_modified(doc, expected_modified, _("user"))
	if not cint(doc.enabled):
		frappe.throw(_("Enable this user account before sending a password reset link."))
	doc.validate_reset_password()
	doc._reset_password(send_email=True)
	return {"user": doc.name, "modified": str(doc.modified)}
