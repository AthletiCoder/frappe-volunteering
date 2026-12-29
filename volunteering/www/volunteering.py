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


def newest_asset(suffix):
	"""The portal's current entry file, by its built name. Empty when the portal is not built."""
	folder = frappe.get_app_path("volunteering", "public", "frontend", "assets")
	if not os.path.isdir(folder):
		return ""
	names = [name for name in os.listdir(folder) if name.startswith("index-") and name.endswith(suffix)]
	return max(names, key=lambda name: os.path.getmtime(os.path.join(folder, name)), default="")


def _load_spa_assets(context):
	context.spa_entry_js = newest_asset(".js")
	context.spa_entry_css = newest_asset(".css")
	context.has_spa_build = 1 if context.spa_entry_js else 0
	return context
