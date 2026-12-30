"""HRMS added its own expense checks in late 2026; ours must stay in charge."""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from volunteering.volunteering.accounting_test_utils import get_or_create_user
from volunteering.volunteering.expense_claim_permissions import EXPENSE_CLAIM_FILER_ROLE


class TestNewerHrmsClaims(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def test_claim_saves_without_an_approver_even_if_hr_marks_it_mandatory(self):
		claim = frappe.new_doc("Expense Claim")
		with patch.object(frappe.db, "get_single_value", return_value=1):
			claim.validate_expense_approver()
		self.assertFalse(claim.expense_approver)

	def test_who_may_file_for_another_employee(self):
		claim = frappe.new_doc("Expense Claim")
		frappe.set_user(get_or_create_user("newer-hrms-staff@example.com", ["Desk User"]))
		self.assertFalse(claim.can_claim_for_others())
		claim.flags.home_delegated_claim = True
		self.assertFalse(claim.can_claim_for_others())

		frappe.set_user("Administrator")
		filer = get_or_create_user("newer-hrms-filer@example.com", [EXPENSE_CLAIM_FILER_ROLE])
		frappe.set_user(filer)
		self.assertTrue(claim.can_claim_for_others())
		claim.flags.home_delegated_claim = False
		self.assertFalse(claim.can_claim_for_others())
