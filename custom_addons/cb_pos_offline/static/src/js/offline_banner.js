/** @odoo-module **/
/**
 * CareerBook POS — offline status banner
 *
 * Core Odoo signals connection trouble with a small chip in the navbar,
 * which is easy to miss on a busy till. A cashier who does not notice keeps
 * serving customers believing the orders are recorded. This banner is
 * deliberately hard to ignore, states plainly that selling continues, and
 * shows exactly how many orders are waiting.
 */

import { Component, useState } from "@odoo/owl";
import { Navbar } from "@point_of_sale/app/navbar/navbar";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

export class CbOfflineBanner extends Component {
    static template = "cb_pos_offline.OfflineBanner";
    static props = {};

    setup() {
        this.pos = usePos();
        this.offline = useService("cb_pos_offline");
        this.state = useState(this.offline.state);
    }

    get enabled() {
        return this.pos && this.pos.cbOfflineEnabled;
    }

    /** Show while offline, or while queued orders remain after recovery. */
    get visible() {
        if (!this.enabled) {
            return false;
        }
        return !this.state.online || this.state.pending > 0;
    }

    get isSyncing() {
        return this.state.syncing;
    }

    get pendingLabel() {
        const n = this.state.pending;
        if (!n) {
            return "";
        }
        return n === 1
            ? _t("1 order waiting to sync")
            : _t("%s orders waiting to sync", n);
    }

    get headline() {
        if (!this.state.online) {
            return _t("Offline — you can keep selling");
        }
        if (this.state.syncing) {
            return _t("Back online — syncing orders…");
        }
        return _t("Back online");
    }

    get detail() {
        if (!this.state.online) {
            return _t(
                "Orders are being saved on this device and will upload " +
                    "automatically when the connection returns."
            );
        }
        return _t("Finishing the upload of orders taken while offline.");
    }

    async onRetry() {
        await this.offline.checkNow();
        if (this.state.online) {
            await this.pos._cbFlushQueue();
        }
    }
}

// Registered as a sub-component of the POS navbar so the banner is present
// on every screen, including payment — the exact moment an outage matters
// most. The XML inherit (offline_banner.xml) places it above the header.
Navbar.components = { ...Navbar.components, CbOfflineBanner };
