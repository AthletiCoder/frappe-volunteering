"""Recover valid website routes from Frappe v16's cold-cache race.

The framework's redis_cache decorator checks GET and EXISTS separately. If a
second request populates a missing key between those calls, the first request
returns None instead of the route list. Website discovery then raises TypeError
before either the portal or login page can render.

Keep the normal cache path and recover only a None result from the two affected
lookups, using their original database readers. Do not patch redis_cache globally,
clear caches, hide query errors, or turn a missing result into an empty route list.
"""

from functools import wraps
from threading import Lock

_installation_lock = Lock()


def _guard_route_lookup(cached):
	if getattr(cached, "_sevamrita_route_cache_guard", False):
		return cached

	uncached = getattr(cached, "__wrapped__", None)
	if not callable(uncached):
		# A framework version without this decorator needs no compatibility shim.
		return cached

	@wraps(cached)
	def lookup(*args, **kwargs):
		routes = cached(*args, **kwargs)
		return uncached(*args, **kwargs) if routes is None else routes

	lookup._sevamrita_route_cache_guard = True
	return lookup


def install_website_route_cache_guard():
	"""Install once per worker, before website routing, including guest requests."""
	from frappe.website.doctype.web_form import web_form
	from frappe.website.doctype.web_page import web_page

	with _installation_lock:
		web_page.get_dynamic_web_pages = _guard_route_lookup(web_page.get_dynamic_web_pages)
		web_form.get_published_web_forms = _guard_route_lookup(web_form.get_published_web_forms)
