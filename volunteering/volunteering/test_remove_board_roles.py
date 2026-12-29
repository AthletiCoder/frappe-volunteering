"""The old board and department head roles go completely; grades and departments decide."""

import frappe
from frappe.tests import IntegrationTestCase

from volunteering.patches import remove_obsolete_board_roles as patch
from volunteering.volunteering.accounting_test_utils import get_or_create_user
from volunteering.volunteering.authority import is_department_head_user, user_has_board_of_directors


class TestRemoveBoardRoles(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		for role in patch.OBSOLETE_ROLES:
			if not frappe.db.exists("Role", role):
				frappe.get_doc({"doctype": "Role", "role_name": role}).insert(ignore_permissions=True)
		self.user = get_or_create_user(f"{frappe.generate_hash(length=8)}@example.com", ["Employee", "Wiki User"])
		doc = frappe.get_doc("User", self.user)
		for role in patch.OBSOLETE_ROLES:
			doc.append("roles", {"role": role})
		doc.save(ignore_permissions=True)

	def left(self):
		return set(frappe.get_all("Has Role", {"role": ["in", patch.OBSOLETE_ROLES]}, pluck="role"))

	def test_the_roles_and_their_authority_are_gone(self):
		self.assertEqual(len(patch.OBSOLETE_ROLES), 5)
		self.assertTrue(user_has_board_of_directors(self.user))
		self.assertTrue(is_department_head_user(self.user))
		frappe.db.set_single_value(
			"Daily Work Log Settings",
			"digest_recipient_roles",
			"Executive Board Member\nHR Manager\nNGO Board Chairperson",
		)
		patch.execute()
		self.assertFalse(frappe.get_all("Role", {"name": ["in", patch.OBSOLETE_ROLES]}))
		self.assertEqual(self.left(), set())
		self.assertFalse(user_has_board_of_directors(self.user))
		self.assertFalse(is_department_head_user(self.user))
		self.assertEqual(
			frappe.db.get_single_value("Daily Work Log Settings", "digest_recipient_roles"), "HR Manager"
		)
		# Their other roles stay, and the removal is written on their record.
		self.assertIn("Wiki User", frappe.get_roles(self.user))
		notes = frappe.get_all(
			"Comment", {"reference_doctype": "User", "reference_name": self.user}, pluck="content"
		)
		self.assertEqual(sum("Obsolete role" in note for note in notes), 5)

	def test_a_department_head_keeps_that_place_without_the_role(self):
		name = frappe.db.get_value("Department", {"name": ["!=", "All Departments"]})
		before = frappe.db.get_value("Department", name, "department_head")
		self.addCleanup(frappe.db.set_value, "Department", name, "department_head", before)
		frappe.db.set_value("Department", name, "department_head", self.user)
		patch.execute()
		self.assertTrue(is_department_head_user(self.user))

	def test_an_assignment_left_behind_by_a_deleted_role_is_removed_too(self):
		frappe.db.delete("Role", {"name": "NGO Board Chairperson"})
		patch.execute()
		self.assertEqual(self.left(), set())
		patch.execute()  # Running again changes nothing.
