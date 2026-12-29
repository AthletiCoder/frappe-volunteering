app_name = "volunteering"
app_title = "Volunteering"
app_publisher = "Vadiraj Tirtha Das"
app_description = "To track volunteers, their activities and donations"
app_email = "varun@sevamrita.org"
app_license = "mit"

# Apps
# ------------------

required_apps = ["hrms"]

# Shown on /apps; also used as default landing when set as User/System default_app
add_to_apps_screen = [
	{
		"name": "volunteering",
		"logo": "/assets/frappe/images/frappe-favicon.svg",
		"title": "Sevamrita",
		"route": "/volunteering/home",
		"has_permission": "volunteering.volunteering.home_access.check_app_permission",
	}
]

# Base site URL → staff Home (login required by the volunteering page)
website_redirects = [
	{"source": "/", "target": "/volunteering/home"},
]

# All authenticated accounts land on Home after login. Explicit login redirect
# targets may still take precedence; the Desk root has a client-side fallback.
on_session_creation = [
	"volunteering.volunteering.home_access.set_staff_login_home",
	"volunteering.volunteering.session_csrf.mark_new_session",
]
on_login = "volunteering.volunteering.login_session.install_session_metadata_isolation"
get_website_user_home_page = "volunteering.volunteering.home_access.get_staff_home_page"

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
app_include_js = [
	"/assets/volunteering/js/form_shell_v10.js",
	"/assets/volunteering/js/home_redirect.js",
]

# Website route for Frappe UI SPA (falls back to Desk pages if not built)
website_route_rules = [
	{"from_route": "/sf-tasks", "to_route": "sf_tasks"},
	{"from_route": "/sf-tasks/<path:app_path>", "to_route": "sf_tasks"},
	# Signing in stays inside the installed portal.
	{"from_route": "/volunteering/login", "to_route": "login"},
	{"from_route": "/volunteering/<path:app_path>", "to_route": "volunteering"},
	{"from_route": "/volunteering", "to_route": "volunteering"},
]

# include js, css files in header of web template
# Brand styling for Frappe's own web pages (login). Rules are scoped to those pages.
web_include_css = "/assets/volunteering/css/brand_web.css"
# web_include_js = "/assets/volunteering/js/volunteering.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "volunteering/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
doctype_list_js = {
	"Participation": [
		"volunteering/doctype/participation/participation_list.js",
	],
	"De Addiction Pledge": [
		"volunteering/doctype/de_addiction_pledge/de_addiction_pledge_list.js",
	],
}
doctype_js = {
	"Employee": "volunteering/doctype/daily_work_log/employee_daily_work_log.js",
	"Leave Application": "public/js/leave_application.js",
	"Attendance Request": "public/js/attendance_request.js",
	"Expense Claim": "public/js/accounting_forms.js",
	"Purchase Order": "public/js/accounting_forms.js",
	"Employee Advance": "public/js/accounting_forms.js",
	"Purchase Invoice": "public/js/purchase_invoice.js",
	"Project": "public/js/project.js",
}

