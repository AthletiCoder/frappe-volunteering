"""Forms O, P, Q, I, IV and IX: what each one shows, who can open it, and the files themselves."""

import base64
import uuid
from datetime import date
from io import BytesIO
from unittest.mock import patch

import frappe
from frappe.utils import flt
from openpyxl import load_workbook

from volunteering.volunteering import day_off_pay as extra
from volunteering.volunteering import form_files, home_service
from volunteering.volunteering import hr_leave_balances as balances
from volunteering.volunteering import statutory_forms as forms
from volunteering.volunteering import test_day_off_pay as pay_tests
from volunteering.volunteering import test_refused_leave as refused_tests
from volunteering.volunteering import test_salary_accounting as salary_tests
from volunteering.volunteering import time_leave_portal as portal

CASUAL = balances.CASUAL


def book(file):
	return load_workbook(BytesIO(base64.b64decode(file["content_base64"])))


def text(sheet):
	return [[cell.value for cell in row] for row in sheet.iter_rows()]


class LeaveCase(refused_tests.TestRefusedLeave):
	pass


for name in dir(refused_tests.TestRefusedLeave):
	if name.startswith("test_"):
		setattr(LeaveCase, name, None)


class TestLeaveForms(LeaveCase):
	def rows(self, section, year=2027):
		return forms.leave_book(self.employee, year)["sections"][section]["rows"]

	def give(self, first, last, leave_type):
		row = self.request(first, last, leave_type)
		self.decide(row, "approve")

	def test_the_leave_book_holds_credits_leave_and_refusals(self):
		self.on("2026-12-24")
		self.enter(12)
		self.on("2027-01-04")
		balances.ensure_current_balance(self.employee)
		self.give("2027-02-01", "2027-02-02", balances.PAID)
		self.refuse("2027-01-05", "2027-03-01", "2027-03-03")
		self.give("2027-02-10", "2027-02-10", CASUAL)
		self.refuse("2027-01-06", "2027-02-17", "2027-02-17", CASUAL)
		rows = self.rows(0)
		self.assertEqual([(row[0], row[1], row[11]) for row in rows if row[0]], [("01-01-2027", 12, "Earned leave brought forward"), ("01-01-2027", 5, "Earned leave")])
		self.assertEqual([(row[2], row[11]) for row in rows if row[2]], [("01-02-2027 to 02-02-2027", "2 days taken")])
		refusal = next(row for row in rows if row[6])
		self.assertEqual((refusal[6], refusal[7]), ("05-01-2027", refused_tests.BUSY))
		self.assertIn("3 days asked for, 01-03-2027 to 03-03-2027. Carried forward without limit.", refusal[11])
		self.assertEqual(self.rows(2), [["01-01-2027", "31-03-2027", 2.5, 1, 1.5, ""]])
		self.assertEqual([row[0] for row in self.rows(3)], ["Casual Leave refused"])
		self.assertIn("earned leave 17 days (including 3 days refused), casual leave 2.5 days", forms.leave_book(self.employee, 2027)["notes"][0])

	def test_casual_leave_runs_on_and_ends_with_the_year(self):
		self.credit("2027-01-04")
		self.credit("2027-12-31")
		rows = self.rows(2)
		self.assertEqual([(row[2], row[4]) for row in rows], [(2.5, 2.5), (5, 5), (7.5, 7.5), (10, 10)])
		self.assertIn("ends on 31-12-2027", rows[-1][5])

	def test_a_settlement_shows_what_was_paid_on_leaving(self):
		self.on("2027-01-04")
		self.enter(10)
		self.on("2027-02-15")
		plan = self.leave_on("2027-02-15")
		self.settle(plan, rate=1000)
		row = next(row for row in self.rows(0) if row[8])
		self.assertEqual((row[8], row[9]), ("15-02-2027", f"Rs. {plan['payable'] * 1000:,.2f}, not yet paid"))

	def test_the_notice_goes_once_to_those_at_the_limit(self):
		self.on("2027-01-04")
		self.enter(45)
		frappe.set_user(self.hr)
		view = forms.get_statutory_forms(2027)
		row = next(row for row in view["notices"] if row["employee"] == self.employee)
		self.assertEqual((row["days"], row["sent_on"], row["has_login"]), (45, "", True))
		waiting = forms.waiting_for_hr(self.hr)
		self.assertEqual([item["route"] for item in waiting], ["/volunteering/hr-setup?tab=forms"])
		self.assertIn("Form P", [item["id"] for item in home_service._approver_inbox(self.hr, None)])
		frappe.set_user(self.staff)
		self.assertEqual(forms.get_my_leave_book(), {"years": [2027], "notices": []})
		with self.assertRaisesRegex(frappe.ValidationError, "nobody"):
			forms.download_my_leave_book(2027, 1)
		frappe.set_user(self.hr)
		before = forms.notices_to_send()
		for _again in range(2):
			view = forms.send_leave_notice(row["name"])
		self.assertEqual(next(item["sent_on"] for item in view["notices"] if item["name"] == row["name"]), "2027-01-04")
		self.assertEqual(forms.notices_to_send(), before - 1)
		self.assertEqual(frappe.db.count("Notification Log", {"for_user": self.staff, "document_name": row["name"]}), 1)
		frappe.set_user(self.staff)
		self.assertEqual(forms.get_my_leave_book()["notices"], [2027])
		self.assertTrue(base64.b64decode(forms.download_my_leave_book(2027, 1)["content_base64"]).startswith(b"%PDF"))

	def test_someone_below_the_limit_gets_no_notice(self):
		self.on("2027-01-04")
		self.enter(44)
		self.assertNotIn(self.employee, [row["employee"] for row in forms._at_limit(2027)])

	def test_only_hr_managers_make_forms_and_staff_get_their_own_book(self):
		self.on("2027-01-04")
		self.enter(5)
		for user in (self.staff, self.manager):
			frappe.set_user(user)
			for work in (forms.get_statutory_forms, lambda: forms.download_statutory_form("O", "pdf", 2027), lambda: forms.save_form_details({}), lambda: forms.send_leave_notice("x")):
				with self.assertRaises(frappe.PermissionError):
					work()
		frappe.set_user(self.staff)
		file = forms.download_my_leave_book(2027)
		self.assertEqual(file["filename"], "My-leave-book-2027.pdf")
		self.assertTrue(base64.b64decode(file["content_base64"]).startswith(b"%PDF"))
		frappe.set_user(self.hr)
		sheet = book(forms.download_statutory_form("O", "excel", 2027, employee=self.employee))
		self.assertEqual(sheet.sheetnames, ["Leave 2027 Staff"])
		self.assertIn("DETAILS OF CASUAL LEAVE", [row[0] for row in text(sheet.active)])
		with self.assertRaises(frappe.ValidationError):
			forms.download_statutory_form("O", "pdf", 2026)


