"""Private, visibility-scoped project evidence published only through approval."""

from contextlib import contextmanager
from contextvars import ContextVar

import frappe
from frappe import _
from frappe.core.doctype.file.file import File
from frappe.core.doctype.file.utils import get_safe_file_name
from frappe.utils import cint

from volunteering.volunteering import project_workspace as workspace
from volunteering.volunteering import legacy_transactions, purchase_followups
from volunteering.volunteering.expense_approval_limits_portal import REVISION_DOCTYPE, can_manage_expense_approval_limits
from volunteering.volunteering.hr_resources import PAYROLL_REVISION_DOCTYPE, is_payroll_manager

_writing = ContextVar("project_evidence_write", default=False)


@contextmanager
def writing():
	token = _writing.set(True)
	try:
		yield
	finally:
		_writing.reset(token)


def scoped(file):
	return file.attached_to_doctype in ("Project", "Project Proposal") and file.attached_to_name


def opening_proof(file):
	if file.attached_to_doctype != "Journal Entry" or not file.attached_to_name:
		return False
	from volunteering.volunteering.opening_balances_portal import MARKER

	return (frappe.db.get_value("Journal Entry", file.attached_to_name, "user_remark") or "").startswith(MARKER)


def approval_limit_proof(file):
	return file.attached_to_doctype == REVISION_DOCTYPE and bool(file.attached_to_name)


def payroll_profile_proof(file):
	return file.attached_to_doctype == PAYROLL_REVISION_DOCTYPE and bool(file.attached_to_name)


def supplier_bill_proof(file):
	return file.attached_to_doctype == purchase_followups.DOCTYPE and bool(file.attached_to_name)


def historical_bill(file):
	return file.attached_to_doctype == legacy_transactions.DOCTYPE and bool(file.attached_to_name)


def can_read(file, user=None):
	from volunteering.volunteering.collaboration import file_scoped, can_read_file
	if file_scoped(file):
		return can_read_file(file, user)
	from volunteering.volunteering.employee_bank_accounts import can_read_file, scoped_file
	from volunteering.volunteering.chart_of_accounts_portal import can_manage

	if scoped_file(file):
		return can_read_file(file, user)
	if opening_proof(file):
		return can_manage(user)
	if approval_limit_proof(file):
		return can_manage_expense_approval_limits(user)
	if payroll_profile_proof(file):
		return bool(cint(file.is_private) and is_payroll_manager(user))
	if historical_bill(file):
		return bool(cint(file.is_private) and legacy_transactions.can_access(user))
	if supplier_bill_proof(file):
		request = frappe.db.get_value(purchase_followups.DOCTYPE, file.attached_to_name, ["owner", "approver", "approved_by"], as_dict=True)
		return bool(request and purchase_followups.has_permission(request, user, ptype="read"))
	if not scoped(file):
		return True
	user = user or frappe.session.user
	if user == "Guest":
		return False
	parent = frappe.get_doc(file.attached_to_doctype, file.attached_to_name)
	if parent.doctype == "Project":
		return workspace._can_view(parent, user) and (
			file.get("project_visibility") == "Basic" or workspace.can_view_finance(parent, user)
		)
	from volunteering.volunteering.project_proposals import _readable

	if not _readable(parent, user):
		return False
	if file.get("project_visibility") == "Basic" or workspace.is_project_manager(user):
		return True
	return parent.request_kind == "New Project" or workspace.can_view_finance(
		frappe.get_doc("Project", parent.project), user
	)


def has_permission(doc, user=None, ptype=None, **kwargs):
	from volunteering.volunteering.collaboration import file_scoped
	if file_scoped(doc):
		return ptype in ("read", "select") and can_read(doc, user)
	from volunteering.volunteering.employee_bank_accounts import scoped_file

	if scoped_file(doc):
		return ptype in ("read", "select") and can_read(doc, user)
	if opening_proof(doc) or approval_limit_proof(doc) or payroll_profile_proof(doc) or supplier_bill_proof(doc) or historical_bill(doc):
		return ptype in ("read", "select", "print") and can_read(doc, user)
	if scoped(doc):
		return ptype in ("read", "select", "print") and can_read(doc, user)
	# Controllers may only deny; True = fall through to core File.has_permission.
	# Returning None is treated as deny on Frappe v16.
	return True


