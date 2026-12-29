import frappe
from frappe import _
from frappe.model.document import Document


class HRRefusedLeave(Document):
	def validate(self):
		if not self.flags.refusal_service:
			frappe.throw(_("Refused leave is recorded when a request is rejected. HR can review it in Home, in the employee's Leave tab under People."), frappe.PermissionError)

	def on_trash(self):
		frappe.throw(_("Keep this record for audit history."))
