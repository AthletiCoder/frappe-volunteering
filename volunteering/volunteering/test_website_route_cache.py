"""Exercise the real cache-miss/fill window, not just a successful cache hit."""

from concurrent.futures import ThreadPoolExecutor
from functools import wraps
from unittest.mock import Mock, patch

import frappe
from frappe.tests import UnitTestCase
from frappe.website.doctype.web_form import web_form
from frappe.website.doctype.web_page import web_page

from volunteering.volunteering.website_route_cache import (
	_guard_route_lookup,
	install_website_route_cache_guard,
)


def _framework_lookup(module, name):
	lookup = getattr(module, name)
	if getattr(lookup, "_sevamrita_route_cache_guard", False):
		lookup = lookup.__wrapped__
	return lookup


class TestWebsiteRouteCache(UnitTestCase):
	def test_guard_is_installed_before_guest_and_authenticated_website_routing(self):
		self.assertIn(
			"volunteering.volunteering.website_route_cache.install_website_route_cache_guard",
			frappe.get_hooks("before_request"),
		)

	def test_real_decorator_miss_then_concurrent_fill_recovers_both_route_lists(self):
		for module, name in (
			(web_page, "get_dynamic_web_pages"),
			(web_form, "get_published_web_forms"),
		):
			with self.subTest(lookup=name):
				cached = _framework_lookup(module, name)
				guarded = _guard_route_lookup(cached)
				cache = Mock()
				cache.get_value.return_value = None
				# Another request filled the key after our GET missed.
				cache.exists.return_value = True
				routes = [frappe._dict(name="published-route", route="public-form", modified="2026-11-29")]
				with (
					patch.object(frappe, "cache", cache),
					patch.object(frappe, "get_all", return_value=routes) as query,
					patch.object(frappe, "get_hooks", return_value=[]),
				):
					self.assertEqual(guarded(), routes)
					query.assert_called_once()
					cache.delete_value.assert_not_called()
					cache.delete_keys.assert_not_called()

	def test_real_cache_hit_including_empty_routes_does_not_query_database(self):
		for module, name in (
			(web_page, "get_dynamic_web_pages"),
			(web_form, "get_published_web_forms"),
		):
			for routes in ([], [{"route": "public-form"}]):
				with self.subTest(lookup=name, routes=routes):
					guarded = _guard_route_lookup(_framework_lookup(module, name))
					cache = Mock()
					cache.get_value.return_value = routes
					with patch.object(frappe, "cache", cache), patch.object(frappe, "get_all") as query:
						self.assertIs(guarded(), routes)
						query.assert_not_called()
						cache.exists.assert_not_called()

	def test_real_cold_cache_load_still_populates_framework_cache(self):
		for module, name in (
			(web_page, "get_dynamic_web_pages"),
			(web_form, "get_published_web_forms"),
		):
			with self.subTest(lookup=name):
				guarded = _guard_route_lookup(_framework_lookup(module, name))
				cache = Mock()
				cache.get_value.return_value = None
				cache.exists.return_value = False
				routes = [{"route": "public-form"}]
				with (
					patch.object(frappe, "cache", cache),
					patch.object(frappe, "get_all", return_value=routes) as query,
					patch.object(frappe, "get_hooks", return_value=[]),
				):
					self.assertEqual(guarded(), routes)
					query.assert_called_once()
					cache.set_value.assert_called_once()

	def test_installer_is_thread_safe_idempotent_and_preserves_cache_invalidation(self):
		originals = [
			_framework_lookup(web_page, "get_dynamic_web_pages"),
			_framework_lookup(web_form, "get_published_web_forms"),
		]
		with (
			patch.object(web_page, "get_dynamic_web_pages", originals[0]),
			patch.object(web_form, "get_published_web_forms", originals[1]),
		):
			with ThreadPoolExecutor(max_workers=8) as pool:
				list(pool.map(lambda _: install_website_route_cache_guard(), range(32)))
			for installed, original in zip(
				(web_page.get_dynamic_web_pages, web_form.get_published_web_forms), originals, strict=True
			):
				self.assertIs(installed.__wrapped__, original)
				self.assertIs(installed.clear_cache, original.clear_cache)
				self.assertEqual(installed.ttl, original.ttl)
				self.assertIs(_guard_route_lookup(installed), installed)

	def test_cache_and_database_errors_are_not_hidden_or_retried(self):
		for source in ("cache", "database"):
			with self.subTest(source=source):
				reader = Mock(side_effect=RuntimeError("database unavailable") if source == "database" else None)

				@wraps(reader)
				def cached():
					if source == "cache":
						raise RuntimeError("cache unavailable")
					return None

				with self.assertRaisesRegex(RuntimeError, f"{source} unavailable"):
					_guard_route_lookup(cached)()
				self.assertEqual(reader.call_count, int(source == "database"))

	def test_uncached_framework_lookup_is_unchanged(self):
		def lookup():
			return []

		self.assertIs(_guard_route_lookup(lookup), lookup)
