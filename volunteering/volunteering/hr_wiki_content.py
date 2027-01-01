# Copyright (c) 2026, Vadiraj Tirtha Das and contributors
# For license information, please see license.txt

"""In-app Wiki content for HR (work log, attendance, leave, WFH, config).

Written in simple English so it is easy to read for everyone.
"""

HR_HOME = """# HR & attendance

Guides for daily work, attendance, leave, and work from home.

## For every employee

1. [Daily Work Log](/help/hr/daily-work-log) — write down your work each day
2. [Work From Home](/help/hr/work-from-home) — get approval before you work from home
3. [Leave](/help/hr/leave) — leave types, notice, balances and leave payouts
4. [Attendance](/help/hr/attendance) — how Present, Absent, and Half Day are decided

## For managers

- [Manager guide](/help/hr/manager-guide) — approve requests, write manager notes, use dashboards

## For HR and admins

- [HR Configuration](/help/hr/configuration) — assign managers, grades, and set up policies
- [HR Settings & Ops](/help/hr/settings) — day-to-day HR tasks and policy details

## Quick links

| Task | Open |
|------|------|
| My calendar, leave and requests | [My time](/volunteering/my-time) |
| New work log | [Daily Work Log](/app/daily-work-log/new) |
| My work logs | [Daily Work Log list](/app/daily-work-log) |
| Request work from home | [My time](/volunteering/my-time?view=requests&new=1) |
| Apply for leave | [My time](/volunteering/my-time?view=requests&new=1) |
| Fix a wrong attendance day | [My time](/volunteering/my-time) |
| Home | [Home](/volunteering/home) |

Related: [How to spend](/help/accounts/how-to-spend) · [Accounts: Tally → ERPNext](/help/accounts/tally-to-erpnext)
"""

HR_DAILY_WORK_LOG = """# Daily Work Log

Write down what you did each day. Your attendance is mostly decided from these hours, so please fill it in every working day.

## Who does what

- **Employee** — create and submit your own log
- **Manager** — see your team's logs and mark them **Reviewed**
- **HR / System Manager** — full access

## How to fill it in

1. Open [New Daily Work Log](/app/daily-work-log/new) (or use the button on your [Employee](/app/employee) page).
2. Choose the **Date**. You can log a day until **4 calendar days** after it.
3. Add **items**. For each item, write the task, choose the **Project** (needed), write a short description, and enter the hours.
4. Only tick **Work From Home** if your work-from-home request for that date is already approved.
5. Click **Save**, then **Submit**.

After you submit, the status becomes **Submitted**, and your attendance for that day is updated.

## Hours guide

| Hours logged | What it means |
|--------------|---------------|
| 6 hours or more | Full day. |
| 3 to less than 6 hours | Half day. |
| Less than 3 hours | Paid for the time worked, unless approved leave covers the day or HR decides otherwise. |

## Missed a day?

After 4 days the day is closed. Open it in [My time](/volunteering/my-time) and ask to fill it in. Your **manager** decides and HR is told. Once it is approved, you can submit the log for that day.

## Working on a day off

Submit a work log for the day as usual. From 1 January 2027 your manager reviews it, then HR approves **double pay**, which is added to that month's salary. If you are paid by the hour, you get your usual hourly rate on any day instead. See [Leave](/help/hr/leave) for the rest day you also get.

## The stages of a log

Draft → **Submitted** → (manager may mark) **Reviewed** → or **Cancelled**

- After a log is **Reviewed**, you cannot change it.
- If a log is cancelled, your attendance is worked out again without those hours.

## Tips

- One log per person per day.
- Choose the correct project so the work is counted in the right place.
- To find days you missed: [Missing Daily Logs Report](/app/query-report/Missing%20Daily%20Logs%20Report)

Settings: [Daily Work Log Settings](/app/daily-work-log-settings/Daily%20Work%20Log%20Settings)

Back to [HR Home](/help/hr/home)
"""

