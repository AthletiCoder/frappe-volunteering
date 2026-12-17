"""Carry forward legacy leave eligibility until an employee's first dated HR setting."""

import frappe
from frappe.utils import getdate, nowdate

from volunteering.volunteering.employee_requirements import DOCTYPE, LEGACY_LEAVE
from volunteering.volunteering.employment_type import is_unpaid_employment_type
from volunteering.volunteering import hr_policy


def execute():
	if not frappe.db.table_exists(DOCTYPE):
		return
	for old, new in LEGACY_LEAVE.items():
		frappe.db.set_value(DOCTYPE, {"personal_leave": old}, "personal_leave", new, update_modified=False)
	if hr_policy.policy_on().get("apply_to_unpaid"):
		return
	for employee in frappe.get_all("Employee", filters={"status": "Active"}, fields=["name", "employment_type", "date_of_joining"]):
		if not is_unpaid_employment_type(employee.employment_type):
			continue
		start = getdate(employee.date_of_joining or nowdate())
		# Seed the original policy only for dates before any saved HR choice takes effect.
		if frappe.db.exists(DOCTYPE, {"employee": employee.name, "effective_from": ["<=", start]}):
			continue
		frappe.get_doc({
			"doctype": DOCTYPE, "employee": employee.name, "effective_from": start,
			"work_logs": "Default", "personal_leave": "Not applicable",
		}).insert(ignore_permissions=True)
