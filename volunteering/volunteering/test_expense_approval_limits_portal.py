import base64
from io import BytesIO

import frappe
from frappe.tests import IntegrationTestCase
from pypdf import PdfWriter

from volunteering.volunteering.accounting_test_utils import get_or_create_user
from volunteering.volunteering.expense_approval_limits_portal import (
	REVISION_DOCTYPE,
	get_expense_approval_limits,
	save_expense_approval_limits,
)
from volunteering.volunteering.home_service import _hr_management_actions


class IntegrationTestExpenseApprovalLimitsPortal(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.hr = get_or_create_user("limits-hr@example.com", ["HR Manager"])
		cls.hr_staff = get_or_create_user("limits-hr-staff@example.com", ["HR User"])
		cls.accounts = get_or_create_user("limits-accounts@example.com", ["Accounts Manager"])

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _form(self, user):
		frappe.set_user(user)
		payload = get_expense_approval_limits()
		rows = [{column: row[column] for column in ("grade", "expense_claim_limit")} for row in payload["rows"]]
		manager = next(row for row in rows if row["grade"] == "Manager")
		manager["expense_claim_limit"] += 100
		return payload, rows, manager

	def test_hr_can_change_limits_and_attach_private_proof(self):
		payload, rows, manager = self._form(self.hr)
		actions = _hr_management_actions(frappe.get_roles())
		self.assertIn("expense_approval_limits", {row["id"] for row in actions})
		buffer = BytesIO()
		writer = PdfWriter()
		writer.add_blank_page(width=72, height=72)
		writer.write(buffer)
		previous = next(row for row in payload["rows"] if row["grade"] == "Manager")
		updated = save_expense_approval_limits(
			rows,
			attachments=[{"file_name": "approval-note.pdf", "content": base64.b64encode(buffer.getvalue()).decode()}],
			expected_modified=payload["modified"],
			advance_limits={"Manager": 0},
		)
		current = next(row for row in updated["rows"] if row["grade"] == "Manager")
		self.assertEqual(current["expense_claim_limit"], manager["expense_claim_limit"])
		self.assertEqual(current["advance_approval_limit"], 0)
		history = updated["history"][0]
		self.assertEqual(history["owner"], self.hr)
		self.assertEqual(history["changes"], [{
			"grade": "Manager", "previous": previous["expense_claim_limit"], "new": manager["expense_claim_limit"],
			"advance_approval": {"previous": previous["advance_approval_limit"], "new": 0},
		}])
		self.assertEqual(len(history["attachments"]), 1)
		file = frappe.get_doc("File", history["attachments"][0]["name"])
		self.assertEqual((file.attached_to_doctype, file.attached_to_name), (REVISION_DOCTYPE, history["name"]))
		self.assertTrue(file.is_private)
		self.assertIn("%PDF-", str(file.get_content()[:10]))
		self.assertFalse(file.has_permission("write", user=self.hr))

		frappe.set_user(self.accounts)
		self.assertEqual(get_expense_approval_limits()["history"][0]["name"], history["name"])
		self.assertTrue(file.is_downloadable())
		frappe.set_user(self.hr_staff)
		self.assertFalse(file.is_downloadable())
		with self.assertRaises(frappe.PermissionError):
			file.get_content()

	def test_save_without_proof_and_block_stale_editor(self):
		payload, rows, manager = self._form(self.hr)
		# Original clients can still save the full settings rows. Advance limits
		# are only written by the explicit advance_limits argument.
		for row in rows:
			row["advance_approval_limit"] = 123456
		updated = save_expense_approval_limits(rows, expected_modified=payload["modified"])
		self.assertEqual(updated["history"][0]["attachments"], [])
		self.assertEqual(
			[row["advance_approval_limit"] for row in updated["rows"]],
			[row["advance_approval_limit"] for row in payload["rows"]],
		)
		manager["expense_claim_limit"] += 100
		with self.assertRaisesRegex(frappe.ValidationError, "changed while you were editing"):
			save_expense_approval_limits(rows, expected_modified=payload["modified"])
		self.assertEqual(get_expense_approval_limits()["modified"], updated["modified"])

	def test_invalid_proof_does_not_change_limits_or_history(self):
		payload, rows, _manager = self._form(self.hr)
		with self.assertRaisesRegex(frappe.ValidationError, "does not match its file type"):
			save_expense_approval_limits(
				rows, attachments=[{"file_name": "invalid.pdf", "content": base64.b64encode(b"invalid").decode()}],
				advance_limits={"Manager": 1500},
			)
		after = get_expense_approval_limits()
		self.assertEqual(after["rows"], payload["rows"])
		self.assertEqual(after["history"], payload["history"])

	def test_advance_limits_validate_amount_and_keep_board_unlimited(self):
		payload, rows, _manager = self._form(self.hr)
		for limits in ({"Manager": -1}, {"Manager": "NaN"}, {"Manager": "1.001"}, {"Board of Directors": 100}):
			with self.subTest(limits=limits), self.assertRaises(frappe.ValidationError):
				save_expense_approval_limits(rows, advance_limits=limits)
		self.assertEqual(get_expense_approval_limits()["rows"], payload["rows"])

	def test_hr_user_without_manager_role_cannot_open_or_save_limits(self):
		frappe.set_user(self.hr_staff)
		self.assertNotIn("expense_approval_limits", {row["id"] for row in _hr_management_actions(frappe.get_roles())})
		with self.assertRaises(frappe.PermissionError):
			get_expense_approval_limits()
		with self.assertRaises(frappe.PermissionError):
			save_expense_approval_limits([], advance_limits={"Manager": 1500})
