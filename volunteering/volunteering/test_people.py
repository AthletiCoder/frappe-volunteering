import frappe
from frappe.tests import IntegrationTestCase

from volunteering.volunteering import employee_bank_accounts as banking
from volunteering.volunteering.accounting_test_utils import get_or_create_department, get_or_create_employee, get_or_create_user, mute_accounting_test_emails
from volunteering.volunteering.home_service import _hr_management_actions, _team_actions
from volunteering.volunteering.people import get_people
from volunteering.volunteering.people_management import SEVAMRITA_COMPANY
from volunteering.volunteering.test_employee_bank_accounts import details

PRIVATE = {"user_id", "department", "designation", "grade", "is_unpaid", "additional_designations"}
NUMBER = "998877665544"


class IntegrationTestPeople(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		mute_accounting_test_emails()
		frappe.set_user("Administrator")
		department = get_or_create_department("People Test")
		cls.users = {
			"hr": get_or_create_user("people.hr@example.com", ["Employee", "HR Manager"]),
			"hr_user": get_or_create_user("people.hruser@example.com", ["HR User"]),
			"accounts": get_or_create_user("people.accounts@example.com", ["Accounts Manager"]),
			"system": get_or_create_user("people.system@example.com", ["System Manager"]),
			"lead": get_or_create_user("people.lead@example.com", ["Employee"]),
			"staff": get_or_create_user("people.staff@example.com", ["Employee"]),
		}
		cls.employees = {key: get_or_create_employee(cls.users[key], department, f"People {key}") for key in ("hr", "lead", "staff")}

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		frappe.db.savepoint("people")
		self.addCleanup(self.rollback)
		for employee in self.employees.values():
			frappe.db.set_value("Employee", employee, {"company": SEVAMRITA_COMPANY, "status": "Active", "reports_to": None})
		frappe.db.set_value("Employee", self.employees["staff"], "reports_to", self.employees["lead"])

	def rollback(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="people")

	def test_each_role_gets_only_its_tabs_and_fields(self):
		expected = {
			"hr": {"record", "bank", "leave", "salary"},
			"hr_user": {"record"},
			"accounts": {"bank", "salary"},
			"system": {"leave", "salary"},
		}
		for role, tabs in expected.items():
			with self.subTest(role):
				frappe.set_user(self.users[role])
				data = get_people()
				self.assertEqual({tab for tab, allowed in data["tabs"].items() if allowed}, tabs)
				row = next(row for row in data["people"] if row["name"] == self.employees["staff"])
				self.assertEqual(PRIVATE & set(row), PRIVATE if "record" in tabs else set())
				self.assertEqual("leave_applies" in row, "leave" in tabs)
				self.assertNotIn("employment_type", row)

	def test_a_manager_gets_only_their_team_and_staff_get_nothing(self):
		frappe.set_user(self.users["lead"])
		data = get_people()
		self.assertTrue(data["has_team"])
		self.assertFalse(any(data["tabs"].values()))
		self.assertEqual(data["people"], [])
		frappe.set_user(self.users["staff"])
		self.assertRaises(frappe.PermissionError, get_people)

	def test_bank_details_are_masked_for_hr_and_full_for_accounts(self):
		staff = self.employees["staff"]
		frappe.set_user(self.users["hr"])
		saved = banking.enter_bank_details_for_employee(staff, details(NUMBER), "Verified against the cancelled cheque")
		seen = banking.get_employee_bank_details(staff)
		self.assertEqual(set(seen["current"]), {"bank_name", "account_number_masked", "ifsc"})
		self.assertNotIn(NUMBER, frappe.as_json(seen))
		self.assertTrue(seen["can_enter"])
		self.assertFalse(seen["can_view_all"])

		own = banking.get_employee_bank_details(self.employees["hr"])
		self.assertTrue(own["is_own"])
		self.assertFalse(own["can_enter"])
		self.assertIsNone(own["current"])

		frappe.set_user(self.users["accounts"])
		full = banking.get_employee_bank_details(staff)
		self.assertEqual((full["current"]["name"], full["current"]["account_number"]), (saved["name"], NUMBER))
		self.assertFalse(full["can_enter"])
		everyone = next(row for row in banking.get_all_employee_bank_details()["employees"] if row["employee"] == staff)
		self.assertEqual({key: full[key] for key in everyone}, everyone)

		for role in ("hr_user", "system", "lead", "staff"):
			frappe.set_user(self.users[role])
			self.assertRaises(frappe.PermissionError, banking.get_employee_bank_details, staff)

	def test_the_android_app_still_gets_the_links_it_can_open(self):
		"""The web menu combines these into People; the server must keep sending them."""
		frappe.set_user(self.users["hr"])
		links = {row["id"]: row["route"] for row in _hr_management_actions({"HR Manager"})}
		self.assertEqual({key: links.get(key) for key in ("manage_employees", "payroll", "leave_taken", "employee_bank_details")}, {
			"manage_employees": "/volunteering/hr-management",
			"payroll": "/volunteering/hr-management/payroll",
			"leave_taken": "/volunteering/hr-management/leave-taken",
			"employee_bank_details": "/volunteering/bank-account?enter=1",
		})
		self.assertEqual({row["id"]: row["route"] for row in _team_actions()}["my_team"], "/volunteering/team")
