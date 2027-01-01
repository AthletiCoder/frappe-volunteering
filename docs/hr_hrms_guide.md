# HR & attendance wiki

## If pages 404

Wiki v3 treats an empty role table as **logged-in only**. Guests see “Page not found”.
After migrate, Sevamrita Wiki space gets **Guest / Employee Read** so `/help/...` links work.

Also **restart `bench start`** after installing wiki so web workers load the app.

## View (website)

| Topic | URL |
|-------|-----|
| HR home | `/help/hr/home` |
| Daily Work Log | `/help/hr/daily-work-log` |
| Attendance | `/help/hr/attendance` |
| Work From Home | `/help/hr/work-from-home` |
| Leave | `/help/hr/leave` |
| Manager guide | `/help/hr/manager-guide` |
| HR settings | `/help/hr/settings` |
| How to spend | `/help/accounts/how-to-spend` |
| Tally → ERPNext | `/help/accounts/tally-to-erpnext` |

Space hub: `/help` (redirects to first page).

## Edit (Desk)

Use **Wiki Document** (not the deprecated Wiki Page).

Or open the Wiki app UI: `/wiki` → space **Sevamrita Wiki**.

## Seed

`volunteering.volunteering.wiki_setup.ensure_help_wikis` runs on migrate.

## Team charter effective 1 December 2026

