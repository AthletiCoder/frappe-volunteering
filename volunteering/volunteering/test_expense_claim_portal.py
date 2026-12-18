# Copyright (c) 2026, Vadiraj Tirtha Das and contributors
# For license information, please see license.txt

import base64
from io import BytesIO
from unittest.mock import Mock, patch

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase

from volunteering.volunteering.accounting_setup import (
	ensure_expense_claim_field_visibility,
	ensure_expense_claim_filer_role,
	setup_accounting_custom_fields,
)
from volunteering.volunteering.approval_routing import get_amount_approval_level, get_document_approval_amount
from volunteering.volunteering.accounting_test_utils import (
	allow_project_expense_account,
	get_or_create_department,
	get_or_create_employee,
	get_or_create_expense_account,
	get_or_create_project_with_cost_center,
	get_or_create_user,
	mute_accounting_test_emails,
	save_test_project,
	set_employee_grade,
)
from volunteering.volunteering.expense_claim_portal import (
	_attach_own_advance,
	_generated_invoice_claim_context,
	_normalise_expenses,
	get_expense_claim_form,
	get_expense_claimants,
	get_my_expense_claim,
	get_my_expense_claims,
	get_project_accounts,
	resubmit_expense_claim,
	submit_expense_claim,
	submit_generated_invoice_expense_claim,
	submit_multi_invoice_expense_claim,
)
from volunteering.volunteering.expense_claim_permissions import (
	EXPENSE_CLAIM_FILER_ROLE,
	validate_expense_claim_employee_self_only,
)
from volunteering.volunteering.expense_claim_workflow_portal import (
	get_expense_claim_work_item,
	get_expense_claim_work_queue,
)
from volunteering.volunteering.project_finance import get_spending
from volunteering.volunteering.receipt_review import review_receipts


def _valid_pdf():
	from pypdf import PdfWriter

	buffer = BytesIO()
	writer = PdfWriter()
	writer.add_blank_page(width=72, height=72)
	writer.write(buffer)
	return buffer.getvalue()


