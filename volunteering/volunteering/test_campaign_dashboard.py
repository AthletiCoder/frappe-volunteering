# Copyright (c) 2026, Vadiraj Tirtha Das and Contributors
# See license.txt

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import nowdate

from volunteering.volunteering import campaign_dashboard as cd
from volunteering.volunteering.test_utils import unique_mobile


class TestCampaignDashboard(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.event = frappe.get_doc(
			{
				"doctype": "NGO Event",
				"title": f"Campaign-{frappe.generate_hash(length=8)}",
				"startdate": nowdate(),
				"enddate": nowdate(),
			}
		).insert(ignore_permissions=True)
		self.coordinator = self.make_user("NGO Coordinator")
		self.volunteer = frappe.get_doc(
			{
				"doctype": "Volunteer",
				"first_name": "Asha",
				"last_name": "Rao",
				"mobile_number": unique_mobile(),
			}
		).insert(ignore_permissions=True)
		self.participation = frappe.get_doc(
			{
				"doctype": "Participation",
				"event": self.event.name,
				"volunteer": self.volunteer.name,
				"temp_full_name": "Asha Rao",
				"extra_details": [{"question": "Pickup slot", "answer": "Morning"}],
			}
		).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")

	def make_user(self, role=None):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"cd-{frappe.generate_hash(length=6)}@example.com",
				"first_name": "Coordinator",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		if role:
			user.add_roles(role)
		return user

	def test_outsider_cannot_open_dashboard(self):
		outsider = self.make_user()
		frappe.set_user(outsider.name)
		with self.assertRaises(frappe.PermissionError):
			cd.get_dashboard(self.event.name)

	def test_dashboard_lists_rows_questions_and_presets(self):
		frappe.set_user(self.coordinator.name)
		data = cd.get_dashboard(self.event.name)
		row = next(r for r in data["rows"] if r["name"] == self.participation.name)
		self.assertEqual(row["display_name"], "Asha Rao")
		self.assertEqual(row["q:Pickup slot"], "Morning")
		self.assertIn("q:Pickup slot", [f["key"] for f in data["fields"]])
		everything = next(v for v in data["views"] if v["preset"] == "everything")
		self.assertIn("q:Pickup slot", everything["columns"])
		self.assertEqual(
			[v["preset"] for v in data["views"][:4]], ["follow_up", "shipping", "attendance", "everything"]
		)

	def test_update_cell_saves_field_and_reports_conflicts(self):
		frappe.set_user(self.coordinator.name)
		result = cd.update_cell(
			self.participation.name, "logging_status", "Reminded", str(self.participation.modified)
		)
		self.assertFalse(result["conflict"])
		self.assertEqual(result["row"]["logging_status"], "Reminded")

		stale = cd.update_cell(
			self.participation.name, "logging_status", "Completed", str(self.participation.modified)
		)
		self.assertTrue(stale["conflict"])
		self.assertEqual(stale["row"]["logging_status"], "Reminded")

	def test_update_cell_rejects_fields_outside_the_grid(self):
		frappe.set_user(self.coordinator.name)
		with self.assertRaises(frappe.ValidationError):
			cd.update_cell(self.participation.name, "rm_rating", 1)

	def test_question_answers_can_be_set_cleared_and_deleted(self):
		frappe.set_user(self.coordinator.name)
		cd.add_question(self.event.name, "T-shirt size")
		row = cd.update_cell(self.participation.name, "q:T-shirt size", "M")["row"]
		self.assertEqual(row["q:T-shirt size"], "M")

		row = cd.update_cell(self.participation.name, "q:T-shirt size", "")["row"]
		self.assertNotIn("q:T-shirt size", row)

		with self.assertRaises(frappe.ValidationError):
			cd.update_cell(self.participation.name, "q:Not a question", "x")

		with self.assertRaises(frappe.ValidationError):
			cd.add_question(self.event.name, "pickup SLOT")

		removed = cd.delete_question(self.event.name, "Pickup slot")
		self.assertEqual(removed["removed_answers"], 1)
		self.assertNotIn("Pickup slot", cd.event_questions(self.event.name))

	def test_bulk_update_sets_many_rows(self):
		other = frappe.get_doc(
			{
				"doctype": "Participation",
				"event": self.event.name,
				"volunteer": self.volunteer.name,
				"temp_full_name": "Ravi",
			}
		).insert(ignore_permissions=True)
		frappe.set_user(self.coordinator.name)
		result = cd.bulk_update([self.participation.name, other.name], "shipping_status", "Delivered")
		self.assertEqual(result["errors"], [])
		self.assertEqual({r["shipping_status"] for r in result["rows"]}, {"Delivered"})

	def test_views_save_override_presets_and_respect_owners(self):
		frappe.set_user(self.coordinator.name)
		cd.save_view("Logging follow-up", ["temp_phone"], preset="follow_up")
		custom = cd.save_view("Callbacks", ["temp_phone", "comments"], event=self.event.name, is_shared=1)
		views = cd.get_dashboard(self.event.name)["views"]
		follow_up = next(v for v in views if v["preset"] == "follow_up")
		self.assertTrue(follow_up["customised"])
		self.assertEqual(follow_up["columns"], ["temp_phone"])
		self.assertIn("Callbacks", [v["view_name"] for v in views])

		other = self.make_user("NGO Coordinator")
		frappe.set_user(other.name)
		shared = next(v for v in cd.get_dashboard(self.event.name)["views"] if v["id"] == custom)
		self.assertFalse(shared["mine"])
		with self.assertRaises(frappe.PermissionError):
			cd.delete_view(custom)

	def test_reassign_moves_participant_to_another_coordinator(self):
		new_manager = self.make_user("NGO Coordinator")
		frappe.set_user(self.coordinator.name)
		row = cd.reassign(self.participation.name, new_manager.name)
		self.assertEqual(row["relationship_manager"], new_manager.name)

		outsider = self.make_user()
		with self.assertRaises(frappe.ValidationError):
			cd.reassign(self.participation.name, outsider.name)