HR_ATTENDANCE = """# Attendance

Attendance is mostly **automatic**. You do not need to mark yourself Present every day.

## How your status is decided

The system checks these in order (top one wins):

1. An **approved attendance fix** for that day — this locks the status.
2. **Approved leave** → On Leave
3. **Holiday** or weekly off → Holiday
4. **Approved work from home** with logged hours → Work From Home
5. Logged hours are **6 or more** → Present
6. Logged hours are **3 to less than 6** → Half Day
7. Logged hours are **less than 3** → paid for the time worked, unless HR decides otherwise
8. Nothing logged in time and no approved leave → Absent, which is unpaid

## Time to log

You can log a day until **4 calendar days** after it. The day's attendance is finished after that.

Example: you can log Monday until the end of Friday. After that, ask your manager in [My time](/volunteering/my-time) to reopen the day.

## Where to look

Open [Attendance](/app/attendance) to see your days. **Regularized** means a manager or HR approved a fix for that day.

## How to fix a wrong day

1. Best way: submit or correct your [Daily Work Log](/help/hr/daily-work-log) within the allowed days.
2. Or open the day in [My time](/volunteering/my-time) and choose **Fix attendance**. Write the reason and the status you want.
3. Your **manager** or HR will approve or reject it. Only one open request per person per day.

## Unpaid staff

People with employment type **Unpaid** are not included in automatic attendance or in the summary emails. See [HR Configuration](/help/hr/configuration).

## Automatic job

Every day at **12:00 noon** the system finishes the attendance of days that can no longer be logged, and can send a summary email.

Back to [HR Home](/help/hr/home)
"""

HR_WFH = """# Work From Home

To work from home, you first ask for approval, and then you log your hours as usual.

## Steps

1. Create an [Attendance Request](/app/attendance-request/new). Set the reason to **Work From Home** and choose the date or dates.
2. Your **manager approves it** by submitting the request. You cannot approve your own request.
3. On the day you work from home, submit a [Daily Work Log](/app/daily-work-log/new) and tick **Work From Home**.
4. With approval and logged hours, your attendance for that day becomes **Work From Home**.

## Important rules

| Your situation | Result |
|----------------|--------|
| Approved + hours logged | Work From Home |
| Approved + **no** hours in time | Absent |
| Work log ticked as home **without** approval | Not allowed |

Managers can cancel or change a request if needed.

## Related

- [Daily Work Log](/help/hr/daily-work-log)
- [Attendance](/help/hr/attendance)

Back to [HR Home](/help/hr/home)
"""

HR_LEAVE = """# Leave

Ask for leave in [My time](/volunteering/my-time): choose a day, or **New request**. Your **reporting manager** decides, however long the leave is.

This page describes the leave policy from **1 January 2027**.

## Leave types

| Type | Days | Credited | If you do not use it |
|------|------|----------|----------------------|
| **Earned Leave** (shown as Privilege Leave in some screens) | 20 a year | 5 on 1 January, 1 April, 1 July and 1 October | Up to 45 days carry into the next year. Days above that are paid out. |
| **Casual Leave** | 10 a year | 2.5 on the same dates | It ends on 31 December and is not paid out. |
| **Leave Without Pay** | No limit | – | – |

- You cannot take more paid leave than you have. If your balance covers only part of a request, you can send the rest as unpaid leave.
- Weekly offs and paid holidays inside your leave are not counted.
- A half day uses 0.5 day.
- There is no separate sick leave. Use casual or earned leave.

If you join during the year, you get leave for the months left in that quarter on your joining date. The joining month counts in full.

## How early to apply

| Your leave | Apply |
|------------|-------|
| Up to 3 days | As many days ahead as the leave is long. For 2 days of leave, 2 days ahead. |
| More than 3 days | At least **14 days** ahead. |
| Sudden illness or emergency | No notice is needed. Tell your manager the **same day**. |

- **Medical** leave needs a medical certificate if you are away for more than 2 days in a row.
- **Emergency** leave covers up to 3 days in a row. Enter it within 48 hours of coming back.
- For anything else at short notice, contact HR.

## If your leave is refused

Earned leave that you applied for and was refused is not lost. HR keeps it on record. It carries into the next year **on top of** the 45 days, and it is not paid out unless you ask or you leave.

## Payment for unused earned leave

- If you have more than 30 days, you can ask in [My time](/volunteering/my-time) to be paid for the days above 30.
- When you leave the Foundation, the earned leave you have not used is paid. Casual leave is not.

## Working on your day off

| You worked on | You get |
|---------------|---------|
| Your weekly off | Double pay for the hours worked, and one full paid rest day within 7 days before or after |
| A paid holiday | Double pay for a full day, and one paid day off within 2 months |

If you are paid by the hour, you get your usual hourly rate for these days, not double pay.

Submit a work log for the day. Ask for the rest day as a **Compensatory Credit** in My time.

## No more than 10 days in a row

Nobody should work more than **10 days in a row** without a full day off. My time and Team time show a warning when that is about to happen. Take your rest day before then.

## Your leave book

In My time, open **My leave book** under your leave balance. It lists every credit, leave taken, refusal and payment for the year, and you can print it.

## Balance looks wrong?

Ask HR to check your leave records.

Back to [HR Home](/help/hr/home)
"""

