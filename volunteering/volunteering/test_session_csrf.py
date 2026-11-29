"""Login token setup happens after validation and before concurrent page loads."""

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase

from volunteering.volunteering import session_csrf


class TestSessionCsrf(UnitTestCase):
	def setUp(self):
		super().setUp()
		self.session = frappe._dict(user="staff@example.com", sid="fresh-sid", data=frappe._dict(csrf_token=None))
		self.flags = frappe._dict()
		for name, value in (("session", self.session), ("flags", self.flags)):
			patched = patch.object(frappe, name, value)
			patched.start()
			self.addCleanup(patched.stop)
		self.response = SimpleNamespace(status_code=200)

	def test_hooks_cover_session_creation_and_the_response_before_it_is_sent(self):
		self.assertIn("volunteering.volunteering.session_csrf.mark_new_session", frappe.get_hooks("on_session_creation"))
		self.assertIn("volunteering.volunteering.session_csrf.initialize_new_session_csrf", frappe.get_hooks("after_request"))

	def test_creation_only_marks_the_session_without_changing_login_validation(self):
		with patch.object(session_csrf, "get_csrf_token") as generate, patch.object(frappe.db, "commit") as commit:
			session_csrf.mark_new_session()
			self.assertEqual(self.flags.sf_new_session_sid, "fresh-sid")
			self.assertIsNone(self.session.data.csrf_token)
			generate.assert_not_called()
			commit.assert_not_called()

	def test_successful_login_uses_the_standard_session_token_provider_once(self):
		session_csrf.mark_new_session()
		with patch.object(session_csrf, "get_csrf_token", return_value="standard-token") as generate:
			self.assertIs(session_csrf.initialize_new_session_csrf(self.response), self.response)
			generate.assert_called_once_with()

	def test_existing_token_is_not_replaced(self):
		session_csrf.mark_new_session()
		self.session.data.csrf_token = "already-established-token"
		with patch.object(session_csrf, "get_csrf_token") as generate:
			session_csrf.initialize_new_session_csrf(self.response)
			generate.assert_not_called()
		self.assertEqual(self.session.data.csrf_token, "already-established-token")

	def test_preflight_without_a_session_does_not_interrupt_other_response_hooks(self):
		with patch.object(frappe, "session", None), patch.object(session_csrf, "get_csrf_token") as generate:
			self.assertIs(session_csrf.initialize_new_session_csrf(self.response), self.response)
			generate.assert_not_called()

	def test_guest_failed_resumed_and_replaced_sessions_are_not_written(self):
		for user, sid, marker, status in (
			("Guest", "Guest", None, 200),
			("staff@example.com", "fresh-sid", "fresh-sid", 401),
			("staff@example.com", "resumed-sid", None, 200),
			("staff@example.com", "replacement-sid", "old-sid", 200),
		):
			with self.subTest(user=user, sid=sid, marker=marker, status=status):
				self.session.user, self.session.sid = user, sid
				self.flags.sf_new_session_sid = marker
				with patch.object(session_csrf, "get_csrf_token") as generate:
					session_csrf.initialize_new_session_csrf(SimpleNamespace(status_code=status))
					generate.assert_not_called()

	def test_does_not_add_commits_rollbacks_or_session_replacement(self):
		session_csrf.mark_new_session()
		with (
			patch.object(session_csrf, "get_csrf_token"),
			patch.object(frappe.db, "commit") as commit,
			patch.object(frappe.db, "rollback") as rollback,
		):
			session_csrf.initialize_new_session_csrf(self.response)
			commit.assert_not_called()
			rollback.assert_not_called()
		self.assertEqual(self.session.sid, "fresh-sid")

	def test_token_persistence_errors_are_not_silently_discarded(self):
		session_csrf.mark_new_session()
		with patch.object(session_csrf, "get_csrf_token", side_effect=frappe.QueryDeadlockError("session conflict")):
			with self.assertRaises(frappe.QueryDeadlockError):
				session_csrf.initialize_new_session_csrf(self.response)
