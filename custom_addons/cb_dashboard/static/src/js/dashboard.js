/** @odoo-module **/
/**
 * CareerBook Home Dashboard
 * =========================
 *
 * The first screen after login. Its job is to answer, in one glance, "what
 * is this system and what can I do with it" — which the stock Odoo landing
 * (a bare app grid, or Discuss) does not.
 *
 * All data arrives in a single `get_dashboard_data` call. The dashboard is
 * on the critical path of every login, so one round-trip rather than one
 * per section is a deliberate latency choice.
 */

import { Component, onWillStart, useState, useRef } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { fuzzyLookup } from "@web/core/utils/search";

export class CbDashboard extends Component {
    static template = "cb_dashboard.Dashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.menuService = useService("menu");
        this.searchRef = useRef("search");

        this.state = useState({
            loading: true,
            error: null,
            data: null,
            query: "",
            editingFavorites: false,
        });

        onWillStart(async () => {
            await this.loadData();
        });
    }

    async loadData() {
        this.state.loading = true;
        this.state.error = null;
        try {
            this.state.data = await this.orm.call(
                "cb.dashboard", "get_dashboard_data", []
            );
        } catch (err) {
            // A broken dashboard must not lock the user out of the system,
            // so the template offers an "Open Apps menu" escape hatch.
            this.state.error =
                _t("The dashboard could not be loaded.");
            console.error("cb_dashboard:", err);
        } finally {
            this.state.loading = false;
        }
    }

    // ==================================================================
    // Derived data
    // ==================================================================
    get data() {
        return this.state.data || {};
    }

    get groups() {
        return this.data.groups || [];
    }

    get allApps() {
        const apps = [];
        for (const group of this.groups) {
            for (const app of group.apps) {
                apps.push({ ...app, groupName: group.name });
            }
        }
        return apps;
    }

    get favoriteIds() {
        return this.data.favorites || [];
    }

    get favoriteApps() {
        const ids = new Set(this.favoriteIds);
        // Ordered by the app list, not by pin order — a stable position is
        // easier to build muscle memory against than a most-recent order.
        return this.allApps.filter((a) => ids.has(a.id));
    }

    /**
     * Search matches app names *and* their sub-menu names, so "invoice"
     * finds Accounting even though the app itself is not called that.
     */
    get searchResults() {
        const query = this.state.query.trim();
        if (!query) {
            return null;
        }

        const candidates = [];
        for (const app of this.allApps) {
            candidates.push({
                type: "app",
                id: `app-${app.id}`,
                menuId: app.id,
                label: app.name,
                sublabel: app.groupName,
                app: app,
                action: app.action,
            });
            for (const sub of app.submenus || []) {
                candidates.push({
                    type: "menu",
                    id: `menu-${sub.id}`,
                    menuId: sub.id,
                    label: sub.name,
                    sublabel: app.name,
                    app: app,
                    action: sub.action,
                });
            }
        }

        return fuzzyLookup(query, candidates, (c) => `${c.label} ${c.sublabel}`)
            .slice(0, 24);
    }

    get isSearching() {
        return Boolean(this.state.query.trim());
    }

    get greeting() {
        return this.data.greeting || _t("Welcome");
    }

    // ==================================================================
    // Icons
    // ==================================================================
    /**
     * Odoo apps carry either an uploaded PNG (`web_icon_data`) or a
     * "module,path" string. Falling back to a generated monogram tile keeps
     * the grid visually even when a module ships no icon at all.
     */
    iconSrc(app) {
        if (app.web_icon_data) {
            const data = app.web_icon_data;
            const prefix = data.startsWith("P") ? "svg+xml" : "png";
            return `data:image/${prefix};base64,${data}`;
        }
        if (app.web_icon && app.web_icon.includes(",")) {
            const [module, path] = app.web_icon.split(",");
            return `/${module}/${path}`;
        }
        return null;
    }

    initials(name) {
        return (name || "?")
            .split(/\s+/)
            .slice(0, 2)
            .map((w) => w[0])
            .join("")
            .toUpperCase();
    }

    // ==================================================================
    // Navigation
    // ==================================================================
    openApp(app) {
        // `get_dashboard_data` uses the server-side menu payload, where an
        // action is represented as e.g. "ir.actions.act_window,42". The web
        // menu service instead expects its own menu object, whose `actionID`
        // is the numeric id. Passing the server string here made every app
        // tile look clickable but do nothing. Resolve the live client menu by
        // id so navigation also keeps the navbar and breadcrumbs in sync.
        const menu = this.menuService.getMenu(app.id);
        if (menu?.actionID) {
            return this.menuService.selectMenu(menu);
        }

        // An action-less root app can still occur for a partially configured
        // custom menu. Keep a safe fallback for that case rather than making
        // the dashboard a dead end.
        const actionId = this._actionId(app.action);
        if (actionId) {
            return this.action.doAction(actionId, { clearBreadcrumbs: true });
        }
    }

    openResult(result) {
        if (result.type === "app") {
            return this.openApp(result.app);
        }

        // Search results point at a child menu. Selecting the client-side
        // menu object (rather than calling its raw server action) is what
        // updates Odoo's active-app state correctly.
        const menu = this.menuService.getMenu(result.menuId);
        if (menu?.actionID) {
            return this.menuService.selectMenu(menu);
        }

        const actionId = this._actionId(result.action);
        if (actionId) {
            return this.action.doAction(actionId, { clearBreadcrumbs: true });
        }
    }

    openQuickAction(quick) {
        this.action.doAction(quick.action_id, {
            additionalContext: { cb_from_dashboard: true },
        });
    }

    openStat(stat) {
        if (stat.action_id) {
            this.action.doAction(stat.action_id);
        }
    }

    /** Menu `action` values arrive as "ir.actions.act_window,42". */
    _actionId(action) {
        if (typeof action === "string" && action.includes(",")) {
            return parseInt(action.split(",")[1], 10);
        }
        return action;
    }

    openAppsMenu() {
        // Escape hatch used by the error state.
        document
            .querySelector(".o_navbar_apps_menu button, .o_navbar_apps_menu .dropdown-toggle")
            ?.click();
    }

    // ==================================================================
    // Favourites
    // ==================================================================
    toggleFavoritesMode() {
        this.state.editingFavorites = !this.state.editingFavorites;
    }

    async toggleFavorite(app, ev) {
        // The card itself is clickable; pinning must not also open the app.
        ev.stopPropagation();
        ev.preventDefault();

        const current = new Set(this.favoriteIds);
        if (current.has(app.id)) {
            current.delete(app.id);
        } else {
            current.add(app.id);
        }
        const next = [...current];

        // Optimistic update — pinning should feel instant; the server call
        // only validates and persists.
        this.state.data.favorites = next;
        try {
            const saved = await this.orm.call(
                "cb.dashboard", "set_favorites", [next]
            );
            this.state.data.favorites = saved;
        } catch (err) {
            this.state.data.favorites = [...current].filter(
                (id) => id !== app.id
            );
            console.error("cb_dashboard: could not save favourites", err);
        }
    }

    isFavorite(app) {
        return this.favoriteIds.includes(app.id);
    }

    // ==================================================================
    // Search box behaviour
    // ==================================================================
    onSearchInput(ev) {
        this.state.query = ev.target.value;
    }

    onSearchKeydown(ev) {
        if (ev.key === "Escape") {
            this.state.query = "";
            ev.target.blur();
        } else if (ev.key === "Enter") {
            const results = this.searchResults;
            if (results && results.length) {
                this.openResult(results[0]);
            }
        }
    }

    clearSearch() {
        this.state.query = "";
        this.searchRef.el?.focus();
    }
}

registry.category("actions").add("cb_dashboard", CbDashboard);
