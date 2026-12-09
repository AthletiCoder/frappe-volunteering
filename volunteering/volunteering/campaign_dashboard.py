# Copyright (c) 2026, Vadiraj Tirtha Das and contributors
# For license information, please see license.txt

"""Campaign Dashboard: the portal page coordinators use to follow up with
campaign participants.

Columns are keyed by Participation fieldname, or ``q:<question>`` for a
campaign's own questions (stored as Participation Extra Detail rows, so the
Generic Event Participation Report keeps working).
"""

from __future__ import annotations

import json

import frappe
from frappe import _
from frappe.utils import cint, cstr

from volunteering.volunteering.doctype.participation.participation import (
	GRID_EDITABLE_FIELDS,
	update_participation_field,
)
from volunteering.volunteering.volunteering_access import (
	VOLUNTEERING_OPS_ROLES,
	user_has_volunteering_ops_access,
)

QUESTION_PREFIX = "q:"
MAX_QUESTION_LENGTH = 140
VIEW_ADMIN_ROLES = {"System Manager", "NGO Admin"}

# Participant columns offered on the dashboard, in catalogue order. The name
# column (temp_full_name) is always shown first, so it is not listed here.
PARTICIPANT_COLUMNS = [
	("temp_phone", "Phone"),
	("logging_status", "Logging status"),
	("hours_logged", "Hours logged"),
	("expected_hours", "Expected hours"),
	("status", "Attendance"),
	("kits_requested", "Kits requested"),
	("kits_delivered", "Kits delivered"),
	("shipping_status", "Shipping status"),
	("comments", "Comments"),
	("temp_email", "Email"),
	("temp_company", "Company"),
	("temp_employee_id", "Employee ID"),
	("temp_address", "Address"),
	("relationship_manager", "Assigned to"),
	("modified", "Last updated"),
]

ROW_FIELDS = [
	"name",
	"modified",
	"volunteer",
	"temp_full_name",
	"relationship_manager",
	*[key for key, _label in PARTICIPANT_COLUMNS if key not in ("modified", "relationship_manager")],
]

ALL_QUESTIONS = "@questions"
PRESET_VIEWS = [
	{
		"key": "follow_up",
		"view_name": "Logging follow-up",
		"columns": ["temp_phone", "logging_status", "hours_logged", "comments"],
	},
	{
		"key": "shipping",
		"view_name": "Kit shipping",
		"columns": ["temp_phone", "kits_requested", "kits_delivered", "shipping_status", "temp_address"],
	},
	{
		"key": "attendance",
		"view_name": "Attendance",
		"columns": ["temp_phone", "status", "hours_logged", "relationship_manager"],
	},
	{
		"key": "everything",
		"view_name": "Everything",
		"columns": [key for key, _label in PARTICIPANT_COLUMNS] + [ALL_QUESTIONS],
	},
]

WHATSAPP_TEMPLATES = [
	{
		"key": "log_reminder",
		"label": "Reminder to log hours",
		"text": "Hi {first_name}, thank you for joining {campaign}! A gentle reminder to log your volunteering hours. Reply here if you need any help.",
	},
	{
		"key": "delivery_check",
		"label": "Kit delivery check",
		"text": "Hi {first_name}, has your kit for {campaign} arrived safely? Let us know if anything is missing.",
	},
	{
		"key": "thanks",
		"label": "Thank you for volunteering",
		"text": "Hi {first_name}, thank you so much for being part of {campaign}. Your time made a real difference!",
	},
]


# ── Access ───────────────────────────────────────────────────────────────


def _require_access():
	if not user_has_volunteering_ops_access(frappe.session.user):
		frappe.throw(
			_("Only volunteering coordinators can open the Campaign Dashboard."), frappe.PermissionError
		)


def _is_view_admin():
	return frappe.session.user == "Administrator" or bool(VIEW_ADMIN_ROLES & set(frappe.get_roles()))


def _ensure_event(event):
	if not event or not frappe.db.exists("NGO Event", event):
		frappe.throw(_("Choose a campaign first."))


# ── Columns and questions ────────────────────────────────────────────────


