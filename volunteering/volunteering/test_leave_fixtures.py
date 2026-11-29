"""Test data must never turn the shared unpaid leave master into paid leave."""

from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase

from volunteering.volunteering.test_utils import (
	ensure_leave_allocation,
	get_or_create_allocatable_leave_type,
)


class TestLeaveFixtures(UnitTestCase):
	def test_unpaid_leave_master_is_never_converted_to_paid(self):
		with (
			patch.object(frappe.db, "exists", return_value=True),
			patch.object(frappe.db, "get_value", return_value=1),
			patch.object(frappe.db, "set_value") as update,
		):
			with self.assertRaises(frappe.ValidationError):
				get_or_create_allocatable_leave_type("Leave Without Pay")
			update.assert_not_called()

	def test_unpaid_leave_allocation_is_rejected_before_creating_a_document(self):
		with (
			patch.object(frappe.db, "get_value", return_value=1),
			patch.object(frappe, "get_doc") as document,
		):
			with self.assertRaises(frappe.ValidationError):
				ensure_leave_allocation("_Test Employee", "Leave Without Pay")
			document.assert_not_called()