def validate_change(doc, method=None):
	from volunteering.volunteering.collaboration import validate_file_change
	validate_file_change(doc, method)
	previous = doc.get_doc_before_save()
	if supplier_bill_proof(doc) or (previous and supplier_bill_proof(previous)):
		if not (doc.is_new() and purchase_followups.writing_bill.get() and cint(doc.is_private)):
			frappe.throw(_("Supplier bill evidence is retained with its payment request."), frappe.PermissionError)
	if approval_limit_proof(doc) or (previous and approval_limit_proof(previous)):
		if not (doc.is_new() and doc.flags.approval_limit_attachment and cint(doc.is_private)
				and can_manage_expense_approval_limits()):
			frappe.throw(_("Supporting documents are saved with an approval limit change."), frappe.PermissionError)
	if opening_proof(doc) or (previous and opening_proof(previous)):
		from volunteering.volunteering.chart_of_accounts_portal import can_manage

		if not can_manage():
			frappe.throw(_("Only Accounts Managers may change opening-balance proof documents."), frappe.PermissionError)
		if not cint(doc.is_private):
			frappe.throw(_("Opening-balance proof documents must be stored privately."))
	if scoped(doc) or (previous and scoped(previous)):
		if not _writing.get():
			frappe.throw(
				_("Project evidence is changed through a proposal, not directly on the approved project."),
				frappe.PermissionError,
			)
		if not cint(doc.is_private):
			frappe.throw(_("Project evidence must be stored privately."))
		if doc.get("project_visibility") not in ("Basic", "Financial"):
			frappe.throw(_("Choose Basic or Financial document visibility."))


