CUSTOM_FIELDS = {
	"Company": [
		{"fieldname": "sf_home_payroll_payable", "label": "Home payroll payable account", "fieldtype": "Link", "options": "Account", "hidden": 1},
	],
	"User": [
		{
			"fieldname": "work_log_reminder_opt_in",
			"label": "Morning Work Log Reminder",
			"fieldtype": "Check",
			"insert_after": "email",
			"default": "1",
			"description": "Email me when yesterday's Daily Work Log is still missing (paid staff).",
		}
	],
	"Leave Application": [
		{"fieldname": "sf_medical_certificate", "label": "Private supporting certificate", "fieldtype": "Attach", "read_only": 1},
		{"fieldname": "sf_manager_notified_on", "label": "Manager informed on", "fieldtype": "Date"},
		{"fieldname": "sf_childbirth_date", "label": "Expected or actual childbirth date", "fieldtype": "Date"},
		{"fieldname": "sf_parental_case", "label": "Parental leave case", "fieldtype": "Select", "options": "\nBirth\nTwo or more surviving children\nAdoption or commissioning"},
		{"fieldname": "sf_eligibility_verified_by", "label": "Eligibility verified by HR", "fieldtype": "Link", "options": "User", "read_only": 1},
		{"fieldname": "sf_eligibility_reason", "label": "Eligibility verification notes", "fieldtype": "Small Text", "read_only": 1},
		{"fieldname": "sf_policy_revision", "label": "HR policy", "fieldtype": "Link", "options": "HR Policy Revision", "read_only": 1, "no_copy": 1},
		{"fieldname": "sf_decision_reason", "label": "Decision reason", "fieldtype": "Small Text", "read_only": 1, "no_copy": 1},
		{"fieldname": "sf_request_key", "label": "Portal request reference", "fieldtype": "Data", "hidden": 1, "no_copy": 1},
		{"fieldname": "sf_request_fingerprint", "label": "Request fingerprint", "fieldtype": "Data", "hidden": 1, "no_copy": 1},
		{"fieldname": "hr_exception_reason", "label": "HR exception reason", "fieldtype": "Small Text", "insert_after": "description"},
		{"fieldname": "hr_exception_by", "label": "HR exception authorised by", "fieldtype": "Link", "options": "User", "read_only": 1},
		{"fieldname": "hr_exception_on", "label": "HR exception authorised on", "fieldtype": "Datetime", "read_only": 1},
		{
			"fieldname": "leave_category",
			"label": "Leave Category",
			"fieldtype": "Select",
			"options": "Normal\nEmergency\nMedical",
			"insert_after": "leave_type",
			"reqd": 1,
			"default": "Normal",
			"in_list_view": 1,
		}
	],
	"Salary Slip": [
		{"fieldname":"sf_employer_pf", "label":"Employer PF contribution", "fieldtype":"Currency", "read_only":1},
		{"fieldname":"sf_payroll_policy", "label":"Payroll policy revision", "fieldtype":"Link", "options":"HR Policy Revision", "read_only":1},
	],
	"Salary Detail": [
		{"fieldname": "sf_payroll_profile_row", "label": "From employee payroll profile", "fieldtype": "Check", "hidden": 1, "read_only": 1},
	],
	"Attendance": [
		{
			"fieldname": "custom_regularized",
			"label": "Regularized",
			"fieldtype": "Check",
			"insert_after": "status",
			"read_only": 1,
			"description": "Set when attendance was adjusted via Attendance Regularization Request",
		}
	],
	"Leave Allocation": [
		{"fieldname": "sf_managed_policy", "label": "Managed HR accrual", "fieldtype": "Check", "read_only": 1},
		{"fieldname": "sf_policy_revision", "label": "HR policy", "fieldtype": "Link", "options": "HR Policy Revision", "read_only": 1},
	],
	"Leave Adjustment": [
		{"fieldname": "sf_policy_posting", "label": "HR policy posting", "fieldtype": "Link", "options": "HR Leave Posting", "read_only": 1},
	],
	"Daily Work Log": [
		{"fieldname": "hr_exception_reason", "label": "HR exception reason", "fieldtype": "Small Text"},
		{"fieldname": "hr_exception_by", "label": "HR exception authorised by", "fieldtype": "Link", "options": "User", "read_only": 1},
		{"fieldname": "hr_exception_on", "label": "HR exception authorised on", "fieldtype": "Datetime", "read_only": 1},
	],
}