HR_MANAGER = """# Manager guide

You approve requests for the people who report to you. This follows the **Reports To** chain on the Employee page.

## What you approve

| Request | How you approve it |
|---------|--------------------|
| Leave, work from home, weekly-off swaps, rest days, attendance fixes and missed work logs | [Team time](/volunteering/team-time), **To review** → Approve or Reject |
| [Daily Work Log](/app/daily-work-log) | [Team time](/volunteering/team-time), **To review** → **Mark as Reviewed** |

You cannot approve your own work-from-home or leave.

- **Refusing earned leave:** write the reason. The refused days are kept on record and the employee can carry them forward without limit.
- **Work on a day off:** review the work log first. HR then decides the double pay, except for staff paid by the hour, who get their usual rate.
- **10 days in a row:** Team time warns you when someone would work more than 10 days without a full day off. Agree a rest day with them.

## Manager notes

You can write private notes about the people who report to you (at any level below you):

- Types: Appreciation, Coaching, or Warning.
- Notes are add-only. **Employees never see them.**
- You can link a note to a work log.

## Dashboards

| Page | Who | Open |
|------|-----|------|
| Home | Employees / Accounts / HR | [Home](/volunteering/home) |
| HR Accountability | HR / System Manager | [HR Accountability](/app/hr-accountability) |
| Missing Daily Logs | Managers / HR | [Report](/app/query-report/Missing%20Daily%20Logs%20Report) |

## Keep the reporting chain correct

Make sure each person's **Reports To** is set correctly. If it is wrong, requests go to the wrong approver. See [HR Configuration](/help/hr/configuration).

Also see: [HR Settings](/help/hr/settings) · [HR Home](/help/hr/home)
"""

