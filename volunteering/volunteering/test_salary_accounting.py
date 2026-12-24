"""A salary slip submitted in Home is recorded in the accounts once, then paid by Accounts."""

import base64
import io
import uuid
from datetime import date, timedelta
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, nowdate

from volunteering.volunteering import hr_policy as policy
from volunteering.volunteering import hr_resources as resources
from volunteering.volunteering import salary_accounting as accounting
from volunteering.volunteering import salary_payments_portal as payments
from volunteering.volunteering import salary_slips_portal as slips
from volunteering.volunteering.accounting_test_utils import (
	get_or_create_department,
	get_or_create_employee,
	get_or_create_expense_account,
	get_or_create_user,
	mute_accounting_test_emails,
)
from volunteering.volunteering.employee_bank_accounts import enter_bank_details_for_employee
from volunteering.volunteering.payroll_rows import COMPANY


class SalaryCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		with patch("frappe.core.doctype.user.user.User.password_strength_test"):
			cls.hr = get_or_create_user("salary.accounting.hr@example.com", ["HR Manager"])
			cls.accounts = get_or_create_user("salary.accounting.accounts@example.com", ["Accounts Manager", "Employee"])
			cls.clerk = get_or_create_user("salary.accounting.clerk@example.com", ["Accounts User"])
			staff = get_or_create_user("salary.accounting.staff@example.com", ["Employee"])
		cls.employee = get_or_create_employee(staff, get_or_create_department("Salary accounting"), "Salary Accounting")

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self.point = f"salary_{uuid.uuid4().hex[:8]}"
		frappe.db.savepoint(self.point)
		self.addCleanup(self.undo)
		self.end = getdate(nowdate()).replace(day=1) - timedelta(days=1)
		self.month = self.end.strftime("%Y-%m")
		frappe.db.set_value("Employee", self.employee, "date_of_joining", date(self.end.year - 1, 1, 1))
		rules = {**policy.DEFAULTS, "charter_enabled": 1, "attendance_based_payroll": 0, "calendar_day_payroll": 1,
			"_revision": frappe.db.get_value("HR Policy Revision", {}, "name")}
		for target in ("overrides.salary_slip", "employee_calendars", "hr_policy", "hr_resources"):
			mocked = patch(f"volunteering.volunteering.{target}.policy_on", return_value=rules)
			mocked.start()
			self.addCleanup(mocked.stop)
		frappe.db.set_single_value("Payroll Settings", "email_salary_slip_to_employee", 0)
		self.expense = get_or_create_expense_account(COMPANY)
		self.payable = self.account("Liability", "Payable")

	def undo(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point=self.point)
		frappe.clear_cache()

	def account(self, root, account_type=""):
		parent = frappe.db.get_value("Account", {"company": COMPANY, "root_type": root, "is_group": 1}, "name")
		return frappe.get_doc({
			"doctype": "Account", "company": COMPANY, "parent_account": parent, "account_type": account_type,
			"account_name": f"Salary test {root} {uuid.uuid4().hex[:8]}",
		}).insert(ignore_permissions=True).name

	def draft(self, payable=None, rows=()):
		frappe.set_user(self.hr)
		slips.save_home_payroll_ledgers(self.expense, payable or self.payable, "Set ledgers for the salary accounting test")
		resources.save_payroll_profile({
			"employee": self.employee, "effective_from": str(self.end.replace(day=1)), "monthly_basic": 20000,
			"payroll_state": "Maharashtra", "basic_component": "Basic", "payroll_rows": list(rows),
		}, "Enter the salary for the accounting test")
		return slips.generate_salary_slip(self.employee, self.month)["slip"]

	def submit(self, slip):
		return slips.submit_salary_slip(self.employee, slip["name"], str(slip["modified"]))

	def ledger(self, entry):
		return {
			row.account: row for row in frappe.get_all(
				"GL Entry", filters={"voucher_type": "Journal Entry", "voucher_no": entry, "is_cancelled": 0},
				fields=["account", "debit", "credit", "party_type", "party", "posting_date", "cost_center"],
			)
		}


