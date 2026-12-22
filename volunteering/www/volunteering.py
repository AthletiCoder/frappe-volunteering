# Copyright (c) 2026, Vadiraj Tirtha Das and contributors
# For license information, please see license.txt

import os

import frappe

from volunteering.volunteering.home_access import require_logged_in_or_redirect
from volunteering.volunteering.legacy_transactions import ROUTE as LEGACY_TRANSACTIONS_ROUTE, require_access as require_legacy_access

no_cache = 1


def is_open_home_route(path):
	return path.rstrip("/") in ("/volunteering", "/volunteering/home", "/volunteering/profile")


def get_context(context):
	require_logged_in_or_redirect()
	# Home and Profile are safe for any authenticated account. Preserve the
	# existing page-level role gate for every other workflow route.
	path = frappe.local.request.path.rstrip("/")
	if path == LEGACY_TRANSACTIONS_ROUTE:
		require_legacy_access()
	elif not is_open_home_route(path):
		if path == "/volunteering/collaboration":
			from volunteering.volunteering.collaboration import _require
			_require()
		else:
			_check_workflow_role()
	context.no_cache = 1
	context.full_width = 1
	context.no_header = 1
	context.show_sidebar = 0
	context.csrf_token = frappe.sessions.get_csrf_token()
	_load_spa_assets(context)


def _check_workflow_role():
	frappe.only_for(
		(
			"Employee",
			"Accounts User",
			"Accounts Manager",
			"System Manager",
			"HR Manager",
			"HR User",
			"NGO Coordinator",
			"Leave Approver",
			"Expense Approver",
			"Expense Receipt Reviewer",
			"Projects User",
			"Projects Manager",
			"Project Proposer",
			"Project Viewer",
			"Auditor",
		)
	)


def _load_spa_assets(context):

	frontend_dir = frappe.get_app_path("volunteering", "public", "frontend", "assets")
	entry_js = None
	entry_css = None
	if os.path.isdir(frontend_dir):
		js_names = []
		css_names = []
		for name in os.listdir(frontend_dir):
			if name.startswith("index-") and name.endswith(".js"):
				js_names.append(name)
			if name.startswith("index-") and name.endswith(".css"):
				css_names.append(name)
		js_names.sort(key=lambda n: os.path.getmtime(os.path.join(frontend_dir, n)), reverse=True)
		css_names.sort(key=lambda n: os.path.getmtime(os.path.join(frontend_dir, n)), reverse=True)
		entry_js = js_names[0] if js_names else None
		entry_css = css_names[0] if css_names else None
	context.has_spa_build = 1 if entry_js else 0
	context.spa_entry_js = entry_js or ""
	context.spa_entry_css = entry_css or ""
	return context