HR_CONFIG = """# HR Configuration

This page shows **where** to assign managers and other HR settings. It is for HR Managers and System Managers.

## 1. Give a person a manager (most important)

A person's manager is set with the **Reports To** field on their Employee page.

1. Open the person's [Employee](/app/employee) page.
2. In **Reports To**, choose their manager.
3. Save.

When you do this, the system automatically:

- Sets the manager as the person's **Leave Approver**.
- Gives the manager the ability to approve that person's leave, work-from-home, and attendance fixes.
- Sends spending approvals up this chain (see [Accounts Configuration](/help/accounts/configuration)).

> Keep Reports To correct for everyone. If it is wrong, requests go to the wrong person.

## 2. Check the leave approver

The **Leave Approver** field on the Employee page is filled in from Reports To automatically. You usually do not need to change it. Only change it by hand if someone needs a different approver.

## 3. Give a person a grade (approval band)

**Designation** is the job title. **Grade** decides how much a person can approve and how large an advance they can take.

1. Open the person's [Employee](/app/employee) page.
2. Set the **Designation** (job title, for example Programme Officer).
3. Choose the **Grade** (for example, Manager, Director, Board of Directors).
4. Save.

The amounts for each grade are set by Accounts. See [Accounts Configuration](/help/accounts/configuration).

## 4. Set the department and department head

1. Open a [Department](/app/department).
2. Set the **Department Head**.
3. On each Employee page, set their **Department**.

This helps route some approvals and reports correctly.

## 5. Mark unpaid staff

For volunteers or unpaid staff, set **Employment Type = Unpaid** on their Employee page. Then they are:

- Left out of automatic attendance,
- Left out of the summary emails.

Leave and work logging do not follow from this. HR sets each of them for every person in [People](/volunteering/people).

## 6. Policy settings

| Setting | Where | What you set |
|---------|-------|--------------|
| Leave and time rules | [HR setup](/volunteering/hr-setup?tab=leave) | Yearly leave, notice, carry-forward, days allowed to log work, hours for a full and half day |
| Opening balances | [HR setup](/volunteering/hr-setup?tab=opening) | The earned leave each person starts 1 January 2027 with |
| Holidays | [HR setup](/volunteering/hr-setup?tab=holidays) | Paid holidays for each year |
| Forms and registers | [HR setup](/volunteering/hr-setup?tab=forms) | Leave books, notices and the registers inspectors ask for |
| Daily Work Log Settings | [Open](/app/daily-work-log-settings/Daily%20Work%20Log%20Settings) | Summary email |

## 7. Work log summary email

On [Daily Work Log Settings](/app/daily-work-log-settings/Daily%20Work%20Log%20Settings) you can turn on an email that summarises everyone's work logs.

You can choose:

- **Who** gets it — by role, plus any extra email addresses.
- **From** which email address it is sent.
- **How often** — daily, weekly, or monthly.

Use **Preview Summary** to see how it looks, and **Send Summary Now** to send it at once.

## New employees

When you add a new employee, choose whether leave and work logging apply to them. Their leave is then credited automatically. Remember to set their **Reports To**, **Designation** (job title) and **Grade** (approval band).

## Related

- [Manager guide](/help/hr/manager-guide)
- [HR Settings & Ops](/help/hr/settings)
- [Accounts Configuration](/help/accounts/configuration)
"""

HR_SETTINGS = """# HR settings & ops

For HR Managers and System Managers. For how to assign managers and grades, see [HR Configuration](/help/hr/configuration).

## Settings pages

| Page | Open | Main fields |
|------|------|-------------|
| Leave and time rules | [HR setup](/volunteering/hr-setup?tab=leave) | Yearly leave, notice, carry-forward, days allowed to log work, hours for a full and half day |
| Daily Work Log Settings | [Open](/app/daily-work-log-settings/Daily%20Work%20Log%20Settings) | Attendance job, summary email |

## Standard data (added on setup)

- Leave types: Privilege Leave (Earned Leave), Casual Leave, Compensatory Leave, Leave Without Pay
- Leave policy: 20 earned and 10 casual days a year from 1 January 2027, credited every three months
- Leave year: January to December
- Employment type: **Unpaid**
- Holiday lists

HR decides for each employee whether leave and work logging apply. Being unpaid does not decide either.

## Unpaid staff

Set **Employment Type = Unpaid** on the Employee page. Effects:

- No automatic attendance
- Not included in the summary email

They can still use the system if their roles allow it.

## Who can do what

| Task | Employee | Manager | HR |
|------|----------|---------|-----|
| Daily Work Log | Own | See team; Review | Full |
| Work From Home | Own | Approve for team | Full |
| Leave Application | Own | Approve (if approver) | Full |
| Attendance Fix | Own | Approve or Reject | Full |
| Manager Notes | No access | For team | Full |

## Automatic job

Every day at **12:00 noon** the system finishes the attendance of days that can no longer be logged, and sends the summary email if it is turned on.

## Related guides

- [HR Configuration](/help/hr/configuration)
- [HR Home](/help/hr/home)
- [Attendance](/help/hr/attendance)
- [Leave](/help/hr/leave)
- [How to spend](/help/accounts/how-to-spend)
"""
