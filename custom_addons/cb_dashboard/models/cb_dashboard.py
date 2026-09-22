# -*- coding: utf-8 -*-
"""Server side of the CareerBook home dashboard.

Everything the dashboard renders is derived from the *user's own* menu tree
(``ir.ui.menu.load_menus``), which Odoo has already filtered by group. That
is a deliberate security choice: the dashboard cannot leak the existence of
an app the user has no right to open, because it never queries the module
list directly.
"""

import logging

from odoo import api, models

_logger = logging.getLogger(__name__)

#: Business areas, in display order. Each entry maps to the Odoo *module*
#: technical names that belong in it. Grouping by hand rather than by the
#: manifest `category` because core categories are inconsistent
#: ("Sales/Sales", "Accounting/Accounting", "Hidden") and produce a messy,
#: unhelpful grid.
APP_GROUPS = [
    {
        "key": "sales",
        "name": "Sales & Customers",
        "icon": "fa-line-chart",
        "modules": [
            "crm", "sale_management", "sale", "point_of_sale", "loyalty",
            "contacts", "helpdesk_mgmt", "website_sale",
        ],
    },
    {
        "key": "finance",
        "name": "Finance",
        "icon": "fa-calculator",
        "modules": [
            "account", "account_accountant", "purchase", "expense",
            "hr_expense", "sale_subscription",
        ],
    },
    {
        "key": "operations",
        "name": "Inventory & Operations",
        "icon": "fa-cubes",
        "modules": [
            "stock", "mrp", "maintenance", "repair", "purchase_stock",
            "fieldservice", "quality",
        ],
    },
    {
        "key": "people",
        "name": "People",
        "icon": "fa-users",
        "modules": [
            "hr", "hr_holidays", "hr_timesheet", "hr_recruitment",
            "hr_attendance", "hr_contract", "gamification",
        ],
    },
    {
        "key": "services",
        "name": "Projects & Services",
        "icon": "fa-tasks",
        "modules": ["project", "timesheet_grid", "planning", "calendar"],
    },
    {
        "key": "marketing",
        "name": "Marketing & Web",
        "icon": "fa-bullhorn",
        "modules": [
            "mass_mailing", "mass_mailing_sms", "website", "website_blog",
            "event", "survey", "marketing_automation",
        ],
    },
    {
        "key": "tools",
        "name": "Tools & Administration",
        "icon": "fa-cog",
        "modules": [
            "mail", "note", "board", "base", "cb_backup",
            "documents", "sign", "iap",
        ],
    },
]

#: Quick actions offered at the top of the dashboard. Each is skipped
#: silently when its module is not installed or the user lacks access.
QUICK_ACTIONS = [
    {
        "key": "new_quotation",
        "label": "New Quotation",
        "icon": "fa-file-text-o",
        "xmlid": "sale.action_quotations_with_onboarding",
        "context": {"default_state": "draft"},
    },
    {
        "key": "new_invoice",
        "label": "New Invoice",
        "icon": "fa-money",
        "xmlid": "account.action_move_out_invoice_type",
    },
    {
        "key": "open_pos",
        "label": "Open Point of Sale",
        "icon": "fa-shopping-basket",
        "xmlid": "point_of_sale.action_client_pos_menu",
    },
    {
        "key": "new_customer",
        "label": "New Customer",
        "icon": "fa-user-plus",
        "xmlid": "contacts.action_contacts",
    },
    {
        "key": "new_product",
        "label": "New Product",
        "icon": "fa-tag",
        "xmlid": "stock.stock_product_normal_action",
    },
]


