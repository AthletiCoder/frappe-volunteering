"""Role-separated employee and login administration in the Home portal."""

import frappe
from unittest.mock import patch
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from volunteering.volunteering.accounting_test_utils import (
	get_or_create_user,
	mute_accounting_test_emails,
)
from volunteering.volunteering.approval_routing import get_approval_band_for_employee
from volunteering.volunteering.employment_type import ensure_employment_type
from volunteering.volunteering.expense_approval_limits_portal import get_expense_approval_limits
from volunteering.volunteering.people_management import (
	get_employee_settings,
	get_hr_management_workspace,
	get_managed_employee,
	get_managed_user,
	get_system_management_workspace,
	save_employee_option,
	save_managed_employee,
	save_managed_user,
	send_managed_user_password_reset,
)


class IntegrationTestPeopleManagement(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.emails = mute_accounting_test_emails()
		cls.hr = get_or_create_user("people-home-hr@example.com", ["HR Manager"], "People HR")
		cls.system = get_or_create_user("people-home-system@example.com", ["System Manager"], "People System")
		cls.employee = get_or_create_user("people-home-ordinary@example.com", ["Employee"], "Ordinary")

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		cls.emails.close()
		frappe.flags.mute_emails = False
		super().tearDownClass()

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _new_user(self):
		return {
			"email": f"people-home-{frappe.generate_hash(length=8)}@example.com",
			"first_name": "Portal",
			"last_name": "Employee",
			"enabled": True,
			"user_type": "System User",
			"send_welcome_email": False,
			"role_mode": "roles",
			"roles": ["Employee"],
			"role_profiles": [],
		}

	def _new_employee(self, user_id):
		return {
			"first_name": "Portal",
			"last_name": "Employee",
			"gender": frappe.get_all("Gender", pluck="name", limit=1)[0],
			"date_of_birth": add_days(nowdate(), -9000),
			"date_of_joining": add_days(nowdate(), -30),
			"status": "Active",
			"user_id": user_id,
		}

	def test_roles_can_manage_only_their_own_records(self):
		frappe.set_user(self.employee)
		with self.assertRaises(frappe.PermissionError):
			get_hr_management_workspace()
		with self.assertRaises(frappe.PermissionError):
			get_system_management_workspace()

		frappe.set_user(self.hr)
		self.assertTrue(get_hr_management_workspace()["can_manage"])
		with self.assertRaises(frappe.PermissionError):
			get_system_management_workspace()
		with self.assertRaises(frappe.PermissionError):
			save_managed_user(self._new_user())

		frappe.set_user(self.system)
		self.assertTrue(get_system_management_workspace()["can_manage"])
		with self.assertRaises(frappe.PermissionError):
			get_hr_management_workspace()
		with self.assertRaises(frappe.PermissionError):
			save_managed_employee(self._new_employee(""))

	def test_system_creates_user_and_hr_links_employee(self):
		frappe.set_user(self.system)
		user = save_managed_user(self._new_user())["user"]
		self.assertEqual(user["user_type"], "System User")
		# ERPNext removes Employee on an unlinked User and adds it when HR links
		# an Employee record. The login account and employee lifecycle stay separate.
		self.assertNotIn("Employee", user["roles"])

		frappe.set_user(self.hr)
		employee = save_managed_employee(self._new_employee(user["name"]))["employee"]
		self.assertEqual(employee["user_id"], user["name"])
		self.assertEqual(get_managed_employee(employee["name"])["name"], employee["name"])
		self.assertIn("Employee", frappe.get_roles(user["name"]))
		updated_employee = save_managed_employee(
			{**employee, "first_name": "Updated"},
			name=employee["name"],
			expected_modified=employee["modified"],
		)["employee"]
		self.assertEqual(updated_employee["employee_name"], "Updated Employee")
		with self.assertRaisesRegex(frappe.ValidationError, "already linked"):
			save_managed_employee(self._new_employee(user["name"]))

		frappe.set_user(self.system)
		self.assertEqual(get_managed_user(user["name"])["employee"]["name"], employee["name"])
		current = get_managed_user(user["name"])
		saved = save_managed_user(
			{
				"first_name": current["first_name"],
				"last_name": current["last_name"],
				"enabled": True,
				"user_type": "System User",
				"role_mode": "roles",
				"roles": [],
			},
			name=user["name"],
			expected_modified=current["modified"],
		)["user"]
		self.assertIn("Employee", saved["roles"])
		self.assertIn("Employee", frappe.get_roles(user["name"]))
		with self.assertRaisesRegex(frappe.ValidationError, "includes the Employee role"):
			save_managed_user(
				{
					"first_name": current["first_name"],
					"last_name": current["last_name"],
					"enabled": True,
					"user_type": "System User",
					"role_mode": "profiles",
					"role_profiles": [],
				},
				name=user["name"],
			)

	def test_hr_managers_can_set_work_logging_and_personal_leave_independently(self):
		frappe.set_user(self.hr)
		employee = save_managed_employee(self._new_employee(""))["employee"]
		self.assertEqual(employee["work_logs"], "Default")
		employee = save_managed_employee(
			{**employee, "work_logs": "Disabled"}, employee["name"], employee["modified"],
		)["employee"]
		self.assertEqual(employee["work_logs"], "Disabled")
		self.assertEqual(employee["personal_leave"], "Applicable")
		employee = save_managed_employee(
			{**employee, "work_logs": "Default", "personal_leave": "Not applicable"},
			employee["name"], employee["modified"],
		)["employee"]
		self.assertEqual(employee["work_logs"], "Default")
		self.assertEqual(employee["personal_leave"], "Not applicable")

		frappe.set_user("Administrator")
		clerk = get_or_create_user("people-requirements-clerk@example.com", ["HR User"])
		frappe.set_user(clerk)
		self.assertNotIn("work_logs", get_managed_employee(employee["name"]))
		with self.assertRaises(frappe.PermissionError):
			save_managed_employee({**employee, "personal_leave": "Applicable"}, employee["name"], employee["modified"])

	def test_employee_settings_create_and_rename_preserve_employee_links(self):
		frappe.set_user(self.hr)
		suffix = frappe.generate_hash(length=8)
		employee = self._new_employee("")
		options = {}
		for kind, field, label in (
			("departments", "department", f"Outreach {suffix}"),
			("designations", "designation", f"Outreach Coordinator {suffix}"),
			("grades", "grade", f"Outreach Level {suffix}"),
			("employment_types", "employment_type", f"Unpaid Outreach {suffix}"),
		):
			rows = save_employee_option(kind, label)
			row = next(row for row in rows if row["label"] == label)
			options[kind] = (field, row)
			employee[field] = row["name"]

		saved_employee = save_managed_employee(employee)["employee"]["name"]
		limits_before = get_expense_approval_limits()
		for kind, (field, row) in options.items():
			label = f"{row['label']} Updated"
			rows = save_employee_option(kind, label, row["name"], row["modified"])
			renamed = next(entry for entry in rows if entry["label"] == label)
			self.assertEqual(renamed["employee_count"], 1)
			self.assertEqual(get_managed_employee(saved_employee)[field], renamed["name"])
			self.assertIn(renamed["name"], get_hr_management_workspace()["options"][kind])
			self.assertNotIn(row["name"], get_hr_management_workspace()["options"][kind])

		grade = get_managed_employee(saved_employee)["grade"]
		limits_after = get_expense_approval_limits()
		self.assertNotEqual(limits_before["modified"], limits_after["modified"])
		self.assertEqual(next(row for row in limits_after["rows"] if row["grade"] == grade)["expense_claim_limit"], 0)

	def test_employee_settings_enforce_role_versions_and_employment_type(self):
		frappe.set_user(self.employee)
		with self.assertRaises(frappe.PermissionError):
			get_employee_settings()
		with self.assertRaises(frappe.PermissionError):
			save_employee_option("departments", "Ordinary Employee Department")

		frappe.set_user(self.hr)
		suffix = frappe.generate_hash(length=8)
		label = f"Unpaid Outreach {suffix}"
		row = next(row for row in save_employee_option("employment_types", label) if row["label"] == label)
		with self.assertRaisesRegex(frappe.ValidationError, "changed"):
			save_employee_option("employment_types", f"{label} Updated", row["name"], "stale")
		with self.assertRaisesRegex(frappe.ValidationError, "between paid and unpaid"):
			save_employee_option("employment_types", f"Paid Outreach {suffix}", row["name"], row["modified"])

	def test_employee_can_hold_multiple_designations_without_changing_approval_band(self):
		frappe.set_user(self.hr)
		suffix = frappe.generate_hash(length=8)
		primary = f"Programme Officer {suffix}"
		additional = [f"Training Lead {suffix}", f"Outreach Lead {suffix}"]
		for title in (primary, *additional):
			save_employee_option("designations", title)

		details = self._new_employee("")
		with self.assertRaisesRegex(frappe.ValidationError, "primary designation"):
			save_managed_employee({**details, "additional_designations": additional})
		saved = save_managed_employee({
			**details, "designation": primary, "additional_designations": [additional[0], primary, *additional],
		})
		employee = saved["employee"]
		self.assertEqual(employee["additional_designations"], additional)
		row = next(row for row in saved["workspace"]["employees"] if row["name"] == employee["name"])
		self.assertEqual(row["additional_designations"], additional)
		self.assertEqual(get_approval_band_for_employee(employee["name"]), primary)

		# Older clients send the original employee fields only.
		updated = save_managed_employee({**details, "designation": primary}, name=employee["name"],
			expected_modified=employee["modified"])["employee"]
		self.assertEqual(updated["additional_designations"], additional)

		option = next(row for row in get_employee_settings()["designations"] if row["name"] == additional[0])
		self.assertEqual(option["employee_count"], 1)
		new_title = f"{additional[0]} Updated"
		save_employee_option("designations", new_title, option["name"], option["modified"])
		self.assertEqual(get_managed_employee(employee["name"])["additional_designations"], [new_title, additional[1]])
		self.assertEqual(get_approval_band_for_employee(employee["name"]), primary)

	def test_employee_directory_classifies_unpaid_using_employment_type(self):
		frappe.set_user("Administrator")
		unpaid_type = ensure_employment_type("Unpaid Directory Test")
		frappe.set_user(self.hr)
		result = save_managed_employee(self._new_employee(""))
		employee = result["employee"]
		row = next(row for row in result["workspace"]["employees"] if row["name"] == employee["name"])
		self.assertFalse(row["is_unpaid"])
		updated = save_managed_employee(
			{**employee, "employment_type": unpaid_type},
			name=employee["name"],
			expected_modified=employee["modified"],
		)
		row = next(row for row in updated["workspace"]["employees"] if row["name"] == employee["name"])
		self.assertTrue(row["is_unpaid"])
		self.assertEqual(row["status"], "Active")

	def test_stale_edits_and_self_lockout_are_rejected(self):
		frappe.set_user(self.system)
		created = save_managed_user(self._new_user())["user"]
		with self.assertRaisesRegex(frappe.ValidationError, "changed after you opened"):
			save_managed_user(
				{
					**self._new_user(),
					"first_name": "Updated",
				},
				name=created["name"],
				expected_modified="old-modified-value",
			)
		self_record = get_managed_user(self.system)
		with self.assertRaisesRegex(frappe.ValidationError, "cannot disable your own"):
			save_managed_user(
				{
					"first_name": self_record["first_name"],
					"last_name": self_record["last_name"],
					"enabled": False,
					"user_type": "System User",
					"role_mode": "roles",
					"roles": ["System Manager"],
				},
				name=self.system,
				expected_modified=self_record["modified"],
			)

	def test_system_manager_can_disable_another_login(self):
		frappe.set_user(self.system)
		details = self._new_user()
		details["roles"] = ["Projects User"]
		created = save_managed_user(details)["user"]
		details["enabled"] = False
		updated = save_managed_user(
			details,
			name=created["name"],
			expected_modified=created["modified"],
		)["user"]
		self.assertFalse(updated["enabled"])
		self.assertFalse(frappe.db.get_value("User", created["name"], "enabled"))

	def test_password_reset_is_role_scoped_and_never_returns_the_link(self):
		frappe.set_user(self.system)
		created = save_managed_user(self._new_user())["user"]
		with patch(
			"frappe.core.doctype.user.user.User._reset_password",
			return_value="https://example.com/private-reset-link",
		) as reset:
			result = send_managed_user_password_reset(created["name"])
			self.assertEqual(result, {"user": created["name"], "modified": str(created["modified"])})
			reset.assert_called_once_with(send_email=True)

			for user in (self.employee, self.hr):
				frappe.set_user(user)
				with self.assertRaises(frappe.PermissionError):
					send_managed_user_password_reset(created["name"])
			frappe.set_user(self.system)
			with self.assertRaises(frappe.PermissionError):
				send_managed_user_password_reset("Administrator")
			reset.assert_called_once()

	def test_reset_returns_updated_version_for_following_save(self):
		frappe.set_user(self.system)
		details = self._new_user()
		created = save_managed_user(details)["user"]
		with patch("frappe.core.doctype.user.user.User.password_reset_mail") as mail:
			result = send_managed_user_password_reset(
				created["name"], expected_modified=created["modified"]
			)
			mail.assert_called_once()
		self.assertNotEqual(result["modified"], str(created["modified"]))
		self.assertEqual(result["modified"], str(frappe.db.get_value("User", created["name"], "modified")))
		self.assertEqual(set(result), {"user", "modified"})
		saved = save_managed_user(
			{**details, "first_name": "Pending edit", "enabled": False},
			name=created["name"], expected_modified=result["modified"],
		)["user"]
		self.assertEqual(saved["first_name"], "Pending edit")
		self.assertFalse(saved["enabled"])

	def test_reset_rejects_stale_editor_without_advancing_its_version(self):
		frappe.set_user(self.system)
		created = save_managed_user(self._new_user())["user"]
		frappe.db.set_value("User", created["name"], "first_name", "Another administrator")
		with patch("frappe.core.doctype.user.user.User._reset_password") as reset:
			with self.assertRaisesRegex(frappe.ValidationError, "changed after you opened"):
				send_managed_user_password_reset(created["name"], expected_modified=created["modified"])
			reset.assert_not_called()

	def test_disabled_user_cannot_receive_reset_link(self):
		frappe.set_user(self.system)
		details = self._new_user()
		created = save_managed_user(details)["user"]
		details["enabled"] = False
		save_managed_user(
			details, name=created["name"], expected_modified=created["modified"]
		)
		with patch("frappe.core.doctype.user.user.User._reset_password") as reset:
			with self.assertRaisesRegex(frappe.ValidationError, "Enable this user"):
				send_managed_user_password_reset(created["name"])
			reset.assert_not_called()

	def test_role_profile_assignment_uses_frappes_effective_roles(self):
		frappe.set_user("Administrator")
		profile_name = f"People Portal {frappe.generate_hash(length=8)}"
		frappe.get_doc(
			{"doctype": "Role Profile", "role_profile": profile_name, "roles": [{"role": "Employee"}]}
		).insert(ignore_permissions=True)
		frappe.set_user(self.system)
		details = self._new_user()
		details.update({"role_mode": "profiles", "roles": [], "role_profiles": [profile_name]})
		user = save_managed_user(details)["user"]
		self.assertEqual(user["role_profiles"], [profile_name])
		self.assertNotIn("Employee", user["roles"])
