import base64
import os
from io import BytesIO
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase

from volunteering.volunteering import employee_bank_accounts as banking
from volunteering.volunteering import invoice_generator as invoices
from volunteering.volunteering.accounting_test_utils import (
	get_or_create_department,
	get_or_create_employee,
	get_or_create_payable_account,
	get_or_create_user,
	mute_accounting_test_emails,
)
from volunteering.volunteering.home_service import _accounts_actions
from volunteering.volunteering.test_invoice_generator import _bind_payload_signatures, _payload


def details(number="123456789012"):
	from pypdf import PdfWriter

	writer = PdfWriter()
	writer.add_blank_page(width=300, height=300)
	proof = BytesIO()
	writer.write(proof)
	return {
		"account_holder_name": "Test Employee",
		"bank_name": "Test Reimbursement Bank",
		"branch": "Test Branch",
		"account_type": "Savings",
		"account_number": number,
		"account_number_confirmation": number,
		"ifsc": "TEST0123456",
		"swift": "TESTINBB",
		"ownership_confirmed": True,
		"proof_filename": "proof.pdf",
		"proof_content": base64.b64encode(proof.getvalue()).decode(),
	}


class UnitTestEmployeeBankDetails(UnitTestCase):
	@patch("volunteering.volunteering.employee_bank_accounts._requests")
	@patch("volunteering.volunteering.employee_bank_accounts._employee_for_current_user", return_value="EMP-1")
	def test_profile_bank_summary_is_own_and_masked(self, employee_for_user, requests):
		requests.side_effect = [
			[{
				"account_holder_name": "Test Employee", "bank_name": "Test Bank", "branch": "Main",
				"account_type": "Savings", "account_number_masked": "••••••9012",
				"account_number": "123456789012", "ifsc": "TEST0123456", "swift": "",
				"reviewed_on": "2026-10-01", "proof_url": "/private/files/proof.pdf",
			}],
			[],
		]
		summary = banking.get_my_bank_account_summary()
		employee_for_user.assert_called_once_with(required=False)
		self.assertEqual(requests.call_args_list[0].args[0], {"employee": "EMP-1", "request_status": banking.APPROVED})
		self.assertEqual(requests.call_args_list[1].args[0], {"employee": "EMP-1", "request_status": banking.PENDING})
		self.assertEqual(summary["approved"]["account_number_masked"], "••••••9012")
		self.assertIsNone(summary["pending"])
		self.assertNotIn("account_number", summary["approved"])
		self.assertNotIn("proof_url", summary["approved"])

	@patch("volunteering.volunteering.employee_bank_accounts._requests")
	@patch("volunteering.volunteering.employee_bank_accounts._employee_for_current_user", return_value=None)
	def test_profile_bank_summary_without_employee_returns_no_details(self, _employee_for_user, requests):
		self.assertEqual(banking.get_my_bank_account_summary(), {"approved": None, "pending": None})
		requests.assert_not_called()

	def test_confirmation_ifsc_and_ownership_are_required(self):
		for overrides in (
			{"account_number_confirmation": "999999"},
			{"ifsc": "INVALID"},
			{"ownership_confirmed": False},
			{"account_type": "Unrecognised"},
			{"account_number": "1" * 31, "account_number_confirmation": "1" * 31},
		):
			with self.assertRaises(frappe.ValidationError):
				banking._normalise_details({**details(), **overrides})

	def test_proof_must_match_allowed_file_type(self):
		for overrides in (
			{"proof_filename": "proof.html"},
			{"proof_content": "not-base64"},
			{"proof_filename": "proof.png"},
			{"proof_filename": ""},
		):
			with self.assertRaises(frappe.ValidationError):
				banking._proof({**details(), **overrides})

	def test_only_accounts_manager_gets_home_review_action(self):
		for roles, expected in (
			(["Accounts User"], ["advance_disbursement", "advance_returns", "chart_of_accounts", "payment_setup"]),
			(["System Manager"], []),
			(
				["Accounts Manager"],
				[
					"advance_disbursement",
					"advance_returns",
					"chart_of_accounts",
					"payment_setup",
					"donations",
					"salary_payments",
					"expense_approval_limits",
					"opening_balances",
					"bank_account",
					"project_account_mapping",
					"legacy_transactions",
				],
			),
		):
			with patch("frappe.get_roles", return_value=roles):
				self.assertEqual(
					[action["id"] for action in _accounts_actions("test@example.com")], expected
				)