def event_questions(event) -> list[str]:
	"""Questions defined on the campaign, then any older ones only found in answers."""
	defined = frappe.get_all(
		"Campaign Question",
		filters={"parent": event, "parenttype": "NGO Event", "parentfield": "campaign_questions"},
		pluck="question",
		order_by="idx asc",
	)
	answered = frappe.db.sql_list(
		"""
		SELECT ed.question
		FROM `tabParticipation Extra Detail` ed
		JOIN `tabParticipation` p ON ed.parent = p.name AND ed.parenttype = 'Participation'
		WHERE p.event = %s AND p.docstatus < 2
		GROUP BY ed.question
		ORDER BY MIN(ed.creation)
		""",
		event,
	)
	seen = set()
	questions = []
	for question in [*defined, *answered]:
		if question and question.lower() not in seen:
			seen.add(question.lower())
			questions.append(question)
	return questions


def _participant_field_meta():
	meta = frappe.get_meta("Participation")
	fields = []
	for key, label in PARTICIPANT_COLUMNS:
		df = meta.get_field(key)
		fieldtype = df.fieldtype if df else "Datetime"
		options = [o for o in cstr(df.options).split("\n") if o] if df and df.fieldtype == "Select" else []
		fields.append(
			{
				"key": key,
				"label": label,
				"fieldtype": fieldtype,
				"options": options,
				"editable": key in GRID_EDITABLE_FIELDS,
				"group": "participant",
			}
		)
	return fields


def _question_meta(questions):
	return [
		{
			"key": QUESTION_PREFIX + question,
			"label": question,
			"fieldtype": "Small Text",
			"options": [],
			"editable": True,
			"group": "campaign",
		}
		for question in questions
	]


# ── Rows ─────────────────────────────────────────────────────────────────


def _serialize_rows(filters, questions=None):
	rows = frappe.get_all(
		"Participation",
		filters=filters,
		fields=ROW_FIELDS,
		order_by="creation asc",
	)
	if not rows:
		return []
	names = [row.name for row in rows]

	answers = {}
	for detail in frappe.get_all(
		"Participation Extra Detail",
		filters={"parent": ["in", names], "parenttype": "Participation"},
		fields=["parent", "question", "answer"],
	):
		answers.setdefault(detail.parent, {})[QUESTION_PREFIX + detail.question] = detail.answer

	volunteers = (
		{
			v.name: v
			for v in frappe.get_all(
				"Volunteer",
				filters={"name": ["in", [r.volunteer for r in rows if r.volunteer]]},
				fields=["name", "first_name", "last_name", "mobile_number"],
			)
		}
		if any(r.volunteer for r in rows)
		else {}
	)

	managers = {r.relationship_manager for r in rows if r.relationship_manager}
	manager_names = (
		{
			u.name: u.full_name
			for u in frappe.get_all(
				"User", filters={"name": ["in", list(managers)]}, fields=["name", "full_name"]
			)
		}
		if managers
		else {}
	)

	result = []
	for row in rows:
		volunteer = volunteers.get(row.volunteer)
		full_name = row.temp_full_name or (
			" ".join(p for p in [volunteer.first_name, volunteer.last_name] if p) if volunteer else ""
		)
		data = dict(row)
		data["modified"] = cstr(row.modified)
		data["display_name"] = full_name or row.name
		data["contact_phone"] = row.temp_phone or (volunteer.mobile_number if volunteer else "")
		data["relationship_manager_name"] = manager_names.get(
			row.relationship_manager, row.relationship_manager or ""
		)
		data.update(answers.get(row.name, {}))
		result.append(data)
	return result


def _row(name):
	rows = _serialize_rows({"name": name})
	return rows[0] if rows else None


# ── Views ────────────────────────────────────────────────────────────────


def _resolve_columns(columns, questions):
	resolved = []
	for key in columns:
		if key == ALL_QUESTIONS:
			resolved.extend(QUESTION_PREFIX + q for q in questions)
		else:
			resolved.append(key)
	return list(dict.fromkeys(resolved))


