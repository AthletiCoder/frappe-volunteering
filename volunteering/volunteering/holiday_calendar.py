"""HR's holiday list for a whole year."""

from datetime import date

import frappe
from frappe import _
from frappe.utils import cint, cstr, getdate, nowdate

from volunteering.volunteering.hr_policy import reason_text, require_policy_manager
from volunteering.volunteering.hr_resources import refresh_calendars, store_holiday
from volunteering.volunteering.payroll_rows import COMPANY

NATIONAL = ((1, 26, "Republic Day"), (5, 1, "Maharashtra Day"), (8, 15, "Independence Day"), (10, 2, "Gandhi Jayanti"))


def _year(value):
	year = cint(value) or getdate(nowdate()).year
	if not 2024 <= year <= 2100:
		frappe.throw(_("Choose a year between 2024 and 2100."))
	return year


def _published(year):
	return frappe.get_all("HR Holiday", filters={"company": COMPANY, "enabled": 1, "holiday_date": ["between", [date(year, 1, 1), date(year, 12, 31)]]},
		fields=["name", "modified", "holiday_date", "holiday_name", "kind"], order_by="holiday_date")


@frappe.whitelist(methods=["POST"])
def get_holiday_year(year=None):
	require_policy_manager()
	year = _year(year)
	rows, fixed = _published(year), {(month, day) for month, day, _name in NATIONAL}
	return {
		"year": year, "today": nowdate(), "holidays": rows,
		"national": [{"holiday_date": str(date(year, month, day)), "holiday_name": name} for month, day, name in NATIONAL],
		# Festival dates move, so only last year's names are offered.
		"previous_names": [row.holiday_name for row in _published(year - 1)
			if row.kind == "Fixed" and (row.holiday_date.month, row.holiday_date.day) not in fixed],
	}


@frappe.whitelist(methods=["POST"])
def save_holiday_year(year, rows, removed=None, reason=""):
	"""Save added, changed and removed holidays of one year together, or none of them."""
	require_policy_manager()
	year, rows, removed = _year(year), frappe.parse_json(rows) or [], frappe.parse_json(removed) or []
	if not all(isinstance(value, list) and all(isinstance(row, dict) for row in value) for value in (rows, removed)) or not 1 <= len(rows) + len(removed) <= 100:
		frappe.throw(_("Add, change or remove at least one holiday."))
	reason = reason_text(reason) if getdate(nowdate()) >= date(year, 1, 1) else cstr(reason).strip() or f"Holiday list for {year}"
	dates = [cstr(row.get("holiday_date")) for row in rows]
	if any(not value or getdate(value).year != year for value in dates):
		frappe.throw(_("Give every holiday a date in {0}.").format(year))
	if len(set(dates)) != len(dates):
		frappe.throw(_("Two holidays have the same date."))
	frappe.db.get_value("Company", COMPANY, "name", for_update=True)
	for row in removed:
		saved = frappe.db.get_value("HR Holiday", row.get("name"), ["holiday_date", "holiday_name", "kind"], as_dict=True)
		if not saved or saved.holiday_date.year != year:
			frappe.throw(_("This holiday changed. Reload the calendar."))
		store_holiday({**saved, "name": row["name"], "enabled": 0}, reason, row.get("modified"))
	for row in rows:
		store_holiday({"kind": "Fixed", **{key: row.get(key) for key in ("name", "holiday_date", "holiday_name")},
			**({"kind": frappe.db.get_value("HR Holiday", row["name"], "kind")} if row.get("name") else {}), "enabled": 1}, reason, row.get("modified"))
	refresh_calendars()
	return get_holiday_year(year)
