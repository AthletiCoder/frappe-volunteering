"""Lets the Home portal be installed on a phone. The installed app is the portal itself."""

from pathlib import Path

import frappe
from werkzeug.wrappers import Response


def current_build():
	"""The entry script this site serves now. An open page compares it with the one it started from."""
	from volunteering.www.volunteering import newest_asset

	return newest_asset(".js")


@frappe.whitelist(allow_guest=True, methods=["GET"])
def service_worker():
	script = Path(frappe.get_app_path("volunteering", "public", "js", "portal_worker.js")).read_text()
	return Response(script, content_type="text/javascript; charset=utf-8", headers={
		"Service-Worker-Allowed": "/volunteering/", "Cache-Control": "no-cache, no-store", "X-Content-Type-Options": "nosniff"})