# Keep the standard HRMS Expense Claim controller while replacing its automatic
# Expense Claim Type → Account mapping with a Project-scoped account selector.
override_doctype_class = {
	"Salary Slip": "volunteering.volunteering.overrides.salary_slip.SevamritaSalarySlip",
	"Leave Application": "volunteering.volunteering.overrides.leave_application.SevamritaLeaveApplication",
	"Leave Adjustment": "volunteering.volunteering.overrides.leave_adjustment.SevamritaLeaveAdjustment",
	"Project": "volunteering.volunteering.overrides.project.VolunteeringProject",
	"File": "volunteering.volunteering.project_documents.ProjectAwareFile",
	"Expense Claim": "volunteering.volunteering.overrides.expense_claim.VolunteeringExpenseClaim",
}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "volunteering/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "volunteering.utils.jinja_methods",
# 	"filters": "volunteering.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "volunteering.install.before_install"
# after_install = "volunteering.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "volunteering.uninstall.before_uninstall"
# after_uninstall = "volunteering.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "volunteering.utils.before_app_install"
# after_app_install = "volunteering.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "volunteering.utils.before_app_uninstall"
# after_app_uninstall = "volunteering.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "volunteering.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# Permission Query Conditions
# This restricts which records appear in List View/Search
permission_query_conditions = {
	"Supplier Payment Request": "volunteering.volunteering.purchase_followups.permission_query",
	"Collaboration Space": "volunteering.volunteering.collaboration.space_query",
	"Collaboration Entry": "volunteering.volunteering.collaboration.entry_query",
	"Collaboration Item": "volunteering.volunteering.collaboration.item_query",
	"Collaboration Member": "volunteering.volunteering.collaboration.member_query",
	"Collaboration Read State": "volunteering.volunteering.collaboration.read_query",
	"Employee Bank Account Request": "volunteering.volunteering.employee_bank_accounts.get_permission_query_conditions",
	"Project Proposal": "volunteering.volunteering.project_proposals.get_permission_query_conditions",
	"Project Budget Revision": "volunteering.volunteering.overrides.project.revision_query",
	"File": "volunteering.volunteering.project_documents.file_query",
	"Project": "volunteering.volunteering.project_workspace.get_permission_query_conditions",
	"Volunteer": "volunteering.volunteering.volunteer_permissions.get_permission_query_conditions",
	"Participation": "volunteering.volunteering.participation_permissions.get_permission_query_conditions",
	"Reciprocation": "volunteering.volunteering.reciprocation_permissions.get_permission_query_conditions",
	"Daily Work Log": "volunteering.volunteering.daily_work_log_permissions.get_permission_query_conditions",
	"Expense Claim": "volunteering.volunteering.expense_claim_permissions.get_permission_query_conditions",
	"Employee Advance": "volunteering.volunteering.employee_advance_permissions.get_permission_query_conditions",
	"Manager Note": "volunteering.volunteering.manager_note_permissions.get_permission_query_conditions",
	"Attendance Request": "volunteering.volunteering.attendance_request_permissions.get_permission_query_conditions",
	"Attendance": "volunteering.volunteering.attendance_permissions.get_permission_query_conditions",
}