class RegisterCase(pay_tests.TestDayOffPay):
	pass


for name in dir(pay_tests.TestDayOffPay):
	if name.startswith("test_"):
		setattr(RegisterCase, name, None)


class TestRegisters(RegisterCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self.name = frappe.db.get_value("Employee", self.employee, "employee_name")
		# One person keeps the test quick; the whole staff is covered on screen.
		person = [row for row in forms._people(date(2027, 1, 1), date(2027, 1, 31), True) if row.name == self.employee]
		only = patch.object(forms, "_people", return_value=person)
		only.start()
		self.addCleanup(only.stop)

	def attend(self, day, status):
		doc = frappe.get_doc({"doctype": "Attendance", "employee": self.employee, "attendance_date": day, "status": status, "company": pay_tests.COMPANY, "docstatus": 1})
		doc.name = frappe.generate_hash(length=10)
		doc.db_insert()

	def named(self, form):
		section = form["sections"][0]
		return {(column["group"], column["label"]): value for column, value in zip(section["columns"], section["rows"][0], strict=True)}

	def test_marks_days_worked_and_overtime(self):
		pay_tests.add_holiday(pay_tests.HOLIDAY)
		self.approved(pay_tests.SUNDAY, 4)
		frappe.set_user("Administrator")
		for day, status in (("2027-01-04", "Present"), ("2027-01-05", "Half Day"), ("2027-01-06", "Absent"), ("2027-01-07", "Work From Home")):
			frappe.db.delete("Attendance", {"employee": self.employee, "attendance_date": day})
			self.attend(day, status)
		frappe.set_user(self.hr)
		row = forms.form_ix(date(2027, 1, 1), date(2027, 1, 31))["sections"][0]["rows"][0]
		marks = row[6:37]
		self.assertEqual([marks[day - 1] for day in (3, 4, 5, 6, 7, 10, 26)], ["WO", "P", "½", "A", "P", "WO-P", "H"])
		self.assertEqual((row[37], row[38]), (3.5, 4))

	def test_wages_match_the_salary_slip(self):
		self.approved(pay_tests.SUNDAY, 3)
		slip = self.submit(self.draft())
		frappe.set_user(self.hr)
		pay = flt(20000 / 26 / 6 * 2 * 3, 2)
		wages = self.named(forms.form_iv(date(2027, 1, 1), date(2027, 1, 31)))
		self.assertEqual((wages["Rate of wages", "Basic"], wages["Amount of wages earned", "Basic"], wages["Amount of wages earned", "Over time"], wages["Amount of wages earned", "Total wages earned"], wages["", "Net Payment"]),
			(20000, 20000, pay, flt(20000 + pay, 2), flt(slip["net_pay"], 2)))
		muster = self.named(forms.form_q(date(2027, 1, 1), date(2027, 1, 31)))
		self.assertEqual((muster["", "Actual Wages Paid Rs."], muster["", "Overtime earnings Rs."], muster["", "Total hours of overtime worked during the month"], muster["", "Net Payable Rs."], muster["", "Amount Deposited Rs."]),
			(20000, pay, 3, flt(slip["net_pay"], 2), ""))

	def test_a_month_without_a_slip_keeps_the_muster_and_leaves_pay_blank(self):
		frappe.set_user(self.hr)
		muster = self.named(forms.form_q(date(2027, 1, 1), date(2027, 1, 31)))
		self.assertEqual((muster["", "Full Name of the worker"], muster["", "Net Payable Rs."]), (self.name, ""))
		self.assertEqual(forms.form_iv(date(2027, 1, 1), date(2027, 1, 31))["sections"][0]["rows"], [])

	def test_every_register_downloads_as_pdf_and_excel(self):
		self.submit(self.draft())
		frappe.set_user(self.hr)
		forms.save_form_details({"employer_name": "Test Employer", "registration_number": "LIN-1"})
		for form in ("Q", "I", "IV", "IX"):
			with self.subTest(form):
				self.assertTrue(base64.b64decode(forms.download_statutory_form(form, "pdf", month="2027-01")["content_base64"]).startswith(b"%PDF"))
				values = text(book(forms.download_statutory_form(form, "excel", month="2027-01")).active)
				self.assertIn("Name of the Employer: Test Employer", [row[0] for row in values])
				self.assertTrue(any(self.employee in row or self.name in row for row in values))
		with self.assertRaises(frappe.ValidationError):
			forms.download_statutory_form("Q", "pdf", month="2027-03")

	def test_the_employee_register_has_all_36_columns(self):
		frappe.set_user(self.hr)
		sheet = form = forms.form_i(excel=True)[0]["sections"][0]
		self.assertEqual((len(sheet["columns"]), len(form["rows"][0])), (36, 36))
		self.assertEqual(form["rows"][0][0], self.employee)


class TestPaymentDates(salary_tests.TestSalaryPayments):
	def test_the_register_shows_the_payment_and_hides_the_account_number_from_hr(self):
		self.approve_bank()
		slip = self.owed_salary()
		self.pay(slip, party_bank_account=self.row(slip)["bank"]["bank_account"])
		first, last = date.fromisoformat(f"{self.month}-01"), frappe.utils.get_last_day(f"{self.month}-01")
		person = [row for row in forms._people(first, last, True) if row.name == self.employee]
		with patch.object(forms, "_people", return_value=person):
			frappe.set_user("Administrator")
			full = forms.form_q(first, last)["sections"][0]["rows"][0]
			frappe.set_user(self.hr)
			masked = forms.form_q(first, last)["sections"][0]["rows"][0]
		self.assertEqual((full[60] != "", full[61], full[63]), (True, "550011229999", 20000))
		self.assertNotIn("550011229999", str(masked))
		self.assertIn("9999", masked[61])
		self.assertEqual(forms._paid_months(self.employee, first, last), {(first.year, first.month): str(frappe.utils.nowdate())})


for name in dir(salary_tests.TestSalaryPayments):
	if name.startswith("test_"):
		setattr(TestPaymentDates, name, None)


class TestFormFiles(frappe.tests.UnitTestCase):
	def form(self, value):
		return {"name": "A/B: [x]", "heading": ["FORM"], "sections": [{"columns": [form_files.col("One", 1, "Both"), form_files.col("Two", 2, "Both", money=True)], "rows": [[value, 1234.5]]}]}

	def test_text_is_never_read_as_a_formula_or_html(self):
		cell = load_workbook(BytesIO(form_files.to_excel([self.form("=1+1\x07"), self.form("b")])))
		self.assertEqual((len(cell.sheetnames), cell.worksheets[0].cell(6, 1).value, cell.worksheets[0].cell(6, 1).data_type), (2, "=1+1", "s"))
		html = form_files.render_html([self.form("<script>x</script>")])
		self.assertNotIn("<script>", html)
		self.assertIn('colspan="2">Both', html)
		self.assertIn("1,234.50", html)
