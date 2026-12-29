"""Monthly, quarterly and yearly project budgets."""

import json
from datetime import date
from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase

from volunteering.volunteering import budget_periods as periods
from volunteering.volunteering.budget_service import (
	get_budget_health,
	get_strict_budget_violations,
	get_supplier_bill_budget_violations,
)
from volunteering.volunteering.project_proposals import get_proposal, save_proposal, submit_proposal
from volunteering.volunteering.project_workspace import get_project
from volunteering.volunteering.test_project_workspace import IntegrationTestProjectGovernance as Governance


class UnitTestBudgetPeriods(UnitTestCase):
	def test_dates_fall_into_april_to_march_periods(self):
		for day, period, start, label in (
			("2027-03-31", "Yearly", "2026-04-01", "2026–27"),
			("2027-04-01", "Yearly", "2027-04-01", "2027–28"),
			("2028-02-29", "Quarterly", "2028-01-01", "Jan–Mar 2028"),
			("2027-06-30", "Quarterly", "2027-04-01", "Apr–Jun 2027"),
			("2027-12-31", "Monthly", "2027-12-01", "December 2027"),
		):
			found = periods.period_start(day, period)
			self.assertEqual((found.isoformat(), periods.period_label(found, period)), (start, label))

	def test_amounts_from_a_browser_are_checked(self):
		self.assertEqual(
			periods.clean_periods({"2027-05-01": "20.014", "2027-04-01": 10, "2027-06-01": 0}),
			{"2027-04-01": 10, "2027-05-01": 20.01},
		)
		for wrong in ([1], {"soon": 1}, {"2027-04-01": -1}, {"2027-04-01": "nan"}, {"2027-04-01": "x"}):
			with self.assertRaises(frappe.ValidationError):
				periods.clean_periods(wrong)


