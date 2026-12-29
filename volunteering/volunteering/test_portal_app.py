import json
from pathlib import Path

import frappe
from frappe.tests import IntegrationTestCase

from volunteering.volunteering import home_service, portal_app


class TestPortalApp(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")

	def test_worker_is_public_and_limited_to_the_portal(self):
		frappe.set_user("Guest")
		response = portal_app.service_worker()
		self.assertEqual(response.headers["Service-Worker-Allowed"], "/volunteering/")
		self.assertIn("no-store", response.headers["Cache-Control"])
		script = response.get_data(as_text=True)
		self.assertIn("Can’t reach Sevamrita", script)
		# Pages and data must never be kept on the phone.
		self.assertNotIn("caches", script)

	def test_manifest_opens_home_and_covers_every_portal_page(self):
		brand = Path(frappe.get_app_path("volunteering", "public", "brand"))
		manifest = json.loads((brand / "app.webmanifest").read_text())
		self.assertTrue(manifest["start_url"].startswith(manifest["scope"]))
		self.assertEqual(manifest["display"], "standalone")
		for icon in manifest["icons"]:
			self.assertTrue((brand / icon["src"]).is_file())

	def test_home_tells_open_pages_which_build_is_live(self):
		build = home_service.get_home_payload()["portal_build"]
		self.assertRegex(build, r"^index-.+\.js$")
		self.assertEqual(build, portal_app.current_build())
