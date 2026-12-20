import frappe
from frappe.tests import IntegrationTestCase

from volunteering.volunteering import payment_setup_portal as setup
from volunteering.volunteering.accounting_test_utils import get_or_create_user
from volunteering.volunteering.home_service import _accounts_actions

COMPANY = setup.SEVAMRITA_COMPANY


class IntegrationTestPaymentSetupPortal(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.manager = get_or_create_user("payment-setup-manager@example.com", ["Accounts Manager"])
		cls.reader = get_or_create_user("payment-setup-reader@example.com", ["Accounts User"])
		cls.employee = get_or_create_user("payment-setup-employee@example.com", ["Employee"])

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		frappe.db.savepoint("payment_setup_test")
		self.addCleanup(self.rollback)
		self.bank = self.ledger("Payment Setup Test Bank", "Bank")
		self.cash = self.ledger("Payment Setup Test Cash", "Cash")
		frappe.set_user(self.manager)

	def rollback(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="payment_setup_test")
		frappe.db.value_cache.clear()

	def ledger(self, name, account_type):
		parent = frappe.db.get_value(
			"Account", {"company": COMPANY, "account_type": account_type, "is_group": 0}, "parent_account"
		) or frappe.db.get_value(
			"Account", {"company": COMPANY, "root_type": "Asset", "is_group": 1, "parent_account": ["is", "set"]}, "name"
		)
		return frappe.get_doc({
			"doctype": "Account", "account_name": f"{name} {frappe.generate_hash(length=6)}",
			"company": COMPANY, "parent_account": parent, "account_type": account_type, "is_group": 0,
		}).insert(ignore_permissions=True).name

	def mode(self, name, workspace=None):
		workspace = workspace or setup.get_payment_setup()
		return next(row for row in workspace["modes"] if row["name"] == name)

	def test_accounts_staff_get_the_home_action_and_only_managers_can_change(self):
		self.assertIn("payment_setup", [row["id"] for row in _accounts_actions(self.reader)])
		self.assertIn("payment_setup", [row["id"] for row in _accounts_actions(self.manager)])
		self.assertEqual(_accounts_actions(self.employee), [])

		frappe.set_user(self.reader)
		workspace = setup.get_payment_setup()
		self.assertFalse(workspace["can_manage"])
		for call, args in (
			(setup.save_payment_mode, ({"mode_of_payment": "Reader Mode", "type": "Bank", "enabled": 1},)),
			(setup.save_cash_payment_limit, (5000,)),
			(setup.save_donation_mode, ("Cash",)),
			(setup.save_company_bank_account, ({"account_name": "X", "bank": "Y", "account_number": "12345678", "account": self.bank},)),
		):
			with self.assertRaises(frappe.PermissionError):
				call(*args)
		frappe.set_user(self.employee)
		with self.assertRaises(frappe.PermissionError):
			setup.get_payment_setup()

	def test_manager_adds_and_edits_a_mode_with_a_matching_default_account(self):
		name = f"Test NEFT {frappe.generate_hash(length=5)}"
		workspace = setup.save_payment_mode({"mode_of_payment": name, "type": "Bank", "enabled": 1, "default_account": self.bank})
		mode = self.mode(name, workspace)
		self.assertEqual((mode["type"], mode["enabled"], mode["default_account"], mode["warnings"]), ("Bank", True, self.bank, []))
		self.assertIn(self.bank, {row["name"] for row in workspace["ledgers"]})

		with self.assertRaises(frappe.ValidationError):
			setup.save_payment_mode({"mode_of_payment": name.upper(), "type": "Bank", "enabled": 1})
		with self.assertRaisesRegex(frappe.ValidationError, "needs a Bank account"):
			setup.save_payment_mode({**mode, "default_account": self.cash})
		with self.assertRaises(frappe.ValidationError):
			setup.save_payment_mode({**mode, "type": "Cheque"})

		workspace = setup.save_payment_mode({**mode, "type": "General", "enabled": 0, "default_account": self.cash})
		updated = self.mode(name, workspace)
		self.assertEqual((updated["type"], updated["enabled"], updated["default_account"]), ("General", False, self.cash))
		self.assertTrue(updated["warnings"], "General modes are flagged because Home payment screens skip them.")
		with self.assertRaises(frappe.TimestampMismatchError):
			setup.save_payment_mode({**mode, "enabled": 1})

	def test_existing_mismatched_default_is_flagged_and_other_company_defaults_are_kept(self):
		name = f"Test UPI {frappe.generate_hash(length=5)}"
		doc = frappe.get_doc({
			"doctype": "Mode of Payment", "mode_of_payment": name, "type": "Bank", "enabled": 1,
			"accounts": [{"company": COMPANY, "default_account": self.cash}],
		}).insert(ignore_permissions=True)
		other = frappe.db.get_value("Company", {"name": ["!=", COMPANY]}, "name")
		other_account = other and frappe.db.get_value("Account", {"company": other, "is_group": 0, "account_type": ["in", ["Bank", "Cash"]]}, "name")
		if other_account:
			doc.append("accounts", {"company": other, "default_account": other_account})
			doc.save(ignore_permissions=True)
		mode = self.mode(name)
		self.assertIn("A Bank mode defaults to a Cash account.", mode["warnings"])

		setup.save_payment_mode({**mode, "default_account": self.bank})
		rows = {row.company: row.default_account for row in frappe.get_doc("Mode of Payment", name).accounts}
		self.assertEqual(rows[COMPANY], self.bank)
		if other_account:
			self.assertEqual(rows[other], other_account)
		self.assertEqual(self.mode(name)["warnings"], [])

	def test_cash_and_the_donation_mode_cannot_be_disabled_or_retyped(self):
		if not frappe.db.exists("Mode of Payment", "Cash"):
			frappe.get_doc({"doctype": "Mode of Payment", "mode_of_payment": "Cash", "type": "Cash", "enabled": 1}).insert(ignore_permissions=True)
		cash = self.mode("Cash")
		self.assertTrue(cash["protected_reason"])
		with self.assertRaisesRegex(frappe.ValidationError, "cannot be disabled"):
			setup.save_payment_mode({**cash, "enabled": 0})
		with self.assertRaisesRegex(frappe.ValidationError, "cannot be changed"):
			setup.save_payment_mode({**cash, "type": "Bank"})

		name = f"Test Gateway {frappe.generate_hash(length=5)}"
		workspace = setup.save_payment_mode({"mode_of_payment": name, "type": "Bank", "enabled": 1})
		if workspace["donation_settings_available"]:
			workspace = setup.save_donation_mode(name)
			self.assertEqual(workspace["donation_mode"], name)
			self.assertEqual(frappe.db.get_single_value(setup.DONATION_SETTINGS, "mode_of_payment"), name)
			with self.assertRaisesRegex(frappe.ValidationError, "cannot be disabled"):
				setup.save_payment_mode({**self.mode(name, workspace), "enabled": 0})
			setup.save_payment_mode({"mode_of_payment": f"{name} Off", "type": "Bank", "enabled": 0})
			with self.assertRaises(frappe.ValidationError):
				setup.save_donation_mode(f"{name} Off")

	def test_cash_limit_must_be_positive_and_is_saved(self):
		for bad in (0, -5, "abc", setup.MAX_CASH_LIMIT + 1):
			with self.assertRaises(frappe.ValidationError):
				setup.save_cash_payment_limit(bad)
		workspace = setup.save_cash_payment_limit("3500.50")
		self.assertEqual(workspace["cash_payment_limit"], 3500.5)
		self.assertFalse(workspace["cash_limit_is_default"])
		self.assertEqual(frappe.db.get_single_value(setup.SETTINGS, "cash_payment_limit"), 3500.5)

	def test_organisation_bank_accounts_are_added_edited_and_masked_for_readers(self):
		bank_name = f"Payment Setup Bank {frappe.generate_hash(length=5)}"
		values = {"account_name": "Programme Account", "bank": bank_name, "account_number": "1234 5678 9012",
			"ifsc": "abcd0123456", "account": self.bank, "is_default": 1}
		workspace = setup.save_company_bank_account(values)
		row = next(row for row in workspace["bank_accounts"] if row["bank"] == bank_name)
		self.assertEqual((row["account_number"], row["ifsc"], row["account"], row["is_default"]), ("123456789012", "ABCD0123456", self.bank, True))
		self.assertTrue(frappe.db.exists("Bank", bank_name))
		doc = frappe.get_doc("Bank Account", row["name"])
		self.assertEqual((doc.is_company_account, doc.company), (1, COMPANY))

		for bad in ({"account_number": "12"}, {"ifsc": "BAD"}, {"account": self.cash}, {"account": ""}):
			with self.assertRaises(frappe.ValidationError):
				setup.save_company_bank_account({**values, "account_name": "Another", **bad})

		workspace = setup.save_company_bank_account({**row, "account_number": "999988887777", "disabled": 1, "is_default": 1})
		row = next(item for item in workspace["bank_accounts"] if item["name"] == row["name"])
		self.assertEqual((row["account_number"], row["disabled"], row["is_default"]), ("999988887777", True, False))

		frappe.set_user(self.reader)
		masked = next(item for item in setup.get_payment_setup()["bank_accounts"] if item["name"] == row["name"])
		self.assertEqual(masked["account_number"], "••••••7777")

		frappe.set_user(self.manager)
		employee_bank = frappe.db.get_value("Bank Account", {"party_type": "Employee"}, "name")
		if employee_bank:
			with self.assertRaises(frappe.ValidationError):
				setup.save_company_bank_account({**values, "name": employee_bank})
