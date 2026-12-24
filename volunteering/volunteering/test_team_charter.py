"""December charter, medical/parental leave, holidays and payroll safeguards."""
import uuid
from datetime import date,timedelta
from unittest.mock import patch
import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate,nowdate
from volunteering.volunteering import hr_policy as policy,hr_resources as resources,hr_special_leave as special,time_leave_portal as portal,hr_leave_balances as balances
from volunteering.volunteering.accounting_test_utils import get_or_create_user,get_or_create_employee,get_or_create_department

class IntegrationTestTeamCharter(IntegrationTestCase):
 @classmethod
 def setUpClass(cls):
  super().setUpClass();frappe.set_user('Administrator')
  with patch('frappe.core.doctype.user.user.User.password_strength_test'):
   cls.staff=get_or_create_user('charter.staff@example.com',['Employee'])
   cls.manager=get_or_create_user('charter.manager@example.com',['Employee','Leave Approver'])
   cls.hr=get_or_create_user('charter.hr@example.com',['HR Manager'])
  dep=get_or_create_department('Charter regression')
  cls.manager_emp=get_or_create_employee(cls.manager,dep,'Charter Manager')
  cls.emp=get_or_create_employee(cls.staff,dep,'Charter Employee')
  frappe.db.set_value('Employee',cls.emp,{'reports_to':cls.manager_emp,'leave_approver':cls.manager})
 def setUp(self):
  super().setUp();frappe.set_user('Administrator');self.today=getdate(nowdate())
  self.rules={**policy.DEFAULTS,'charter_enabled':1,'work_log_days':4,'comp_valid_months':2,'half_day_hours':3,'director_approval_days':0,'calendar_day_payroll':1,
   '_revision':frappe.db.get_value('HR Policy Revision',{},'name'),'_effective_from':'2026-12-01'}
  self.patches=[patch.object(m,'policy_on',side_effect=lambda day=None,revision=None:self.rules) for m in (policy,resources,special,portal,balances)]
  for p in self.patches:p.start();self.addCleanup(p.stop)
  frappe.local.sf_employee_calendars={}
  for dt in ['Leave Application','Leave Allocation','Leave Adjustment','Leave Ledger Entry','HR Leave Posting','Staff Time Request','Compensatory Leave Use','HR Payroll Profile','HR Payroll Profile Revision','Attendance']:
   frappe.db.delete(dt,{'employee':self.emp})
  frappe.db.set_value('Employee',self.emp,{'gender':'Male','date_of_joining':date(self.today.year,1,1),'employment_type':None})
  frappe.db.set_single_value('HR Settings','restrict_backdated_leave_application',0)
  special.ensure_types();balances.sync_leave_masters()
 def tearDown(self):frappe.set_user('Administrator');super().tearDown()
 def request(self,type='Privilege Leave',**more):
  frappe.set_user(self.staff)
  raw={'type':type,'from_date':str(self.today+timedelta(days=18)),'reason':'Detailed team charter regression request'};raw.update(more)
  return portal.submit_time_request(raw,uuid.uuid4().hex)
 def next_paternity_workday(self):
  from volunteering.volunteering.employee_calendars import holiday_on
  day = self.today + timedelta(days=2)
  while holiday_on(self.emp, day):
   day += timedelta(days=1)
  return str(day)
 def test_december_revision_is_dated_and_seeded_only_once(self):
  for p in self.patches:p.stop()
  frappe.local.sf_hr_policies=None
  try:
   policy.ensure_policy_defaults();before=frappe.db.count('HR Policy Revision');policy.ensure_policy_defaults()
   self.assertEqual(before,frappe.db.count('HR Policy Revision'))
   self.assertEqual(policy.policy_on('2026-11-30')['work_log_days'],2)
   revised=policy.policy_on('2026-12-01');self.assertEqual(revised['work_log_days'],4);self.assertEqual(revised['comp_valid_months'],2)
   self.assertEqual(revised['director_approval_days'],0);self.assertEqual(revised['half_day_hours'],3)
  finally:
   for p in self.patches:p.start()
   frappe.local.sf_hr_policies=None
 def test_future_policy_publication_rejects_a_stale_editor(self):
  frappe.set_user(self.hr)
  workspace=policy.get_hr_policy_workspace()
  policy.publish_hr_policy({k:self.rules[k] for k in policy.DEFAULTS},str(self.today+timedelta(days=50)),
   'Confirmed a future policy revision for stale editor regression',workspace['revision'],workspace['publication_revision'])
  with self.assertRaises(frappe.ValidationError):policy.publish_hr_policy({k:self.rules[k] for k in policy.DEFAULTS},str(self.today+timedelta(days=51)),
   'Stale future policy publication must be rejected',workspace['revision'],workspace['publication_revision'])
 def test_under_three_hours_absent_and_three_hours_half_day(self):
  from volunteering.volunteering import attendance_service as service
  day=self.today-timedelta(days=6)
  with patch.object(service,'get_holiday_info',return_value=None),patch.object(service,'get_submitted_work_log_hours',return_value=2.99),patch.object(service,'ensure_attendance',return_value=('ATT','created')) as write:
   service.process_employee_attendance(self.emp,day);self.assertEqual(write.call_args.kwargs['status'],'Absent')
  with patch.object(service,'get_holiday_info',return_value=None),patch.object(service,'get_submitted_work_log_hours',return_value=3),patch.object(service,'ensure_attendance',return_value=('ATT','created')) as write:
   service.process_employee_attendance(self.emp,day);self.assertEqual(write.call_args.kwargs['status'],'Half Day')
 def test_medical_notice_waives_advance_and_three_day_limit(self):
  start=self.today-timedelta(days=1)
  row=self.request(category='Medical',from_date=str(start),to_date=str(start+timedelta(days=4)),manager_notified_on=str(start))
  self.assertEqual(row['status'],'Open')
  frappe.set_user(self.manager)
  with self.assertRaises(frappe.ValidationError):portal.decide_time_request('Leave Application',row['name'],'approve',row['modified'])
 def test_medical_late_notice_needs_hr_exception(self):
  start=self.today-timedelta(days=2)
  with self.assertRaises(frappe.ValidationError):self.request(category='Medical',from_date=str(start),manager_notified_on=str(self.today))
 def test_certificate_upload_private_and_rejects_forged_file(self):
  import base64
  frappe.set_user(self.staff)
  with self.assertRaises(frappe.ValidationError):special.upload_certificate('proof.pdf',base64.b64encode(b'not a PDF').decode())
  with self.assertRaises(frappe.ValidationError):special.upload_certificate('corrupt.pdf',base64.b64encode(b'%PDF-1.7\nnot a valid document').decode())
  from io import BytesIO
  from pypdf import PdfWriter
  stream=BytesIO();writer=PdfWriter();writer.add_blank_page(width=100,height=100);writer.write(stream)
  certificate=special.upload_certificate('medical-proof.pdf',base64.b64encode(stream.getvalue()).decode())
  self.assertEqual(frappe.db.get_value('File',{'file_url':certificate['file_url']},'is_private'),1)
  row=self.request(category='Medical',from_date=str(self.today),to_date=str(self.today+timedelta(days=3)),manager_notified_on=str(self.today),certificate_url=certificate['file_url'])
  self.assertEqual(row['certificate_url'],certificate['file_url'])
  frappe.set_user(self.manager)
  result=portal.decide_time_request('Leave Application',row['name'],'approve',row['modified'])
  self.assertEqual(result['status'],'Approved')
 def test_paternity_uses_separate_balance_and_hr_verification(self):
  event=self.today-timedelta(days=2)
  row=self.request('Paternity Leave',from_date=self.next_paternity_workday(),childbirth_date=str(event))
  self.assertTrue(frappe.db.exists('Leave Allocation',{'employee':self.emp,'leave_type':'Paternity Leave','new_leaves_allocated':5}))
  frappe.set_user(self.manager)
  with self.assertRaises(frappe.ValidationError):portal.decide_time_request('Leave Application',row['name'],'approve',row['modified'])
  frappe.set_user(self.hr)
  row=special.verify_parental_eligibility(row['name'],row['modified'],'Verified childbirth date and employee entitlement records')
  frappe.set_user(self.manager)
  self.assertEqual(portal.decide_time_request('Leave Application',row['name'],'approve',row['modified'])['status'],'Approved')
 def test_paternity_outside_three_month_window_rejected(self):
  with self.assertRaises(frappe.ValidationError):self.request('Paternity Leave',childbirth_date=str(self.today-timedelta(days=150)))
 def test_revised_leave_routes_to_direct_manager_over_legacy_approver(self):
  frappe.db.set_value('Employee',self.emp,'leave_approver',self.hr)
  with patch('volunteering.volunteering.leave_policy.policy_on',return_value=self.rules):
   row=self.request(from_date=str(self.today+timedelta(days=20)))
  self.assertEqual(row['approver'],self.manager)
 def test_parental_type_matches_verified_employee_details(self):
  with self.assertRaises(frappe.ValidationError):self.request('Maternity Leave',childbirth_date=str(self.today))
 def test_parental_leave_does_not_inherit_medical_requirements(self):
  row=self.request('Paternity Leave',category='Medical',from_date=self.next_paternity_workday(),childbirth_date=str(self.today))
  self.assertEqual(frappe.db.get_value('Leave Application',row['name'],'leave_category'),'Normal')
 def test_hr_with_own_employee_restriction_can_verify_parental_leave(self):
  from frappe.core.doctype.user_permission.user_permission import get_user_permissions
  hr_employee=get_or_create_employee(self.hr,None,'Charter HR Employee')
  if not frappe.db.exists('User Permission',{'user':self.hr,'allow':'Employee','for_value':hr_employee}):
   frappe.get_doc({'doctype':'User Permission','user':self.hr,'allow':'Employee','for_value':hr_employee,'apply_to_all_doctypes':1}).insert(ignore_permissions=True)
  frappe.clear_cache(user=self.hr)
  row=self.request('Paternity Leave',from_date=self.next_paternity_workday(),childbirth_date=str(self.today))
  frappe.set_user(self.hr)
  original=get_user_permissions(self.hr)
  self.assertFalse(frappe.has_permission('Employee','read',self.emp))
  result=special.verify_parental_eligibility(row['name'],row['modified'],'Verified entitlement despite automatic own-employee restriction')
  self.assertEqual(result['eligibility_verified_by'],self.hr)
  self.assertFalse(frappe.has_permission('Employee','read',self.emp))
  self.assertEqual(get_user_permissions(self.hr),original)
  self.assertEqual(frappe.session.user,self.hr)
 def test_maternity_calendar_entitlement_and_cross_year(self):
  frappe.db.set_value('Employee',self.emp,'gender','Female')
  start=date(self.today.year,12,10);end=start+timedelta(days=181)
  row=self.request('Maternity Leave',from_date=str(start),to_date=str(end),childbirth_date=str(start),parental_case='Birth')
  self.assertEqual(row['days'],182)
  self.assertEqual(frappe.db.get_value('Leave Allocation',{'employee':self.emp,'leave_type':'Maternity Leave'},'new_leaves_allocated'),182)
 def test_employee_cannot_forge_parental_eligibility(self):
  doc=frappe.get_doc({'doctype':'Leave Application','employee':self.emp,'leave_type':'Maternity Leave','from_date':self.today,'to_date':self.today,'sf_eligibility_verified_by':self.hr})
  frappe.set_user(self.staff)
  with self.assertRaises(frappe.PermissionError):special.validate_details(doc)
 def test_optional_holiday_uses_own_two_day_allowance(self):
  day=date(self.today.year+3,2,10)
  while day.weekday()==6:day+=timedelta(days=1)
  frappe.set_user(self.hr)
  data=resources.save_holiday({'holiday_date':str(day),'holiday_name':'Optional test observance','kind':'Optional','enabled':True},'Confirmed optional holiday calendar date')
  self.assertTrue(data['holidays'])
  row=self.request('Optional Holiday',from_date=str(day))
  self.assertEqual(row['days'],1);self.assertEqual(special.optional_units(self.emp,day),1)
  self.assertEqual(frappe.db.get_value('Leave Allocation',{'employee':self.emp,'leave_type':'Optional Holiday'},'new_leaves_allocated'),2)
 def test_revised_calendar_does_not_inherit_extra_fixed_holidays(self):
  from volunteering.volunteering import employee_calendars as calendars
  # Do not overlap unrelated browser fixtures already approved on the site.
  day=date(self.today.year+3,1,10)
  while day.weekday()==6:day+=timedelta(days=1)
  inherited={day:frappe._dict(weekly_off=0,description='Old optional day treated as fixed')}
  with patch.object(calendars,'_base_holidays',return_value=inherited),patch.object(calendars,'policy_on',return_value={**self.rules,'charter_enabled':0}):
   calendars.clear_calendar_cache();self.assertIn(day,calendars.calendar_days(self.emp,day.year))
  with patch.object(calendars,'_base_holidays',return_value=inherited),patch.object(calendars,'policy_on',return_value=self.rules):
   calendars.clear_calendar_cache();self.assertNotIn(day,calendars.calendar_days(self.emp,day.year))
   frappe.set_user(self.hr)
   resources.save_holiday({'holiday_date':str(day),'holiday_name':'Confirmed company fixed holiday','kind':'Fixed'},'Published the confirmed company holiday calendar date')
   self.assertEqual(calendars.calendar_days(self.emp,day.year)[day]['description'],'Confirmed company fixed holiday')
 def test_only_hr_can_edit_holidays_and_payroll_profiles(self):
  frappe.set_user(self.staff)
  with self.assertRaises(frappe.PermissionError):resources.save_holiday({'holiday_date':str(self.today),'holiday_name':'X','kind':'Fixed'},'Unauthorised calendar change')
  with self.assertRaises(frappe.PermissionError):resources.get_payroll_profile(self.emp)
  with self.assertRaises(frappe.PermissionError):resources.get_payroll_workspace()

 def test_employee_profile_returns_only_own_submitted_salary_slips(self):
  from volunteering.volunteering.employee_profile import get_my_payroll

  own, draft, other = (uuid.uuid4().hex for _ in range(3))
  try:
   for name, employee, status in ((own, self.emp, 1), (draft, self.emp, 0), (other, self.manager_emp, 1)):
    # Seed records directly to check visibility independently of payroll posting.
    frappe.get_doc({
     'doctype': 'Salary Slip', 'name': name, 'employee': employee, 'docstatus': status,
     'start_date': self.today, 'end_date': self.today, 'net_pay': 20000,
    }).db_insert()
   frappe.set_user(self.staff)
   slips = frappe.call(get_my_payroll, employee=self.manager_emp)['slips']
   self.assertEqual([row.name for row in slips], [own])
   self.assertEqual(slips[0].net_pay, 20000)
  finally:
   frappe.db.delete('Salary Slip', {'name': ['in', [own, draft, other]]})
 def test_new_holiday_cannot_recalculate_an_existing_leave(self):
  day=self.today+timedelta(days=23)
  while day.weekday()==6:day+=timedelta(days=1)
  self.request(from_date=str(day))
  frappe.set_user(self.hr)
  with self.assertRaises(frappe.ValidationError):resources.save_holiday({'holiday_date':str(day),'holiday_name':'Unsafe new fixed holiday','kind':'Fixed'},'Attempted calendar change with a pending leave request')
 def test_empty_verification_fields_are_not_an_hr_verification(self):
  doc=frappe.get_doc({'doctype':'Leave Application','employee':self.emp,'leave_type':'Privilege Leave','from_date':self.today,'to_date':self.today,'sf_eligibility_reason':''})
  special.validate_details(doc)
 def test_employee_cannot_attach_another_users_private_certificate(self):
  import base64
  from io import BytesIO
  from pypdf import PdfWriter
  stream=BytesIO();writer=PdfWriter();writer.add_blank_page(width=101,height=101);writer.write(stream)
  frappe.set_user(self.hr)
  certificate=special.upload_certificate('hr-private-proof.pdf',base64.b64encode(stream.getvalue()).decode())
  from volunteering.volunteering.employee_calendars import holiday_on
  day=self.today
  while holiday_on(self.emp,day):day+=timedelta(days=1)
  with self.assertRaises(frappe.PermissionError):self.request(category='Medical',from_date=str(day),manager_notified_on=str(self.today),certificate_url=certificate['file_url'])
 def test_pf_and_professional_tax_slabs_and_february(self):
  profile={'pf_enrolled':1,'pt_applicable':1,'payroll_state':'Maharashtra'}
  result=resources.deduction_values(20000,30000,'Male',2,profile,self.rules)
  self.assertEqual(result['employee_pf'],2400);self.assertEqual(result['employer_pf'],2400);self.assertEqual(result['professional_tax'],300)
  self.assertEqual(resources.deduction_values(30000,40000,'Male',1,profile,self.rules)['employee_pf'],3000)
  self.assertEqual(resources.deduction_values(10000,25000,'Female',1,profile,self.rules)['professional_tax'],0)
  self.assertEqual(resources.deduction_values(5000,9000,'Male',1,profile,self.rules)['professional_tax'],175)
 def test_company_switches_pause_automatic_deductions_independently(self):
  frappe.set_user(self.hr)
  resources.save_payroll_profile({
   'employee': self.emp, 'effective_from': str(self.today.replace(day=1)), 'monthly_basic': 31000,
   'payroll_state': 'Maharashtra', 'pf_enrolled': 1, 'pt_applicable': 1,
  }, 'Set up PF and Professional Tax for the test employee')
  for pf_enabled, pt_enabled in ((0, 1), (1, 0), (0, 0), (1, 1)):
   with self.subTest(pf_enabled=pf_enabled, pt_enabled=pt_enabled):
    self.rules.update(pf_enabled=pf_enabled, pt_enabled=pt_enabled)
    result = resources.preview_payroll(self.emp, f'{self.today.year}-12')
    self.assertEqual(result['employee_pf'], 3000 * pf_enabled)
    self.assertEqual(result['employer_pf'], 3000 * pf_enabled)
    self.assertEqual(result['professional_tax'], 200 * pt_enabled)
    self.assertEqual(result['net_before_other_deductions'], 31000 - 3000 * pf_enabled - 200 * pt_enabled)
    self.assertEqual((result['pf_enabled'], result['pt_enabled']), (bool(pf_enabled), bool(pt_enabled)))
 def test_payroll_profile_preview_uses_calendar_days_and_keeps_history(self):
  frappe.set_user(self.hr)
  raw={'employee':self.emp,'effective_from':str(self.today.replace(day=1)),'monthly_basic':20000,'monthly_gross':31000,'pf_enrolled':1,'pt_applicable':1,'payroll_state':'Maharashtra','basic_component':''}
  result=resources.save_payroll_profile(raw,'Verified payroll enrolment and monthly salary values')
  self.assertEqual(len(result['history']),1)
  preview=resources.preview_payroll(self.emp,f'{self.today.year}-12',1)
  self.assertEqual(preview['calendar_days'],31);self.assertEqual(preview['salary_reduction'],1000)
  self.assertEqual(preview['employer_pf'],round(20000*30/31*.12))
 def test_payroll_supporting_document_is_private_and_retained_with_its_revision(self):
  import base64
  from frappe.core.doctype.file.utils import find_file_by_url

  frappe.set_user('Administrator')
  accounts = get_or_create_user('charter-payroll.accounts@example.com', ['Accounts Manager'])
  frappe.set_user(self.hr)
  details = {'employee': self.emp, 'effective_from': str(self.today), 'monthly_basic': 25000, 'payroll_state': 'Maharashtra'}
  contents = f'Approval,Reference\nPayroll review,{uuid.uuid4().hex}\n'.encode()
  proof = {'file_name': 'salary-review.csv', 'content': base64.b64encode(contents).decode()}
  with self.assertRaises(frappe.ValidationError):
   resources.save_payroll_profile(details, '', supporting_document=proof)
  self.assertEqual(resources.get_payroll_profile(self.emp)['history'], [])

  first = resources.save_payroll_profile(details, 'Documented payroll change approved by HR', supporting_document=proof)
  revision = first['history'][0]
  stored = revision['supporting_document']
  file = frappe.get_doc('File', stored['name'])
  self.assertEqual((file.attached_to_doctype, file.attached_to_name), (resources.PAYROLL_REVISION_DOCTYPE, revision.name))
  self.assertEqual(file.file_name, 'salary-review.csv')
  self.assertTrue(file.is_private)
  self.assertTrue(file.file_url.startswith('/private/files/'))
  self.assertEqual(file.get_content(encodings=()), contents)
  self.assertFalse(file.has_permission('write'))

  with self.assertRaises(frappe.ValidationError):
   resources.save_payroll_profile(
    details, 'A payroll change with an invalid supporting document', first['profile'].modified,
    supporting_document={**proof, 'file_name': 'salary-review.pdf'},
   )
  self.assertEqual(len(resources.get_payroll_profile(self.emp)['history']), 1)

  frappe.set_user(accounts)
  self.assertEqual(find_file_by_url(stored.file_url, name=stored.name).name, file.name)
  later = resources.save_payroll_profile(
   {**details, 'monthly_basic': 26000}, 'Changed salary in a later payroll revision', first['profile'].modified,
  )
  self.assertIsNone(later['history'][0]['supporting_document'])
  self.assertEqual(later['history'][1]['supporting_document'].name, file.name)
  for user in (self.staff, 'Guest'):
   frappe.set_user(user)
   with self.assertRaises(frappe.PermissionError):
    resources.get_payroll_profile(self.emp)
   self.assertIsNone(find_file_by_url(stored.file_url, name=stored.name))
   with self.assertRaises(frappe.PermissionError):
    frappe.get_doc('File', file.name).get_content()

 def test_basic_only_profile_derives_gross_and_preserves_previous_revisions(self):
  frappe.set_user(self.hr)
  year = self.today.year
  details = {
   'employee': self.emp, 'effective_from': f'{year}-12-01', 'monthly_basic': 25000,
   'payroll_state': 'Maharashtra', 'pf_enrolled': 1, 'pt_applicable': 1,
  }
  old = resources.save_payroll_profile({**details, 'monthly_gross': 48000}, 'Saved prior profile with other earnings')
  details.update(effective_from=f'{year + 1}-01-01', monthly_basic=31000)
  new = resources.save_payroll_profile(details, 'Saved Basic-only profile for the next payroll period', old['profile']['modified'])
  self.assertEqual(new['profile']['monthly_gross'], 31000)
  self.assertEqual(resources.preview_payroll(self.emp, f'{year}-12')['gross_after_absence'], 48000)
  preview = resources.preview_payroll(self.emp, f'{year + 1}-01')
  self.assertEqual(preview['gross_after_absence'], 31000)
  self.assertEqual(preview['employee_pf'], 3000)
  self.assertEqual(preview['professional_tax'], 200)
  self.assertEqual(preview['net_before_other_deductions'], 27800)
 def test_handbook_revision_is_permissioned_and_reporting_cycles_rejected(self):
  frappe.set_user(self.hr)
  raw=dict(resources.DEFAULT_CHARTER);raw['positions']=[{'id':'a','name':'A','manager_id':'b'},{'id':'b','name':'B','manager_id':'a'}]
  with self.assertRaises(frappe.ValidationError):resources.save_charter(raw,resources.charter()['revision'],'Changed reporting structure after review')
 def test_payroll_profile_cannot_change_submitted_salary_period(self):
  frappe.set_user(self.hr)
  with patch.object(balances,'salary_processed',return_value=True):
   with self.assertRaises(frappe.ValidationError):resources.save_payroll_profile({'employee':self.emp,'effective_from':str(self.today)},'Attempted change to locked payroll period')
 def test_hr_generates_and_reads_home_salary_slip_without_existing_structure(self):
  from volunteering.volunteering import salary_slips_portal as slips
  from volunteering.volunteering.accounting_test_utils import get_or_create_expense_account, get_or_create_payable_account
  from volunteering.volunteering.employee_profile import get_my_payroll

  frappe.db.savepoint('salary_slip_submission')
  self.addCleanup(frappe.db.rollback, save_point='salary_slip_submission')
  company = frappe.db.get_value('Employee', self.emp, 'company')
  expense = get_or_create_expense_account(company)
  payable = get_or_create_payable_account(company)
  year = self.today.year
  period = f'{year}-12'
  joining = date(year, 1, 1)
  self.rules['attendance_based_payroll'] = 0
  self.assertFalse(frappe.db.exists('Salary Structure Assignment', {'employee': self.emp, 'docstatus': 1}))
  frappe.set_user(self.hr)
  slips.save_home_payroll_ledgers(expense, payable, 'Set ledgers for the test Home payroll structure')
  profile = resources.save_payroll_profile({
   'employee': self.emp, 'effective_from': str(joining), 'monthly_basic': 18250,
   'payroll_state': 'Maharashtra', 'basic_component': 'Basic',
  }, 'Enter dated Basic pay for the Home salary slip regression')
  with patch('volunteering.volunteering.overrides.salary_slip.policy_on', return_value=self.rules):
   first = slips.generate_salary_slip(self.emp, period)
   second = slips.generate_salary_slip(self.emp, period)
  self.assertTrue(first['created'])
  self.assertFalse(second['created'])
  self.assertEqual(first['slip']['name'], second['slip']['name'])
  self.assertEqual(first['slip']['gross_pay'], 18250)
  self.assertEqual(first['slip']['net_pay'], 18250)
  self.assertEqual(first['slip']['docstatus'], 0)
  self.assertTrue(first['slip']['can_submit'])
  self.assertEqual(first['slip']['earnings'][0]['component'], slips.HOME_BASIC)
  self.assertEqual(first['slip']['earnings'][0]['proration_base'], 18250)
  self.assertEqual(first['slip']['calculation']['payroll_days'], 31)
  saved = slips.get_salary_slip(self.emp, first['slip']['name'])
  self.assertEqual(saved['earnings'], first['slip']['earnings'])
  self.assertEqual(saved['calculation'], first['slip']['calculation'])
  self.assertIn(first['slip']['name'], [row.name for row in slips.list_salary_slips(self.emp, year)['slips']])
  resources.save_payroll_profile({
   'employee': self.emp, 'effective_from': f'{year + 1}-01-01', 'monthly_basic': 19500,
   'payroll_state': 'Maharashtra', 'basic_component': 'Basic',
  }, 'Change Basic pay for the next payroll month', profile['profile']['modified'])
  with patch('volunteering.volunteering.overrides.salary_slip.policy_on', return_value=self.rules):
   next_month = slips.generate_salary_slip(self.emp, f'{year + 1}-01')
  self.assertEqual(next_month['slip']['gross_pay'], 19500)
  self.assertEqual(slips.get_salary_slip(self.emp, first['slip']['name'])['gross_pay'], 18250)
  self.assertEqual(frappe.db.count('Salary Structure Assignment', {'employee': self.emp, 'docstatus': 1}), 1)
  with self.assertRaises(frappe.PermissionError):
   slips.get_salary_slip(self.manager_emp, first['slip']['name'])
  slip_name = first['slip']['name']
  modified = str(first['slip']['modified'])
  with self.assertRaises(frappe.PermissionError):
   slips.submit_salary_slip(self.manager_emp, slip_name, modified)
  with self.assertRaises(frappe.TimestampMismatchError):
   slips.submit_salary_slip(self.emp, slip_name, str(joining))
  self.assertEqual(frappe.db.get_value('Salary Slip', slip_name, 'docstatus'), 0)
  frappe.set_user(self.staff)
  for action, arguments in (
   (slips.list_salary_slips, (self.emp, year)),
   (slips.get_salary_slip, (self.emp, first['slip']['name'])),
   (slips.generate_salary_slip, (self.emp, period)),
   (slips.submit_salary_slip, (self.emp, slip_name, modified)),
  ):
   with self.assertRaises(frappe.PermissionError):
    action(*arguments)
  self.assertNotIn(slip_name, [row.name for row in get_my_payroll()['slips']])

  frappe.set_user(self.hr)
  frappe.db.set_single_value('Payroll Settings', 'email_salary_slip_to_employee', 0)
  with (
   patch('volunteering.volunteering.overrides.salary_slip.policy_on', return_value=self.rules),
   patch('volunteering.volunteering.employee_calendars.policy_on', return_value=self.rules),
   patch('volunteering.volunteering.employee_calendars.nowdate', return_value=f'{year + 1}-02-01'),
  ):
   submitted = slips.submit_salary_slip(self.emp, slip_name, modified)
   retried = slips.submit_salary_slip(self.emp, slip_name, modified)
  self.assertEqual(submitted['docstatus'], 1)
  self.assertEqual(submitted['status'], 'Submitted')
  self.assertEqual(submitted['net_pay'], 18250)
  self.assertFalse(submitted['can_submit'])
  self.assertEqual(retried['modified'], submitted['modified'])
  self.assertEqual(submitted['accounting']['status'], 'posted')
  self.assertEqual(retried['accounting'], submitted['accounting'])
  self.assertEqual(slips.get_salary_slip(self.emp, slip_name)['docstatus'], 1)
  frappe.set_user(self.staff)
  self.assertIn(slip_name, [row.name for row in get_my_payroll()['slips']])

 def test_custom_earnings_and_deductions_reach_preview_and_salary_slip(self):
  from volunteering.volunteering.overrides.salary_slip import SevamritaSalarySlip

  year = self.today.year
  start, end = date(year, 12, 1), date(year, 12, 31)
  company = frappe.db.get_value('Employee', self.emp, 'company')
  ledgers = {}
  for root in ('Expense', 'Liability'):
   parent = frappe.db.get_value('Account', {'company': company, 'root_type': root, 'is_group': 1}, 'name')
   ledgers[root] = frappe.get_doc({
    'doctype': 'Account', 'company': company, 'parent_account': parent,
    'account_name': f'Payroll rows {root} {uuid.uuid4().hex[:8]}',
   }).insert(ignore_permissions=True).name
  frappe.set_user(self.staff)
  with self.assertRaises(frappe.PermissionError):
   resources.create_payroll_component('Performance incentive', 'Earning', ledgers['Expense'])
  frappe.set_user(self.hr)
  earning = resources.create_payroll_component(f'Incentive {uuid.uuid4().hex[:8]}', 'Earning', ledgers['Expense'], 1)
  deduction = resources.create_payroll_component(f'Recovery {uuid.uuid4().hex[:8]}', 'Deduction', ledgers['Liability'])
  details = {
   'employee': self.emp, 'effective_from': str(start), 'monthly_basic': 20000, 'payroll_state': 'Maharashtra',
   'payroll_rows': [
    {'component': earning['name'], 'schedule': 'Monthly', 'amount': 500},
    {'component': earning['name'], 'schedule': 'One-time', 'amount': 750, 'month': f'{year}-12'},
    {'component': earning['name'], 'schedule': 'Hourly', 'amount': 225, 'hours': 6.5, 'month': f'{year}-12'},
    {'component': deduction['name'], 'schedule': 'Monthly', 'amount': 250},
   ],
  }
  result = resources.save_payroll_profile(details, 'Enter approved employee earnings and deductions')
  self.assertEqual(len(result['profile']['payroll_rows']), 4)
  current = resources.preview_payroll(self.emp, f'{year}-12')
  self.assertEqual(current['gross_after_absence'], 22712.50)
  self.assertEqual(current['total_deduction'], 250)
  self.assertEqual(current['net_pay'], 22462.50)
  self.assertEqual(resources.preview_payroll(self.emp, f'{year + 1}-01')['net_pay'], 20250)
  with self.assertRaisesRegex(frappe.ValidationError, 'effective month'):
   resources.save_payroll_profile(
    {**details, 'effective_from': f'{year + 1}-01-01'}, 'Reject a one-time amount before its effective month', result['profile']['modified'],
   )

  slip = frappe.get_doc({
   'doctype': 'Salary Slip', 'employee': self.emp, 'company': company,
   'start_date': start, 'end_date': end, 'currency': 'INR', 'exchange_rate': 1,
   'salary_structure': 'Test structure', 'earnings': [{'salary_component': 'Basic', 'amount': 20000}],
  })
  slip._evaluated_components = {'earnings': [], 'deductions': [], 'employer_contributions': []}
  with (
   patch.object(SevamritaSalarySlip, 'add_structure_components'),
   patch.object(SevamritaSalarySlip, 'add_employee_benefits'),
   patch.object(SevamritaSalarySlip, 'add_tax_components'),
   patch('volunteering.volunteering.overrides.salary_slip.policy_on', return_value=self.rules),
  ):
   for _ in range(2):
    slip.calculate_net_pay(skip_tax_breakup_computation=True)
    self.assertEqual(len(slip.earnings), 4)
    self.assertEqual(len(slip.deductions), 1)
    self.assertEqual(slip.gross_pay, current['gross_after_absence'])
    self.assertEqual(slip.net_pay, current['net_pay'])
    self.assertTrue(slip.earnings[-1].is_tax_applicable)

  details['effective_from'] = f'{year + 1}-01-01'
  details['payroll_rows'] = []
  resources.save_payroll_profile(details, 'Remove additional salary rows from next month', result['profile']['modified'])
  self.assertEqual(resources.preview_payroll(self.emp, f'{year}-12')['net_pay'], 22462.50)
  self.assertEqual(resources.preview_payroll(self.emp, f'{year + 1}-01')['net_pay'], 20000)

 def test_payroll_ledgers_require_unrestricted_liability_accounts(self):
  from volunteering.volunteering.accounting_test_utils import get_or_create_bank_account,get_or_create_payable_account
  bank=get_or_create_bank_account();payable=get_or_create_payable_account()
  frappe.set_user(self.hr)
  for account in [bank,payable]:
   with self.assertRaises(frappe.ValidationError):resources.configure_payroll_ledgers(account,account,'Verified payroll ledger validation test')
  company=frappe.db.get_value('Employee',self.emp,'company')
  parent=frappe.db.get_value('Account',{'company':company,'root_type':'Liability','is_group':1},'name')
  account=frappe.get_doc({'doctype':'Account','account_name':'Charter payroll deductions '+uuid.uuid4().hex[:8],'parent_account':parent,'company':company,'is_group':0}).insert(ignore_permissions=True).name
  self.assertTrue(resources.configure_payroll_ledgers(account,account,'Verified employee PF and PT payable mappings')['configured'])
  self.assertEqual(frappe.db.get_value('Salary Component Account',{'parent':'SF Employee PF','company':company},'account'),account)
 def test_monthly_home_payroll_takes_unpaid_days_from_the_review(self):
  start, end = date(self.today.year, 11, 1), date(self.today.year, 11, 30)
  slip = frappe.get_doc({'doctype': 'Salary Slip', 'employee': self.emp, 'company': 'Sevamrita Foundation',
   'payroll_frequency': 'Monthly', 'start_date': start, 'end_date': end, 'joining_date': start})
  decided = date(self.today.year, 11, 9)
  review = [{'date': start, 'decided': False, 'unpaid_days': 1}, {'date': decided, 'decided': True, 'unpaid_days': 0.5},
   {'date': date(self.today.year, 11, 10), 'decided': False, 'unpaid_days': 0}]
  with (
   patch('volunteering.volunteering.overrides.salary_slip.policy_on', return_value={**self.rules, 'calendar_day_payroll': 0}),
   patch('volunteering.volunteering.overrides.salary_slip.calendar_days', return_value={date(self.today.year, 11, 8): {}}),
   patch('volunteering.volunteering.overrides.salary_slip.attendance_review', return_value=review),
   patch.object(type(slip), 'calculate_lwp_or_ppl_based_on_leave_application', return_value=1) as leave_days,
  ):
   slip.get_working_days_details(lwp=5)
  self.assertNotIn(date(self.today.year, 11, 8), leave_days.call_args.kwargs['working_days_list'])
  self.assertNotIn(decided, leave_days.call_args.kwargs['working_days_list'], 'A day HR decided is not counted again as unpaid leave.')
  self.assertEqual((slip.total_working_days, slip.absent_days, slip.leave_without_pay, slip.payment_days), (30, 1.5, 1, 27.5))

 def test_unpaid_leave_works_with_the_installed_and_both_known_hrms_versions(self):
  from volunteering.volunteering.overrides.salary_slip import _unpaid_leave
  def older(holidays, working_days_list, daily_wages_fraction_for_half_day):
   return holidays, working_days_list, daily_wages_fraction_for_half_day
  def newer(holidays, half_day_holidays, working_days_list, daily_wages_fraction_for_half_day):
   self.assertEqual(half_day_holidays, [])
   return holidays, working_days_list, daily_wages_fraction_for_half_day
  for method in (older, newer):
   self.assertEqual(_unpaid_leave(method, holidays=['h'], working_days_list=['d'], daily_wages_fraction_for_half_day=0.5), (['h'], ['d'], 0.5))
  # The real HRMS calculations, for each way Home can work out payable days.
  start = date(self.today.year, 11, 1)
  for rules in ({'calendar_day_payroll': 0}, {'calendar_day_payroll': 1, 'attendance_based_payroll': 0}, {'calendar_day_payroll': 1, 'attendance_based_payroll': 1}):
   for monthly in (True, False):
    slip = frappe.get_doc({'doctype': 'Salary Slip', 'employee': self.emp, 'company': 'Sevamrita Foundation',
     'payroll_frequency': 'Monthly', 'start_date': start, 'end_date': date(self.today.year, 11, 30)})
    with (self.subTest(rules=rules, monthly=monthly),
     patch('volunteering.volunteering.overrides.salary_slip.policy_on', return_value={**self.rules, **rules}),
     patch('volunteering.volunteering.overrides.salary_slip.calendar_payroll', return_value=monthly),
     patch('volunteering.volunteering.overrides.salary_slip.reviews_attendance', return_value=False),
     patch('volunteering.volunteering.overrides.salary_slip.calendar_days', return_value={}),
     patch.object(type(slip), 'get_holidays_for_employee', return_value=[]),
    ):
     if monthly or rules['calendar_day_payroll']:
      slip.get_working_days_details()
      self.assertEqual(slip.total_working_days, 30)
 def test_work_logging_off_counts_unmarked_days_as_present(self):
  from volunteering.volunteering import payroll_attendance
  from volunteering.volunteering.attendance_service import ensure_attendance
  from volunteering.volunteering.employee_requirements import DOCTYPE
  end = self.today.replace(day=1) - timedelta(days=1)
  start = end.replace(day=1)
  off_day = start + timedelta(days=7)
  absent_day = start + timedelta(days=9)
  plain_day = start + timedelta(days=10)
  frappe.db.set_value('Employee', self.emp, 'date_of_joining', start)
  slip = frappe._dict(employee=self.emp, actual_start_date=start, actual_end_date=end)
  self.addCleanup(frappe.db.delete, DOCTYPE, {'employee': self.emp})
  self.addCleanup(frappe.db.delete, payroll_attendance.DOCTYPE, {'employee': self.emp})
  with patch('volunteering.volunteering.employee_calendars.calendar_days', return_value={off_day: {}}):
   rows = {row['date']: row for row in payroll_attendance.attendance_review(slip)}
   self.assertTrue(rows[plain_day]['pending'], 'With logging on, a day with no attendance needs review.')

   frappe.get_doc({'doctype': DOCTYPE, 'employee': self.emp, 'effective_from': start,
    'work_logs': 'Disabled', 'personal_leave': 'Applicable'}).insert(ignore_permissions=True)
   ensure_attendance(self.emp, absent_day, 'Absent')
   rows = {row['date']: row for row in payroll_attendance.attendance_review(slip)}
   self.assertEqual((rows[off_day]['day_off'], rows[off_day]['day_unpaid'], rows[off_day]['pending']), (True, 0, False))
   self.assertFalse(rows[plain_day]['pending'])
   self.assertTrue(rows[plain_day]['present_by_default'])
   self.assertEqual(rows[plain_day]['unpaid_days'], 0)
   self.assertEqual((rows[absent_day]['pending'], rows[absent_day]['day_unpaid']), (False, 1), 'An absence HR recorded is unpaid.')
   self.assertFalse(rows[absent_day]['present_by_default'])

   payroll_attendance.save_decisions(slip, [{'date': str(plain_day), 'decision': 'Unpaid', 'unpaid_days': 1,
    'reason': 'Verified absence reported by the project lead'}])
   rows = {row['date']: row for row in payroll_attendance.attendance_review(slip)}
   self.assertEqual(rows[plain_day]['unpaid_days'], 1)
   self.assertTrue(rows[plain_day]['changed_by_hr'])
   self.assertFalse([day for day, row in rows.items() if row['pending']])

 def test_weekly_payroll_requires_attendance_when_work_logging_is_off(self):
  from volunteering.volunteering import employee_calendars
  from volunteering.volunteering.attendance_service import ensure_attendance
  from volunteering.volunteering.employee_requirements import save_requirements

  save_requirements(self.emp, {'work_logs': 'Disabled'})
  slip = frappe._dict(
   employee=self.emp, company=frappe.db.get_value('Employee', self.emp, 'company'),
   payroll_frequency='Weekly', salary_slip_based_on_timesheet=0,
   start_date=self.today, end_date=self.today,
  )
  with (
   patch.object(employee_calendars, 'policy_on', return_value=self.rules),
   patch.object(employee_calendars, 'holiday_on', return_value=None),
  ):
   with self.assertRaisesRegex(frappe.ValidationError, 'Record attendance'):
    employee_calendars.validate_salary_policy(slip)
   ensure_attendance(self.emp, self.today, 'Present')
   employee_calendars.validate_salary_policy(slip)

 def test_actual_salary_uses_calendar_divisor_and_employer_pf_is_separate(self):
  from volunteering.volunteering.overrides.salary_slip import SevamritaSalarySlip
  from volunteering.volunteering.salary_slips_portal import _calculation_details, _proration_base

  start=date(self.today.year,12,1);end=date(self.today.year,12,31)
  slip=frappe.get_doc({'doctype':'Salary Slip','employee':self.emp,'start_date':start,'end_date':end,'actual_start_date':start,'actual_end_date':end})
  with patch('volunteering.volunteering.overrides.salary_slip.policy_on',return_value=self.rules),patch.object(type(slip),'get_holidays_for_employee',return_value=[]),patch.object(type(slip),'calculate_lwp_ppl_and_absent_days_based_on_attendance',return_value=(0,1)),patch.object(type(slip),'get_half_absent_days',return_value=1):
   slip.get_working_days_details()
  self.assertEqual(slip.total_working_days,31);self.assertEqual(slip.payment_days,29.5)
  slip.salary_structure = 'Test salary structure'
  basic = slip.append('earnings', {'salary_component': 'Basic', 'default_amount': 31000, 'amount': 29500, 'depends_on_payment_days': 1})
  calculation = _calculation_details(slip)
  self.assertEqual((calculation['payroll_days'], calculation['absent_days'], calculation['other_days']), (31, 1.5, 0))
  self.assertEqual(_proration_base(slip, basic), 31000)
  basic.amount = 29000
  self.assertIsNone(_proration_base(slip, basic))
  profile={'pf_enrolled':1,'pt_applicable':1,'payroll_state':'Maharashtra','basic_component':'Basic'}
  slip.set('earnings',[{'salary_component':'Basic','amount':20000}]);slip.gross_pay=30000
  with patch('volunteering.volunteering.overrides.salary_slip.policy_on',return_value=self.rules),patch.object(resources,'payroll_profile_on',return_value=profile):slip.apply_regional_deductions()
  self.assertEqual(sum(row.amount for row in slip.deductions),2600)
  self.assertEqual(slip.sf_employer_pf,2400)
  self.assertEqual(sum(row.amount for row in slip.employer_contributions),2400)
  # Recalculating cannot duplicate contributions or retain unenrolled ones.
  with patch('volunteering.volunteering.overrides.salary_slip.policy_on',return_value=self.rules),patch.object(resources,'payroll_profile_on',return_value=profile):slip.apply_regional_deductions()
  self.assertEqual(len(slip.deductions),2);self.assertEqual(len(slip.employer_contributions),1)
  # A company-wide pause also removes deductions on recalculation of an existing draft.
  slip.set('earnings', [])
  with patch('volunteering.volunteering.overrides.salary_slip.policy_on', return_value={**self.rules, 'pf_enabled': 0, 'pt_enabled': 0}), patch.object(resources, 'payroll_profile_on', return_value=profile):
   slip.apply_regional_deductions()
  self.assertEqual(len(slip.deductions), 0)
  self.assertEqual(len(slip.employer_contributions), 0)
  self.assertEqual(slip.sf_employer_pf, 0)
  self.assertEqual(slip.sf_payroll_policy, self.rules['_revision'])
  with patch('volunteering.volunteering.overrides.salary_slip.policy_on', return_value={**self.rules, 'pf_enabled': 0}), patch.object(resources, 'payroll_profile_on', return_value=profile):
   slip.apply_regional_deductions()
  self.assertEqual([(row.salary_component, row.amount) for row in slip.deductions], [('SF Professional Tax', 200)])
  with patch('volunteering.volunteering.overrides.salary_slip.policy_on',return_value=self.rules),patch.object(resources,'payroll_profile_on',return_value={'pf_enrolled':0,'pt_applicable':0}):slip.apply_regional_deductions()
  self.assertEqual(len(slip.deductions),0);self.assertEqual(len(slip.employer_contributions),0);self.assertEqual(slip.sf_employer_pf,0)
 def test_optional_quota_reservation_cannot_exceed_two(self):
  day=date(self.today.year+3,3,10);rows=[]
  for i in range(3):
   while day.weekday()==6:day+=timedelta(days=1)
   frappe.set_user(self.hr);resources.save_holiday({'holiday_date':str(day),'holiday_name':f'Optional quota test {i}','kind':'Optional','enabled':True},'Confirmed optional holiday date for quota check')
   if i<2:rows.append(self.request('Optional Holiday',from_date=str(day)))
   else:
    with self.assertRaises(frappe.ValidationError):self.request('Optional Holiday',from_date=str(day))
   day+=timedelta(days=1)
  frappe.set_user(self.manager)
  self.assertEqual(portal.decide_time_request('Leave Application',rows[0]['name'],'approve',rows[0]['modified'])['status'],'Approved')
 def test_reporting_changes_are_audited_and_cycles_blocked(self):
  frappe.set_user(self.hr);employee=resources.get_employee_reporting(self.emp)
  result=resources.save_employee_reporting(self.emp,self.manager_emp,'Volunteer Relationship Coordinator',employee.modified,'Reviewed role and reporting relationship')
  self.assertEqual(result.designation,'Volunteer Relationship Coordinator')
  manager=resources.get_employee_reporting(self.manager_emp)
  with self.assertRaises(frappe.ValidationError):resources.save_employee_reporting(self.manager_emp,self.emp,'Operations Head',manager.modified,'Attempted reporting cycle must be rejected')
 def test_old_dates_do_not_gain_new_entitlements(self):
  for p in self.patches:p.stop()
  frappe.local.sf_hr_policies=None
  try:
   with self.assertRaises(frappe.ValidationError):self.request('Paternity Leave',from_date='2026-11-30',childbirth_date='2026-11-29')
  finally:
   for p in self.patches:p.start()
 def test_payroll_preview_covers_leap_february(self):
  frappe.set_user(self.hr)
  resources.save_payroll_profile({'employee':self.emp,'effective_from':str(self.today),'monthly_basic':20000,'monthly_gross':29000,'payroll_state':'Maharashtra','pt_applicable':1,'pf_enrolled':1},'Verified profile for leap-year salary calculation')
  result=resources.preview_payroll(self.emp,'2028-02',1)
  self.assertEqual(result['calendar_days'],29);self.assertEqual(result['salary_reduction'],1000)
  self.assertEqual(result['professional_tax'],300)
