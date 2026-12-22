"""People in Home: one directory, with a tab for each thing a role may already see.

Read only. Each tab loads and saves through its own service, which checks access again.
"""

import frappe
from frappe import _
from frappe.utils import nowdate

from volunteering.volunteering.advance_freeze import direct_reports, employee_for_user
from volunteering.volunteering.employee_bank_accounts import _is_accounts_manager, _is_hr_manager
from volunteering.volunteering.employee_designations import additional_designations_by_employee
from volunteering.volunteering.employee_requirements import leave_applies, requirements_by_employee
from volunteering.volunteering.employment_type import is_unpaid_employment_type
from volunteering.volunteering.hr_policy import is_policy_manager
from volunteering.volunteering.hr_resources import is_payroll_manager
from volunteering.volunteering.people_management import (
	SEVAMRITA_COMPANY,
	can_manage_employee_settings,
	can_manage_employees,
)


def people_tabs():
	return {
		"record": can_manage_employees(),
		"bank": _is_hr_manager() or _is_accounts_manager(),
		"leave": is_policy_manager(),
		"salary": is_payroll_manager(),
	}


@frappe.whitelist(methods=["POST"])
def get_people():
	tabs = people_tabs()
	own = employee_for_user(required=False)
	has_team = bool(own and direct_reports(own))
	if not any(tabs.values()) and not has_team:
		frappe.throw(
			_("Only an HR Manager, HR User, Accounts Manager, Administrator or a manager with direct reports can open People."),
			frappe.PermissionError,
		)
	return {
		"tabs": tabs,
		"has_team": has_team,
		"own_employee": own,
		"can_manage_employee_settings": can_manage_employee_settings(),
		"today": nowdate(),
		"people": _directory(tabs) if any(tabs.values()) else [],
	}


def _directory(tabs):
	fields = ["name", "employee_name", "status"]
	if tabs["record"]:
		fields += ["user_id", "department", "designation", "grade", "employment_type"]
	# Bank details cover every employee; the other tabs only Sevamrita's.
	people = frappe.get_all(
		"Employee", filters={} if tabs["bank"] else {"company": SEVAMRITA_COMPANY},
		fields=fields, order_by="employee_name asc, name asc", limit_page_length=0,
	)
	if tabs["record"]:
		additional = additional_designations_by_employee(row.name for row in people)
		for row in people:
			row["is_unpaid"] = is_unpaid_employment_type(row.pop("employment_type"))
			row["additional_designations"] = additional.get(row.name, [])
	if tabs["leave"]:
		today = nowdate()
		history = requirements_by_employee([row.name for row in people], today)
		for row in people:
			row["leave_applies"] = leave_applies(row.name, today, history)
	return people
