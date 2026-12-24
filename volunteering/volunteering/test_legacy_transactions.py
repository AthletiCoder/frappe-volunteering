"""Historical transaction capture, retry handling and evidence permissions."""

import base64
from unittest.mock import patch
from uuid import uuid4

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, CallbackManager, nowdate

from volunteering.volunteering import legacy_transactions as portal, project_documents
from volunteering.volunteering.accounting_test_utils import get_or_create_user
from volunteering.volunteering.doctype.historical_transaction.historical_transaction import HistoricalTransaction


class IntegrationTestLegacyTransactions(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.manager = get_or_create_user("historical-manager@example.com", ["Accounts Manager"])
		cls.second_manager = get_or_create_user("historical-reviewer@example.com", ["Accounts Manager"])
		cls.employee = get_or_create_user("historical-employee@example.com", ["Employee"])

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def details(self, **changes):
		return {"transaction_reference": f"HIST-{uuid4().hex}", "transaction_date": nowdate(),
			"amount": "1250.25", **changes}

	def test_save_with_and_without_bills_and_retry(self):
		frappe.set_user(self.manager)
		gl_count = frappe.db.count("GL Entry")
		without = portal.save_transaction(self.details(), uuid4().hex)["transaction"]
		self.assertEqual(without["bills"], [])
		details = self.details(attachments=[
			{"file_name": f"bill-{index}.csv", "content": base64.b64encode(f"invoice,amount\n{index},150\n".encode()).decode()}
			for index in range(12)
		])
		request_id = uuid4().hex
		saved = portal.save_transaction(details, request_id)["transaction"]
		self.assertEqual(saved["transaction_reference"], details["transaction_reference"])
		self.assertEqual(float(saved["amount"]), 1250.25)
		self.assertEqual(len(saved["bills"]), 12)
		self.assertEqual(portal.save_transaction(details, request_id)["transaction"]["name"], saved["name"])
		with self.assertRaises(frappe.ValidationError):
			portal.save_transaction({**details, "amount": "100"}, request_id)
		self.assertEqual(frappe.db.count("GL Entry"), gl_count)
		frappe.set_user(self.second_manager)
		rows = portal.get_workspace()["transactions"]["rows"]
		self.assertIn(saved["name"], [row.name for row in rows])
		for bill in saved["bills"]:
			file = frappe.get_doc("File", bill.name)
			self.assertTrue(file.is_private)
			self.assertTrue(file.is_downloadable())
			self.assertTrue(file.get_content())
		frappe.set_user(self.employee)
		with self.assertRaises(frappe.PermissionError):
			portal.get_workspace()
		with self.assertRaises(frappe.PermissionError):
			portal.save_transaction(details, uuid4().hex)
		for bill in saved["bills"]:
			file = frappe.get_doc("File", bill.name)
			self.assertFalse(project_documents.can_read(file))
			self.assertFalse(file.is_downloadable())
			with self.assertRaises(frappe.PermissionError):
				file.get_content()

	def test_invalid_fields_and_invalid_bills_are_rejected(self):
		frappe.set_user(self.manager)
		before = frappe.db.count(portal.DOCTYPE)
		for fields in ({"transaction_reference": " "}, {"transaction_date": ""},
			{"transaction_date": add_days(nowdate(), 1)}, {"amount": "0"}, {"amount": "12.345"},
			{"attachments": [{"file_name": "bad.pdf", "content": base64.b64encode(b"not a PDF").decode()}]}):
			with self.assertRaises(frappe.ValidationError):
				portal.save_transaction(self.details(**fields), uuid4().hex)
		self.assertEqual(frappe.db.count(portal.DOCTYPE), before)

	def bill(self, name="bill.csv"):
		return {"file_name": name, "content": base64.b64encode(f"invoice,amount\n{uuid4().hex},150\n".encode()).decode()}

	def test_duplicates_are_reported_and_saved_only_when_confirmed(self):
		frappe.set_user(self.manager)
		details = self.details(transaction_reference=f"Utr {uuid4().hex}")
		first = portal.save_transaction(details, uuid4().hex)["transaction"]
		frappe.set_user(self.second_manager)
		same = {**details, "transaction_reference": f"  {details['transaction_reference'].upper()} ", "amount": 1250.25}
		count = frappe.db.count(portal.DOCTYPE)
		result = portal.save_transaction(same, uuid4().hex)
		self.assertIsNone(result["transaction"])
		self.assertEqual([row["name"] for row in result["duplicates"]], [first["name"]])
		self.assertEqual(frappe.db.count(portal.DOCTYPE), count)
		for change in ({"amount": "1250.26"}, {"transaction_date": add_days(nowdate(), -1)}, {"transaction_reference": f"HIST-{uuid4().hex}"}):
			self.assertTrue(portal.save_transaction({**details, **change}, uuid4().hex)["transaction"])
		confirmed = portal.save_transaction(same, uuid4().hex, allow_duplicate=1)["transaction"]
		self.assertNotEqual(confirmed["name"], first["name"])

		# An already confirmed duplicate can still be corrected without another warning.
		self.assertTrue(portal.update_transaction(confirmed["name"], confirmed["modified"],
			{**same, "attachments": [self.bill()]})["transaction"])
		other = portal.save_transaction(self.details(), uuid4().hex)["transaction"]
		result = portal.update_transaction(other["name"], other["modified"], details)
		self.assertEqual(len(result["duplicates"]), 2)
		self.assertEqual(frappe.db.get_value(portal.DOCTYPE, other["name"], "transaction_reference"), other["transaction_reference"])

	def test_managers_edit_details_and_bills_with_history(self):
		frappe.set_user(self.manager)
		saved = portal.save_transaction(self.details(attachments=[self.bill("keep.csv"), self.bill("wrong.csv")]), uuid4().hex)["transaction"]
		keep, wrong = sorted(saved["bills"], key=lambda bill: bill.file_name)
		changes = {"transaction_reference": f"FIXED-{uuid4().hex}", "transaction_date": "2020-04-01", "amount": "99.50",
			"attachments": [self.bill("added.csv")], "removed_bills": [wrong.name]}
		frappe.set_user(self.second_manager)
		updated = portal.update_transaction(saved["name"], saved["modified"], changes)["transaction"]
		self.assertEqual((updated["transaction_reference"], str(updated["transaction_date"]), float(updated["amount"])),
			(changes["transaction_reference"], "2020-04-01", 99.5))
		self.assertEqual({bill.file_name for bill in updated["bills"]}, {"keep.csv", "added.csv"})
		self.assertFalse(frappe.db.exists("File", wrong.name))
		self.assertTrue(frappe.get_doc("File", keep.name).get_content())
		self.assertTrue(frappe.db.exists("Version", {"ref_doctype": portal.DOCTYPE, "docname": saved["name"], "owner": self.second_manager}))

		with self.assertRaises(frappe.TimestampMismatchError):
			portal.update_transaction(saved["name"], saved["modified"], changes)
		with self.assertRaises(frappe.TimestampMismatchError):
			portal.delete_transaction(saved["name"], saved["modified"])
		other = portal.save_transaction(self.details(attachments=[self.bill()]), uuid4().hex)["transaction"]
		for bad in ({"amount": "0"}, {"transaction_date": add_days(nowdate(), 1)}, {"removed_bills": [other["bills"][0].name]}):
			with self.assertRaises(frappe.ValidationError):
				portal.update_transaction(updated["name"], updated["modified"], {**self.details(), **bad})
		with self.assertRaises(frappe.PermissionError):
			frappe.delete_doc("File", keep.name, ignore_permissions=True)

	def test_only_managers_edit_or_delete_and_delete_removes_bills(self):
		frappe.set_user(self.manager)
		saved = portal.save_transaction(self.details(attachments=[self.bill()]), uuid4().hex)["transaction"]
		frappe.set_user(self.employee)
		with self.assertRaises(frappe.PermissionError):
			portal.update_transaction(saved["name"], saved["modified"], self.details())
		with self.assertRaises(frappe.PermissionError):
			portal.delete_transaction(saved["name"], saved["modified"])
		frappe.set_user(self.manager)
		file = frappe.get_doc("File", saved["bills"][0].name)
		callbacks = CallbackManager()
		with patch.object(frappe.db, "after_commit", callbacks):
			self.assertTrue(portal.delete_transaction(saved["name"], saved["modified"])["deleted"])
		self.assertFalse(frappe.db.exists(portal.DOCTYPE, saved["name"]))
		self.assertFalse(frappe.db.exists("File", file.name))
		self.assertTrue(file.exists_on_disk())
		callbacks.run()
		self.assertFalse(file.exists_on_disk())

	def test_failed_delete_keeps_the_bill_after_rollback(self):
		frappe.set_user(self.manager)
		saved = portal.save_transaction(self.details(attachments=[self.bill()]), uuid4().hex)["transaction"]
		file = frappe.get_doc("File", saved["bills"][0].name)
		content = file.get_content()
		callbacks = CallbackManager()
		frappe.db.savepoint("before_historical_delete")
		with (
			patch.object(frappe.db, "after_commit", callbacks),
			patch.object(HistoricalTransaction, "delete", side_effect=frappe.LinkExistsError("Linked transaction")),
		):
			with self.assertRaises(frappe.LinkExistsError):
				portal.delete_transaction(saved["name"], saved["modified"])
		frappe.db.rollback(save_point="before_historical_delete")
		callbacks.run()
		self.assertTrue(frappe.db.exists(portal.DOCTYPE, saved["name"]))
		self.assertEqual(frappe.get_doc("File", file.name).get_content(), content)