# Override "Has Permission" logic for specific row-level updates
has_permission = {
	"Supplier Payment Request": "volunteering.volunteering.purchase_followups.has_permission",
	"Collaboration Space": "volunteering.volunteering.collaboration.has_permission",
	"Collaboration Entry": "volunteering.volunteering.collaboration.has_permission",
	"Collaboration Item": "volunteering.volunteering.collaboration.has_permission",
	"Collaboration Member": "volunteering.volunteering.collaboration.has_permission",
	"Collaboration Read State": "volunteering.volunteering.collaboration.has_permission",
	"Employee Bank Account Request": "volunteering.volunteering.employee_bank_accounts.has_permission",
	"Project Proposal": "volunteering.volunteering.project_proposals.has_permission",
	"Project Budget Revision": "volunteering.volunteering.overrides.project.revision_permission",
	"File": "volunteering.volunteering.project_documents.has_permission",
	"Project": "volunteering.volunteering.project_workspace.has_permission",
	"Volunteer": "volunteering.volunteering.volunteer_permissions.has_permission",
	"Daily Work Log": "volunteering.volunteering.daily_work_log_permissions.has_permission",
	"Expense Claim": "volunteering.volunteering.expense_claim_permissions.has_permission",
	"Employee Advance": "volunteering.volunteering.employee_advance_permissions.has_permission",
	"Manager Note": "volunteering.volunteering.manager_note_permissions.has_permission",
	"Attendance Request": "volunteering.volunteering.attendance_request_permissions.has_permission",
	"Attendance": "volunteering.volunteering.attendance_permissions.has_permission",
}

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
	"Collaboration Entry": {"after_insert": ["volunteering.volunteering.collaboration_push.queue_entry", "volunteering.volunteering.tasks_web_push.queue_entry"]},
	"Address": {
		"before_insert": "volunteering.volunteering.office_addresses.validate_office_address_mutation",
		"before_save": "volunteering.volunteering.office_addresses.validate_office_address_mutation",
		"on_trash": "volunteering.volunteering.office_addresses.validate_office_address_mutation",
	},
	"Bank Account": {
		"before_save": "volunteering.volunteering.employee_bank_accounts.validate_employee_bank_account_change",
		"on_trash": "volunteering.volunteering.employee_bank_accounts.validate_employee_bank_account_change",
	},
	"DocShare": {
		"validate": [
			"volunteering.volunteering.project_workspace.validate_project_share",
			"volunteering.volunteering.employee_bank_accounts.validate_bank_share",
		],
	},
	"Purchase Invoice": {
		"before_save": [
			"volunteering.volunteering.accounting_controls.set_cost_center_from_project",
			"volunteering.volunteering.accounting_controls.validate_project_has_cost_center",
			"volunteering.volunteering.accounting_controls.assign_department_from_owner",
			"volunteering.volunteering.budget_service.validate_budget_on_save",
		],
		"before_submit": "volunteering.volunteering.accounting_controls.validate_purchase_invoice_po_chain",
	},
	"Expense Claim": {
		"before_validate": [
			"volunteering.volunteering.accounting_controls.ensure_expense_claim_accounts",
			"volunteering.volunteering.expense_claim_withdrawal.validate_closed_claim",
			"volunteering.volunteering.expense_claim_portal.validate_expense_submission_integrity",
		],
		"before_save": [
			"volunteering.volunteering.project_workspace.validate_project_claim_access",
			"volunteering.volunteering.expense_claim_permissions.validate_expense_claim_employee_self_only",
			"volunteering.volunteering.accounting_controls.validate_project_required",
			"volunteering.volunteering.accounting_controls.set_cost_center_from_project",
			"volunteering.volunteering.accounting_controls.validate_project_has_cost_center",
			"volunteering.volunteering.accounting_controls.assign_department_from_employee",
			"volunteering.volunteering.receipt_review.prepare_receipt_review_on_save",
			"volunteering.volunteering.approval_routing.before_accounting_document_save",
			"volunteering.volunteering.expense_account_classification.prepare_account_classification",
			"volunteering.volunteering.receipt_review.validate_verified_receipts",
			"volunteering.volunteering.budget_service.validate_budget_on_save",
			"volunteering.volunteering.spend_controls.validate_spend_controls",
			"volunteering.volunteering.manager_float_service.validate_manager_float_expense_claim",
		],
		# Approve sets docstatus=1 and calls submit() (skips before_save) — re-check budget here.
		"before_submit": [
			"volunteering.volunteering.expense_claim_withdrawal.validate_closed_claim",
			"volunteering.volunteering.expense_claim_portal.validate_expense_submission_integrity",
			"volunteering.volunteering.project_workspace.validate_project_claim_access",
			"volunteering.volunteering.accounting_controls.validate_project_required",
			"volunteering.volunteering.accounting_controls.set_cost_center_from_project",
			"volunteering.volunteering.receipt_review.validate_verified_receipts",
			"volunteering.volunteering.expense_account_classification.validate_account_classification_before_submit",
			"volunteering.volunteering.approval_routing.sync_expense_claim_approval_status_before_submit",
			"volunteering.volunteering.approval_routing.before_accounting_document_submit",
			"volunteering.volunteering.budget_service.validate_budget_on_save",
		],
		"on_submit": "volunteering.volunteering.manager_float_service.settle_manager_float_expense_claim_on_submit",
		"on_update": [
			"volunteering.volunteering.approval_routing.on_accounting_workflow_state_change",
			"volunteering.volunteering.project_expense_accounts.add_account_change_audit_comment",
		],
	},
	"File": {
		"validate": [
			"volunteering.volunteering.project_documents.validate_change",
			"volunteering.volunteering.employee_bank_accounts.validate_bank_proof_change",
		],
		"before_insert": ["volunteering.volunteering.receipt_review.validate_receipt_file_change", "volunteering.volunteering.project_documents.validate_change"],
		"after_insert": "volunteering.volunteering.receipt_review.reset_review_after_file_change",
		"on_trash": [
			"volunteering.volunteering.employee_bank_accounts.validate_bank_proof_change",
			"volunteering.volunteering.project_documents.validate_change",
			"volunteering.volunteering.receipt_review.validate_receipt_file_change",
			"volunteering.volunteering.receipt_review.reset_review_after_file_change",
		],
	},
	"Purchase Order": {
		"validate": [
			"volunteering.volunteering.purchase_supplier.validate_pending_supplier",
			"volunteering.volunteering.purchase_followups.validate_review_flag",
		],
		"before_save": [
			"volunteering.volunteering.project_workspace.validate_project_claim_access",
			"volunteering.volunteering.accounting_controls.validate_project_required",
			"volunteering.volunteering.accounting_controls.set_cost_center_from_project",
			"volunteering.volunteering.accounting_controls.validate_project_has_cost_center",
			"volunteering.volunteering.accounting_controls.assign_department_from_owner",
			"volunteering.volunteering.approval_routing.before_accounting_document_save",
			"volunteering.volunteering.budget_service.validate_budget_on_save",
			"volunteering.volunteering.spend_controls.validate_spend_controls",
		],
		"before_submit": [
			"volunteering.volunteering.project_workspace.validate_project_claim_access",
			"volunteering.volunteering.accounting_controls.validate_project_required",
			"volunteering.volunteering.approval_routing.before_accounting_document_submit",
			"volunteering.volunteering.budget_service.validate_budget_on_save",
		],
		"on_update": "volunteering.volunteering.approval_routing.on_accounting_workflow_state_change",
	},
	"Employee Advance": {
		"before_save": [
			"volunteering.volunteering.employee_advance_controls.before_employee_advance_save",
			"volunteering.volunteering.approval_routing.before_accounting_document_save",
		],
		"before_submit": [
			"volunteering.volunteering.approval_routing.before_accounting_document_submit",
		],
		"on_update": "volunteering.volunteering.approval_routing.on_accounting_workflow_state_change",
	},
	"Payment Entry": {
		"before_validate": "volunteering.volunteering.employee_bank_accounts.validate_employee_payment_bank",
		"before_submit": [
			"volunteering.volunteering.employee_bank_accounts.validate_employee_payment_bank",
			"volunteering.volunteering.accounting_controls.validate_payment_entry",
			"volunteering.volunteering.spend_controls.validate_spend_controls",
		],
		"on_submit": "volunteering.volunteering.disbursement_notifications.on_payment_entry_submit",
	},
	"Leave Application": {
		"before_validate": "volunteering.volunteering.overrides.leave_application.prepare_leave_policy",
		"validate": "volunteering.volunteering.leave_policy.validate_leave_application",
		"on_update": ["volunteering.volunteering.time_leave_portal.sync_comp_uses", "volunteering.volunteering.hr_policy.audit_exception"],
		"on_submit": ["volunteering.volunteering.hr_leave_balances.reconcile_leave_carry", "volunteering.volunteering.refused_leave.on_leave_decided"],
		"on_cancel": ["volunteering.volunteering.time_leave_portal.sync_comp_uses", "volunteering.volunteering.hr_leave_balances.reconcile_leave_carry", "volunteering.volunteering.refused_leave.on_leave_decided"],
	},
	"Salary Slip": {"before_validate": "volunteering.volunteering.employee_calendars.prepare_salary_calendar", "before_submit": "volunteering.volunteering.employee_calendars.validate_salary_policy"},
	"Attendance Request": {
		"validate": "volunteering.volunteering.attendance_request_permissions.validate_attendance_request",
		"before_cancel": "volunteering.volunteering.attendance_request_permissions.before_cancel_attendance_request",
	},
	"Daily Work Log": {
		"validate": "volunteering.volunteering.daily_work_log_permissions.validate_daily_work_log",
		"on_update": "volunteering.volunteering.hr_policy.audit_exception",
	},
	"Employee": {
		"after_insert": "volunteering.volunteering.leave_setup.assign_default_leave_policy",
		"validate": [
			"volunteering.volunteering.leave_pending.sync_leave_approver_from_reports_to",
			"volunteering.volunteering.employee_designations.validate_additional_designations",
		],
	},
	"Project": {
		"validate": [
			"volunteering.volunteering.budget_service.validate_project_budgets",
			"volunteering.volunteering.project_account_mapping.validate_mapping_changes",
			"volunteering.volunteering.project_workspace.validate_project_structure",
		],
		"on_update": "volunteering.volunteering.project_workspace.record_budget_revision",
	},
}

