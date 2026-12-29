import frappe
from frappe import _
from frappe.model.document import Document


class HRLeavePayout(Document):
	def validate(self):
		if not self.flags.payout_service:
			frappe.throw(_("Leave payouts are managed in Home, in the employee's Leave tab under People."), frappe.PermissionError)

	def on_trash(self):
		frappe.throw(_("Keep this record for audit history."))
