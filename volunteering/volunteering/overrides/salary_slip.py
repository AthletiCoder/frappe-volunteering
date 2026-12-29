"""Dated calendar-day payroll and explicitly enrolled employee deductions."""
import calendar
import inspect
import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate
from hrms.payroll.doctype.salary_slip.salary_slip import SalarySlip, get_salary_component_data, verify_lwp_days_corrected
from volunteering.volunteering.hr_policy import policy_on
from volunteering.volunteering.payroll_attendance import attendance_review, calendar_payroll, reviews_attendance
from volunteering.volunteering.employee_calendars import calendar_days
from volunteering.volunteering import leave_payouts
from volunteering.volunteering.payroll_rows import rows_for_slip
from volunteering.volunteering.day_off_pay import approved_pay, ensure_component, slip_work
from volunteering.volunteering.salary_slips_portal import HOME_BASIC, HOME_STRUCTURE


def _unpaid_leave(method, **values):
    """Call an HRMS leave calculation by name; HRMS 16.51 added half-day holidays to them.

    Calendar-day salary counts every holiday in full, so none is passed as a half day,
    as HRMS itself does when holidays are part of the working days.
    """
    if "half_day_holidays" in inspect.signature(method).parameters:
        values["half_day_holidays"] = []
    return method(**values)


def _pay_figures(slip):
    figures = {key: flt(slip.get(key), 2) for key in ("payment_days", "gross_pay", "total_deduction", "total_loan_repayment", "net_pay")}
    for table in ("earnings", "deductions", "employer_contributions"):
        for row in slip.get(table) or []:
            if flt(row.amount, 2):
                key = (table, row.salary_component)
                figures[key] = flt(figures.get(key, 0) + flt(row.amount), 2)
    return figures