def _views(event, questions):
	user = frappe.session.user
	saved = frappe.get_all(
		"Campaign Dashboard View",
		or_filters=[["owner", "=", user], ["is_shared", "=", 1]],
		fields=["name", "view_name", "preset", "event", "is_shared", "columns", "owner"],
		order_by="creation asc",
		ignore_permissions=True,
	)
	unique = [v for v in saved if not v.event or v.event == event]

	overrides = {v.preset: v for v in unique if v.preset and v.owner == user}
	views = []
	for preset in PRESET_VIEWS:
		override = overrides.get(preset["key"])
		views.append(
			{
				"id": override.name if override else preset["key"],
				"preset": preset["key"],
				"view_name": preset["view_name"],
				"columns": _resolve_columns(
					json.loads(override.columns) if override else preset["columns"], questions
				),
				"default_columns": _resolve_columns(preset["columns"], questions),
				"builtin": True,
				"customised": bool(override),
				"is_shared": 0,
				"mine": True,
				"event": None,
			}
		)
	for view in unique:
		if view.preset:
			continue
		views.append(
			{
				"id": view.name,
				"preset": None,
				"view_name": view.view_name,
				"columns": _resolve_columns(json.loads(view.columns or "[]"), questions),
				"builtin": False,
				"customised": False,
				"is_shared": cint(view.is_shared),
				"mine": view.owner == user,
				"event": view.event,
			}
		)
	return views


# ── Read API ─────────────────────────────────────────────────────────────


@frappe.whitelist()
def get_campaigns():
	_require_access()
	events = frappe.get_all(
		"NGO Event",
		fields=["name", "title", "status", "event_type", "startdate", "enddate", "location_name"],
		order_by="creation desc",
	)
	counts = dict(
		frappe.db.sql("SELECT event, COUNT(*) FROM `tabParticipation` WHERE docstatus < 2 GROUP BY event")
	)
	for event in events:
		event["participants"] = counts.get(event.name, 0)
	return {"campaigns": events, "default": events[0].name if events else None}


@frappe.whitelist()
def get_dashboard(event):
	_require_access()
	_ensure_event(event)
	questions = event_questions(event)
	campaign = frappe.db.get_value(
		"NGO Event",
		event,
		["name", "title", "status", "event_type", "startdate", "enddate", "location_name"],
		as_dict=True,
	)
	return {
		"campaign": campaign,
		"fields": _participant_field_meta() + _question_meta(questions),
		"rows": _serialize_rows({"event": event, "docstatus": ["<", 2]}),
		"views": _views(event, questions),
		"me": frappe.session.user,
		"can_manage_views": _is_view_admin(),
		"whatsapp_templates": WHATSAPP_TEMPLATES,
	}


@frappe.whitelist()
def get_coordinators():
	_require_access()
	users = frappe.get_all(
		"Has Role",
		filters={"role": ["in", list(VOLUNTEERING_OPS_ROLES)], "parenttype": "User"},
		pluck="parent",
		distinct=True,
	)
	users = [u for u in users if u not in ("Administrator", "Guest")]
	if not users:
		return []
	return frappe.get_all(
		"User",
		filters={"name": ["in", users], "enabled": 1},
		fields=["name", "full_name"],
		order_by="full_name asc",
	)


# ── Write API ────────────────────────────────────────────────────────────


def _set_answer(doc, question, value):
	value = cstr(value).strip()
	existing = next((d for d in doc.get("extra_details") or [] if d.question == question), None)
	if not value:
		if existing:
			doc.remove(existing)
	elif existing:
		existing.answer = value
	else:
		doc.append("extra_details", {"question": question, "answer": value})


def _update(name, key, value, modified=None):
	if key.startswith(QUESTION_PREFIX):
		question = key[len(QUESTION_PREFIX) :]
		doc = frappe.get_doc("Participation", name)
		doc.check_permission("write")
		if question not in event_questions(doc.event):
			frappe.throw(_("“{0}” isn't a question in this campaign.").format(question))
		if modified:
			doc.modified = modified
		_set_answer(doc, question, value)
		doc.save()
	else:
		update_participation_field(name, key, value, modified)


@frappe.whitelist()
def update_cell(name, key, value=None, modified=None):
	"""Save one cell. A stale ``modified`` returns the latest row instead of overwriting it."""
	_require_access()
	try:
		_update(name, key, value, modified)
	except frappe.TimestampMismatchError:
		frappe.clear_last_message()
		return {"conflict": True, "row": _row(name)}
	return {"conflict": False, "row": _row(name)}


@frappe.whitelist()
def bulk_update(names, key, value=None):
	_require_access()
	names = frappe.parse_json(names) if isinstance(names, str) else names
	if not isinstance(names, list) or not names:
		frappe.throw(_("Select at least one participant."))
	rows, errors = [], []
	for name in names:
		try:
			_update(name, key, value)
			rows.append(_row(name))
		except Exception as exc:
			frappe.clear_last_message()
			errors.append({"name": name, "message": cstr(exc) or _("Couldn't save this row.")})
	return {"rows": rows, "errors": errors}


