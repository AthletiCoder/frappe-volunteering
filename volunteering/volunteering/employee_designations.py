"""Additional job titles held alongside the standard Employee designation."""

from collections import defaultdict

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

ADDITIONAL_DESIGNATIONS_FIELD = "sf_additional_designations"
DESIGNATION_ASSIGNMENT = "Employee Designation Assignment"


def setup_employee_designations():
	create_custom_fields({
		"Employee": [{
			"fieldname": ADDITIONAL_DESIGNATIONS_FIELD,
			"label": "Additional designations",
			"fieldtype": "Table MultiSelect",
			"options": DESIGNATION_ASSIGNMENT,
			"insert_after": "designation",
		}],
	})


def additional_designations_by_employee(employee_names):
	names = list(employee_names)
	if not names or not frappe.get_meta("Employee").has_field(ADDITIONAL_DESIGNATIONS_FIELD):
		return {}
	rows = frappe.get_all(
		DESIGNATION_ASSIGNMENT,
		filters={"parent": ["in", names], "parenttype": "Employee", "parentfield": ADDITIONAL_DESIGNATIONS_FIELD},
		fields=["parent", "designation"],
		order_by="idx asc",
	)
	assignments = defaultdict(list)
	for row in rows:
		assignments[row.parent].append(row.designation)
	return dict(assignments)


def validate_additional_designations(employee, method=None):
	rows = employee.get(ADDITIONAL_DESIGNATIONS_FIELD) or []
	if not rows:
		return
	if not employee.designation:
		frappe.throw(_("Choose a primary designation before adding other designations."))
	# Changing the primary designation can promote a title already assigned.
	seen = {employee.designation.casefold()}
	for row in list(rows):
		key = row.designation.casefold() if row.designation else ""
		if key in seen:
			employee.remove(row)
		else:
			seen.add(key)