class TestSalaryAccounting(SalaryCase):
	def test_submitting_records_earnings_deductions_and_the_amount_to_pay(self):
		bonus, recovery = self.account("Expense"), self.account("Liability")
		frappe.set_user(self.hr)
		earning = resources.create_payroll_component(f"Bonus {uuid.uuid4().hex[:8]}", "Earning", bonus)["name"]
		deduction = resources.create_payroll_component(f"Recovery {uuid.uuid4().hex[:8]}", "Deduction", recovery)["name"]
		slip = self.draft(rows=[
			{"component": earning, "schedule": "Monthly", "amount": 1500.50},
			{"component": deduction, "schedule": "Monthly", "amount": 700.25},
		])
		self.assertEqual(slip["accounting"]["status"], "planned")
		self.assertEqual(slip["accounting"]["problems"], [])
		self.assertEqual(slip["accounting"]["posting_date"], str(self.end))
		self.assertEqual(sum(row["debit"] for row in slip["accounting"]["rows"]), 21500.50)
		self.assertFalse(frappe.db.get_value("Salary Slip", slip["name"], "journal_entry"))

		done = self.submit(slip)["accounting"]
		self.assertEqual((done["status"], done["posting_date"]), ("posted", str(self.end)))
		entries = self.ledger(done["journal_entry"])
		self.assertEqual({account: (row.debit, row.credit) for account, row in entries.items()}, {
			self.expense: (20000, 0), bonus: (1500.50, 0), recovery: (0, 700.25), self.payable: (0, 20800.25),
		})
		self.assertEqual(entries[self.payable].credit, slip["net_pay"])
		self.assertEqual((entries[self.payable].party_type, entries[self.payable].party), ("Employee", self.employee))
		self.assertFalse(entries[self.expense].party)
		self.assertEqual({row.posting_date for row in entries.values()}, {self.end})
		self.assertTrue(all(row.cost_center for row in entries.values()))

		self.submit(slip)
		self.assertEqual(frappe.db.count("Journal Entry", {"user_remark": ["like", f"%{slip['name']}%"]}), 1)

	def test_the_payable_ledger_must_track_each_employee_first(self):
		payable = self.account("Liability")
		slip = self.draft(payable)
		self.assertIn("Salary payments", slip["accounting"]["problems"][0])
		with self.assertRaises(frappe.PermissionError):
			payments.set_up_payroll_payable()
		frappe.set_user(self.accounts)
		self.assertFalse(payments.get_salary_payments()["setup"]["ready"])
		self.assertTrue(payments.set_up_payroll_payable()["setup"]["ready"])
		self.assertEqual(frappe.db.get_value("Account", payable, "account_type"), "Payable")
		frappe.set_user(self.hr)
		self.assertEqual(slips.get_salary_slip(self.employee, slip["name"])["accounting"]["problems"], [])

	def test_setup_refuses_a_ledger_used_for_something_else(self):
		taxes = self.account("Liability", "Tax")
		frappe.set_user(self.hr)
		slips.save_home_payroll_ledgers(self.expense, taxes, "Set a tax ledger for the setup test")
		frappe.set_user(self.accounts)
		with self.assertRaisesRegex(frappe.ValidationError, "something else"):
			payments.set_up_payroll_payable()

	def test_a_missing_ledger_is_named_and_leaves_the_slip_a_draft(self):
		frappe.set_user(self.hr)
		recovery = self.account_as_admin("Liability")
		deduction = resources.create_payroll_component(f"Recovery {uuid.uuid4().hex[:8]}", "Deduction", recovery)["name"]
		slip = self.draft(rows=[{"component": deduction, "schedule": "Monthly", "amount": 100}])
		frappe.db.delete("Salary Component Account", {"parent": deduction})
		shown = slips.get_salary_slip(self.employee, slip["name"])["accounting"]
		self.assertEqual(shown["rows"], [])
		self.assertIn(deduction, shown["problems"][0])
		frappe.db.savepoint("refused")
		with self.assertRaisesRegex(frappe.ValidationError, "no active ledger"):
			self.submit(slip)
		frappe.db.rollback(save_point="refused")
		self.assertEqual(frappe.db.get_value("Salary Slip", slip["name"], ["docstatus", "journal_entry"]), (0, None))

	def account_as_admin(self, root):
		user = frappe.session.user
		frappe.set_user("Administrator")
		try:
			return self.account(root)
		finally:
			frappe.set_user(user)

	def test_a_closed_period_refuses_the_slip_and_the_entry_together(self):
		slip = self.draft()
		frappe.db.set_value("Company", COMPANY, "accounts_frozen_till_date", self.end)
		frappe.db.savepoint("closed")
		with self.assertRaises(frappe.ValidationError):
			self.submit(slip)
		frappe.db.rollback(save_point="closed")
		self.assertEqual(frappe.db.get_value("Salary Slip", slip["name"], "docstatus"), 0)
		self.assertFalse(frappe.db.exists("Journal Entry", {"user_remark": ["like", f"%{slip['name']}%"]}))

	def test_cancelling_the_slip_cancels_only_its_own_entry(self):
		slip = self.draft()
		entry = self.submit(slip)["accounting"]["journal_entry"]
		frappe.set_user("Administrator")
		doc = frappe.get_doc("Salary Slip", slip["name"])
		doc.cancel()
		self.assertEqual(frappe.db.get_value("Journal Entry", entry, "docstatus"), 2)
		self.assertEqual(self.ledger(entry), {})
		amended = frappe.copy_doc(doc)
		amended.update({"amended_from": doc.name, "docstatus": 0})
		amended.insert()
		again = self.submit({"name": amended.name, "modified": amended.modified})["accounting"]
		self.assertEqual(again["status"], "posted")
		self.assertNotEqual(again["journal_entry"], entry)

	def test_an_entry_made_elsewhere_is_left_alone(self):
		slip = self.draft()
		entry = self.submit(slip)["accounting"]["journal_entry"]
		frappe.set_user("Administrator")
		frappe.db.set_value("Journal Entry", entry, "user_remark", "Recorded by Accounts for several people")
		frappe.get_doc("Salary Slip", slip["name"]).cancel()
		self.assertEqual(frappe.db.get_value("Journal Entry", entry, "docstatus"), 1)

	def test_a_slip_submitted_in_desk_is_shown_as_not_linked(self):
		slip = self.draft()
		frappe.set_user("Administrator")
		frappe.get_doc("Salary Slip", slip["name"]).submit()
		self.assertEqual(slips.get_salary_slip(self.employee, slip["name"])["accounting"], {"status": "missing"})

	def test_the_entry_is_never_dated_in_the_future(self):
		slip = frappe._dict(end_date=add_days(nowdate(), 5))
		self.assertEqual(accounting.posting_date(slip), getdate(nowdate()))

	def test_an_advance_recovered_from_salary_is_posted_against_that_advance(self):
		advances = frappe.db.get_value("Account", {"company": COMPANY, "account_type": "Receivable", "is_group": 0, "disabled": 0}, "name")
		slip = frappe.get_doc({
			"doctype": "Salary Slip", "employee": self.employee, "company": COMPANY, "currency": "INR",
			"start_date": self.end.replace(day=1), "end_date": self.end, "salary_structure": "None",
			"earnings": [{"salary_component": "Basic", "amount": 20000}],
			"deductions": [{"salary_component": "Advance recovery", "amount": 3000, "additional_salary": "ADD-1"}],
		})
		slips.save_home_payroll_ledgers(self.expense, self.payable, "Set ledgers for the advance recovery test")
		real = frappe.db.get_value

		def lookup(doctype, filters=None, *args, **kwargs):
			name = filters
			if doctype == "Salary Component Account" and isinstance(name, dict) and name.get("parent") in ("Basic", "Advance recovery"):
				return self.expense if name["parent"] == "Basic" else advances
			if doctype == "Additional Salary":
				return frappe._dict(ref_doctype="Employee Advance", ref_docname="HR-EAD-TEST")
			return real(doctype, filters, *args, **kwargs)

		with patch.object(frappe.db, "get_value", side_effect=lookup):
			rows, problems = accounting.posting_rows(slip)
		self.assertEqual(problems, [])
		recovery = next(row for row in rows if row["account"] == advances)
		self.assertEqual(
			(recovery["credit_in_account_currency"], recovery["reference_name"], recovery["is_advance"], recovery["party"]),
			(3000, "HR-EAD-TEST", "Yes", self.employee),
		)
		self.assertEqual(rows[-1]["credit_in_account_currency"], 17000)


