import frappe
from frappe import _
from frappe.model.document import Document


class HRLeaveOpening(Document):
	def validate(self):
		if not self.flags.opening_service:
			frappe.throw(_("Set opening balances in Home, under HR setup."), frappe.PermissionError)

	def on_trash(self):
		frappe.throw(_("Keep this record for audit history."))
