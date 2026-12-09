# Copyright (c) 2026, Vadiraj Tirtha Das and contributors
# For license information, please see license.txt

import frappe
from frappe.tests import UnitTestCase

from volunteering.volunteering.budget_service import (
	BUDGET_TRACKED_DOCTYPES,
	_is_approving,
	get_allocated_budget,
	get_document_amount,
)


class UnitTestBudgetService(UnitTestCase):
	def test_claim_without_a_manager_decision_gets_strict_budget_checks_at_posting(self):
		previous = frappe._dict(workflow_state="Pending Accounts Classification", pending_approver=None)
		doc = frappe._dict(doctype="Expense Claim", workflow_state="Approved", get_doc_before_save=lambda: previous)
		self.assertTrue(_is_approving(doc))
		previous.pending_approver = "manager@example.com"
		self.assertFalse(_is_approving(doc))

	def test_budget_tracked_doctypes_are_claims_and_orders(self):
		self.assertEqual(BUDGET_TRACKED_DOCTYPES, ("Expense Claim", "Purchase Order"))
		self.assertNotIn("Employee Advance", BUDGET_TRACKED_DOCTYPES)
	def test_get_document_amount_uses_grand_total_for_po(self):
		doc = frappe._dict(doctype="Purchase Order", grand_total=2500)
		self.assertEqual(get_document_amount(doc), 2500)

	def test_get_document_amount_uses_claimed_amount_for_ec(self):
		doc = frappe._dict(doctype="Expense Claim", total_claimed_amount=1800)
		self.assertEqual(get_document_amount(doc), 1800)

	def test_get_allocated_budget_returns_zero_when_missing(self):
		self.assertEqual(get_allocated_budget("_missing_project", "_missing_dept"), 0)

	def test_get_budget_snapshot_empty_without_project(self):
		from volunteering.volunteering.budget_service import get_budget_snapshot

		self.assertEqual(get_budget_snapshot(""), {})