@frappe.whitelist()
def add_question(event, question):
	_require_access()
	_ensure_event(event)
	question = " ".join(cstr(question).split())
	if not question:
		frappe.throw(_("Give the column a name."))
	if len(question) > MAX_QUESTION_LENGTH:
		frappe.throw(_("Keep the column name under {0} characters.").format(MAX_QUESTION_LENGTH))
	existing = {q.lower() for q in event_questions(event)}
	existing |= {label.lower() for _key, label in PARTICIPANT_COLUMNS} | {"name"}
	if question.lower() in existing:
		frappe.throw(_("This campaign already has a “{0}” column.").format(question))
	doc = frappe.get_doc("NGO Event", event)
	doc.check_permission("write")
	doc.append("campaign_questions", {"question": question})
	doc.save()
	return _question_meta([question])[0]


@frappe.whitelist()
def delete_question(event, question):
	"""Remove a campaign question and every participant's answer to it."""
	_require_access()
	_ensure_event(event)
	doc = frappe.get_doc("NGO Event", event)
	doc.check_permission("write")
	for row in list(doc.get("campaign_questions") or []):
		if row.question == question:
			doc.remove(row)
	doc.save()
	names = frappe.get_all("Participation", filters={"event": event}, pluck="name")
	removed = 0
	if names:
		removed = frappe.db.count(
			"Participation Extra Detail",
			{"parent": ["in", names], "parenttype": "Participation", "question": question},
		)
		frappe.db.delete(
			"Participation Extra Detail",
			{"parent": ["in", names], "parenttype": "Participation", "question": question},
		)
	return {"removed_answers": removed}


@frappe.whitelist()
def save_view(view_name, columns, event=None, is_shared=0, name=None, preset=None):
	_require_access()
	columns = frappe.parse_json(columns) if isinstance(columns, str) else columns
	view_name = cstr(view_name).strip()
	if not view_name:
		frappe.throw(_("Give the view a name."))
	if preset and preset not in {p["key"] for p in PRESET_VIEWS}:
		frappe.throw(_("Unknown built-in view."))

	doc = None
	if name and frappe.db.exists("Campaign Dashboard View", name):
		doc = frappe.get_doc("Campaign Dashboard View", name)
	elif preset:
		existing = frappe.db.get_value(
			"Campaign Dashboard View", {"preset": preset, "owner": frappe.session.user}, "name"
		)
		doc = frappe.get_doc("Campaign Dashboard View", existing) if existing else None

	if doc:
		if doc.owner != frappe.session.user and not _is_view_admin():
			frappe.throw(_("Only the person who made this view can change it."), frappe.PermissionError)
	else:
		doc = frappe.new_doc("Campaign Dashboard View")
		doc.preset = preset

	doc.view_name = view_name
	doc.columns = json.dumps(columns or [])
	doc.event = None if preset else (event or None)
	doc.is_shared = 0 if preset else cint(is_shared)
	doc.save(ignore_permissions=True)
	return doc.name


@frappe.whitelist()
def delete_view(name):
	_require_access()
	doc = frappe.get_doc("Campaign Dashboard View", name)
	if doc.owner != frappe.session.user and not _is_view_admin():
		frappe.throw(_("Only the person who made this view can delete it."), frappe.PermissionError)
	doc.delete(ignore_permissions=True)
	return True


@frappe.whitelist()
def reassign(name, user):
	"""Change who follows up with this participant (set on their Volunteer record)."""
	_require_access()
	doc = frappe.get_doc("Participation", name)
	doc.check_permission("write")
	if not doc.volunteer:
		frappe.throw(
			_("This participant isn't linked to a volunteer record yet, so they can't be reassigned.")
		)
	if not frappe.db.get_value("User", user, "enabled") or not user_has_volunteering_ops_access(user):
		frappe.throw(_("Choose an active volunteering coordinator."))
	volunteer = frappe.get_doc("Volunteer", doc.volunteer)
	volunteer.check_permission("write")
	volunteer.relationship_manager = user
	volunteer.save()
	return _row(name)
