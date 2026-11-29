# Copyright (c) 2026, Vadiraj Tirtha Das and contributors
# For license information, please see license.txt

import json

import frappe
from frappe import _
from frappe.model.document import Document


class CampaignDashboardView(Document):
	def validate(self):
		try:
			columns = json.loads(self.columns or "[]")
		except ValueError:
			frappe.throw(_("Columns must be a JSON list."))
		if not isinstance(columns, list) or not all(isinstance(c, str) for c in columns):
			frappe.throw(_("Columns must be a JSON list of column keys."))
		self.columns = json.dumps(columns)