class CbDashboard(models.AbstractModel):
    _name = "cb.dashboard"
    _description = "CareerBook Home Dashboard"

    # ==================================================================
    # Main payload
    # ==================================================================
    @api.model
    def get_dashboard_data(self):
        """Everything the client needs, in one round-trip.

        A single call rather than one per section: the dashboard is the
        first screen after login, so its latency is the user's first
        impression of the whole system.
        """
        user = self.env.user
        apps = self._get_user_apps()

        return {
            "user": {
                "name": user.name,
                "login": user.login,
                "company": user.company_id.name,
                "is_admin": user.has_group("base.group_system"),
            },
            "greeting": self._greeting(),
            "groups": self._group_apps(apps),
            "quick_actions": self._get_quick_actions(),
            "favorites": self._get_favorites(),
            "stats": self._get_stats(),
        }

    def _greeting(self):
        """Time-of-day greeting, in the *user's* timezone.

        Using the server clock here would greet a Cairo user with "Good
        evening" at breakfast whenever the host runs on UTC.
        """
        import pytz
        from datetime import datetime

        tz_name = self.env.user.tz or "UTC"
        try:
            now = datetime.now(pytz.timezone(tz_name))
        except Exception:  # noqa: BLE001 — an invalid tz must not break login
            now = datetime.utcnow()

        hour = now.hour
        if hour < 12:
            return "Good morning"
        if hour < 18:
            return "Good afternoon"
        return "Good evening"

    # ------------------------------------------------------------------
    # Apps
    # ------------------------------------------------------------------
    def _get_user_apps(self):
        """Root menus the current user is allowed to see.

        ``load_menus`` is ORM-cached per user and already group-filtered, so
        this is both cheap and safe.
        """
        menus = self.env["ir.ui.menu"].load_menus(False)
        root = menus.get("root", {})
        apps = []

        for menu_id in root.get("children", []):
            menu = menus.get(menu_id) or menus.get(str(menu_id))
            if not menu:
                continue
            xmlid = menu.get("xmlid") or ""
            module = xmlid.split(".")[0] if "." in xmlid else ""
            apps.append({
                "id": menu["id"],
                "name": menu.get("name", ""),
                "xmlid": xmlid,
                "module": module,
                "action": menu.get("action") or False,
                "web_icon": menu.get("web_icon") or "",
                "web_icon_data": menu.get("web_icon_data") or "",
                "backgroundColor": menu.get("backgroundColor") or "",
                "submenus": self._collect_submenus(menus, menu),
            })
        return apps

    def _collect_submenus(self, menus, menu, depth=0):
        """Flatten the sub-menu tree so the search box can match on it."""
        if depth > 2:  # deeper than this is noise in a search result
            return []
        result = []
        for child_id in menu.get("children", []):
            child = menus.get(child_id) or menus.get(str(child_id))
            if not child:
                continue
            if child.get("action"):
                result.append({
                    "id": child["id"],
                    "name": child.get("name", ""),
                    "action": child["action"],
                })
            result.extend(self._collect_submenus(menus, child, depth + 1))
        return result[:40]  # a hard cap keeps the payload small

    def _group_apps(self, apps):
        """Bucket the apps into business areas, preserving order."""
        by_module = {}
        for app in apps:
            by_module.setdefault(app["module"], []).append(app)

        used = set()
        groups = []

        for spec in APP_GROUPS:
            members = []
            for module in spec["modules"]:
                for app in by_module.get(module, []):
                    if app["id"] in used:
                        continue
                    used.add(app["id"])
                    members.append(app)
            if members:
                groups.append({
                    "key": spec["key"],
                    "name": spec["name"],
                    "icon": spec["icon"],
                    "apps": members,
                })

        # Anything unclassified (custom or newly installed modules) must
        # still be reachable — silently dropping an app the user installed
        # would be worse than an imperfect grouping.
        leftovers = [a for a in apps if a["id"] not in used]
        if leftovers:
            groups.append({
                "key": "other",
                "name": "More Applications",
                "icon": "fa-th",
                "apps": sorted(leftovers, key=lambda a: a["name"]),
            })

        return groups

    # ------------------------------------------------------------------
    # Quick actions
    # ------------------------------------------------------------------
    def _get_quick_actions(self):
        result = []
        for spec in QUICK_ACTIONS:
            action = self.env.ref(spec["xmlid"], raise_if_not_found=False)
            if not action:
                continue  # module not installed
            try:
                # Read one field as the current user: that runs the same
                # access-rights and record-rule checks the action itself
                # would, so an action this user cannot open never reaches
                # the client.
                action.sudo(False).read(["id"])
            except Exception:  # noqa: BLE001 — AccessError is the expected case
                continue
            result.append({
                "key": spec["key"],
                "label": spec["label"],
                "icon": spec["icon"],
                "action_id": action.id,
                "xmlid": spec["xmlid"],
            })
        return result

    # ------------------------------------------------------------------
    # Favourites
    # ------------------------------------------------------------------
    def _get_favorites(self):
        return self.env.user.sudo().cb_dashboard_favorites or []

    @api.model
    def set_favorites(self, menu_ids):
        """Persist the user's pinned apps.

        Stored on res.users as a simple list of menu ids; validated against
        the menus that user can actually see so a crafted RPC cannot pin
        (and thereby reveal the name of) a restricted app.
        """
        allowed = {app["id"] for app in self._get_user_apps()}
        clean = [mid for mid in (menu_ids or []) if mid in allowed]
        self.env.user.sudo().cb_dashboard_favorites = clean
        return clean

    # ------------------------------------------------------------------
    # Headline numbers
    # ------------------------------------------------------------------
    def _get_stats(self):
        """A few live counters, each guarded so a missing module or a
        permission gap degrades to "no tile" instead of a traceback."""
        stats = []

        def add(key, label, model, domain, icon, action_xmlid=None):
            if model not in self.env:
                return
            try:
                count = self.env[model].search_count(domain)
            except Exception:  # noqa: BLE001 — access errors are expected
                return
            action = None
            if action_xmlid:
                rec = self.env.ref(action_xmlid, raise_if_not_found=False)
                action = rec.id if rec else None
            stats.append({
                "key": key, "label": label, "value": count,
                "icon": icon, "action_id": action,
            })

        add("quotations", "Open Quotations", "sale.order",
            [("state", "in", ("draft", "sent"))], "fa-file-text-o",
            "sale.action_quotations_with_onboarding")
        add("invoices", "Unpaid Invoices", "account.move",
            [("move_type", "=", "out_invoice"),
             ("state", "=", "posted"),
             ("payment_state", "in", ("not_paid", "partial"))],
            "fa-money", "account.action_move_out_invoice_type")
        add("deliveries", "Deliveries To Do", "stock.picking",
            [("state", "in", ("assigned", "confirmed")),
             ("picking_type_id.code", "=", "outgoing")],
            "fa-truck", "stock.action_picking_tree_ready")
        add("tasks", "My Open Tasks", "project.task",
            [("user_ids", "in", self.env.uid),
             ("is_closed", "=", False)], "fa-tasks")

        return stats