class TestPeriodBudgets(Governance):
	"""A Strict project: Materials 1,000 a month from April 2027, Travel in May only."""

	def setUp(self):
		super().setUp()
		self.materials = "2027-04-01 2027-05-01 2027-06-01".split()
		self.data.update(
			total_approved_budget=10000,
			project_budget_control="No Control",
			account_budget_control="Strict",
			budget_period="Monthly",
			account_budgets=[
				self.label("Materials", {start: 1000 for start in self.materials}),
				self.label("Travel", {"2027-05-01": 500}),
			],
		)

	def label(self, name, amounts, key=""):
		return {
			"budget_key": key,
			"employee_label": name,
			"approved_amount": sum(amounts.values()),
			"is_active": 1,
			"periods": amounts,
		}

	def make_project(self, **changes):
		self.data.update(changes)
		frappe.set_user(self.proposer)
		self.request = save_proposal(self.data, reason="Yearly plan", assigned_approver=self.manager)
		self.project = self.approve()["project"]
		frappe.set_user("Administrator")
		self.keys = {
			row.employee_label: row.budget_key
			for row in frappe.get_doc("Project", self.project).account_budgets
		}
		return self.project

	def change(self, data, approve=True):
		"""A project change request, as the website or the phone app sends it."""
		frappe.set_user(self.proposer)
		self.request = save_proposal(
			data, project=self.project, reason="Revised plan", assigned_approver=self.manager
		)
		if approve:
			self.approve()
			frappe.set_user("Administrator")
		return self.request

	def spend(self, label, day, amount, state="Approved"):
		"""A stored claim. Routing and posting have their own tests."""
		doc = frappe.get_doc(self.claim(label, day, amount, state))
		doc.name = "TEST-PERIOD-" + frappe.generate_hash(length=8)
		doc.docstatus = 1 if state == "Approved" else 0
		doc.db_insert()
		for row in doc.expenses:
			row.parent, row.name = doc.name, frappe.generate_hash(length=10)
			row.docstatus = doc.docstatus
			row.db_insert()
		return frappe.get_doc("Expense Claim", doc.name)

	def claim(self, label, day, amount, state="Pending Approval"):
		lines = label if isinstance(label, list) else [(label, day, amount)]
		return {
			"doctype": "Expense Claim",
			"project": self.project,
			"company": self.company,
			"posting_date": "2027-08-01",
			"workflow_state": state,
			"expenses": [
				{
					"doctype": "Expense Claim Detail",
					"parenttype": "Expense Claim",
					"parentfield": "expenses",
					"idx": index + 1,
					"project_expense_account": self.keys.get(name, name),
					"expense_date": on,
					"amount": value,
					"base_amount": value,
					"sanctioned_amount": value,
					"base_sanctioned_amount": value,
				}
				for index, (name, on, value) in enumerate(lines)
			],
		}

	def problems(self, label, day=None, amount=None):
		return get_strict_budget_violations(frappe.get_doc(self.claim(label, day, amount)))

	def health(self):
		return get_budget_health(self.project)[0]

	# --- setting up -------------------------------------------------------

	def test_label_totals_come_from_the_periods_and_the_rest_waits_to_be_allotted(self):
		doc = frappe.get_doc("Project", self.make_project())
		self.assertEqual(
			[(row.employee_label, row.approved_amount, row.is_active) for row in doc.account_budgets],
			[("Materials", 3000, 1), ("Travel", 500, 1), ("Others", 6500, 0)],
		)
		shown = get_project(self.project)
		self.assertEqual(shown["budget_period"], "Monthly")
		self.assertEqual(shown["account_budgets"][1]["periods"], {"2027-05-01": 500})
		self.assertEqual(self.health()["periods"]["not_allotted"], 6500)

	def test_wrong_period_amounts_cannot_be_submitted(self):
		for rows, message in (
			([self.label("Materials", {"2027-04-15": 10})], "do not match the chosen budget period"),
			([self.label("Materials", {})], "greater than zero for Materials"),
			([{**self.label("Materials", {"2027-04-01": 10}), "approved_amount": 900}], "amounts by period"),
			(
				[self.label("Materials", {"2027-04-01": 10}), self.label("Others", {"2027-04-01": 10})],
				"Others is the money not yet allotted",
			),
			([self.label("Materials", {"2027-04-01": 20000})], "exceeds the total project budget"),
		):
			frappe.set_user(self.proposer)
			request = save_proposal(
				{**self.data, "account_budgets": rows}, reason="Plan", assigned_approver=self.manager
			)
			with self.subTest(message), self.assertRaisesRegex(frappe.ValidationError, message):
				submit_proposal(request["name"], request["modified"])

	def test_a_monthly_budget_needs_at_least_one_amount(self):
		data = {
			**self.data,
			"account_budget_control": "No Control",
			"account_budgets": [self.label("Materials", {})],
		}
		request = save_proposal(data, reason="Plan", assigned_approver=self.manager)
		with self.assertRaisesRegex(frappe.ValidationError, "Allot at least one monthly amount"):
			submit_proposal(request["name"], request["modified"])

	def test_whole_project_budgets_ignore_dates_as_before(self):
		self.make_project(
			budget_period="Whole project",
			account_budgets=[{"employee_label": "Materials", "approved_amount": 3000, "is_active": 1}],
		)
		doc = frappe.get_doc("Project", self.project)
		self.assertEqual((doc.budget_period, doc.period_budgets), ("Whole project", []))
		self.spend("Materials", "2027-04-10", 2500)
		self.assertEqual(self.problems("Materials", "2030-01-10", 500), [])
		self.assertEqual(len(self.problems("Materials", "2027-04-10", 501)), 1)
		self.assertIsNone(self.health()["periods"])
		self.assertNotIn("periods", get_project(self.project)["account_budgets"][0])

	# --- checking claims --------------------------------------------------

	def test_each_expense_counts_in_the_month_of_its_date(self):
		self.make_project()
		self.assertEqual(self.problems("Materials", "2027-04-30", 1000), [])
		self.assertRegex(self.problems("Materials", "2027-04-30", 1001)[0], "Materials, April 2027")
		# One claim with bills from two months.
		both = [("Materials", "2027-04-30", 1000), ("Materials", "2027-05-01", 1000)]
		self.assertEqual(self.problems(both), [])
		both[0] = ("Materials", "2027-04-30", 1200)
		self.assertRegex(self.problems(both)[0], "April 2027")
		self.assertRegex(self.problems("Travel", "2027-04-30", 1)[0], "no budget is allotted for April 2027")

	def test_unspent_money_moves_to_later_months_until_31_march(self):
		self.make_project()
		self.spend("Materials", "2027-04-10", 400)
		self.assertEqual(self.problems("Materials", "2027-05-10", 1600), [])
		self.assertRegex(self.problems("Materials", "2027-05-10", 1601)[0], "May 2027")
		self.assertEqual(self.problems("Materials", "2028-03-31", 2600), [])
		self.assertRegex(
			self.problems("Materials", "2028-04-01", 1)[0], "no budget is allotted for April 2028"
		)

	def test_a_late_bill_cannot_reuse_money_a_later_month_already_spent(self):
		self.make_project()
		self.spend("Materials", "2027-05-10", 1900)  # Used 900 left over from April.
		self.assertEqual(self.problems("Materials", "2027-04-20", 100), [])
		self.assertRegex(self.problems("Materials", "2027-04-20", 101)[0], "May 2027")

	def test_the_project_total_is_checked_for_each_period_too(self):
		self.make_project(project_budget_control="Strict", account_budget_control="No Control")
		self.spend("Materials", "2027-04-10", 900, state="Pending Approval")
		self.assertEqual(self.problems("Travel", "2027-04-20", 100), [])
		self.assertRegex(self.problems("Travel", "2027-04-20", 101)[0], "Project budget, April 2027")

	def test_warn_only_does_not_block_and_rejected_claims_are_free(self):
		self.make_project(account_budget_control="Warn Only")
		self.spend("Materials", "2027-04-10", 5000, state="Rejected")
		self.assertEqual(self.health()["periods"]["years"][0]["committed"], 0)
		self.assertEqual(self.problems("Materials", "2027-04-10", 5000), [])

	def test_spending_before_the_first_budgeted_month_does_not_shrink_it(self):
		self.make_project(
			account_budgets=[self.label("Materials", {"2027-06-01": 1000})],
		)
		self.spend("Materials", "2027-04-10", 3000)
		self.assertEqual(self.problems("Materials", "2027-06-10", 1000), [])
		year = self.health()["periods"]["years"][0]
		self.assertEqual((year["committed"], year["remaining"]), (3000, 1000))
		self.assertEqual([row["budgeted"] for row in year["periods"][:3]], [False, False, True])

	def test_orders_and_their_bills_count_in_the_month_of_the_order(self):
		self.make_project()
		doc = frappe.get_doc("Project", self.project)
		row = next(row for row in doc.account_budgets if row.employee_label == "Materials")
		row.db_set("expense_account", self.account)
		order = frappe._dict(
			doctype="Purchase Order",
			project=self.project,
			transaction_date="2027-04-20",
			items=[frappe._dict(expense_account=self.account, base_amount=1001)],
			is_new=lambda: True,
		)
		self.assertRegex(get_strict_budget_violations(order)[0], "April 2027")
		order["items"][0].base_amount = 1000
		self.assertEqual(get_strict_budget_violations(order), [])
		bill = frappe.get_doc(
			{
				"doctype": "Purchase Invoice",
				"project": self.project,
				"posting_date": "2027-06-01",
				"items": [{"purchase_order": "PO-1", "expense_account": self.account, "base_amount": 1001}],
			}
		)
		with patch.object(frappe.db, "get_value", wraps=frappe.db.get_value) as get_value:
			real = get_value._mock_wraps
			get_value.side_effect = lambda doctype, *args, **kwargs: (
				date(2027, 4, 20) if doctype == "Purchase Order" else real(doctype, *args, **kwargs)
			)
			self.assertRegex(get_supplier_bill_budget_violations(bill)[0].message, "April 2027")

	# --- the phone app ----------------------------------------------------

	def app_payload(self, **amounts):
		"""SF Tasks sends labels and totals, and knows nothing about periods."""
		return {
			"project_name": self.data["project_name"],
			"project_purpose": "Changed on the phone",
			"total_approved_budget": 10000,
			"project_budget_control": "No Control",
			"account_budget_control": "Strict",
			"account_budgets": [
				{"budget_key": self.keys[name], "employee_label": name, "approved_amount": value, "is_active": 1}
				for name, value in amounts.items()
			],
		}

	def test_editing_in_the_app_keeps_the_monthly_amounts(self):
		self.make_project()
		before = frappe.get_doc("Project", self.project)
		self.change(self.app_payload(Materials=3000, Travel=500))
		after = frappe.get_doc("Project", self.project)
		self.assertEqual((after.budget_period, after.project_purpose), ("Monthly", "Changed on the phone"))
		values = lambda doc: [(row.budget_key, str(row.period_start), row.amount) for row in doc.period_budgets]
		self.assertEqual(values(after), values(before))

	def test_the_app_cannot_change_one_total_without_its_months(self):
		self.make_project()
		request = self.change(self.app_payload(Materials=3500, Travel=500), approve=False)
		with self.assertRaisesRegex(frappe.ValidationError, "Change its amounts by period in Home"):
			submit_proposal(request["name"], request["modified"])

	def test_a_draft_made_on_the_website_survives_an_edit_in_the_app(self):
		self.keys = {}
		frappe.set_user(self.proposer)
		draft = save_proposal(self.data, reason="Plan", assigned_approver=self.manager)
		self.keys = {row["employee_label"]: row["budget_key"] for row in draft["data"]["account_budgets"]}
		draft = save_proposal(
			self.app_payload(Materials=3000, Travel=500), proposal=draft["name"], modified=draft["modified"]
		)
		data = get_proposal(draft["name"])["data"]
		self.assertEqual(data["budget_period"], "Monthly")
		self.assertEqual(data["account_budgets"][1]["periods"], {"2027-05-01": 500})

	# --- changing the period ----------------------------------------------

	def test_the_period_can_change_and_past_spending_is_placed_by_date(self):
		self.make_project()
		self.spend("Materials", "2027-05-10", 800)
		self.change(
			{
				"budget_period": "Quarterly",
				"account_budgets": [
					self.label("Materials", {"2027-04-01": 3000}, self.keys["Materials"]),
					self.label("Travel", {"2027-04-01": 500}, self.keys["Travel"]),
				],
			}
		)
		first = self.health()["periods"]["years"][0]["periods"][0]
		self.assertEqual((first["label"], first["allotted"], first["committed"]), ("Apr–Jun 2027", 3500, 800))
		revision = frappe.get_last_doc("Project Budget Revision", {"project": self.project})
		self.assertEqual(json.loads(revision.before_values)["budget_period"], "Monthly")
		self.assertEqual(json.loads(revision.after_values)["budget_period"], "Quarterly")
		# Back to one budget: the period amounts go, the label totals stay.
		self.change(
			{
				"budget_period": "Whole project",
				"account_budgets": [
					{**self.label("Materials", {}, self.keys["Materials"]), "approved_amount": 3000}
				],
			}
		)
		self.assertEqual(frappe.get_doc("Project", self.project).period_budgets, [])

	def test_changing_only_the_period_name_is_refused(self):
		self.make_project()
		request = self.change({"budget_period": "Yearly"}, approve=False)
		with self.assertRaisesRegex(frappe.ValidationError, "do not match the chosen budget period"):
			submit_proposal(request["name"], request["modified"])

	# --- 31 March ---------------------------------------------------------

	def carry(self, today="2028-04-05", user=None, reason="The grant allows it", **amounts):
		frappe.set_user(user or self.manager)
		try:
			with patch.object(periods, "nowdate", return_value=today):
				return periods.carry_over_unspent(
					self.project,
					"2027-04-01",
					{self.keys[name]: value for name, value in amounts.items()},
					reason,
					str(frappe.db.get_value("Project", self.project, "modified")),
				)
		finally:
			frappe.set_user("Administrator")

	def test_the_manager_moves_unspent_money_into_the_next_year(self):
		self.make_project()
		self.spend("Materials", "2027-05-10", 1200)
		self.assertRegex(self.problems("Materials", "2028-04-10", 1)[0], "April 2028")
		row = self.carry(Materials=1500)[0]
		old, new = row["periods"]["years"]
		self.assertEqual((old["carried_out"], old["remaining"]), (1500, 800))  # Materials 300, Travel 500.
		self.assertEqual((new["label"], new["carried_in"], new["remaining"]), ("2028–29", 1500, 1500))
		# The new year may spend it; the old year can no longer spend it as well.
		self.assertEqual(self.problems("Materials", "2028-04-10", 1500), [])
		self.assertEqual(len(self.problems("Materials", "2028-04-10", 1501)), 1)
		self.assertEqual(self.problems("Materials", "2027-06-10", 300), [])
		self.assertRegex(self.problems("Materials", "2027-06-10", 301)[0], "March 2028")
		doc = frappe.get_doc("Project", self.project)
		self.assertEqual(doc.account_budgets[0].approved_amount, 3000, "Moving money adds none.")
		revision = frappe.get_last_doc("Project Budget Revision", {"project": self.project})
		self.assertEqual(revision.changed_by, self.manager)
		self.assertEqual(revision.reason, "Carried over from 2027–28: The grant allows it")
		# It can be corrected, and a later project change keeps it.
		self.carry(Materials=1800)
		self.change(self.app_payload(Materials=3000, Travel=500))
		self.assertEqual(self.problems("Materials", "2028-04-10", 1800), [])
		self.carry(Materials=0)
		self.assertEqual(len(self.health()["periods"]["years"]), 1)

	def test_carrying_over_has_limits(self):
		self.make_project()
		self.spend("Materials", "2027-05-10", 1200)
		refused = lambda message, error=frappe.ValidationError, **values: self.refused(message, error, values)
		refused("has .* unspent", Materials=1801)
		refused("once the financial year has ended", today="2028-03-31", Materials=1)
		refused("Explain why", reason=" ", Materials=1)
		refused("valid amount", Materials="lots")
		for user in (self.proposer, self.accounts_manager, self.basic):
			refused("Only a Projects Manager", frappe.PermissionError, user=user, Materials=1)
		# An overspent label leaves less for the project as a whole.
		self.spend("Travel", "2027-05-10", 1000)
		refused("unspent in 2027–28 overall", Materials=1800)
		self.carry(Materials=1300)

	def refused(self, message, error, values):
		with self.subTest(message), self.assertRaisesRegex(error, message):
			self.carry(**values)

	def test_period_amounts_cannot_be_edited_directly(self):
		self.make_project()
		doc = frappe.get_doc("Project", self.project)
		april = next(row for row in doc.period_budgets if str(row.period_start) == "2027-04-01")
		april.carried_in = 100
		with self.assertRaises(frappe.PermissionError):
			doc.save(ignore_permissions=True)

	def test_people_without_financial_access_see_no_amounts(self):
		self.make_project()
		frappe.set_user(self.basic)
		shown = get_project(self.project)
		self.assertNotIn("budget_period", shown)
		self.assertNotIn("account_budgets", shown)


# The imported base class would otherwise run its own tests again here.
for _name in [name for name in dir(Governance) if name.startswith("test_")]:
	setattr(TestPeriodBudgets, _name, None)
del Governance, _name