after_sync = "volunteering.volunteering.employee_designations.setup_employee_designations"

after_migrate = [
	"volunteering.volunteering.employee_designations.setup_employee_designations",
	"volunteering.volunteering.collaboration_setup.ensure_chat_role",
	"volunteering.volunteering.leave_setup.after_migrate",
	"volunteering.volunteering.workspace_setup.ensure_defaults",
	"volunteering.volunteering.workspace_setup.backfill_participation_relationship_managers",
	"volunteering.volunteering.hr_dashboard_setup.ensure_hr_dashboards",
	"volunteering.volunteering.quick_links_setup.ensure_quick_links",
	"volunteering.volunteering.desk_icons_setup.ensure_desk_icons",
	"volunteering.volunteering.accounting_setup.after_migrate",
	"volunteering.volunteering.project_workspace.setup_project_workspace",
	"volunteering.volunteering.project_proposals.backfill_unassigned_project_proposals",
	"volunteering.volunteering.project_account_mapping.backfill_budget_labels",
]

boot_session = "volunteering.volunteering.workspace_setup.boot_session"

# Scheduled Tasks
# ---------------

scheduler_events = {
	"daily": [
		"volunteering.volunteering.hr_leave_balances.daily_leave_jobs",
		"volunteering.volunteering.api.digest.send_daily_donation_digest",
	],
	"weekly": [
		"volunteering.volunteering.accounting_dashboard.setup.send_weekly_pending_approval_reminder",
	],
	"cron": {
		"* * * * *": ["volunteering.volunteering.collaboration_push.flush_pending", "volunteering.volunteering.tasks_web_push.flush_pending"],
		"0 12 * * *": [
			"volunteering.volunteering.api.attendance_digest.run_noon_attendance_jobs",
		],
		"0 * * * *": [
			"volunteering.volunteering.api.work_log_reminder.run_morning_missing_log_reminders",
		],
		"*/15 * * * *": [
			"volunteering.volunteering.api.reconcile.reconcile_pending_donations",
		],
	},
}