class ProjectAwareFile(File):
	def is_downloadable(self):
		if payroll_profile_proof(self) or historical_bill(self):
			return can_read(self)
		return can_read(self) and super().is_downloadable()

	def _validate_payroll_proof(self):
		previous = self.get_doc_before_save()
		if payroll_profile_proof(self) or (previous and payroll_profile_proof(previous)):
			if not (self.is_new() and self.flags.payroll_profile_attachment and cint(self.is_private)
				and is_payroll_manager()):
				frappe.throw(_("Supporting documents are retained with their payroll change."), frappe.PermissionError)
		elif self.file_url and self.file_url.startswith("/private/files/") and frappe.db.exists("File", {
			"file_url": self.file_url, "attached_to_doctype": PAYROLL_REVISION_DOCTYPE,
		}):
			frappe.throw(_("Payroll supporting documents can only be opened from payroll history."), frappe.PermissionError)

	def _validate_historical_bill(self):
		previous = self.get_doc_before_save()
		if historical_bill(self) or (previous and historical_bill(previous)):
			if not (self.is_new() and self.flags.historical_transaction_attachment and cint(self.is_private)
				and legacy_transactions.can_access()):
				frappe.throw(_("Bills are retained with their historical transaction."), frappe.PermissionError)
		elif self.file_url and self.file_url.startswith("/private/files/") and frappe.db.exists("File", {
			"file_url": self.file_url, "attached_to_doctype": legacy_transactions.DOCTYPE,
		}):
			frappe.throw(_("Historical bills can only be opened from their transaction."), frappe.PermissionError)

	def before_insert(self):
		self._validate_payroll_proof()
		self._validate_historical_bill()
		return super().before_insert()

	def validate(self):
		self._validate_payroll_proof()
		self._validate_historical_bill()
		return super().validate()

	def save_file(self, content=None, decode=False, ignore_existing_file_check=False, overwrite=False):
		from volunteering.volunteering.employee_bank_accounts import scoped_file

		bank_proof = scoped_file(self) and self.get("content")
		if not (payroll_profile_proof(self) or historical_bill(self) or bank_proof):
			return super().save_file(content, decode, ignore_existing_file_check, overwrite)
		if historical_bill(self):
			self._validate_historical_bill()
			prefix = "historical-" + frappe.generate_hash(length=16)
		elif bank_proof:
			prefix = frappe.generate_hash(length=16)
		else:
			self._validate_payroll_proof()
			prefix = f"payroll-{self.attached_to_name}"
		file_name = self.file_name
		# Prevent global content deduplication from sharing this private file with other documents.
		self.flags.ignore_duplicate_entry_error = True
		self.file_name = get_safe_file_name(f"{prefix}-{file_name}")
		try:
			result = super().save_file(content, decode, ignore_existing_file_check=True)
			self.content_hash = None
			return result
		finally:
			self.file_name = file_name

	def _delete_file_on_disk(self):
		from volunteering.volunteering.employee_bank_accounts import scoped_file

		if self.flags.defer_historical_bill_removal:
			frappe.db.after_commit.add(self._remove_committed_historical_bill)
			return
		if self.flags.historical_bill_removed:
			# Newer Frappe versions call this only after the commit.
			return self._remove_committed_historical_bill()
		# Bank proofs saved before they had their own copy keep a hash and may share the stored file.
		own_bank_proof = scoped_file(self) and not self.content_hash
		if payroll_profile_proof(self) or historical_bill(self) or own_bank_proof:
			return self.delete_file_data_content()
		return super()._delete_file_on_disk()

	def _remove_committed_historical_bill(self):
		try:
			# Savepoint rollbacks can restore the File row without clearing commit callbacks.
			if not frappe.db.exists("File", self.name):
				self.delete_file_data_content()
		except Exception:
			frappe.logger().exception("Could not remove historical bill file %s", self.name)

	def on_trash(self):
		if payroll_profile_proof(self):
			frappe.throw(_("Supporting documents are retained with their payroll change."), frappe.PermissionError)
		if not historical_bill(self):
			return super().on_trash()
		if not (self.flags.historical_transaction_attachment and legacy_transactions.can_access()):
			frappe.throw(_("Remove bills by editing their historical transaction."), frappe.PermissionError)
		self.flags.defer_historical_bill_removal = self.flags.historical_bill_removed = True
		try:
			return super().on_trash()
		finally:
			self.flags.pop("defer_historical_bill_removal", None)

	def get_content(self, encodings=None):
		from volunteering.volunteering.employee_bank_accounts import scoped_file

		from volunteering.volunteering.collaboration import file_scoped
		if (payroll_profile_proof(self) or historical_bill(self)) and not can_read(self):
			frappe.throw(_("You cannot download this private document."), frappe.PermissionError)
		if (scoped(self) or scoped_file(self) or opening_proof(self) or approval_limit_proof(self) or supplier_bill_proof(self) or file_scoped(self)) and not _writing.get() and not can_read(self):
			frappe.throw(_("You cannot download this private document."), frappe.PermissionError)
		return super().get_content(encodings)


def list_documents(doctype, name):
	return [
		row
		for row in frappe.get_all(
			"File",
			filters={"attached_to_doctype": doctype, "attached_to_name": name},
			fields=["name", "file_name", "file_url", "is_private", "project_visibility"],
		)
		if can_read(frappe.get_doc("File", row.name))
	]


def publish(doc):
	# Retain originals on the immutable request; new private attachment records
	# publish the approved evidence to current project membership.
	from frappe.utils.file_manager import save_file

	with writing():
		for row in list_documents("Project Proposal", doc.name):
			file = frappe.get_doc("File", row.name)
			created = save_file(file.file_name, file.get_content(), "Project", doc.project, is_private=1)
			created.project_visibility = file.project_visibility
			created.save(ignore_permissions=True)