_SPEND_GUIDE_HTML = (
	'<p><a href="/help/accounts/how-to-spend" target="_blank">How to spend guide</a> · '
	'<a href="/help/accounts/tally-to-erpnext" target="_blank">Accounts: Tally → ERPNext</a> · '
	'<a href="/help/hr/home" target="_blank">HR guide</a></p>'
)

_PENDING_STATES_DEPENDS = (
	"eval:doc.escalation_reason || "
	"['Pending Approval', 'Pending Department Head', 'Pending Accounts Review', "
	"'Pending Board Member', 'Pending Board Chair'].includes(doc.workflow_state)"
)

_BUDGET_REASON_DEPENDS = "eval:doc.budget_override_reason || doc.workflow_state=='Pending Approval'"

_VENDOR_REASON_DEPENDS = "eval:doc.vendor_override_reason || doc.is_emergency"


def _approval_routing_fields(
	insert_after_anchor, emergency_label="Emergency Purchase", include_emergency=True
):
	"""Shared Approval tab + Exceptions + Budget sections for EC / PO / EA."""
	fields = [
		{
			"fieldname": "approval_routing_tab",
			"fieldtype": "Section Break",
			"label": "Approval & Routing",
			"insert_after": insert_after_anchor,
			"collapsible": 1,
		},
		{
			"fieldname": "approval_level",
			"label": "Approval Level",
			"fieldtype": "Int",
			"insert_after": "approval_routing_tab",
			"read_only": 1,
			"hidden": 1,
		},
		{
			"fieldname": "pending_approver",
			"label": "Pending Approver",
			"fieldtype": "Link",
			"options": "User",
			"insert_after": "approval_level",
			"read_only": 1,
			"depends_on": _PENDING_STATES_DEPENDS,
			"ignore_user_permissions": 1,
		},
		{
			"fieldname": "escalation_reason",
			"label": "Escalation Reason",
			"fieldtype": "Small Text",
			"insert_after": "pending_approver",
			"depends_on": _PENDING_STATES_DEPENDS,
			"read_only": 1,
		},
		{
			"fieldname": "exceptions_section",
			"fieldtype": "Section Break",
			"label": "Exceptions",
			"insert_after": "escalation_reason",
			"collapsible": 1,
			"collapsed": 1,
		},
	]
	budget_after = "exceptions_section"
	if include_emergency:
		fields.append(
			{
				"fieldname": "is_emergency",
				"label": emergency_label,
				"fieldtype": "Check",
				"insert_after": "exceptions_section",
				"default": "0",
			}
		)
		budget_after = "is_emergency"
	fields.extend(
		[
			{
				"fieldname": "budget_section",
				"fieldtype": "Section Break",
				"label": "Budget Exceedance",
				"insert_after": budget_after,
				"collapsible": 1,
				"collapsed": 1,
				"depends_on": _BUDGET_REASON_DEPENDS,
			},
			{
				"fieldname": "budget_override_reason",
				"label": "Budget Exceedance Reason",
				"fieldtype": "Small Text",
				"insert_after": "budget_section",
				"description": (
					"Required when an authorised override approves spending above a strict "
					"Project or Expense Account budget."
				),
				"depends_on": _BUDGET_REASON_DEPENDS,
			},
		]
	)
	return fields