# Framework compatibility and donation-site CORS (also set allow_cors).
before_request = [
	"volunteering.volunteering.website_route_cache.install_website_route_cache_guard",
	"volunteering.volunteering.login_session.install_session_metadata_isolation",
	"volunteering.volunteering.api.cors.handle_donation_cors_preflight",
]
after_request = [
	"volunteering.volunteering.session_csrf.initialize_new_session_csrf",
	"volunteering.volunteering.api.cors.apply_donation_cors_headers",
]

# Testing
# -------

# before_tests = "volunteering.install.before_tests"

# Extend DocType Class
# ------------------------------
extend_doctype_class = {
	"Attendance": ["volunteering.volunteering.attendance_override.AttendanceHolidayMixin"],
}

# Overriding Methods
# ------------------------------
#
override_whitelisted_methods = {
	"frappe.model.workflow.get_transitions": "volunteering.volunteering.approval_routing.get_live_workflow_transitions",
	"frappe.desk.doctype.dashboard_chart.dashboard_chart.get": "volunteering.volunteering.dashboard_chart.get",
	"frappe.desk.doctype.number_card.number_card.get_result": "volunteering.volunteering.number_card.get_result",
}
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
override_doctype_dashboards = {
	"Employee": "volunteering.volunteering.dashboard_overrides.get_dashboard_for_employee",
}

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["volunteering.utils.before_request"]
# after_request = ["volunteering.utils.after_request"]

# Job Events
# ----------
# before_job = ["volunteering.utils.before_job"]
# after_job = ["volunteering.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"volunteering.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

fixtures = [
	{
		"dt": "Role",
		"filters": [
			[
				"name",
				"in",
				[
					"NGO Admin",
					"NGO Coordinator",
					"NGO Member",
				],
			]
		],
	},
	{"dt": "Web Form", "filters": [["module", "=", "Volunteering"]]},
	{
		"doctype": "Custom Field",
		"filters": [["dt", "in", ["Purchase Order", "Purchase Invoice", "Expense Claim", "Payment Entry"]]],
	},
	{
		"doctype": "Property Setter",
		"filters": [
			["doc_type", "in", ["Purchase Order", "Purchase Invoice", "Expense Claim", "Payment Entry"]]
		],
	},
	{
		"doctype": "Workflow",
		"filters": [
			[
				"document_type",
				"in",
				["Purchase Order", "Purchase Invoice", "Expense Claim", "Payment Entry", "Employee Advance"],
			]
		],
	},
	"Workflow State",
	"Workflow Action",
	{"doctype": "Custom Field", "filters": [["dt", "=", "Project"], ["fieldname", "=", "hours_per_kit"]]},
]