class TestSalaryPayments(SalaryCase):
	def setUp(self):
		super().setUp()
		emails = mute_accounting_test_emails()
		self.addCleanup(emails.close)
		self.bank = self.account("Asset", "Bank")
		self.cash = self.account("Asset", "Cash")

	@staticmethod
	def proof():
		from pypdf import PdfWriter

		writer, out = PdfWriter(), io.BytesIO()
		writer.add_blank_page(width=300, height=300)
		writer.add_metadata({"/Title": uuid.uuid4().hex})
		writer.write(out)
		return out.getvalue()

	def approve_bank(self, account_number="550011229999"):
		frappe.set_user(self.hr)
		return enter_bank_details_for_employee(self.employee, {
			"account_holder_name": "Salary Accounting", "bank_name": "Salary Test Bank", "account_type": "Savings",
			"account_number": account_number, "account_number_confirmation": account_number, "ifsc": "DEMO0123456",
			"ownership_confirmed": True, "proof_filename": "proof.pdf",
			"proof_content": base64.b64encode(self.proof()).decode(),
		}, "Bank details for the salary payment test")

	def owed_salary(self):
		slip = self.submit(self.draft())
		frappe.set_user(self.accounts)
		return slip

	def row(self, slip, workspace=None):
		return next((row for row in (workspace or payments.get_salary_payments())["unpaid"] if row["slip"] == slip["name"]), None)

	def pay(self, slip, owed=20000, **details):
		return payments.pay_salary(slip["name"], owed, {
			"amount": owed, "paid_from": self.bank, "posting_date": nowdate(), "reference_no": "UTR-1", **details,
		})

	def test_accounts_pays_from_the_bank_and_the_ledger_clears(self):
		self.approve_bank()
		slip = self.owed_salary()
		row = self.row(slip)
		self.assertEqual((row["owed"], row["bank"]["account_number"]), (20000, "550011229999"))
		before = payments.salaries_to_pay()
		done = self.pay(slip, party_bank_account=row["bank"]["bank_account"])
		self.assertEqual(frappe.db.get_value("Payment Entry", done["payment_entry"], "party_bank_account"), row["bank"]["bank_account"])
		self.assertIsNone(self.row(slip, done["workspace"]))
		self.assertEqual(payments.salaries_to_pay(), before - 1)
		made = next(row for row in done["workspace"]["payments"] if row["name"] == done["payment_entry"])
		self.assertEqual((made["amount"], made["reference_no"], made["employee"]), (20000, "UTR-1", self.employee))
		entries = {row.account: (row.debit, row.credit) for row in frappe.get_all(
			"GL Entry", filters={"voucher_no": done["payment_entry"], "is_cancelled": 0}, fields=["account", "debit", "credit"],
		)}
		self.assertEqual(entries, {self.payable: (20000, 0), self.bank: (0, 20000)})
		total = frappe.db.sql("select sum(debit - credit) from `tabGL Entry` where account=%s and is_cancelled=0", self.payable)[0][0]
		self.assertEqual(total, 0)
		frappe.set_user(self.hr)
		self.assertEqual(slips.get_salary_slip(self.employee, slip["name"])["accounting"]["owed"], 0)

	def test_a_salary_cannot_be_paid_twice_or_too_much(self):
		bank_account = self.approve_bank()["bank_account"]
		slip = self.owed_salary()
		for amount in (0, -5, 20000.01, 10.005, float("nan")):
			with self.assertRaises(frappe.ValidationError):
				self.pay(slip, amount=amount)
		done = self.pay(slip, amount=12000, party_bank_account=bank_account)
		self.assertEqual(self.row(slip, done["workspace"])["owed"], 8000)
		with self.assertRaises(frappe.TimestampMismatchError):
			self.pay(slip, amount=5000)
		self.pay(slip, owed=8000, party_bank_account=bank_account)
		with self.assertRaisesRegex(frappe.ValidationError, "already paid"):
			self.pay(slip)

	def test_a_bank_payment_needs_approved_details_and_a_reference(self):
		slip = self.owed_salary()
		self.assertIsNone(self.row(slip)["bank"])
		with self.assertRaisesRegex(frappe.ValidationError, "bank details"):
			self.pay(slip)
		with self.assertRaisesRegex(frappe.ValidationError, "future"):
			self.pay(slip, paid_from=self.cash, posting_date=add_days(nowdate(), 1))
		with self.assertRaisesRegex(frappe.ValidationError, "bank or cash"):
			self.pay(slip, paid_from=self.expense)
		self.approve_bank()
		frappe.set_user(self.accounts)
		with self.assertRaisesRegex(frappe.ValidationError, "reference"):
			self.pay(slip, reference_no=" ")
		with self.assertRaisesRegex(frappe.ValidationError, "bank details"):
			self.pay(slip)

	def test_payment_rejects_a_destination_replaced_after_opening_the_form(self):
		self.approve_bank()
		slip = self.owed_salary()
		opened = self.row(slip)
		replacement = self.approve_bank("550011338888")["bank_account"]
		frappe.set_user(self.accounts)

		with self.assertRaisesRegex(frappe.ValidationError, "differs from the employee's currently approved bank account"):
			self.pay(slip, owed=opened["owed"], party_bank_account=opened["bank"]["bank_account"])
		refreshed = self.row(slip)
		self.assertEqual((refreshed["owed"], refreshed["bank"]["bank_account"]), (opened["owed"], replacement))
		done = self.pay(slip, owed=refreshed["owed"], party_bank_account=refreshed["bank"]["bank_account"])
		self.assertEqual(frappe.db.get_value("Payment Entry", done["payment_entry"], "party_bank_account"), replacement)

	def test_cash_needs_no_bank_details(self):
		slip = self.owed_salary()
		done = self.pay(slip, paid_from=self.cash, reference_no="")
		self.assertIsNone(self.row(slip, done["workspace"]))

	def test_a_paid_slip_is_cancelled_only_after_its_payment(self):
		slip = self.owed_salary()
		done = self.pay(slip, paid_from=self.cash)
		frappe.set_user("Administrator")
		frappe.db.savepoint("paid_slip")
		with self.assertRaisesRegex(frappe.ValidationError, "Cancel its Payment Entry"):
			frappe.get_doc("Salary Slip", slip["name"]).cancel()
		frappe.db.rollback(save_point="paid_slip")
		frappe.get_doc("Payment Entry", done["payment_entry"]).cancel()
		self.assertEqual(self.row(slip)["owed"], 20000)
		frappe.get_doc("Salary Slip", slip["name"]).cancel()
		self.assertIsNone(self.row(slip))

	def test_only_an_accounts_manager_can_see_or_pay(self):
		slip = self.owed_salary()
		for user in (self.hr, self.clerk, "salary.accounting.staff@example.com"):
			frappe.set_user(user)
			for action in (payments.get_salary_payments, payments.set_up_payroll_payable, lambda: self.pay(slip)):
				with self.assertRaises(frappe.PermissionError):
					action()

	def test_the_payment_rule_accepts_only_this_employees_salary(self):
		slip = self.owed_salary()
		entry = slip["accounting"]["journal_entry"]
		self.assertTrue(accounting.is_salary_owed_to(entry, self.employee))
		other = frappe.db.get_value("Employee", {"name": ["!=", self.employee]}, "name")
		self.assertFalse(accounting.is_salary_owed_to(entry, other))
		from volunteering.volunteering.accounting_controls import validate_payment_entry

		def paying(party, name):
			return frappe._dict(party_type="Employee", party=party, references=[frappe._dict(reference_doctype="Journal Entry", reference_name=name)])

		validate_payment_entry(paying(self.employee, entry))
		for party, name in ((other, entry), (self.employee, "ACC-JV-NONE")):
			with self.assertRaisesRegex(frappe.ValidationError, "must only reference"):
				validate_payment_entry(paying(party, name))