ACCOUNTING_CUSTOM_FIELDS = {
	"Department": [
		{
			"fieldname": "department_head",
			"label": "Department Head",
			"fieldtype": "Link",
			"options": "User",
			"insert_after": "department_name",
		}
	],
	"Expense Claim": [
        {"fieldname": "withdrawn_by", "label": "Withdrawn by", "fieldtype": "Link", "options": "User", "read_only": 1, "no_copy": 1, "insert_after": "remark"},
        {"fieldname": "withdrawn_on", "label": "Withdrawn on", "fieldtype": "Datetime", "read_only": 1, "no_copy": 1, "insert_after": "withdrawn_by"},
        {"fieldname": "withdrawal_reason", "label": "Withdrawal reason", "fieldtype": "Small Text", "read_only": 1, "no_copy": 1, "insert_after": "withdrawn_on"},
		*_approval_routing_fields("expense_approver", emergency_label="Emergency Expense"),
		{
			"fieldname": "expense_submission_id",
			"label": "Expense Submission ID",
			"fieldtype": "Data",
			"insert_after": "expense_approver",
			"read_only": 1,
			"hidden": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "expense_submission_total",
			"label": "Original Submission Total",
			"fieldtype": "Currency",
			"insert_after": "expense_submission_id",
			"read_only": 1,
			"hidden": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "emergency_date",
			"label": "Emergency Date",
			"fieldtype": "Date",
			"insert_after": "is_emergency",
			"depends_on": "eval:doc.is_emergency",
		},
		{
			"fieldname": "emergency_reason",
			"label": "Emergency Reason",
			"fieldtype": "Small Text",
			"insert_after": "emergency_date",
			"depends_on": "eval:doc.is_emergency",
			"description": (
				"Explain the emergency and why the normal prior-purchase process could not be followed."
			),
		},
		{
			"fieldname": "vendor_override_reason",
			"label": "Vendor Payment Override Reason",
			"fieldtype": "Small Text",
			"insert_after": "emergency_reason",
			"depends_on": _VENDOR_REASON_DEPENDS,
			"description": "Historical reason for a reimbursement exception.",
		},
		{
			"fieldname": "reimbursement_section",
			"fieldtype": "Section Break",
			"label": "Reimbursement Source",
			"insert_after": "vendor_override_reason",
			"collapsible": 1,
		},
		{
			"fieldname": "reimbursement_source",
			"label": "Reimbursement Source",
			"fieldtype": "Select",
			"options": "Out of Pocket\nManager Advance",
			"insert_after": "reimbursement_section",
			"default": "Out of Pocket",
			"hidden": 1,
			"description": (
				"Manager Advance: settle from your reporting manager's paid advance "
				"after approval (no bank reimbursement to you). "
				"Not available when you already have your own unsettled paid advance."
			),
		},
		{
			"fieldname": "manager_float_holder",
			"label": "Manager",
			"fieldtype": "Link",
			"options": "Employee",
			"insert_after": "reimbursement_source",
			"read_only": 1,
			"depends_on": "eval:doc.reimbursement_source=='Manager Advance'",
			"ignore_user_permissions": 1,
		},
		{
			"fieldname": "manager_float_advance",
			"label": "Manager's Advance",
			"fieldtype": "Link",
			"options": "Employee Advance",
			"insert_after": "manager_float_holder",
			"read_only": 1,
			"depends_on": "eval:doc.reimbursement_source=='Manager Advance'",
			"ignore_user_permissions": 1,
			"description": (
				"Suggested from your manager's paid advances with residual. "
				"Final settlement may use a different advance if the claim amount requires it."
			),
		},
		{
			"fieldname": "spend_guide_section",
			"fieldtype": "Section Break",
			"label": "Spend Guide",
			"insert_after": "approval_status",
			"collapsible": 1,
			"collapsed": 1,
		},
		{
			"fieldname": "spend_guide_html",
			"label": "Spend Guide",
			"fieldtype": "HTML",
			"insert_after": "spend_guide_section",
			"options": _SPEND_GUIDE_HTML,
		},
		{
			"fieldname": "receipt_review_section",
			"fieldtype": "Section Break",
			"label": "Receipt Review",
			"insert_after": "spend_guide_html",
			"collapsible": 1,
			"collapsed": 0,
			"depends_on": "eval:doc.workflow_state && doc.workflow_state!='Draft'",
		},
		{
			"fieldname": "receipt_review_status",
			"label": "Receipt Review Status",
			"fieldtype": "Select",
			"options": "Not Submitted\nPending Review\nVerified\nCorrection Required",
			"insert_after": "receipt_review_section",
			"default": "Not Submitted",
			"read_only": 1,
			"in_list_view": 1,
			"in_standard_filter": 1,
		},
		{
			"fieldname": "receipt_reviewed_by",
			"label": "Reviewed By",
			"fieldtype": "Link",
			"options": "User",
			"insert_after": "receipt_review_status",
			"read_only": 1,
			"ignore_user_permissions": 1,
		},
		{
			"fieldname": "receipt_reviewed_on",
			"label": "Reviewed On",
			"fieldtype": "Datetime",
			"insert_after": "receipt_reviewed_by",
			"read_only": 1,
		},
		{
			"fieldname": "receipt_review_notes",
			"label": "Receipt Review Notes",
			"fieldtype": "Small Text",
			"insert_after": "receipt_reviewed_on",
			"read_only": 1,
		},
		{
			"fieldname": "receipt_review_checklist",
			"label": "Legacy Audit Checklist Result",
			"fieldtype": "Small Text",
			"insert_after": "receipt_review_notes",
			"read_only": 1,
			"hidden": 1,
		},
		{
			"fieldname": "reviewed_attachments",
			"label": "Reviewed Attachments (Audit Snapshot)",
			"fieldtype": "Long Text",
			"insert_after": "receipt_review_checklist",
			"read_only": 1,
			"hidden": 1,
			"description": "Immutable names and hashes of the files covered by the review.",
		},
		{
			"fieldname": "account_classification_section",
			"fieldtype": "Section Break",
			"label": "Accounts Classification",
			"insert_after": "reviewed_attachments",
			"hidden": 1,
		},
		{
			"fieldname": "account_classification_status",
			"label": "Account Classification Status",
			"fieldtype": "Select",
			"options": "Not Started\nPending\nComplete",
			"default": "Not Started",
			"insert_after": "account_classification_section",
			"read_only": 1,
			"hidden": 1,
		},
		{
			"fieldname": "account_classified_by",
			"label": "Classified By",
			"fieldtype": "Link",
			"options": "User",
			"insert_after": "account_classification_status",
			"read_only": 1,
			"hidden": 1,
			"ignore_user_permissions": 1,
		},
		{
			"fieldname": "account_classified_on",
			"label": "Classified On",
			"fieldtype": "Datetime",
			"insert_after": "account_classified_by",
			"read_only": 1,
			"hidden": 1,
		},
		{
			"fieldname": "account_classification_note",
			"label": "Accounts Note",
			"fieldtype": "Small Text",
			"insert_after": "account_classified_on",
			"read_only": 1,
			"hidden": 1,
		},
		{
			"fieldname": "account_allocations",
			"label": "Account Allocations",
			"fieldtype": "Table",
			"options": "Expense Claim Account Allocation",
			"insert_after": "account_classification_note",
			"read_only": 1,
			"hidden": 1,
		},
	],
	"Expense Claim Detail": [
		{
			"fieldname": "item_name",
			"label": "Item Name",
			"fieldtype": "Data",
			"insert_after": "description",
		},
		{
			"fieldname": "project_expense_account",
			"label": "Project Expense Category",
			"fieldtype": "Autocomplete",
			"insert_after": "column_break_2",
			"reqd": 1,
			"in_list_view": 1,
			"print_width": "180px",
			"width": "200px",
			"description": (
				"Choose an approved employee-facing expense label for the selected Project. "
				"Its ledger account is assigned separately by an Accounts Manager."
			),
		},
		{
			"fieldname": "supplier_name",
			"label": "Supplier / Payee",
			"fieldtype": "Data",
			"insert_after": "item_name",
			"in_list_view": 1,
		},
		{
			"fieldname": "supplier_invoice_number",
			"label": "Receipt / Invoice Number",
			"fieldtype": "Data",
			"insert_after": "supplier_name",
		},
		{
			"fieldname": "receipt_attachment",
			"label": "Receipt Evidence",
			"fieldtype": "Attach",
			"insert_after": "supplier_invoice_number",
			"read_only": 1,
			"description": "Private evidence uploaded for this expense item through the employee portal.",
		},
	],
	"Purchase Order": [
		{
			"fieldname": "home_purchase_supplier_details",
			"label": "Supplier proposed in Home",
			"fieldtype": "Code", "options": "JSON", "insert_after": "supplier",
			"hidden": 1, "read_only": 1, "no_copy": 1,
		},
		{
			"fieldname": "party_account_currency",
			"label": "Supplier account currency",
			"fieldtype": "Link", "options": "Currency",
			"read_only": 1, "hidden": 1, "insert_after": "currency",
			"description": "Resolved by Home purchasing so employees do not need ledger read permission.",
		},
		{
			"fieldname": "home_purchase_request_key",
			"label": "Home purchase request key",
			"fieldtype": "Data",
			"unique": 1,
			"read_only": 1,
			"hidden": 1,
			"no_copy": 1,
			"insert_after": "project",
		},
		{
			"fieldname": "department",
			"label": "Department",
			"fieldtype": "Link",
			"options": "Department",
			"insert_after": "project",
		},
		*_approval_routing_fields("department"),
		{
			"fieldname": "spend_guide_section",
			"fieldtype": "Section Break",
			"label": "Spend Guide",
			"insert_after": "transaction_date",
			"collapsible": 1,
			"collapsed": 1,
		},
		{
			"fieldname": "spend_guide_html",
			"label": "Spend Guide",
			"fieldtype": "HTML",
			"insert_after": "spend_guide_section",
			"options": _SPEND_GUIDE_HTML,
		},
	],
	"Supplier": [
		{
			"fieldname": "home_purchase_supplier_pan",
			"label": "Supplier PAN", "fieldtype": "Data", "insert_after": "tax_id",
			"hidden": 1, "read_only": 1, "search_index": 1,
		},
	],
	"Purchase Invoice": [
		{
			"fieldname": "home_purchase_tax_breakup",
			"label": "Home purchase tax breakup",
			"fieldtype": "Code", "options": "JSON",
			"read_only": 1, "hidden": 1, "no_copy": 1, "permlevel": 1,
			"description": "Accounts-only record of non-recoverable tax included in gross purchase costs; does not create input tax credit.",
		},
		{
			"fieldname": "department",
			"label": "Department",
			"fieldtype": "Link",
			"options": "Department",
			"insert_after": "project",
		},
	],
	"Employee Advance": [
		{
			"fieldname": "project",
			"label": "Project",
			"fieldtype": "Link",
			"options": "Project",
			"insert_after": "department",
			"reqd": 0,
			"hidden": 1,
			"description": "Auto-set for budget tracking; hidden from employees.",
		},
		{
			"fieldname": "intended_project",
			"label": "Intended Project",
			"fieldtype": "Link",
			"options": "Project",
			"insert_after": "project",
			"reqd": 0,
			"description": (
				"Informational project for which the advance is requested. "
				"The advance itself does not consume project budget."
			),
		},
		{
			"fieldname": "required_by_date",
			"label": "Required By",
			"fieldtype": "Date",
			"insert_after": "intended_project",
		},
		{
			"fieldname": "expected_settlement_date",
			"label": "Expected Settlement Date",
			"fieldtype": "Date",
			"insert_after": "required_by_date",
			"hidden": 1,
		},
		{
			"fieldname": "advance_use",
			"label": "Advance Use",
			"fieldtype": "Select",
			"options": "My expenses\nTeam expenses",
			"default": "My expenses",
			"hidden": 1,
			"insert_after": "expected_settlement_date",
		},
		{
			"fieldname": "advance_additional_note",
			"label": "Additional Note",
			"fieldtype": "Small Text",
			"insert_after": "advance_use",
		},
		{
			"fieldname": "advance_supporting_document",
			"label": "Budget document / supporting document",
			"fieldtype": "Attach",
			"insert_after": "advance_additional_note",
		},
		*_approval_routing_fields("return_amount", include_emergency=False),
		{
			"fieldname": "spend_guide_section",
			"fieldtype": "Section Break",
			"label": "Spend Guide",
			"insert_after": "purpose",
			"collapsible": 1,
			"collapsed": 1,
		},
		{
			"fieldname": "spend_guide_html",
			"label": "Spend Guide",
			"fieldtype": "HTML",
			"insert_after": "spend_guide_section",
			"options": _SPEND_GUIDE_HTML,
		},
	],
	"Project": [
		{
			"fieldname": "parent_campaign",
			"label": "Parent Campaign",
			"fieldtype": "Link",
			"options": "Project",
			"insert_after": "project_type",
			"depends_on": "eval:doc.project_type=='Event'",
		},
		{
			"fieldname": "budget_status",
			"label": "Budget Status",
			"fieldtype": "Select",
			"options": "Active\nExhausted\nClosed",
			"default": "Active",
			"insert_after": "parent_campaign",
			"in_standard_filter": 1,
		},
		{
			"fieldname": "project_budget_controls_section",
			"fieldtype": "Section Break",
			"label": "Project Budget Controls",
			"insert_after": "cost_center",
			"collapsible": 1,
			"collapsed": 0,
		},
		{
			"fieldname": "project_budget_control",
			"label": "Overall Project Budget Control",
			"fieldtype": "Select",
			"options": "No Control\nWarn Only\nStrict",
			"default": "No Control",
			"reqd": 1,
			"insert_after": "project_budget_controls_section",
			"description": (
				"No Control tracks only; Warn Only allows overruns with a warning; "
				"Strict requires an authorised override."
			),
		},
		{
			"fieldname": "total_approved_budget",
			"label": "Total Approved Budget",
			"fieldtype": "Currency",
			"non_negative": 1,
			"insert_after": "project_budget_control",
			"description": "Independent ceiling for all committed spending on this Project.",
		},
		{
			"fieldname": "account_budget_control",
			"label": "Expense Category Budget Control",
			"fieldtype": "Select",
			"options": "No Control\nWarn Only\nStrict",
			"default": "No Control",
			"reqd": 1,
			"insert_after": "total_approved_budget",
			"description": "Controls each approved expense break up allocation independently.",
		},
		{
			"fieldname": "account_budgets",
			"label": "Expense Break Up",
			"fieldtype": "Table",
			"options": "Project Account Budget",
			"insert_after": "account_budget_control",
			"description": (
				"Define the project's plain-language expense break up and the budget for each label. "
				"Accounts Managers map approved labels to ledger accounts separately."
			),
		},
		{
			"fieldname": "expense_account_mappings",
			"label": "Expense Account Suggestions",
			"fieldtype": "Table",
			"options": "Project Expense Account Mapping",
			"insert_after": "account_budgets",
			"hidden": 1,
		},
		{
			"fieldname": "budget_period",
			"label": "Budget Period",
			"fieldtype": "Select",
			"options": "Whole project\nMonthly\nQuarterly\nYearly\nCustom",
			"default": "Whole project",
			"insert_after": "expense_account_mappings",
			"read_only": 1,
			"description": "Chosen in Home → Projects. Monthly, quarterly and yearly periods follow April to March.",
		},
		{
			"fieldname": "period_budgets",
			"label": "Budget by Period",
			"fieldtype": "Table",
			"options": "Project Period Budget",
			"insert_after": "budget_period",
			"read_only": 1,
			"depends_on": "eval:doc.budget_period && doc.budget_period!='Whole project'",
		},
		{
			"fieldname": "department_budgets_section",
			"fieldtype": "Section Break",
			"label": "Department Budgets",
			"insert_after": "account_budgets",
			"collapsible": 1,
			"collapsed": 0,
			"hidden": 1,
		},
		{
			"fieldname": "department_budgets",
			"label": "Department Budgets",
			"fieldtype": "Table",
			"options": "Project Department Budget",
			"insert_after": "department_budgets_section",
			"hidden": 1,
		},
	],
	"Payment Entry": [
		{
			"fieldname": "is_cash_payment",
			"label": "Cash Payment",
			"fieldtype": "Check",
			"insert_after": "mode_of_payment",
			"read_only": 1,
			"default": "0",
		},
	],
}

