app_name = "culinova"
app_title = "Culinova"
app_publisher = "Codes Soft"
app_description = "culinova erp customizations"
app_email = "info@codessoft.com"
app_license = "mit"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "culinova",
# 		"logo": "/assets/culinova/logo.png",
# 		"title": "Culinova",
# 		"route": "/culinova",
# 		"has_permission": "culinova.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/culinova/css/culinova.css"
# app_include_js = "/assets/culinova/js/culinova.js"

# include js, css files in header of web template
# web_include_css = "/assets/culinova/css/culinova.css"
# web_include_js = "/assets/culinova/js/culinova.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "culinova/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "culinova/public/icons.svg"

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

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "culinova.utils.jinja_methods",
# 	"filters": "culinova.utils.jinja_filters"
# }

# Fixtures
# --------
# custom fields of this app, kept in culinova/fixtures/custom_field.json and synced on `bench migrate`
fixtures = [
	{"dt": "Custom Field", "filters": [["module", "=", "Culinova"]]},
	{"dt": "Property Setter", "filters": [["module", "=", "Culinova"]]},
]

# Update Payment Terms button on submitted Sales Orders
doctype_js = {"Sales Order": "public/js/sales_order.js"}
# keeps the print page working while print_designer and Frappe are on versions that do not match
# page_js = {"print": "public/js/print_fix.js"}
boot_session = "culinova.boot.boot_session"

# Installation
# ------------

# before_install = "culinova.install.before_install"
# after_install = "culinova.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "culinova.uninstall.before_uninstall"
# after_uninstall = "culinova.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "culinova.utils.before_app_install"
# after_app_install = "culinova.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "culinova.utils.before_app_uninstall"
# after_app_uninstall = "culinova.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "culinova.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"culinova.tasks.all"
# 	],
# 	"daily": [
# 		"culinova.tasks.daily"
# 	],
# 	"hourly": [
# 		"culinova.tasks.hourly"
# 	],
# 	"weekly": [
# 		"culinova.tasks.weekly"
# 	],
# 	"monthly": [
# 		"culinova.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "culinova.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "culinova.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "culinova.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["culinova.utils.before_request"]
# after_request = ["culinova.utils.after_request"]

# Job Events
# ----------
# before_job = ["culinova.utils.before_job"]
# after_job = ["culinova.utils.after_job"]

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
# 	"culinova.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