def file_query(user=None):
	user = user or frappe.session.user
	from volunteering.volunteering.collaboration import _root_ids
	roots = _root_ids(user)
	chat_access = "0=1" if not roots else "cs.root_space in (" + ",".join(frappe.db.escape(value) for value in roots) + ")"
	chat_scope = f"(`tabFile`.attached_to_doctype IS NULL OR `tabFile`.attached_to_doctype != 'Collaboration Entry' OR EXISTS (SELECT 1 FROM `tabCollaboration Entry` ce JOIN `tabCollaboration Space` cs ON cs.name=ce.space WHERE ce.name=`tabFile`.attached_to_name AND ce.is_deleted=0 AND {chat_access}))" if frappe.db.table_exists("Collaboration Entry") else "1=1"
	from volunteering.volunteering.employee_bank_accounts import _is_accounts_manager
	from volunteering.volunteering.chart_of_accounts_portal import can_manage
	from volunteering.volunteering.opening_balances_portal import MARKER

	bank_scope = (
		"1=1"
		if _is_accounts_manager(user)
		else (
			f"(`tabFile`.attached_to_doctype IS NULL OR `tabFile`.attached_to_doctype != 'Employee Bank Account Request' "
			f"OR EXISTS (SELECT 1 FROM `tabEmployee Bank Account Request` b WHERE b.name=`tabFile`.attached_to_name AND b.submitted_by={frappe.db.escape(user)}))"
		)
	)
	opening_scope = (
		"1=1" if can_manage(user) else
		f"NOT (`tabFile`.attached_to_doctype='Journal Entry' AND EXISTS ("
		f"SELECT 1 FROM `tabJournal Entry` je WHERE je.name=`tabFile`.attached_to_name "
		f"AND je.user_remark LIKE {frappe.db.escape(MARKER + '%')}))"
	)
	supplier_scope = purchase_followups.permission_query(user) if frappe.db.table_exists(purchase_followups.DOCTYPE) else ""
	if supplier_scope:
		supplier_scope = f"(`tabFile`.attached_to_doctype IS NULL OR `tabFile`.attached_to_doctype != 'Supplier Payment Request' OR EXISTS (SELECT 1 FROM `tabSupplier Payment Request` WHERE `tabSupplier Payment Request`.name=`tabFile`.attached_to_name AND {supplier_scope}))"
	payroll_scope = "1=1" if is_payroll_manager(user) else (
		f"(`tabFile`.attached_to_doctype IS NULL OR `tabFile`.attached_to_doctype != {frappe.db.escape(PAYROLL_REVISION_DOCTYPE)})"
	)
	historical_scope = "1=1" if legacy_transactions.can_access(user) else (
		f"(`tabFile`.attached_to_doctype IS NULL OR `tabFile`.attached_to_doctype != {frappe.db.escape(legacy_transactions.DOCTYPE)})"
	)
	bank_scope = f"({bank_scope}) AND {chat_scope} AND {supplier_scope or '1=1'} AND {payroll_scope} AND {historical_scope}"
	if workspace.is_project_manager(user):
		return f"{bank_scope} AND {opening_scope}"
	escaped = frappe.db.escape(user)
	finance = (
		"1=1"
		if workspace._is_admin(user) or workspace.FINANCE_READ_ROLES.intersection(workspace._roles(user))
		else f"(p.owner={escaped} OR p.project_owner={escaped})"
	)
	view = (
		"1=1"
		if workspace._can_oversee(user)
		else f"(p.owner={escaped} OR p.project_owner={escaped} OR p.project_proposed_by={escaped} OR EXISTS (SELECT 1 FROM `tabProject Participant` pm WHERE pm.parent=p.name AND pm.parenttype='Project' AND pm.user={escaped}))"
	)
	return f"""{bank_scope} AND {opening_scope} AND (`tabFile`.attached_to_doctype NOT IN ('Project', 'Project Proposal') OR `tabFile`.attached_to_doctype IS NULL
	 OR (`tabFile`.attached_to_doctype='Project' AND EXISTS (SELECT 1 FROM `tabProject` p WHERE p.name=`tabFile`.attached_to_name AND {view} AND (`tabFile`.project_visibility='Basic' OR {finance})))
	 OR (`tabFile`.attached_to_doctype='Project Proposal' AND EXISTS (SELECT 1 FROM `tabProject Proposal` r WHERE r.name=`tabFile`.attached_to_name AND r.proposed_by={escaped}
	 AND (`tabFile`.project_visibility='Basic' OR r.request_kind='New Project' OR EXISTS (SELECT 1 FROM `tabProject` p WHERE p.name=r.project AND {finance})))))"""
