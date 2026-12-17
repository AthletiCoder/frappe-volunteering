"""Dated per-employee settings HR uses for work logging and leave.

Paid or unpaid status plays no part: HR decides both for each employee.
"""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import getdate, nowdate

DOCTYPE = "Employee Work Leave Requirement"
DEFAULTS = {"work_logs": "Default", "personal_leave": "Applicable"}
OPTIONS = {"work_logs": ("Default", "Disabled"), "personal_leave": ("Applicable", "Not applicable")}
# Values saved before leave became an entitlement setting.
LEGACY_LEAVE = {"Visible": "Applicable", "Hidden": "Not applicable"}
LEAVE_OFF_MESSAGE = "The leave system is not enabled for you. Contact HR if this is a mistake."


def requirements_by_employee(employees, through):
	if not employees or not frappe.db.table_exists(DOCTYPE):
		return {}
	history = defaultdict(list)
	for row in frappe.get_all(
		DOCTYPE,
		filters={"employee": ["in", list(employees)], "effective_from": ["<=", getdate(through)]},
		fields=["employee", "effective_from", *DEFAULTS],
		order_by="effective_from desc",
		limit_page_length=0,
	):
		history[row.employee].append(row)
	return history


def requirements_on(employee, day=None, history=None):
	if not employee:
		return DEFAULTS.copy()
	day = getdate(day or nowdate())
	if history is None:
		history = requirements_by_employee([employee], day)
	row = next((row for row in history.get(employee, ()) if getdate(row.effective_from) <= day), DEFAULTS)
	values = {field: row.get(field) or default for field, default in DEFAULTS.items()}
	values["personal_leave"] = LEGACY_LEAVE.get(values["personal_leave"], values["personal_leave"])
	return values


def work_logs_disabled(employee, day=None, history=None):
	return bool(employee and requirements_on(employee, day, history)["work_logs"] == "Disabled")


def work_logs_required_during(employee, start, end, history=None):
	"""True if HR required work logging for any day from start to end."""
	if not employee:
		return False
	start, end = getdate(start), getdate(end)
	if history is None:
		history = requirements_by_employee([employee], end)
	if not work_logs_disabled(employee, start, history):
		return True
	return any(
		start < getdate(row.effective_from) <= end and (row.get("work_logs") or DEFAULTS["work_logs"]) != "Disabled"
		for row in history.get(employee, ())
	)


def leave_applies(employee, day=None, history=None):
	"""True when HR has made the leave system applicable to this employee on day."""
	return bool(employee and requirements_on(employee, day, history)["personal_leave"] == "Applicable")


def requirement_changes(details):
	changes = {field: details[field] for field in DEFAULTS if field in details}
	if not changes:
		return {}
	if frappe.session.user != "Administrator" and "HR Manager" not in frappe.get_roles():
		frappe.throw(_("Only an HR Manager or Administrator can change work and leave settings."), frappe.PermissionError)
	for field, value in changes.items():
		if value not in OPTIONS[field]:
			frappe.throw(_("Choose a valid work or leave setting."))
	if not frappe.db.table_exists(DOCTYPE):
		if all(value == DEFAULTS[field] for field, value in changes.items()):
			return {}
		frappe.throw(_("Work and leave settings are unavailable until the site is updated."))
	return changes


def save_requirements(employee, changes):
	if not changes:
		return
	# The caller holds the Employee record lock.
	today = getdate(nowdate())
	current = requirements_on(employee, today)
	values = {**current, **changes}
	if values == current:
		return
	name = frappe.db.get_value(DOCTYPE, {"employee": employee, "effective_from": today}, "name", for_update=True)
	doc = frappe.get_doc(DOCTYPE, name) if name else frappe.get_doc({
		"doctype": DOCTYPE, "employee": employee, "effective_from": today,
	})
	doc.update(values)
	doc.save(ignore_permissions=True)