class IntegrationTestEmployeeBankAccounts(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.emails = mute_accounting_test_emails()
		frappe.set_user("Administrator")
		cls.employee_user = get_or_create_user("bank-employee@example.com", ["Employee"])
		cls.other_user = get_or_create_user("bank-other@example.com", ["Employee"])
		cls.manager = get_or_create_user("bank-manager@example.com", ["Employee", "Accounts Manager"])
		cls.operator = get_or_create_user("bank-operator@example.com", ["Employee", "Accounts User"])
		cls.projects = get_or_create_user("bank-projects@example.com", ["Employee", "Projects Manager"])
		cls.system = get_or_create_user("bank-system@example.com", ["Employee", "System Manager"])
		cls.hr = get_or_create_user("bank-hr@example.com", ["Employee", "HR Manager"])
		department = get_or_create_department("Bank Workflow Test")
		with patch("volunteering.volunteering.leave_setup.assign_leave_policy_to_employee"):
			cls.employee = get_or_create_employee(cls.employee_user, department)
			cls.other_employee = get_or_create_employee(cls.other_user, department)
			for user in (cls.manager, cls.operator, cls.projects, cls.system):
				get_or_create_employee(user, department)
			cls.hr_employee = get_or_create_employee(cls.hr, department)

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		cls.emails.close()
		frappe.flags.mute_emails = False
		super().tearDownClass()

	def setUp(self):
		super().setUp()
		frappe.db.savepoint("employee_bank_test")
		self.addCleanup(self.rollback_test)
		frappe.set_user(self.employee_user)
		self.request = banking.submit_bank_account_request(details())

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def rollback_test(self):
		frappe.db.rollback(save_point="employee_bank_test")
		frappe.db.value_cache.clear()

	def approve(self, request=None):
		request = request or self.request
		frappe.set_user(self.manager)
		return banking.review_bank_account_request(request["name"], "approve", request["modified"])

	def test_pending_is_bound_to_employee_masked_encrypted_and_not_published(self):
		self.assertEqual(self.request["employee"], self.employee)
		self.assertEqual(self.request["submitted_by"], self.employee_user)
		self.assertNotIn("account_number", self.request)
		self.assertEqual(self.request["account_number_masked"], "••••••9012")
		self.assertFalse(self.request["bank_account"])
		self.assertIsNone(banking.get_approved_bank_details(self.employee))
		stored = frappe.db.get_value(banking.REQUEST_DOCTYPE, self.request["name"], "account_number")
		self.assertNotEqual(stored, details()["account_number"])
		self.assertEqual(
			banking._account_number(frappe.get_doc(banking.REQUEST_DOCTYPE, self.request["name"])),
			details()["account_number"],
		)
		workspace = banking.get_bank_account_workspace()
		self.assertFalse(workspace["can_review"])
		self.assertEqual(workspace["pending_requests"], [])
		self.assertNotIn("account_number", workspace["requests"][0])

	def test_duplicate_pending_request_is_blocked(self):
		with self.assertRaises(frappe.ValidationError):
			banking.submit_bank_account_request(details("987654321012"))

	def test_non_accounts_manager_roles_cannot_decide_or_see_other_proof(self):
		file = frappe.get_doc(
			"File", {"file_url": self.request["proof_url"], "attached_to_name": self.request["name"]}
		)
		for user in (self.employee_user, self.other_user, self.operator, self.projects, self.system):
			frappe.set_user(user)
			for action in ("approve", "return", "reject"):
				with self.assertRaises(frappe.PermissionError):
					banking.review_bank_account_request(
						self.request["name"], action, self.request["modified"], comments="Reviewed"
					)
			if user != self.employee_user:
				self.assertFalse(file.has_permission("read"))
				self.assertFalse(file.is_downloadable())
				with self.assertRaises(frappe.PermissionError):
					file.get_content()
		frappe.set_user(self.employee_user)
		self.assertTrue(file.is_downloadable())
		frappe.set_user(self.manager)
		self.assertTrue(file.is_downloadable())
		self.assertEqual(
			banking.get_bank_account_workspace()["pending_requests"][0]["account_number"],
			details()["account_number"],
		)

	def test_approval_publishes_employee_bank_and_preserves_payroll(self):
		before = frappe.db.get_value(
			"Employee", self.employee, ["bank_name", "bank_ac_no", "ifsc_code"], as_dict=True
		)
		approved = self.approve()
		self.assertEqual(approved["request_status"], "Approved")
		self.assertEqual(approved["reviewed_by"], self.manager)
		self.assertTrue(approved["reviewed_on"])
		bank = frappe.get_doc("Bank Account", approved["bank_account"])
		self.assertEqual(bank.party_type, "Employee")
		self.assertEqual(bank.party, self.employee)
		self.assertTrue(bank.is_default)
		self.assertFalse(bank.disabled)
		self.assertEqual(bank.bank_account_no, details()["account_number"])
		self.assertEqual(
			before,
			frappe.db.get_value(
				"Employee", self.employee, ["bank_name", "bank_ac_no", "ifsc_code"], as_dict=True
			),
		)
		self.assertEqual(banking.get_approved_bank_details(self.employee)["account_name"], "Test Employee")

	def test_pending_replacement_preserves_active_account_then_supersedes(self):
		old = self.approve()
		frappe.set_user(self.employee_user)
		pending = banking.submit_bank_account_request(details("987654329012"))
		self.assertEqual(
			banking.get_approved_bank_details(self.employee)["account_number"], details()["account_number"]
		)
		new = self.approve(pending)
		self.assertNotEqual(new["bank_account"], old["bank_account"])
		self.assertEqual(
			frappe.db.get_value(banking.REQUEST_DOCTYPE, old["name"], "request_status"), "Superseded"
		)
		old_bank = frappe.get_doc("Bank Account", old["bank_account"])
		self.assertTrue(old_bank.disabled)
		self.assertFalse(old_bank.is_default)
		self.assertEqual(old_bank.bank_account_no, details()["account_number"])
		self.assertEqual(banking.get_approved_bank_details(self.employee)["account_number"], "987654329012")

	def test_return_reject_comments_and_resubmission_retain_history(self):
		frappe.set_user(self.manager)
		with self.assertRaises(frappe.ValidationError):
			banking.review_bank_account_request(self.request["name"], "return", self.request["modified"])
		returned = banking.review_bank_account_request(
			self.request["name"], "return", self.request["modified"], "Proof is unreadable"
		)
		self.assertEqual(returned["request_status"], "Returned")
		frappe.set_user(self.employee_user)
		new = banking.submit_bank_account_request(details("987654321234"))
		frappe.set_user(self.manager)
		rejected = banking.review_bank_account_request(
			new["name"], "reject", new["modified"], "Holder does not match"
		)
		self.assertEqual(rejected["request_status"], "Rejected")
		frappe.set_user(self.employee_user)
		self.assertEqual(
			{r["request_status"] for r in banking.get_bank_account_workspace()["requests"]},
			{"Returned", "Rejected"},
		)
		self.assertIsNone(banking.get_approved_bank_details(self.employee))

	def test_stale_and_repeat_decisions_cannot_publish_twice(self):
		frappe.set_user(self.manager)
		with self.assertRaises(frappe.TimestampMismatchError):
			banking.review_bank_account_request(self.request["name"], "approve", "2000-01-01")
		approved = self.approve()
		with self.assertRaises(frappe.ValidationError):
			banking.review_bank_account_request(approved["name"], "approve", approved["modified"])

	def test_direct_request_and_proof_mutations_and_sharing_are_blocked(self):
		frappe.set_user(self.manager)
		doc = frappe.get_doc(banking.REQUEST_DOCTYPE, self.request["name"])
		doc.request_status = "Approved"
		with self.assertRaises(frappe.PermissionError):
			doc.save(ignore_permissions=True)
		with self.assertRaises(frappe.PermissionError):
			frappe.delete_doc(doc.doctype, doc.name, ignore_permissions=True)
		file = frappe.get_doc("File", {"file_url": self.request["proof_url"], "attached_to_name": doc.name})
		file.attached_to_doctype = None
		file.attached_to_name = None
		with self.assertRaises(frappe.PermissionError):
			file.save(ignore_permissions=True)
		for doctype, name in ((doc.doctype, doc.name), ("File", file.name)):
			with self.assertRaises(frappe.PermissionError):
				frappe.get_doc(
					{
						"doctype": "DocShare",
						"share_doctype": doctype,
						"share_name": name,
						"user": self.other_user,
						"read": 1,
					}
				).insert(ignore_permissions=True)

	def test_bank_destination_cannot_be_changed_directly_even_by_manager(self):
		approved = self.approve()
		for overrides in ({"bank_account_no": "999999999999"}, {"party_type": "Supplier", "party": None}):
			bank = frappe.get_doc("Bank Account", approved["bank_account"])
			bank.update(overrides)
			with self.assertRaises(frappe.PermissionError):
				bank.save(ignore_permissions=True)
		with self.assertRaises(frappe.PermissionError):
			frappe.delete_doc("Bank Account", approved["bank_account"], ignore_permissions=True)

	def test_invoice_does_not_require_employee_bank_approval(self):
		frappe.set_user(self.employee_user)
		defaults = invoices.get_invoice_generator_defaults()
		self.assertNotIn("has_approved_bank", defaults)
		self.assertNotIn("remittance_bank", defaults)
		self.assertNotIn(details()["account_number"], str(defaults))
		payload = _payload()
		_bind_payload_signatures(payload, self.employee)
		with patch.object(
			invoices, "_build_pdf", side_effect=lambda data: invoices._render_pdf_html(data).encode()
		):
			generated = invoices.generate_invoice_documents(payload, output_format="pdf")
		html = base64.b64decode(generated["pdf"]["content_base64"]).decode()
		self.assertNotIn("Remittance Details", html)

	def test_pdf_and_word_use_supplier_bank_not_approved_employee_bank(self):
		from docx import Document

		self.approve()
		frappe.set_user(self.employee_user)
		payload = _payload("NON_GST")
		payload["bank"] = {
			"account_name": "Example Kitchen Supplies",
			"account_number": "999999999999",
			"bank_name": "Supplier Bank",
			"ifsc": "SUPP0123456",
		}
		_bind_payload_signatures(payload, self.employee)
		with patch.object(
			invoices, "_build_pdf", side_effect=lambda data: invoices._render_pdf_html(data).encode()
		):
			generated = invoices.generate_invoice_documents(payload)
		html = base64.b64decode(generated["pdf"]["content_base64"]).decode()
		word = Document(BytesIO(base64.b64decode(generated["docx"]["content_base64"])))
		text = "\n".join(cell.text for table in word.tables for row in table.rows for cell in row.cells)
		for content in (html, text):
			self.assertIn("999999999999", content)
			self.assertIn("Supplier Bank", content)
			self.assertIn("Supplier Remittance Details", content)
			self.assertNotIn(details()["account_number"], content)
			self.assertNotIn("Test Reimbursement Bank", content)

	def test_generated_invoice_remembers_vendor_only_for_current_employee(self):
		frappe.set_user(self.employee_user)
		payload = _payload("NON_GST")
		payload["bank"] = {
			"account_name": "Example Kitchen Supplies",
			"bank_name": "Remembered Supplier Bank",
			"account_number": "998877665544",
			"ifsc": "MEMO0123456",
		}
		_bind_payload_signatures(payload, self.employee)
		with patch.object(
			invoices, "_build_pdf", side_effect=lambda data: invoices._render_pdf_html(data).encode()
		):
			generated = invoices.generate_invoice_documents(payload, output_format="pdf")
			again = invoices.generate_invoice_documents(
				payload,
				output_format="docx",
				generation_reference=generated["generation_reference"],
			)
		self.assertEqual(generated["vendor_address"]["name"], again["vendor_address"]["name"])
		self.assertEqual(generated["invoice_number"], again["invoice_number"])
		self.assertEqual(generated["invoice_style"], again["invoice_style"])
		self.assertEqual(again["vendor_address"]["use_count"], 1)
		with patch.object(
			invoices, "_build_pdf", side_effect=lambda data: invoices._render_pdf_html(data).encode()
		):
			new_invoice = invoices.generate_invoice_documents(payload, output_format="pdf")
		self.assertNotEqual(generated["invoice_number"], new_invoice["invoice_number"])
		self.assertEqual(generated["invoice_style"], new_invoice["invoice_style"])
		self.assertEqual(new_invoice["vendor_address"]["use_count"], 2)
		choices = invoices.get_invoice_generator_defaults()["vendor_addresses"]
		self.assertEqual(len(choices), 1)
		self.assertEqual(choices[0]["party"], payload["supplier"])
		self.assertEqual(choices[0]["bank"], invoices._bank(payload["bank"]))
		self.assertEqual(choices[0]["invoice_style"], generated["invoice_style"])
		frappe.set_user(self.other_user)
		self.assertEqual(invoices._vendor_address_choices(self.other_employee), [])

	def payment(self, destination=None):
		return frappe._dict(
			payment_type="Pay",
			party_type="Employee",
			party=self.employee,
			paid_from="Test Bank Ledger",
			party_bank_account=destination,
		)

	def test_bank_payment_requires_approval_cash_remains_unchanged(self):
		with patch("frappe.db.get_value", return_value="Bank"):
			with self.assertRaises(frappe.ValidationError):
				banking.validate_employee_payment_bank(self.payment())
		cash = self.payment()
		with patch("frappe.db.get_value", return_value="Cash"):
			banking.validate_employee_payment_bank(cash)
		self.assertIsNone(cash.party_bank_account)

	def test_bank_payment_autofills_current_and_blocks_stale_destination(self):
		old = self.approve()
		real_get = frappe.db.get_value

		def value(doctype, *args, **kwargs):
			return "Bank" if doctype == "Account" else real_get(doctype, *args, **kwargs)

		with patch("frappe.db.get_value", side_effect=value):
			payment = self.payment()
			banking.validate_employee_payment_bank(payment)
			self.assertEqual(payment.party_bank_account, old["bank_account"])
			frappe.set_user(self.employee_user)
			pending = banking.submit_bank_account_request(details("987654321012"))
			new = self.approve(pending)
			with self.assertRaises(frappe.ValidationError):
				banking.validate_employee_payment_bank(payment)
			current = self.payment()
			banking.validate_employee_payment_bank(current)
			self.assertEqual(current.party_bank_account, new["bank_account"])

	def test_payment_entry_save_hook_requires_and_sets_approved_bank(self):
		from frappe.utils import nowdate

		frappe.set_user("Administrator")
		company = frappe.db.get_value("Employee", self.employee, "company")
		parent = frappe.db.get_value(
			"Account", {"company": company, "root_type": "Asset", "is_group": 1}, "name"
		)
		ledger = (
			frappe.get_doc(
				{
					"doctype": "Account",
					"account_name": "_Test Bank Approval Ledger " + frappe.generate_hash(length=6),
					"company": company,
					"parent_account": parent,
					"account_type": "Bank",
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		currency = frappe.db.get_value("Company", company, "default_currency")

		def payment():
			return frappe.get_doc(
				{
					"doctype": "Payment Entry",
					"payment_type": "Pay",
					"company": company,
					"posting_date": nowdate(),
					"party_type": "Employee",
					"party": self.employee,
					"paid_from": ledger,
					"paid_to": get_or_create_payable_account(company),
					"paid_from_account_currency": currency,
					"paid_to_account_currency": currency,
					"source_exchange_rate": 1,
					"target_exchange_rate": 1,
					"paid_amount": 1,
					"received_amount": 1,
					"reference_no": "LOCAL-TEST",
					"reference_date": nowdate(),
				}
			)

		with self.assertRaisesRegex(frappe.ValidationError, "approve this employee"):
			payment().insert(ignore_permissions=True)
		approved = self.approve()
		doc = payment().insert(ignore_permissions=True)
		self.assertEqual(doc.party_bank_account, approved["bank_account"])
		frappe.set_user(self.employee_user)
		pending = banking.submit_bank_account_request(details("987654321012"))
		self.approve(pending)
		# Real submit dispatch must recheck a draft saved before a replacement.
		with self.assertRaisesRegex(frappe.ValidationError, "currently approved"):
			doc.run_method("before_submit")

	def test_tampered_record_is_not_used_for_documents_or_payments(self):
		approved = self.approve()
		frappe.db.set_value("Bank Account", approved["bank_account"], "bank_account_no", "999999999999")
		with self.assertRaises(frappe.ValidationError):
			banking.get_approved_bank_details(self.employee)

	def enter(self, employee=None, number="555566667777", reason="Employee has left; final dues pending", **overrides):
		frappe.set_user(self.hr)
		return banking.enter_bank_details_for_employee(
			employee or self.other_employee, {**details(number), **overrides}, reason
		)

	def test_hr_entry_takes_effect_at_once_and_replaces_the_current_account(self):
		first = self.enter()
		self.assertEqual(first["request_status"], banking.APPROVED)
		self.assertTrue(first["entered_by_hr"])
		self.assertEqual(first["submitted_by"], self.hr)
		self.assertEqual(first["reviewed_by"], self.hr)
		self.assertEqual(first["entry_reason"], "Employee has left; final dues pending")
		self.assertNotIn("account_number", first)
		self.assertEqual(banking.get_approved_bank_details(self.other_employee)["account_number"], "555566667777")
		bank = frappe.get_doc("Bank Account", first["bank_account"])
		self.assertEqual((bank.party_type, bank.party, bank.disabled), ("Employee", self.other_employee, 0))

		second = self.enter(number="111122223333")
		self.assertEqual(frappe.db.get_value(banking.REQUEST_DOCTYPE, first["name"], "request_status"), "Superseded")
		self.assertTrue(frappe.db.get_value("Bank Account", first["bank_account"], "disabled"))
		self.assertEqual(banking.get_approved_bank_details(self.other_employee)["account_number"], "111122223333")
		self.assertNotEqual(second["bank_account"], first["bank_account"])

	def test_hr_entry_covers_former_staff_but_not_hr_themselves(self):
		frappe.db.set_value("Employee", self.other_employee, "status", "Left")
		self.assertEqual(self.enter()["request_status"], banking.APPROVED)
		with self.assertRaises(frappe.PermissionError):
			self.enter(self.hr_employee)
		for kwargs in (
			{"reason": ""},
			{"reason": "Typed 999988887777 by mistake"},
			{"ownership_confirmed": False},
			{"account_number_confirmation": "999999"},
			{"proof_filename": "proof.html"},
		):
			with self.assertRaises(frappe.ValidationError):
				self.enter(number="999988887777", **kwargs)
		with self.assertRaises(frappe.ValidationError):
			self.enter("NO-SUCH-EMPLOYEE")

	def test_only_hr_manager_can_enter_details_for_others(self):
		for user in (self.employee_user, self.manager, self.operator, self.system):
			frappe.set_user(user)
			with self.assertRaises(frappe.PermissionError):
				banking.enter_bank_details_for_employee(self.other_employee, details(), "Urgent payment")
			with self.assertRaises(frappe.PermissionError):
				banking.get_bank_entry_employees()

	def test_hr_picker_lists_former_staff_masked_and_leaves_out_hr(self):
		self.enter()
		frappe.db.set_value("Employee", self.other_employee, "status", "Left")
		frappe.set_user(self.hr)
		people = {row["employee"]: row for row in banking.get_bank_entry_employees()["employees"]}
		self.assertNotIn(self.hr_employee, people)
		self.assertEqual(people[self.other_employee]["status"], "Left")
		self.assertEqual(people[self.other_employee]["current"]["account_number_masked"], "••••••7777")
		self.assertNotIn("account_number", people[self.other_employee]["current"])
		self.assertIsNone(people[self.employee]["current"])
		workspace = banking.get_bank_account_workspace()
		self.assertTrue(workspace["can_enter_for_others"])
		self.assertFalse(workspace["can_view_all"])

	def test_accounts_manager_sees_everyone_in_full_including_former_staff(self):
		self.approve()
		self.enter()
		self.enter(number="111122223333")
		frappe.db.set_value("Employee", self.other_employee, "status", "Left")
		frappe.set_user(self.manager)
		self.assertTrue(banking.get_bank_account_workspace()["can_view_all"])
		people = {row["employee"]: row for row in banking.get_all_employee_bank_details()["employees"]}
		mine = people[self.employee]["current"]
		self.assertEqual((mine["account_number"], mine["in_use"], mine["entered_by_hr"]), (details()["account_number"], True, False))
		former = people[self.other_employee]
		self.assertEqual(former["status"], "Left")
		self.assertEqual(former["current"]["account_number"], "111122223333")
		self.assertTrue(former["current"]["entered_by_hr"])
		self.assertEqual([(row["request_status"], row["account_number"]) for row in former["history"]], [("Superseded", "555566667777")])
		self.assertIsNone(people[self.hr_employee]["current"])

		frappe.db.set_value("Bank Account", former["current"]["bank_account"], "disabled", 1)
		people = {row["employee"]: row for row in banking.get_all_employee_bank_details()["employees"]}
		self.assertEqual(people[self.other_employee]["current"]["account_number"], "111122223333")
		self.assertFalse(people[self.other_employee]["current"]["in_use"])

		for user in (self.hr, self.employee_user, self.operator, self.system):
			frappe.set_user(user)
			with self.assertRaises(frappe.PermissionError):
				banking.get_all_employee_bank_details()

	def test_hr_entry_proof_is_private_to_hr_and_accounts(self):
		saved = self.enter()
		file = frappe.get_doc("File", {"file_url": saved["proof_url"], "attached_to_name": saved["name"]})
		self.assertTrue(file.is_private)
		for user, allowed in ((self.hr, True), (self.manager, True), (self.other_user, False), (self.employee_user, False), (self.operator, False)):
			frappe.set_user(user)
			self.assertEqual(file.is_downloadable(), allowed, user)
		frappe.set_user(self.other_user)
		own = banking.get_bank_account_workspace()["approved"]
		self.assertTrue(own["entered_by_hr"])
		self.assertEqual(own["account_number_masked"], "••••••7777")
		self.assertNotIn("account_number", own)

	def test_the_same_proof_can_be_used_by_the_employee_and_hr(self):
		def proof_of(row):
			files = frappe.get_all("File", {"attached_to_doctype": banking.REQUEST_DOCTYPE, "attached_to_name": row["name"]}, pluck="name")
			self.assertEqual(len(files), 1)
			return frappe.get_doc("File", files[0])

		shared = details()
		same = {key: shared[key] for key in ("proof_filename", "proof_content")}
		frappe.set_user(self.other_user)
		submitted = banking.submit_bank_account_request({**details(), **same})
		entered = self.enter(**same)
		self.assertEqual(entered["request_status"], banking.APPROVED)
		theirs, ours = proof_of(submitted), proof_of(entered)
		self.assertNotEqual(theirs.file_url, ours.file_url)
		content = base64.b64decode(same["proof_content"])
		for file, allowed in ((theirs, {self.other_user, self.manager}), (ours, {self.hr, self.manager})):
			with open(file.get_full_path(), "rb") as stored:
				self.assertEqual(stored.read(), content)
			for user in (self.hr, self.other_user, self.employee_user, self.manager):
				frappe.set_user(user)
				self.assertEqual(file.is_downloadable(), user in allowed, user)

		# Likewise the other way round: HR's copy does not stop the employee submitting it later.
		frappe.set_user(self.manager)
		banking.review_bank_account_request(submitted["name"], "reject", submitted["modified"], comments="Replaced by HR")
		frappe.set_user(self.other_user)
		again = banking.submit_bank_account_request({**details(), **same})
		self.assertNotIn(proof_of(again).file_url, (theirs.file_url, ours.file_url))

		# Removing one copy leaves the others in place.
		path = theirs.get_full_path()
		theirs._delete_file_on_disk()
		self.assertFalse(os.path.exists(path))
		self.assertTrue(os.path.exists(ours.get_full_path()))

	def test_proof_already_stored_as_another_private_document(self):
		shared = details()
		frappe.set_user(self.employee_user)
		frappe.get_doc({"doctype": "File", "file_name": "certificate.pdf", "is_private": 1,
			"content": base64.b64decode(shared["proof_content"])}).insert(ignore_permissions=True)
		entered = self.enter(**{key: shared[key] for key in ("proof_filename", "proof_content")})
		self.assertEqual(entered["request_status"], banking.APPROVED)

	def test_guest_and_inactive_employee_cannot_submit(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			banking.get_bank_account_workspace()
		frappe.set_user(self.other_user)
		frappe.db.set_value("Employee", self.other_employee, "status", "Inactive")
		with self.assertRaises(frappe.PermissionError):
			banking.submit_bank_account_request(details())
		with self.assertRaises(frappe.PermissionError):
			invoices.get_invoice_generator_defaults()
