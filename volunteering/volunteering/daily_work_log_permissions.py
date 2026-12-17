import frappe
from frappe import _
from volunteering.volunteering.employee_requirements import work_logs_disabled


HR_ROLES = {"HR Manager", "HR User", "System Manager"}


def validate_daily_work_log(doc, method=None):
	"""Non-HR users may only create work logs for themselves."""
	if doc.is_new() and work_logs_disabled(doc.employee, doc.date):
		frappe.throw(_("Work logging is disabled for this employee on this date."), frappe.PermissionError)
	if frappe.session.user == "Administrator":
		return

	roles = set(frappe.get_roles(frappe.session.user))
	if roles.intersection(HR_ROLES):
		return

	session_employee = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name")
	if not session_employee:
		frappe.throw(_("Your user is not linked to an Employee record."))

	if not doc.employee:
		doc.employee = session_employee
	elif doc.employee != session_employee:
		frappe.throw(_("You can only create Daily Work Logs for yourself."))


def get_permission_query_conditions(user):
	if not user:
		user = frappe.session.user

	if user == "Administrator":
		return ""

	roles = set(frappe.get_roles(user))
	if roles.intersection(HR_ROLES):
		return ""

	manager_employee = frappe.db.get_value("Employee", {"user_id": user}, "name")
	conditions = []

	own_employee = manager_employee
	if own_employee:
		conditions.append(f"`tabDaily Work Log`.employee = {frappe.db.escape(own_employee)}")

	if manager_employee:
		conditions.append(
			f"""`tabDaily Work Log`.employee IN (
				SELECT name FROM `tabEmployee` WHERE reports_to = {frappe.db.escape(manager_employee)}
			)"""
		)

	if conditions:
		return f"({' OR '.join(conditions)})"

	return "1=0"


def has_permission(doc, ptype, user):
	if not user:
		user = frappe.session.user

	if user == "Administrator":
		return True

	roles = set(frappe.get_roles(user))
	if roles.intersection(HR_ROLES):
		return True

	if ptype in {"read", "print", "email", "export", "report"}:
		return can_view_work_log(doc, user)

	if ptype in {"write", "create", "submit", "cancel", "delete"}:
		return can_edit_work_log(doc, user)

	return False


def can_view_work_log(doc, user):
	employee = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if not employee:
		return False

	if doc.employee == employee:
		return True

	return frappe.db.get_value("Employee", doc.employee, "reports_to") == employee


def can_edit_work_log(doc, user):
	employee = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if not employee:
		return False

	if doc.employee != employee or work_logs_disabled(employee):
		return False

	if doc.docstatus == 1 and doc.status == "Reviewed":
		return False

	return True


def can_review_work_log(doc):
	user = frappe.session.user
	employee = frappe.db.get_value("Employee", doc.employee, ["user_id", "reports_to"], as_dict=True)
	if not employee or employee.user_id == user:
		return False

	if user == "Administrator":
		return True

	roles = set(frappe.get_roles(user))
	if roles.intersection(HR_ROLES):
		return True

	manager_employee = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if not manager_employee:
		return False

	return employee.reports_to == manager_employee