class SevamritaSalarySlip(SalarySlip):
    def before_submit(self):
        """Submitting works the salary out again. Stop if that is not the pay the approver was shown."""
        leave_payouts.hold_salary(self)
        shown = self.get_doc_before_save()
        # Slips in a payroll run are approved together, not one by one.
        if self.payroll_entry or not shown or _pay_figures(shown) == _pay_figures(self):
            return
        if flt(shown.net_pay, 2) != flt(self.net_pay, 2):
            change = _("Take-home pay was {0} and is now {1}.").format(
                *(frappe.format_value(value, {"fieldtype": "Currency"}, currency=self.currency) for value in (shown.net_pay, self.net_pay)))
        else:
            change = _("The payable days, earnings or deductions are different.")
        frappe.throw(_("The pay on this draft is out of date, so it was not submitted. {0} Recalculate the draft, check it and submit it again.").format(change))

    def on_submit(self):
        super().on_submit()
        leave_payouts.mark_slip_paid(self)

    def on_cancel(self):
        from volunteering.volunteering.salary_accounting import cancel_posting

        super().on_cancel()
        cancel_posting(self)
        leave_payouts.release_slip(self)

    def calculate_net_pay(self, skip_tax_breakup_computation=False):
        for field in ("earnings", "deductions"):
            rows = self.get(field) or []
            if any(row.get("sf_payroll_profile_row") for row in rows):
                self.set(field, [row for row in rows if not row.get("sf_payroll_profile_row")])
        from volunteering.volunteering.hr_resources import payroll_profile_on

        profile = payroll_profile_on(self.employee, self.end_date) if self.employee and self.end_date else None
        if self.salary_structure == HOME_STRUCTURE:
            if not profile or flt(profile["monthly_gross"]) != flt(profile["monthly_basic"]):
                frappe.throw(_("Save an effective payroll profile with separate salary rows for any additional earnings."))
            self.set_salary_structure_assignment()
            self._salary_structure_assignment.base = profile["monthly_basic"]
            # The Home structure reads the dated profile for this slip's base.
            # Use a local assignment document to preserve the shared HRMS cache.
            self._ssa_doc = frappe.get_doc("Salary Structure Assignment", self._salary_structure_assignment.name)
            self._ssa_doc.base = profile["monthly_basic"]
            self._evaluated_components = None
        self._profile_salary_rows = (
            rows_for_slip(profile, self.start_date, self.end_date, self.relieving_date)
            if profile and profile.get("payroll_rows") else []
        )
        day_off_pay = approved_pay(slip_work(self))
        if day_off_pay:
            self._profile_salary_rows = [*self._profile_salary_rows, {"kind": "Earning", "component": ensure_component(), "total": day_off_pay}]
        payout = leave_payouts.payout_pay(self)
        if payout:
            self._profile_salary_rows = [*self._profile_salary_rows, {"kind": "Earning", "component": ensure_component(leave_payouts.COMPONENT, "SFLVPO"), "total": payout}]
        return super().calculate_net_pay(skip_tax_breakup_computation)

    def add_additional_salary_components(self, component_type):
        super().add_additional_salary_components(component_type)
        kind = "Earning" if component_type == "earnings" else "Deduction"
        for row in getattr(self, "_profile_salary_rows", []):
            if row["kind"] != kind:
                continue
            component = row["component"]
            data = get_salary_component_data(component)
            if not data or frappe.db.get_value("Salary Component", component, "type") != kind:
                frappe.throw(_("Review salary component {0} in the employee payroll profile.").format(component))
            self.append(component_type, {
                **data,
                "amount": row["total"],
                "default_amount": row["total"],
                "depends_on_payment_days": 0,
                "sf_payroll_profile_row": 1,
            })

    def get_working_days_details(self,lwp=None,for_preview=0,lwp_days_corrected=None):
        policy=policy_on(self.end_date)
        if calendar_payroll(self):
            self.get_monthly_calendar_payable_days(policy, for_preview)
            return
        if not policy.get('calendar_day_payroll') or self.salary_slip_based_on_timesheet:
            return super().get_working_days_details(lwp,for_preview,lwp_days_corrected)
        start,end=getdate(self.start_date),getdate(self.end_date)
        if (start.year,start.month)!=(end.year,end.month):frappe.throw(_('Calendar-day salary must cover dates in a single month.'))
        total=calendar.monthrange(start.year,start.month)[1]
        if for_preview:self.total_working_days=total;self.payment_days=(end-start).days+1;return
        holidays=self.get_holidays_for_employee(start,end)
        settings=frappe.get_single('Payroll Settings')
        fraction=0.5
        if policy['attendance_based_payroll']:
            actual_lwp,absent=_unpaid_leave(
                self.calculate_lwp_ppl_and_absent_days_based_on_attendance, holidays=holidays,
                daily_wages_fraction_for_half_day=fraction, consider_marked_attendance_on_holidays=False,
            )
            half=self.get_half_absent_days(False,holidays)*fraction
            # Missing work becomes unpaid only after the dated logging window;
            # submission validation prevents finalising a still-open window.
            absent+=half
        else:
            actual_lwp=_unpaid_leave(
                self.calculate_lwp_or_ppl_based_on_leave_application, holidays=holidays,
                working_days_list=[add_days(start,i) for i in range((end-start).days+1)], daily_wages_fraction_for_half_day=fraction,
            )
            absent=0
        self.leave_without_pay=flt(actual_lwp if lwp is None else lwp)
        self.total_working_days=total;self.absent_days=absent
        paid=self.get_payment_days(True)
        self.payment_days=max(0,paid-self.leave_without_pay-absent)
        if lwp_days_corrected and verify_lwp_days_corrected(self.employee,start,end,lwp_days_corrected):self.payment_days=min(paid,self.payment_days+lwp_days_corrected)

    def get_monthly_calendar_payable_days(self, policy, for_preview):
        start, end = getdate(self.actual_start_date), getdate(self.actual_end_date)
        month = getdate(self.start_date)
        self.total_working_days = calendar.monthrange(month.year, month.month)[1]
        paid_days = max(0, (end - start).days + 1)
        self.absent_days = 0
        self.leave_without_pay = 0
        if not for_preview:
            holidays = calendar_days(self.employee, start.year)
            review = attendance_review(self) if reviews_attendance(self, policy) else []
            # HR's own decision covers the whole day, including any leave without pay on it.
            decided = {row["date"] for row in review if row["decided"]}
            workdays = [
                day for day in (add_days(start, offset) for offset in range(paid_days))
                if day not in holidays and day not in decided
            ]
            self.leave_without_pay = _unpaid_leave(
                self.calculate_lwp_or_ppl_based_on_leave_application, holidays=holidays,
                working_days_list=workdays, daily_wages_fraction_for_half_day=0.5,
            )
            self.absent_days = sum(row["unpaid_days"] for row in review)
        self.payment_days = max(0, paid_days - flt(self.leave_without_pay) - flt(self.absent_days))

    def apply_regional_deductions(self):
        super().apply_regional_deductions()
        # Recalculation must not retain deductions from an earlier profile.
        owned_deductions = {'SF Employee PF', 'SF Professional Tax'}
        self.set('deductions', [row for row in self.get('deductions') or [] if row.salary_component not in owned_deductions])
        self.set('employer_contributions', [row for row in self.get('employer_contributions') or [] if row.salary_component != 'SF Employer PF'])
        self.sf_employer_pf = 0
        self.sf_payroll_policy = None
        policy=policy_on(self.end_date)
        if not policy.get('charter_enabled'):return
        from volunteering.volunteering.hr_resources import payroll_profile_on,deduction_values
        profile=payroll_profile_on(self.employee,self.end_date)
        if not profile:return
        self.sf_payroll_policy = policy.get('_revision')
        calculate_pf = policy.get('pf_enabled', 1) and profile.get('pf_enrolled')
        calculate_pt = policy.get('pt_enabled', 1) and profile.get('pt_applicable')
        if not (calculate_pf or calculate_pt):return
        basic_component=HOME_BASIC if self.salary_structure == HOME_STRUCTURE else (profile.get('basic_component') or 'Basic')
        basic=next((flt(row.amount) for row in self.earnings if row.salary_component==basic_component),None)
        if calculate_pf and basic is None:frappe.throw(_('Choose the Basic salary component in this employee payroll profile before calculating PF.'))
        values=deduction_values(basic or 0,flt(self.gross_pay),frappe.db.get_value('Employee',self.employee,'gender'),getdate(self.end_date).month,profile,policy)
        names={'employee_pf':'SF Employee PF','professional_tax':'SF Professional Tax'}
        for key,name in names.items():
            amount=values[key]
            if amount:
                for row in self.deductions:
                    other=(row.salary_component or '').lower()
                    if row.salary_component!=name and (('provident' in other or other in {'pf','epf'}) if key=='employee_pf' else 'professional tax' in other):
                        frappe.throw(_('This salary already has {0}. Resolve the existing deduction before enabling an additional automatic deduction.').format(row.salary_component))
                if not frappe.db.exists('Salary Component',name):
                    frappe.get_doc({'doctype':'Salary Component','salary_component':name,'salary_component_abbr':'SFEPF' if key=='employee_pf' else 'SFPT',
                        'type':'Deduction','depends_on_payment_days':0}).insert(ignore_permissions=True)
            existing=next((row for row in self.deductions if row.salary_component==name),None)
            if existing:existing.amount=amount;existing.default_amount=amount;existing.amount_based_on_formula=0;existing.depends_on_payment_days=0
            elif amount:self.append('deductions',{'salary_component':name,'amount':amount,'default_amount':amount,'depends_on_payment_days':0})
        contribution=next((row for row in self.get('employer_contributions') or [] if row.salary_component=='SF Employer PF'),None)
        if values['employer_pf']:
            if not frappe.db.exists('Salary Component','SF Employer PF'):
                frappe.get_doc({'doctype':'Salary Component','salary_component':'SF Employer PF','salary_component_abbr':'SFERPF','type':'Employer Contribution','depends_on_payment_days':0}).insert(ignore_permissions=True)
            if contribution:contribution.amount=values['employer_pf'];contribution.default_amount=values['employer_pf']
            else:self.append('employer_contributions',{'salary_component':'SF Employer PF','amount':values['employer_pf'],'default_amount':values['employer_pf'],'depends_on_payment_days':0})
        elif contribution:contribution.amount=0;contribution.default_amount=0
        self.sf_employer_pf=values['employer_pf']