# Budget section follows vendor override on Expense Claim
for _doctype in ("Purchase Receipt", "Purchase Invoice", "Payment Entry"):
	ACCOUNTING_CUSTOM_FIELDS.setdefault(_doctype, []).append({
		"fieldname": "home_purchase_request_key", "label": "Home purchase request key",
		"fieldtype": "Data", "unique": 1, "read_only": 1, "hidden": 1, "no_copy": 1,
	})

ACCOUNTING_CUSTOM_FIELDS["Purchase Receipt"].append({
	"fieldname": "home_supplier_bill_submission", "label": "Supplier bill sent to Accounts",
	"fieldtype": "Small Text", "read_only": 1, "hidden": 1, "no_copy": 1,
})

ACCOUNTING_CUSTOM_FIELDS["Purchase Order"].append({
	"fieldname": "home_supplier_payment_review_required", "label": "Supplier payment review required",
	"fieldtype": "Check", "read_only": 1, "hidden": 1, "no_copy": 1,
})

for _doctype in ("Purchase Order Item", "Purchase Receipt Item", "Purchase Invoice Item"):
	ACCOUNTING_CUSTOM_FIELDS.setdefault(_doctype, []).append({
		"fieldname": "home_purchase_item_reference", "label": "Requested item code",
		"fieldtype": "Data", "length": 100, "insert_after": "description", "read_only": 1,
	})

ACCOUNTING_CUSTOM_FIELDS["Purchase Order Item"].extend([
	{
		"fieldname": "home_purchase_unit_price_before_tax", "label": "Quoted unit price before tax",
		"fieldtype": "Currency", "precision": "2", "insert_after": "rate", "read_only": 1,
	},
	{
		"fieldname": "home_purchase_tax_percent", "label": "Quoted tax percentage",
		"fieldtype": "Percent", "precision": "2", "insert_after": "home_purchase_unit_price_before_tax", "read_only": 1,
	},
])

for _field in ACCOUNTING_CUSTOM_FIELDS["Expense Claim"]:
	if _field.get("fieldname") == "budget_section":
		_field["insert_after"] = "vendor_override_reason"
	if _field.get("fieldname") == "is_emergency":
		_field["hidden"] = 1
