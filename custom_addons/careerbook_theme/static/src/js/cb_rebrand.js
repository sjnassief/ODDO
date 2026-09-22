/** @odoo-module **/

// CareerBook rebranding of the web client chrome:
//   * browser tab title: leading part says "CareerBook", not "Odoo"
//   * user menu: Documentation / Support point at careerbookpro.com, and the
//     "My Odoo.com account" entry is removed entirely.

import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";

import { WebClient } from "@web/webclient/webclient";

const CAREERBOOK_URL = "https://www.careerbookpro.com";

// 1. Browser tab title.
patch(WebClient.prototype, {
    setup() {
        super.setup();
        this.title.setParts({ zopenerp: "CareerBook" });
    },
});

// 2. User menu entries.
const items = registry.category("user_menuitems");

if (items.contains("odoo_account")) {
    items.remove("odoo_account");
}
if (items.contains("documentation")) {
    items.remove("documentation");
    items.add("documentation", () => ({
        type: "item",
        id: "documentation",
        description: _t("CareerBook Website"),
        href: CAREERBOOK_URL,
        callback: () => {
            browser.open(CAREERBOOK_URL, "_blank");
        },
        sequence: 10,
    }));
}
if (items.contains("support")) {
    items.remove("support");
    items.add("support", () => ({
        type: "item",
        id: "support",
        description: _t("Support"),
        href: CAREERBOOK_URL,
        callback: () => {
            browser.open(CAREERBOOK_URL, "_blank");
        },
        sequence: 20,
    }));
}