**People** (`/volunteering/people`) has one page per employee. Its tabs follow the
person's role: **Record** (HR Manager, HR User), **Bank details** (HR Manager sees
the masked account and can enter a new one; Accounts Manager sees it in full),
**Leave** taken and balances (HR Manager, System Manager), **Salary setup** (HR,
System and Accounts Managers) and **Overview** (the employee's direct manager).
It replaces Employees, Employee bank details, Leave taken and My team; their old
links still open the matching part. The Android apps keep their own screens.

**My time** (`/volunteering/my-time`) and **Team time** (`/volunteering/team-time`)
in the Home website and the native SF Tasks **Time and leave** screen share the
same request and review APIs. In Home,
employees find submitted salary slips under **Profile → My payslips**. Direct managers see their team's
requests. HR Managers and System Managers can publish dated policy revisions,
adjust balances and record reasoned exceptions; they cannot approve their own
leave. Accounts Managers can also maintain payroll profiles and ledger mappings.

After the logging days are over, an employee can open the missed day in **My time**
and choose **Ask to fill in this day**, with a reason. The reporting manager decides
in **Team time**. Every HR Manager is notified and can decide it too. Approval reopens only that day
for the employee, until its salary slip is submitted. Attendance and pay change when
the log itself is submitted. HR Managers can still add a late log directly.

The migration seeds the December revision once. Earlier policy snapshots and
attendance are retained. The revised rules allow four days for work logging,
count 3 to under 6 logged hours as half a day, require 6 hours for a full day,
and extend compensatory credit to two months. Under three hours counts as
absent, but the hours logged are paid in proportion to a six-hour day (2 hours
is a third of a day). HR can mark any such day fully paid, paid for the hours
worked, or unpaid. A day HR itself marks Absent is unpaid.
Automatic attendance and leave rules apply to salaried staff; work logging
remains available to volunteers. Annual leave uses January–December. Until
31 December 2026 it accrues 2.5 days per month.

### Work on days off from 1 January 2027

1. The employee submits a work log for the weekly off or paid holiday.
2. The reporting manager reviews it as usual. HR Managers are then notified.
3. An HR Manager opens it from **Team time → To review** and approves the double pay,
   or declines it with a reason. HR cannot decide pay for their own work.
4. Approved work is added to that month's draft salary slip as **Double pay for days
   off**. Recalculate a draft made earlier. A slip cannot be submitted while any of
   this work is waiting for a decision.

Weekly off: monthly gross ÷ 26 ÷ the hours of a full day (6) × 2 × hours worked.
Paid holiday: monthly gross ÷ 26 × 2, whatever the hours. This is on top of the normal
salary. Monthly gross includes regular monthly earnings, not one-time ones. Work on
the usual weekly off after an approved swap is normal work.

**Staff paid only by the hour** get their usual hourly rate on any day, without double
pay. The manager reviews the log and HR decides nothing more. Count those hours in the
month's **Payable hours** in Salary setup; the draft slip lists them as a reminder.
Someone with both a monthly salary and an hourly row gets double pay worked out from the
monthly salary only, so leave those hours out of Payable hours.

The employee also asks for a paid rest day under **Ask for a rest day**, which the
manager approves. For a weekly off it can be used within 7 days before or after the
day worked, and can be asked for up to a week ahead. For a paid holiday it stays two
months. If a rest day was taken ahead and no work log follows, salary cannot be
submitted until HR adds the log or reverses the rest day.

### Leave from 1 January 2027

- **Earned leave:** 20 days a year, 5 on 1 January, 1 April, 1 July and
  1 October. Up to 45 days carry into the next year. The system still stores it
  as "Privilege Leave", the name the installed Android app uses.
- **Casual leave:** 10 days a year, 2.5 each quarter. It ends with the year.
- **Joiners:** on the joining date they get both for the months left in that
  quarter only, counting the joining month in full: 5, 4 or 2 earned days and
  2.5, 2 or 2 casual days for joining in its first, second or third month. The
  regular credits start with the next quarter.
- **If the site was updated late:** credits already given under the earlier
  half-yearly version are corrected once, automatically.
- **Not enough balance:** nobody can take more paid leave than they have. The
  request form offers to split it into paid and unpaid parts, which are sent as
  separate requests. Credits due by the date of the leave are counted.
- **Optional holidays** stop.

Open **HR setup → Opening balances** and enter the leave each person had left on
31 December. An entry can be changed until 1 January and is then added once. HR can
still enter a balance after 1 January: it is added at once, and later corrections are
made in the **Leave** tab in People. Someone without an entry has only the new credits.
Another HR Manager or a System Manager enters an HR Manager's own balance.

**Leave payouts.** Days above 45 are paid out at the average daily rate HR enters. Home
adds the payout to the person's next monthly salary slip, or HR marks it **Paid
separately** in the **Leave** tab. Never add it as a salary row by hand, or it is paid
twice. Submitting the slip shows the payout as **In salary slip**. It shows as **Paid**
once Accounts has recorded the payment of that salary in full.

All revised leave and weekly-off swaps route to the direct reporting manager.
Medical requests waive advance notice and record when the manager was informed.
A private medical certificate is required before approving an absence exceeding
two consecutive calendar days, unless HR records an exception. Certificates can
be uploaded with the request or added to an open request later (PDF, PNG or JPEG,
up to 5 MB).

Maternity, paternity and optional holidays have separate allocations. Parental
requests record the expected/actual childbirth date; HR must verify eligibility
before the manager approves. Maternity defaults to 26 calendar weeks for the
standard eligible case, with the shorter applicable cases available separately.
Paternity is five working days within three months of childbirth. The HR
verification action records the reviewer and explanation; it does not infer
statutory eligibility from an employee name or designation.

### HR setup in Home

**HR management → HR setup** has a tab for each of these. Items 1–3 are for HR and System Managers.

1. **Holidays:** choose a year, add its national holidays and festivals, and save
   the list together. Last year's festival names can be copied; HR enters their
   dates. After the year starts, future dates can change with a reason and past
   dates are locked. Optional holidays apply only until 31 December 2026.
   Existing leave and submitted payroll protect affected dates against edits.
   From the charter effective date, these published fixed dates replace inherited
   non-weekly holidays; they are not added on top of an older holiday list. Weekly
   offs continue to apply while the confirmed festival calendar is being filled.
2. **Staff guide:** maintain the organisation guide, contacts and working-day
   expectations. Everyone reads it under My time. Editing a name in the
   published guide does not silently change an Employee record: HR changes an
   employee's role or manager in the **Record** tab in People. System Managers
   without that tab have an employee reporting form here instead.
3. **Leave and attendance** lets HR publish effective-dated leave and work-log rules. Leave balances are
   adjusted, with a reason, in the **Leave** tab of the employee in People. Existing April–March leave allocations
   require explicit HR adoption into the calendar-year policy; the portal does
   not silently replace their balances.
4. **People → Salary setup** lets HR and Accounts Managers explicitly enrol employees for PF and/or Professional Tax,
   select the Basic salary component, enter monthly Basic pay and record
   exemptions. Home uses Basic as gross for new profile revisions and shows estimated
   take-home after selected deductions. Configure PF and PT liability ledgers before submitting salaries.
   HR and System Managers publish dated changes to payroll rules in the **Payroll rules** tab of HR setup.
   **HR management → Payroll** has salary slips and ledger mappings.
   Attendance decides how each day of a monthly salary is paid: present is paid, absent is unpaid and a half day
   without leave is half paid. Leave, days off and people whose work logging is off follow their own rules. HR can
   change how any day is paid, on the draft slip or in Team time, without changing its attendance; Home asks for
   confirmation when that goes against the attendance. Marking the attendance again makes pay follow it once more.
   A draft whose pay has changed since it was worked out cannot be submitted until it is recalculated.
   Submitting a salary slip there also records it in the accounts, in one step: earnings are debited to their
   ledgers, deductions are credited to theirs, and the amount to pay is credited to the payroll payable ledger.
   The entry is dated the last day of the salary period and names the employee, so the payroll payable ledger's
   type must be Payable. An Accounts Manager sets that with one button in Accounts → Salary payments.
   The draft shows the entry first and lists any ledger still to be chosen. Cancelling the slip in Desk cancels
   the entry. Slips submitted in Desk are still posted only through a Payroll Entry. Do not record a slip
   submitted in Home again by hand.
   **Accounts → Salary payments** lists what each employee is still owed, with their approved bank details. An
   Accounts Manager pays from the bank, then records the payment there, in full or in part. This credits the bank or
   cash account and clears the payroll payable ledger. Home does not send money. To undo a payment, cancel its
   Payment Entry in Desk; a paid slip cannot be cancelled until then.
   Company-wide switches can pause automatic PF and Professional Tax independently.
   Pausing PF covers both employee deductions and employer contributions. Individual
   payroll profiles retain their settings when either company switch is off.
   Profile revisions and submitted salaries protect historical payroll.

The preview uses the configured monthly values; actual Salary Slips continue to
use the employee's Salary Structure/Assignment. Calendar-day payroll divides by
the actual 28/29/30/31 days in the month. Employee PF and Maharashtra PT are
deductions; employer PF is shown separately as an employer contribution and is
excluded from take-home deductions. Employer contribution accounting/remittance
continues through the organisation's payroll accounting process; merely viewing
the preview does not post a journal or remit PF/PT.

The deck's ₹25,000 PF ceiling is a configurable **company policy**. It is not the
general EPFO statutory ₹15,000 wage ceiling; higher-wage contribution arrangements
must be verified before enrolment. Maharashtra PT slabs, February amounts and
employee exemptions are configurable rather than inferred for every employee.
Reference sources: [EPFO contribution rates](https://www.epfindia.nic.in/site_docs/PDFs/MiscPDFs/ContributionRate.pdf),
[Maharashtra PT schedule](https://cdnbbsr.s3waas.gov.in/s36a4cbdaedcbda0fa8ddc7ea32073c475/uploads/2026/02/202602161497231504.pdf),
[Maternity Benefit amendment clarifications](https://labour.gov.in/sites/default/files/the_maternity_benefit_amendment_act2017_-clarifications.pdf).

### Regression coverage

`test_team_charter`, `test_time_leave_portal`, `test_leave_policy`,
`test_attendance_service`, `test_work_log_portal`, `test_home_service`,
`test_attendance_digest` and `test_people_management` cover the backend rules and
access controls. `team-charter.spec.ts` and `time-leave.spec.ts` exercise the Home
forms at desktop and phone widths. They require explicit isolated local HR
fixtures (`E2E_HR_FIXTURES`), with a generated blank PDF supplied through
`E2E_MEDICAL_PDF` for certificate upload tests. They must not target production.
Android debug/release unit tests and APK compilation validate the shared native
implementation. On 25 November 2026, the employee → HR eligibility verification →
reporting-manager approval flow was also exercised on a physical Android phone.
This uncovered and fixed inherited medical/half-day form fields, misleading
optional wording for the required childbirth date, and HR validation failures
caused by the automatic own-Employee restriction. HR validation scopes that
restriction only in the request-local cache; it does not change saved User
Permissions or the acting user. Time and leave now offers account switching,
and an HR action denial no longer clears its navigation permissions.