class IntegrationTestExpenseClaimPortal(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls._email_patcher = mute_accounting_test_emails()
		setup_accounting_custom_fields()
		ensure_expense_claim_field_visibility()
		ensure_expense_claim_filer_role()
		cls.user = get_or_create_user(
			"expense-portal-employee@example.com", ["Employee", "Projects User"], "Portal Employee"
		)
		cls.department = get_or_create_department("Portal Operations")
		cls.employee = get_or_create_employee(cls.user, cls.department, "Portal Employee")
		cls.company = frappe.db.get_value("Employee", cls.employee, "company")
		cls.project = get_or_create_project_with_cost_center()
		cls.account = get_or_create_expense_account(cls.company)

	@classmethod
	def tearDownClass(cls):
		cls._email_patcher.close()
		frappe.flags.mute_emails = False
		super().tearDownClass()

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		project = frappe.get_doc("Project", self.project)
		project.project_setup_version = 1
		project.project_purpose = project.project_purpose or "Portal test project"
		project.project_owner = self.user
		project.operational_status = "Active"
		project.budget_status = "Active"
		project.is_archived = 0
		if self.user not in [row.user for row in project.project_participants]:
			project.append("project_participants", {"user": self.user, "access_level": "Basic"})
		save_test_project(project)
		allow_project_expense_account(self.project, self.account, label="Portal project costs")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.delete("Expense Claim", {"employee": self.employee})
		super().tearDown()

	def _payload(self, **overrides):
		payload = {
			"project": self.project,
			"reimbursement_source": "PERSONAL",
			"employee_advance": "",
			"expenses": [
				{
					"expense_date": frappe.utils.nowdate(),
					"account": frappe.db.get_value(
						"Project Account Budget",
						{"parent": self.project, "expense_account": self.account, "employee_label": "Portal project costs"},
						"budget_key",
					),
					"supplier_name": "Portal supplier",
					"invoice_number": "PORTAL-001",
					"description": "Portal test expense",
					"amount": 125,
					"receipt_filename": "receipt.png",
					"receipt_content": base64.b64encode(
						base64.b64decode(
							"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9ZlVAAAAAASUVORK5CYII="
						)
					).decode(),
				}
			],
		}
		payload.update(overrides)
		return payload

	def test_defaults_and_accounts_disclose_only_safe_choices(self):
		frappe.set_user(self.user)
		defaults = get_expense_claim_form()
		self.assertEqual(defaults["employee"], self.employee)
		self.assertIn(self.project, [row["value"] for row in defaults["projects"]])
		accounts = get_project_accounts(self.project)
		key = frappe.db.get_value(
			"Project Account Budget", {"parent": self.project, "expense_account": self.account, "employee_label": "Portal project costs"}, "budget_key"
		)
		self.assertIn(key, [row["value"] for row in accounts])
		self.assertNotIn(self.account, frappe.as_json(accounts))
		for account in accounts:
			self.assertNotIn("approved_amount", account)
			self.assertNotIn("balance", account)

	@patch("volunteering.volunteering.expense_claim_portal.get_manager_float_context")
	@patch("volunteering.volunteering.expense_claim_portal.get_accounting_settings")
	def test_manager_advance_payment_source_is_opt_in(self, settings, context):
		frappe.set_user(self.user)
		settings.return_value = {}
		self.assertFalse(get_expense_claim_form()["manager_advance"]["enabled"])
		context.assert_not_called()

		settings.return_value = {"show_manager_advance_payment_source": 1}
		context.return_value = {"can_request": True, "fundable_advances": [{"residual": 1800}, {"residual": 700}]}
		advance = get_expense_claim_form()["manager_advance"]
		self.assertTrue(advance["enabled"])
		self.assertTrue(advance["available"])
		self.assertEqual(advance["maximum_available"], 1800)

		context.return_value["can_request"] = False
		self.assertFalse(get_expense_claim_form()["manager_advance"]["available"])

	def test_submission_creates_private_item_receipt_and_enters_review(self):
		frappe.set_user(self.user)
		result = submit_expense_claim(self._payload())
		claim = frappe.get_doc("Expense Claim", result["name"])
		self.assertEqual(claim.employee, self.employee)
		self.assertEqual(claim.workflow_state, "Pending Receipt Review")
		self.assertEqual(claim.receipt_review_status, "Pending Review")
		self.assertEqual(claim.remark, "Portal test expense")
		self.assertEqual(claim.expenses[0].supplier_name, "Portal supplier")
		self.assertEqual(claim.expenses[0].supplier_invoice_number, "PORTAL-001")
		self.assertTrue(claim.expenses[0].receipt_attachment.startswith("/private/files/"))
		file_row = frappe.db.get_value(
			"File",
			{"attached_to_doctype": "Expense Claim", "attached_to_name": claim.name},
			["is_private", "file_url"],
			as_dict=True,
		)
		self.assertEqual(file_row.is_private, 1)
		self.assertEqual(file_row.file_url, claim.expenses[0].receipt_attachment)

	def test_single_invoice_attaches_one_private_receipt_to_multiple_items(self):
		frappe.set_user(self.user)
		payload = self._payload()
		item = payload.pop("expenses")[0]
		payload["invoice"] = {
			"invoice_date": item["expense_date"], "invoice_number": item["invoice_number"],
			"supplier_name": item["supplier_name"], "receipt_filename": item["receipt_filename"],
			"receipt_content": item["receipt_content"],
			"items": [
				{"account": item["account"], "item_name": "", "description": "Training material", "amount": 75},
				{"account": item["account"], "item_name": "Pens", "amount": 50},
			],
		}
		with self.assertRaisesRegex(frappe.ValidationError, "Item name is required"):
			submit_expense_claim(payload)
		payload["invoice"]["items"][0]["item_name"] = "Notebooks"
		result = submit_expense_claim(payload)
		claim = frappe.get_doc("Expense Claim", result["name"])
		self.assertEqual(result["total"], 125)
		self.assertEqual(len(claim.expenses), 2)
		self.assertEqual(claim.remark, "Notebooks · Pens")
		self.assertEqual(claim.expenses[0].description, "Training material")
		self.assertEqual(get_my_expense_claim(claim.name)["expenses"][1]["item_name"], "Pens")
		self.assertFalse(claim.expenses[1].description)
		self.assertEqual(claim.expenses[0].receipt_attachment, claim.expenses[1].receipt_attachment)
		self.assertEqual(frappe.db.count("File", {"attached_to_doctype": "Expense Claim", "attached_to_name": claim.name, "is_private": 1}), 1)
		old_url = claim.expenses[0].receipt_attachment
		frappe.set_user("Administrator")
		review_receipts(claim.name, "request_correction", "Upload the corrected bill.")
		frappe.set_user(self.user)
		rows = get_my_expense_claim(claim.name)["expenses"]
		for row in rows:
			for field in ("category", "sanctioned_amount", "receipt_attachment"):
				row.pop(field)
		rows[0].update(receipt_filename="corrected.pdf", receipt_content=base64.b64encode(_valid_pdf()).decode())
		resubmit_expense_claim(claim.name, {"expenses": rows})
		claim.reload()
		self.assertNotEqual(claim.expenses[0].receipt_attachment, old_url)
		self.assertEqual(claim.expenses[0].receipt_attachment, claim.expenses[1].receipt_attachment)
		self.assertEqual(frappe.db.count("File", {"attached_to_doctype": "Expense Claim", "attached_to_name": claim.name, "is_private": 1}), 1)

	def test_accounts_manager_can_inspect_claim_before_receipt_review(self):
		manager = get_or_create_user(
			"project-spending-accounts@example.com", ["Accounts Manager"], "Project Finance Reviewer",
		)
		frappe.set_user(self.user)
		result = submit_expense_claim(self._payload())
		with self.assertRaises(frappe.PermissionError):
			get_spending(self.project)
		with self.assertRaises(frappe.PermissionError):
			get_expense_claim_work_item(result["name"], review_project=self.project)

		frappe.set_user(manager)
		with self.assertRaises(frappe.PermissionError):
			get_expense_claim_work_item(result["name"])
		claims = {row["name"]: row for row in get_spending(self.project)["claims"]}
		self.assertEqual(claims[result["name"]]["pending_with"], "Receipt reviewers")
		detail = get_expense_claim_work_item(result["name"], review_project=self.project)
		self.assertFalse(any(detail["access"].values()))
		self.assertFalse(detail["approval_recorded"])
		self.assertEqual(detail["expenses"][0]["invoice_number"], "PORTAL-001")
		self.assertTrue(detail["expenses"][0]["receipt_attachment"].startswith("/private/files/"))

	def test_possible_duplicate_receipts_follow_the_claim_through_verification(self):
		from pypdf import PdfWriter

		reviewer = get_or_create_user("duplicate-receipt-reviewer@example.com", ["Expense Receipt Reviewer"])
		accounts_manager = get_or_create_user("duplicate-receipt-accounts@example.com", ["Accounts Manager"])
		original_grade = frappe.db.get_value("Employee", self.employee, "grade")
		set_employee_grade(self.employee, "Board of Directors")
		tag = frappe.generate_hash(length=10)

		def receipt(marker):
			writer = PdfWriter()
			writer.add_blank_page(width=72, height=72)
			writer.add_metadata({"/Title": f"Duplicate receipt test {tag} {marker}"})
			buffer = BytesIO()
			writer.write(buffer)
			return base64.b64encode(buffer.getvalue()).decode()

		def submit(supplier, number, content, filename):
			payload = self._payload()
			payload["expenses"][0].update(
				supplier_name=supplier, invoice_number=number, receipt_filename=filename, receipt_content=content,
			)
			result = submit_expense_claim(payload, request_key=frappe.generate_hash(length=24))
			self.assertEqual(result["workflow_state"], "Pending Receipt Review")
			return result["name"]

		try:
			frappe.set_user(self.user)
			first_pdf, second_pdf = receipt("first"), receipt("second")
			by_file = submit("Different supplier", "OTHER-1", first_pdf, "original.pdf")
			by_invoice = submit(f"Supplier {tag}", "INV-123", second_pdf, "other-scan.pdf")
			submit("Different supplier", "INV-123", second_pdf, "unrelated.pdf")
			current = submit(f"SUPPLIER {tag.upper()}", "inv-123", first_pdf, "renamed.pdf")
			self.assertNotIn("duplicate_receipts", get_my_expense_claim(current))

			frappe.set_user(reviewer)
			matches = get_expense_claim_work_item(current)["duplicate_receipts"]
			self.assertEqual({row["name"]: row["reasons"] for row in matches}, {
				by_file: ["Identical receipt file"], by_invoice: ["Same supplier and invoice number"],
			})
			self.assertTrue(all(row["review_project"] is None for row in matches))
			review_receipts(current, "verify", "Checked the two matching claims.")

			frappe.set_user(accounts_manager)
			work_item = get_expense_claim_work_item(current)
			self.assertTrue(work_item["access"]["classification"])
			self.assertEqual(work_item["receipt_review_status"], "Verified")
			self.assertEqual(work_item["receipt_review_notes"], "Checked the two matching claims.")
			self.assertEqual({row["name"] for row in work_item["duplicate_receipts"]}, {by_file, by_invoice})
			self.assertTrue(all(row["review_project"] == self.project for row in work_item["duplicate_receipts"]))
			doc = frappe.get_doc("Expense Claim", current)
			doc.onload()
			self.assertEqual(doc.get_onload("duplicate_receipts"), work_item["duplicate_receipts"])
		finally:
			frappe.set_user("Administrator")
			frappe.db.set_value("Employee", self.employee, "grade", original_grade)

	def test_large_claim_submits_despite_saved_legacy_caps(self):
		settings = "Volunteering Accounting Settings"
		frappe.db.set_single_value(settings, "vendor_payment_threshold", 5000)
		frappe.db.set_single_value(settings, "monthly_reimbursement_cap", 3000)
		frappe.clear_cache(doctype=settings)
		try:
			frappe.set_user(self.user)
			# Previously saved clients may send an obsolete emergency flag.
			payload = self._payload(is_emergency=1)
			payload["expenses"][0]["amount"] = 1_000_000_000.01
			result = submit_expense_claim(payload)
			claim = frappe.get_doc("Expense Claim", result["name"])
			self.assertEqual(claim.workflow_state, "Pending Receipt Review")
			self.assertAlmostEqual(claim.total_claimed_amount, 1_000_000_000.01, places=2)
			self.assertFalse(claim.is_emergency)
		finally:
			frappe.clear_cache(doctype=settings)

	def test_staff_file_for_project_member_and_keep_claimant_and_filer_separate(self):
		filer = get_or_create_user(
			"expense-portal-filer@example.com", ["Employee", "HR Manager", "Expense Receipt Reviewer"],
			"Portal Filer",
		)
		filer_employee = get_or_create_employee(filer, self.department, "Portal Filer")
		approver = get_or_create_user("expense-portal-independent@example.com", ["Employee"], "Independent Approver")
		approver_employee = get_or_create_employee(approver, self.department, "Independent Approver")
		reviewer = get_or_create_user(
			"expense-portal-independent-receipt@example.com", ["Employee", "Expense Receipt Reviewer"],
			"Independent Reviewer",
		)
		frappe.db.set_value("Employee", self.employee, "reports_to", filer_employee)
		frappe.db.set_value("Employee", filer_employee, "reports_to", approver_employee)
		payload = self._payload(claimant=self.employee)

		frappe.set_user(filer)
		self.assertNotIn(self.project, [row["value"] for row in get_expense_claim_form()["projects"]])
		self.assertIn(self.employee, [row["value"] for row in get_expense_claimants()])
		options = get_expense_claim_form(self.employee)
		self.assertIn(self.project, [row["value"] for row in options["projects"]])
		self.assertEqual(options["own_advances"], [])
		self.assertIn(
			payload["expenses"][0]["account"],
			[row["value"] for row in get_project_accounts(self.project, self.employee)],
		)

		key = frappe.generate_hash(length=32)
		result = submit_expense_claim(payload, request_key=key)
		self.assertEqual(submit_expense_claim(payload, request_key=key), result)
		name = result["name"]
		doc = frappe.get_doc("Expense Claim", name)
		self.assertEqual((doc.employee, doc.owner), (self.employee, filer))
		self.assertEqual(doc.workflow_state, "Pending Receipt Review")
		self.assertTrue(doc.expenses[0].receipt_attachment.startswith("/private/files/"))
		self.assertNotIn(name, [row["name"] for row in get_my_expense_claims()["claims"]])
		self.assertIn(name, [row["name"] for row in get_my_expense_claims("filed")["claims"]])
		self.assertFalse(get_my_expense_claim(name)["can_withdraw"])
		self.assertNotIn(name, [row["name"] for row in get_expense_claim_work_queue()["queues"]["receipt_review"]])
		with self.assertRaisesRegex(frappe.ValidationError, "filed for someone else"):
			review_receipts(name, "verify")

		frappe.set_user(reviewer)
		review_receipts(name, "verify")
		doc.reload()
		self.assertEqual(doc.pending_approver, approver)
		frappe.set_user(self.user)
		detail = get_my_expense_claim(name)
		self.assertFalse(detail["filed_for_other"])
		self.assertEqual(detail["timeline"][0]["by"], filer)

	def test_project_filer_can_only_delegate_on_shared_projects(self):
		filer = get_or_create_user(
			"expense-portal-bundle-filer@example.com", ["Employee", EXPENSE_CLAIM_FILER_ROLE]
		)
		get_or_create_employee(filer, self.department)
		accounts_user = get_or_create_user(
			"expense-portal-accounts-filer@example.com", ["Employee", "Accounts User"]
		)
		get_or_create_employee(accounts_user, self.department)
		item = self._payload()["expenses"][0]
		invoices = [
			{
				"invoice_date": item["expense_date"],
				"invoice_number": f"DELEGATED-{index}",
				"supplier_name": item["supplier_name"],
				"receipt_filename": f"invoice-{index}.pdf",
				"receipt_content": base64.b64encode(_valid_pdf()).decode(),
				"items": [{"account": item["account"], "amount": 125, "description": item["description"]}],
			}
			for index in (1, 2)
		]
		bundle = {
			"project": self.project,
			"claimant": self.employee,
			"reimbursement_source": "PERSONAL",
			"invoices": invoices,
		}
		payload = self._payload(claimant=self.employee)
		frappe.set_user(filer)
		self.assertTrue(get_expense_claim_form()["can_file_for_others"])
		self.assertTrue(get_expense_claim_form()["requires_shared_project"])
		self.assertNotIn(self.employee, [row["value"] for row in get_expense_claimants()])
		with self.assertRaisesRegex(frappe.PermissionError, "shares an eligible project"):
			get_expense_claim_form(self.employee)
		for request in (
			lambda: get_project_accounts(self.project, self.employee),
			lambda: submit_expense_claim(payload),
			lambda: submit_multi_invoice_expense_claim(bundle),
		):
			with self.assertRaisesRegex(frappe.PermissionError, "listed member"):
				request()
		desk_draft = frappe.new_doc("Expense Claim", employee=self.employee)
		with self.assertRaisesRegex(frappe.ValidationError, "only create Expense Claims for yourself"):
			validate_expense_claim_employee_self_only(desk_draft)

		frappe.set_user(accounts_user)
		self.assertFalse(get_expense_claim_form()["projects"])
		self.assertFalse(get_expense_claim_form()["requires_shared_project"])
		self.assertIn(self.employee, [row["value"] for row in get_expense_claimants()])
		self.assertIn(self.project, [row["value"] for row in get_expense_claim_form(self.employee)["projects"]])
		self.assertTrue(get_project_accounts(self.project, self.employee))

		frappe.set_user("Administrator")
		project = frappe.get_doc("Project", self.project)
		other_project = save_test_project(frappe.get_doc({
			"doctype": "Project",
			"project_name": "Portal project outside filer membership",
			"company": self.company,
			"cost_center": project.cost_center,
			"project_setup_version": 1,
			"project_purpose": "Test claims for employees in more than one project",
			"project_owner": self.user,
			"operational_status": "Active",
			"budget_status": "Active",
			"project_participants": [{"user": self.user, "access_level": "Basic"}],
		})).name
		allow_project_expense_account(other_project, self.account, label="Other project costs")
		project.append("project_participants", {"user": filer, "access_level": "Basic"})
		save_test_project(project)
		frappe.set_user(filer)
		self.assertIn(self.employee, [row["value"] for row in get_expense_claimants()])
		self.assertEqual([self.project], [row["value"] for row in get_expense_claim_form(self.employee)["projects"]])
		with self.assertRaisesRegex(frappe.PermissionError, "listed member"):
			submit_expense_claim({**payload, "project": other_project})
		result = submit_multi_invoice_expense_claim(bundle)
		self.assertEqual(len(result["claims"]), 2)
		for claim in result["claims"]:
			doc = frappe.get_doc("Expense Claim", claim["name"])
			self.assertEqual((doc.employee, doc.owner), (self.employee, filer))
			self.assertEqual(doc.expense_submission_id, result["submission_id"])
			self.assertEqual(doc.workflow_state, "Pending Receipt Review")
		queues = get_expense_claim_work_queue()
		self.assertFalse(queues["can_review_receipts"])
		self.assertFalse(queues["can_classify"])
		self.assertFalse(queues["can_reimburse"])
		frappe.set_user(accounts_user)
		self.assertEqual(
			{self.project, other_project},
			{row["value"] for row in get_expense_claim_form(self.employee)["projects"]},
		)

	def test_claimant_selection_cannot_be_used_by_ordinary_employee(self):
		colleague = get_or_create_user(
			"expense-portal-colleague@example.com", ["Employee"], "Portal Colleague"
		)
		colleague_employee = get_or_create_employee(colleague, self.department, "Portal Colleague")
		payload = self._payload(claimant=colleague_employee)
		frappe.set_user(self.user)
		for request in (
			get_expense_claimants,
			lambda: get_expense_claim_form(colleague_employee),
			lambda: get_project_accounts(self.project, colleague_employee),
			lambda: submit_expense_claim(payload),
			lambda: get_my_expense_claims("filed"),
		):
			with self.assertRaises(frappe.PermissionError):
				request()

	def test_delegate_must_use_claimant_project_and_personal_reimbursement(self):
		filer = get_or_create_user("expense-portal-limits@example.com", ["Employee", "HR Manager"], "Portal Staff")
		get_or_create_employee(filer, self.department, "Portal Staff")
		other = get_or_create_user("expense-portal-outsider@example.com", ["Employee"], "Outside Project")
		nonmember = get_or_create_employee(other, self.department, "Outside Project")
		payload = self._payload()
		frappe.set_user(filer)
		with self.assertRaisesRegex(frappe.PermissionError, "listed member"):
			submit_expense_claim({**payload, "claimant": nonmember})
		with self.assertRaisesRegex(frappe.ValidationError, "personal reimbursement"):
			submit_expense_claim({**payload, "claimant": self.employee, "reimbursement_source": "OWN_ADVANCE"})
		with self.assertRaisesRegex(frappe.ValidationError, "existing invoice"):
			submit_generated_invoice_expense_claim({**payload, "claimant": self.employee}, {})

	def test_multiple_invoices_create_separately_dated_linked_claims(self):
		frappe.set_user("Administrator")
		previous_year = "2025-2026"
		created_year = not frappe.db.exists("Fiscal Year", previous_year)
		if created_year:
			frappe.get_doc({
				"doctype": "Fiscal Year",
				"year": previous_year,
				"year_start_date": "2025-04-01",
				"year_end_date": "2026-03-31",
				"companies": [{"company": self.company}],
			}).insert()
		try:
			frappe.set_user(self.user)
			item = self._payload()["expenses"][0]
			invoice = lambda date, amount: {
				"invoice_date": date,
				"invoice_number": f"TEST-{date}",
				"supplier_name": "Portal supplier",
				"receipt_filename": "bill.pdf",
				"receipt_content": base64.b64encode(_valid_pdf()).decode(),
				"items": [
					{"account": item["account"], "description": "Billed item 1", "amount": amount},
					{"account": item["account"], "description": "Billed item 2", "amount": 25},
				],
			}
			result = submit_multi_invoice_expense_claim({
				"project": self.project,
				"reimbursement_source": "PERSONAL",
				"invoices": [invoice("2026-03-31", 100), invoice("2026-04-01", 200)],
			})
			self.assertEqual(result["total"], 350)
			claims = [frappe.get_doc("Expense Claim", row["name"]) for row in result["claims"]]
			self.assertEqual([str(row.posting_date) for row in claims], ["2026-03-31", "2026-04-01"])
			for claim, fiscal_year_start in zip(claims, ["2025-04-01", "2026-04-01"], strict=True):
				gl_row = claim.get_gl_dict({"account": self.account, "debit": 1})
				self.assertEqual(gl_row.posting_date, claim.posting_date)
				self.assertEqual(
					str(frappe.db.get_value("Fiscal Year", gl_row.fiscal_year, "year_start_date")), fiscal_year_start
				)
			self.assertEqual({row.expense_submission_id for row in claims}, {result["submission_id"]})
			self.assertEqual([get_document_approval_amount(claim) for claim in claims], [125, 225])
			with patch("volunteering.volunteering.approval_routing.get_accounting_settings", return_value=frappe._dict(tier_1_limit=150, tier_2_limit=250)):
				self.assertEqual([get_amount_approval_level(claim) for claim in claims], [1, 2])
			for claim in claims:
				self.assertEqual(claim.workflow_state, "Pending Receipt Review")
				self.assertEqual(claim.expense_submission_total, 350)
				self.assertEqual(claim.expenses[0].receipt_attachment, claim.expenses[1].receipt_attachment)
				self.assertEqual(
					frappe.db.count("File", {"attached_to_doctype": "Expense Claim", "attached_to_name": claim.name}),
					1,
				)
		finally:
			frappe.set_user("Administrator")
			if created_year:
				frappe.db.delete("Expense Claim", {"employee": self.employee})
				frappe.delete_doc("Fiscal Year", previous_year)

	def test_single_claim_rejects_mixed_invoice_dates(self):
		frappe.set_user(self.user)
		payload = self._payload()
		payload["expenses"].append({**payload["expenses"][0], "expense_date": "2026-04-01"})
		with self.assertRaises(frappe.ValidationError):
			submit_expense_claim(payload)
		self.assertFalse(frappe.db.exists("Expense Claim", {"employee": self.employee}))

	def test_invalid_second_invoice_creates_no_partial_submission(self):
		frappe.set_user(self.user)
		item = self._payload()["expenses"][0]
		invoice = {
			"invoice_date": frappe.utils.nowdate(),
			"receipt_filename": "bill.pdf",
			"receipt_content": base64.b64encode(_valid_pdf()).decode(),
			"items": [{"account": item["account"], "description": "Billed item", "amount": 125}],
		}
		with self.assertRaises(frappe.ValidationError):
			submit_multi_invoice_expense_claim({
				"project": self.project,
				"reimbursement_source": "PERSONAL",
				"invoices": [invoice, {**invoice, "receipt_content": "invalid"}],
			})
		self.assertFalse(frappe.db.exists("Expense Claim", {"employee": self.employee}))

	def test_late_second_invoice_failure_rolls_back_first_claim(self):
		from volunteering.volunteering import expense_claim_portal

		frappe.set_user(self.user)
		item = self._payload()["expenses"][0]
		invoice = {
			"invoice_date": frappe.utils.nowdate(),
			"receipt_filename": "bill.pdf",
			"receipt_content": base64.b64encode(_valid_pdf()).decode(),
			"items": [{"account": item["account"], "description": "Billed item", "amount": 125}],
		}
		original = expense_claim_portal._submit_expense_claim_data
		calls = 0

		def fail_second(*args, **kwargs):
			nonlocal calls
			calls += 1
			if calls == 2:
				raise frappe.ValidationError("Second invoice failed after the first was saved")
			return original(*args, **kwargs)

		with patch.object(expense_claim_portal, "_submit_expense_claim_data", side_effect=fail_second):
			with self.assertRaisesRegex(frappe.ValidationError, "Second invoice failed"):
				submit_multi_invoice_expense_claim({
					"project": self.project,
					"reimbursement_source": "PERSONAL",
					"invoices": [invoice, invoice],
				})
		self.assertEqual(calls, 2)
		self.assertFalse(frappe.db.exists("Expense Claim", {"employee": self.employee}))

	@patch("volunteering.volunteering.invoice_generator.generate_invoice_documents")
	def test_signed_generated_invoice_is_privately_attached_and_submitted(self, generate):
		generate.return_value = {
			"invoice_number": "INV-2026-000321",
			"supplier_name": "Generated supplier",
			"grand_total": 125,
			"pdf": {
				"filename": "invoice-INV-2026-000321.pdf",
				"content_base64": base64.b64encode(_valid_pdf()).decode(),
			},
		}
		payload = self._payload()
		payload["expenses"][0].pop("receipt_filename")
		payload["expenses"][0].pop("receipt_content")
		frappe.set_user(self.user)
		invoice_payload = {
			"volunteer_signature_data": "data:image/png;base64,signed",
			"signature_context": _generated_invoice_claim_context(payload),
			"bank": {
				"account_name": "Generated supplier",
				"bank_name": "Supplier Bank",
				"account_number": "998877665544",
				"ifsc": "SUPP0123456",
			},
		}
		result = submit_generated_invoice_expense_claim(
			payload,
			invoice_payload,
		)
		claim = frappe.get_doc("Expense Claim", result["name"])
		self.assertEqual(result["generated_invoice_number"], "INV-2026-000321")
		self.assertEqual(claim.workflow_state, "Pending Receipt Review")
		self.assertEqual(claim.expenses[0].supplier_name, "Generated supplier")
		self.assertEqual(claim.expenses[0].supplier_invoice_number, "INV-2026-000321")
		self.assertTrue(claim.expenses[0].receipt_attachment.startswith("/private/files/"))
		generate.assert_called_once_with(invoice_payload, output_format="pdf")

	@patch("volunteering.volunteering.invoice_generator.generate_invoice_documents")
	def test_generated_invoice_requires_signature_and_matching_total(self, generate):
		payload = self._payload()
		payload["expenses"][0].pop("receipt_filename")
		payload["expenses"][0].pop("receipt_content")
		frappe.set_user(self.user)
		with self.assertRaisesRegex(frappe.ValidationError, "volunteer signature"):
			submit_generated_invoice_expense_claim(payload, {"volunteer_signature_data": ""})
		generate.assert_not_called()

		generate.return_value = {
			"invoice_number": "INV-2026-000322",
			"supplier_name": "Generated supplier",
			"grand_total": 124,
			"pdf": {
				"filename": "invoice.pdf",
				"content_base64": base64.b64encode(_valid_pdf()).decode(),
			},
		}
		with self.assertRaisesRegex(frappe.ValidationError, "must equal the expense amount"):
			submit_generated_invoice_expense_claim(
				payload,
				{
					"volunteer_signature_data": "data:image/png;base64,signed",
					"signature_context": _generated_invoice_claim_context(payload),
				},
			)
		self.assertFalse(frappe.db.exists("Expense Claim", {"employee": self.employee}))

	@patch("volunteering.volunteering.invoice_generator.generate_invoice_documents")
	def test_generated_invoice_rejects_claim_details_changed_after_signing(self, generate):
		payload = self._payload()
		payload["expenses"][0]["item_name"] = "Training supplies"
		invoice = {
			"volunteer_signature_data": "data:image/png;base64,signed",
			"signature_context": _generated_invoice_claim_context(payload),
		}
		payload["expenses"][0]["item_name"] = "Changed item name after signing"
		frappe.set_user(self.user)
		with self.assertRaisesRegex(frappe.ValidationError, "changed after signing"):
			submit_generated_invoice_expense_claim(payload, invoice)
		generate.assert_not_called()

	@patch("volunteering.volunteering.invoice_generator.generate_invoice_documents")
	def test_generated_invoice_date_must_match_claim_bill_date(self, generate):
		payload = self._payload()
		invoice = {
			"invoice_date": "2026-04-01",
			"volunteer_signature_data": "data:image/png;base64,signed",
			"signature_context": _generated_invoice_claim_context(payload),
		}
		frappe.set_user(self.user)
		with self.assertRaisesRegex(frappe.ValidationError, "must match the bill date"):
			submit_generated_invoice_expense_claim(payload, invoice)
		generate.assert_not_called()

	def test_employee_can_correct_and_resubmit_from_home(self):
		frappe.set_user(self.user)
		result = submit_expense_claim(self._payload())
		frappe.set_user("Administrator")
		review_receipts(result["name"], "request_correction", "Clarify the supplier name.")

		frappe.set_user(self.user)
		detail = get_my_expense_claim(result["name"])
		self.assertTrue(detail["can_correct"])
		item = detail["expenses"][0]
		self.assertEqual(item["description"], "Portal test expense")
		item.update(item_name="Training supplies", description="")
		item["supplier_name"] = "Corrected supplier"
		item.pop("category")
		item.pop("sanctioned_amount")
		item.pop("receipt_attachment")
		corrected = resubmit_expense_claim(
			result["name"],
			{"expenses": [item], "correction_note": "Supplier name corrected."},
		)
		self.assertEqual(corrected["workflow_state"], "Pending Receipt Review")
		claim = frappe.get_doc("Expense Claim", result["name"])
		self.assertEqual(claim.expenses[0].supplier_name, "Corrected supplier")
		self.assertEqual(claim.expenses[0].item_name, "Training supplies")
		self.assertFalse(claim.expenses[0].description)
		self.assertEqual(claim.receipt_review_status, "Pending Review")

	def test_employee_history_lists_and_opens_only_their_claim(self):
		frappe.set_user(self.user)
		result = submit_expense_claim(self._payload())
		workspace = get_my_expense_claims()
		row = next(item for item in workspace["claims"] if item["name"] == result["name"])
		self.assertEqual(row["stage"], "Receipt review")
		self.assertEqual(row["project"], self.project)
		self.assertEqual(row["claimed_amount"], 125)
		self.assertGreaterEqual(workspace["counts"]["Receipt review"], 1)

		detail = get_my_expense_claim(result["name"])
		self.assertEqual(detail["name"], result["name"])
		self.assertEqual(detail["source"], "Paid personally")
		self.assertEqual(detail["expenses"][0]["category"], "Portal project costs")
		self.assertTrue(detail["expenses"][0]["receipt_attachment"].startswith("/private/files/"))
		self.assertEqual(detail["timeline"][0]["label"], "Claim created")

	def test_legacy_project_claim_is_hidden_from_home_history_and_review(self):
		frappe.set_user(self.user)
		name = submit_expense_claim(self._payload())["name"]
		frappe.set_user("Administrator")
		frappe.db.set_value("Project", self.project, "project_setup_version", 0)

		frappe.set_user(self.user)
		self.assertNotIn(name, [row["name"] for row in get_my_expense_claims()["claims"]])
		with self.assertRaises(frappe.PermissionError):
			get_my_expense_claim(name)

		frappe.set_user("Administrator")
		self.assertNotIn(
			name,
			[row["name"] for row in get_expense_claim_work_queue()["queues"]["receipt_review"]],
		)
		with self.assertRaises(frappe.PermissionError):
			get_expense_claim_work_item(name)

	def test_claim_history_filters_by_invoice_date_and_project(self):
		base_project = frappe.get_doc("Project", self.project)
		other_project = frappe.get_doc({
			"doctype": "Project",
			"project_name": f"Claim history project {frappe.generate_hash(length=8)}",
			"company": self.company,
			"cost_center": base_project.cost_center,
			"project_purpose": "Separate project for the claim history filter regression",
			"project_setup_version": 1,
			"project_owner": self.user,
			"project_participants": [{"user": self.user, "access_level": "Basic"}],
			"operational_status": "Active",
		})
		save_test_project(other_project)
		names = []
		for project, day in ((self.project, "2026-04-02"), (self.project, "2026-05-15"), (other_project.name, "2026-05-15")):
			claim = frappe.get_doc({
				"doctype": "Expense Claim", "name": frappe.generate_hash(length=12), "employee": self.employee,
				"company": self.company, "project": project, "posting_date": day, "workflow_state": "Draft",
			})
			claim.db_insert()
			names.append(claim.name)

		frappe.set_user(self.user)
		self.assertEqual({row["name"] for row in get_my_expense_claims(to_date="2026-04-02")["claims"]}, {names[0]})
		self.assertEqual({row["name"] for row in get_my_expense_claims(from_date="2026-05-15")["claims"]}, set(names[1:]))
		filtered = get_my_expense_claims(project=self.project, from_date="2026-05-15", to_date="2026-05-15")
		self.assertEqual([row["name"] for row in filtered["claims"]], [names[1]])
		self.assertEqual(filtered["counts"]["All"], 1)
		self.assertEqual({option["value"] for option in filtered["projects"]}, {self.project, other_project.name})
		self.assertEqual(get_my_expense_claims(project="unknown-project")["claims"], [])
		with self.assertRaises(frappe.ValidationError):
			get_my_expense_claims(from_date="2026-05-15", to_date="2026-04-02")

	def test_each_expense_requires_its_own_receipt(self):
		frappe.set_user(self.user)
		payload = self._payload()
		second = dict(payload["expenses"][0], receipt_content="", receipt_filename="")
		payload["expenses"].append(second)
		with self.assertRaises(frappe.ValidationError):
			submit_expense_claim(payload)
		self.assertFalse(frappe.db.exists("Expense Claim", {"employee": self.employee}))

	def test_employee_cannot_send_internal_accounting_fields(self):
		frappe.set_user(self.user)
		with self.assertRaises(frappe.ValidationError):
			submit_expense_claim(self._payload(payable_account=self.account))

	def test_forged_project_account_is_rejected(self):
		frappe.set_user(self.user)
		allowed = {row["value"] for row in get_project_accounts(self.project)}
		frappe.set_user("Administrator")
		other = frappe.db.get_value(
			"Account",
			{
				"company": self.company,
				"root_type": "Expense",
				"is_group": 0,
				"disabled": 0,
				"name": ["not in", list(allowed)],
			},
			"name",
		)
		if not other:
			self.skipTest("The test company has only one leaf Expense Account")
		payload = self._payload()
		payload["expenses"][0]["account"] = other
		frappe.set_user(self.user)
		with self.assertRaises(frappe.PermissionError):
			submit_expense_claim(payload)

	def test_project_membership_is_checked_server_side(self):
		try:
			frappe.set_user("Administrator")
			frappe.db.delete("Project Participant", {"parent": self.project, "user": self.user})
			frappe.set_user(self.user)
			with self.assertRaises(frappe.PermissionError):
				submit_expense_claim(self._payload())
		finally:
			frappe.set_user("Administrator")
			project = frappe.get_doc("Project", self.project)
			if self.user not in [row.user for row in project.project_participants]:
				project.append("project_participants", {"user": self.user, "access_level": "Basic"})
			save_test_project(project)


	def test_submission_retry_returns_same_claim_and_private_receipt(self):
		from volunteering.volunteering.expense_claim_requests import get_expense_submission_status
		frappe.set_user(self.user)
		key = frappe.generate_hash(length=32)
		payload = self._payload()
		one = submit_expense_claim(payload, request_key=key)
		two = submit_expense_claim(payload, request_key=key)
		self.assertEqual(one, two)
		self.assertEqual(frappe.db.count("Expense Claim", {"employee": self.employee}), 1)
		self.assertEqual(frappe.db.count("File", {"attached_to_name": one["name"], "attached_to_doctype": "Expense Claim"}), 1)
		self.assertEqual(get_expense_submission_status(key), {"found": True, "result": one})
		payload["expenses"][0]["amount"] = 126
		with self.assertRaisesRegex(frappe.ValidationError, "different details"):
			submit_expense_claim(payload, request_key=key)
		other = get_or_create_user("claim-retry-other@example.com", ["Employee"])
		get_or_create_employee(other, self.department, "Another claimant")
		frappe.set_user(other)
		self.assertFalse(get_expense_submission_status(key)["found"])

	def test_failed_submission_leaves_no_request_or_partial_claim_and_can_retry(self):
		from volunteering.volunteering.expense_claim_requests import get_expense_submission_status
		frappe.set_user(self.user)
		key = frappe.generate_hash(length=32)
		with patch("volunteering.volunteering.expense_claim_portal.apply_workflow", side_effect=frappe.ValidationError("Temporary validation failure")):
			with self.assertRaises(frappe.ValidationError):
				submit_expense_claim(self._payload(), request_key=key)
		self.assertFalse(get_expense_submission_status(key)["found"])
		self.assertFalse(frappe.db.exists("Expense Claim", {"employee": self.employee}))
		result = submit_expense_claim(self._payload(), request_key=key)
		self.assertTrue(get_expense_submission_status(key)["found"])
		self.assertTrue(result["name"])

	def test_multiple_invoice_retry_does_not_repeat_any_claim(self):
		frappe.set_user(self.user)
		item = self._payload()["expenses"][0]
		invoice = {"invoice_date": str(frappe.utils.nowdate()), "invoice_number": "RETRY-1", "supplier_name": "Supplier",
			"receipt_filename": item["receipt_filename"], "receipt_content": item["receipt_content"],
			"items": [{"account": item["account"], "description": "First item", "amount": 125}]}
		payload = {"project": self.project, "invoices": [invoice, {**invoice, "invoice_number": "RETRY-2"}]}
		key = frappe.generate_hash(length=32)
		one = submit_multi_invoice_expense_claim(payload, request_key=key)
		self.assertEqual(submit_multi_invoice_expense_claim(payload, request_key=key), one)
		self.assertEqual(frappe.db.count("Expense Claim", {"employee": self.employee}), 2)

	@patch("volunteering.volunteering.invoice_generator.generate_invoice_documents")
	def test_generated_retry_does_not_generate_or_number_another_invoice(self, generate):
		frappe.set_user(self.user)
		generate.return_value = {"invoice_number": "INV-SAFE-1", "supplier_name": "Supplier", "grand_total": 125,
			"pdf": {"filename": "safe.pdf", "content_base64": base64.b64encode(_valid_pdf()).decode()}}
		payload = self._payload()
		invoice = {"volunteer_signature_data": "signature", "volunteer_signature_proof": "proof-one",
			"signature_context": _generated_invoice_claim_context(payload)}
		key = frappe.generate_hash(length=32)
		original = frappe.as_json(payload)
		one = submit_generated_invoice_expense_claim(payload, invoice, request_key=key)
		self.assertEqual(frappe.as_json(payload), original)
		invoice["volunteer_signature_proof"] = "proof-refreshed"
		self.assertEqual(submit_generated_invoice_expense_claim(payload, invoice, request_key=key), one)
		self.assertEqual(generate.call_count, 1)
		self.assertEqual(frappe.db.count("Expense Claim", {"employee": self.employee}), 1)

	def test_pending_approved_and_withdrawn_amount_labels(self):
		frappe.set_user(self.user)
		name = submit_expense_claim(self._payload())["name"]
		detail = get_my_expense_claim(name)
		self.assertFalse(detail["is_approved"])
		self.assertIsNone(detail["approved_amount"])
		self.assertIsNone(detail["outstanding_amount"])
		self.assertEqual(detail["sanctioned_amount"], 125)
		frappe.db.set_value("Expense Claim", name, {"workflow_state": "Pending Accounts Classification", "approval_status": "Approved", "total_sanctioned_amount": 100})
		detail = get_my_expense_claim(name)
		self.assertTrue(detail["is_approved"])
		self.assertEqual(detail["approved_amount"], 100)
		self.assertEqual(detail["outstanding_amount"], 100)
		self.assertFalse(detail["can_withdraw"])

	def test_withdrawal_retains_evidence_releases_budget_and_is_terminal(self):
		from volunteering.volunteering.expense_claim_withdrawal import withdraw_expense_claim
		from volunteering.volunteering.budget_service import get_consumed_amount
		frappe.set_user(self.user)
		before = get_consumed_amount(self.project)
		name = submit_expense_claim(self._payload())["name"]
		detail = get_my_expense_claim(name)
		self.assertEqual(get_consumed_amount(self.project), before + 125)
		closed = withdraw_expense_claim(name, detail["modified"], "Duplicate submitted after a lost confirmation")
		self.assertEqual(closed["stage"], "Withdrawn")
		self.assertEqual(closed["outstanding_amount"], 0)
		self.assertFalse(closed["can_withdraw"])
		self.assertFalse(closed["can_correct"])
		self.assertEqual(closed["expenses"][0]["receipt_attachment"], detail["expenses"][0]["receipt_attachment"])
		self.assertEqual(get_consumed_amount(self.project), before)
		self.assertEqual(withdraw_expense_claim(name, detail["modified"], "Retry")["stage"], "Withdrawn")
		self.assertTrue(any(row["label"] == "Claim withdrawn" for row in closed["timeline"]))
		self.assertFalse(frappe.db.exists("GL Entry", {"voucher_type": "Expense Claim", "voucher_no": name}))
		with self.assertRaisesRegex(frappe.ValidationError, "closed"):
			doc = frappe.get_doc("Expense Claim", name)
			doc.workflow_state = "Draft"
			doc.save(ignore_permissions=True)
		frappe.set_user("Administrator")
		self.assertNotIn(name, [row["name"] for row in get_expense_claim_work_queue()["queues"]["receipt_review"]])

	def test_withdrawal_requires_owner_reason_current_version_and_pending_state(self):
		from volunteering.volunteering.expense_claim_withdrawal import withdraw_expense_claim
		frappe.set_user(self.user)
		name = submit_expense_claim(self._payload())["name"]
		detail = get_my_expense_claim(name)
		for reason, stamp in [("", detail["modified"]), ("Duplicate", "old")]:
			with self.assertRaises(frappe.ValidationError): withdraw_expense_claim(name, stamp, reason)
		other = get_or_create_user("claim-withdraw-other@example.com", ["Employee"])
		get_or_create_employee(other, self.department, "Another employee")
		frappe.set_user(other)
		with self.assertRaises(frappe.PermissionError): withdraw_expense_claim(name, detail["modified"], "Not mine")
		frappe.set_user(self.user)
		frappe.db.set_value("Expense Claim", name, {"workflow_state": "Pending Accounts Classification", "approval_status": "Approved"})
		with self.assertRaises(frappe.ValidationError): withdraw_expense_claim(name, detail["modified"], "Too late")

	def test_withdrawn_verified_claim_cannot_be_reopened_by_changing_receipts(self):
		from volunteering.volunteering.expense_claim_withdrawal import withdraw_expense_claim
		from volunteering.volunteering.receipt_review import reset_review_after_file_change
		frappe.set_user(self.user)
		name = submit_expense_claim(self._payload())["name"]
		frappe.db.set_value("Expense Claim", name, {"workflow_state": "Pending Approval", "receipt_review_status": "Verified"})
		detail = get_my_expense_claim(name)
		withdraw_expense_claim(name, detail["modified"], "Duplicate after receipt review")
		file = frappe.get_doc("File", frappe.db.get_value("File", {"attached_to_doctype": "Expense Claim", "attached_to_name": name}, "name"))
		with self.assertRaisesRegex(frappe.ValidationError, "withdrawn"):
			frappe.delete_doc("File", file.name, ignore_permissions=True)
		with self.assertRaisesRegex(frappe.ValidationError, "withdrawn"):
			frappe.get_doc({"doctype": "File", "file_name": "replacement.pdf", "content": _valid_pdf(), "is_private": 1,
				"attached_to_doctype": "Expense Claim", "attached_to_name": name}).insert(ignore_permissions=True)
		reset_review_after_file_change(file)
		self.assertEqual(frappe.db.get_value("Expense Claim", name, "workflow_state"), "Withdrawn")
		self.assertTrue(frappe.db.exists("File", file.name))

	def test_delete_only_allows_unsubmitted_own_drafts(self):
		from volunteering.volunteering.expense_claim_withdrawal import delete_expense_claim_draft
		frappe.set_user(self.user)
		name = submit_expense_claim(self._payload())["name"]
		detail = get_my_expense_claim(name)
		with self.assertRaises(frappe.ValidationError): delete_expense_claim_draft(name, detail["modified"])
		# This fixture represents a genuine unsubmitted Desk draft.
		frappe.db.set_value("Expense Claim", name, {"workflow_state": "Draft"})
		detail = get_my_expense_claim(name)
		self.assertTrue(detail["can_delete"])
		delete_expense_claim_draft(name, detail["modified"])
		self.assertFalse(frappe.db.exists("Expense Claim", name))


class UnitTestExpenseClaimPortal(UnitTestCase):
	def test_snapshot_conflict_retries_after_full_rollback(self):
		from volunteering.volunteering.expense_claim_requests import _retry_snapshot_conflict
		op = Mock(side_effect=[frappe.QueryDeadlockError("snapshot changed"), "existing claim"])
		with patch.object(frappe.db, "transaction_writes", 0), patch.object(frappe.db, "rollback") as rollback:
			self.assertEqual(_retry_snapshot_conflict(op), "existing claim")
			rollback.assert_called_once_with()

	def test_snapshot_retry_never_discards_callers_earlier_writes(self):
		from volunteering.volunteering.expense_claim_requests import _retry_snapshot_conflict
		op = Mock(side_effect=frappe.QueryDeadlockError("snapshot changed"))
		with patch.object(frappe.db, "transaction_writes", 1), patch.object(frappe.db, "rollback") as rollback:
			with self.assertRaises(frappe.QueryDeadlockError): _retry_snapshot_conflict(op)
			rollback.assert_not_called()
			self.assertEqual(op.call_count, 1)

	def test_snapshot_retry_is_bounded(self):
		from volunteering.volunteering.expense_claim_requests import _retry_snapshot_conflict
		op = Mock(side_effect=frappe.QueryDeadlockError("snapshot changed"))
		with patch.object(frappe.db, "transaction_writes", 0), patch.object(frappe.db, "rollback") as rollback:
			with self.assertRaises(frappe.QueryDeadlockError): _retry_snapshot_conflict(op)
			self.assertEqual(op.call_count, 3)
			self.assertEqual(rollback.call_count, 2)

	def test_non_finite_amount_is_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			_normalise_expenses([{"account": "ACCOUNT", "amount": "nan"}], {"ACCOUNT"})

	def test_fake_pdf_is_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			_normalise_expenses(
				[
					{
						"account": "ACCOUNT",
						"amount": 10,
						"receipt_filename": "receipt.pdf",
						"receipt_content": base64.b64encode(b"not a PDF").decode(),
					}
				],
				{"ACCOUNT"},
			)

	@patch("hrms.hr.doctype.expense_claim.expense_claim.get_expense_claim_advances")
	@patch("volunteering.volunteering.expense_claim_portal.frappe.get_doc")
	@patch("volunteering.volunteering.expense_claim_portal.is_home_advance", return_value=True)
	def test_paid_own_advance_allocates_only_up_to_claim_total(self, _home, get_doc, get_advances):
		get_doc.return_value = frappe._dict(
			employee="EMPLOYEE",
			company="COMPANY",
			docstatus=1,
			paid_amount=1000,
			claimed_amount=100,
			return_amount=50,
			currency="INR",
		)
		# get_doc is mocked only to resolve the advance; use a real empty claim.
		from hrms.hr.doctype.expense_claim.expense_claim import ExpenseClaim

		doc = ExpenseClaim({"doctype": "Expense Claim", "company": "COMPANY", "currency": "INR"})
		get_advances.side_effect = lambda claim, advance: claim.append(
			"advances", {"unclaimed_amount": 900, "return_amount": 50}
		)
		_attach_own_advance(doc, "ADVANCE", "EMPLOYEE", 125)
		self.assertEqual(doc.advances[0].allocated_amount, 125)

	@patch("volunteering.volunteering.expense_claim_portal.frappe.get_doc")
	@patch("volunteering.volunteering.expense_claim_portal.is_home_advance", return_value=True)
	def test_another_employees_advance_is_rejected(self, _home, get_doc):
		get_doc.return_value = frappe._dict(employee="OTHER", company="COMPANY")
		with self.assertRaises(frappe.PermissionError):
			_attach_own_advance(frappe._dict(company="COMPANY"), "ADVANCE", "EMPLOYEE", 125)

	@patch("volunteering.volunteering.expense_claim_portal.frappe.get_doc")
	@patch("volunteering.volunteering.expense_claim_portal.is_home_advance", return_value=True)
	def test_unpaid_advance_is_rejected(self, _home, get_doc):
		get_doc.return_value = frappe._dict(
			employee="EMPLOYEE",
			company="COMPANY",
			docstatus=1,
			paid_amount=0,
		)
		with self.assertRaises(frappe.ValidationError):
			_attach_own_advance(frappe._dict(company="COMPANY"), "ADVANCE", "EMPLOYEE", 125)
