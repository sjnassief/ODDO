/** @odoo-module **/
/**
 * CareerBook POS — offline behaviour wired into the POS store
 * ===========================================================
 *
 * Three things happen here:
 *
 * 1. **Service-worker registration.** Done from the POS store rather than at
 *    page load so it only happens for tills that have offline mode enabled,
 *    and only once the session config is known.
 *
 * 2. **Automatic queue flushing.** Core Odoo leaves queued orders sitting
 *    until a human clicks the sync chip. Here the connectivity service tells
 *    us the moment the link is back and the queue is pushed on its own.
 *
 * 3. **Accurate pending count.** The banner needs to know how many orders
 *    are stranded, which the store already tracks in its local database.
 */

import { PosStore } from "@point_of_sale/app/store/pos_store";
import { ErrorPopup } from "@point_of_sale/app/errors/popups/error_popup";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";

patch(PosStore.prototype, {
    async setup() {
        await super.setup(...arguments);

        this.cbOffline = this.env.services.cb_pos_offline;
        if (!this.cbOffline) {
            return;
        }

        const config = this.config || {};
        this.cbOfflineEnabled = config.cb_offline_enabled !== false;

        if (!this.cbOfflineEnabled) {
            return;
        }

        this.cbOffline.configure({
            retrySeconds: config.cb_offline_retry_seconds || 15,
        });

        if (config.cb_offline_cache_shell !== false) {
            this._cbRegisterServiceWorker();
        }

        this._cbRefreshPendingCount();

        if (config.cb_offline_autosync !== false) {
            this._cbUnsubscribe = this.cbOffline.onChange((online) => {
                if (online) {
                    this._cbFlushQueue();
                }
            });
        }

        this.cbOffline.start();
    },

    /**
     * Register the root-scoped worker that makes an offline reload possible.
     * Failure is non-fatal: without it the till still works, it just cannot
     * survive a page refresh during an outage.
     */
    async _cbRegisterServiceWorker() {
        if (!("serviceWorker" in navigator)) {
            return;
        }
        // Service workers require a secure context. On plain HTTP (other than
        // localhost) registration throws, so skip it rather than log noise.
        if (!window.isSecureContext) {
            console.info(
                "cb_pos_offline: offline caching needs HTTPS; skipping worker."
            );
            return;
        }
        try {
            const registration = await navigator.serviceWorker.register(
                "/cb_pos_offline/service_worker.js",
                { scope: "/" }
            );
            // Ask it to warm the shell now that we are definitely online and
            // authenticated — caching /pos/ui before login would store a
            // redirect to the login page instead of the real interface.
            const worker = registration.active || registration.waiting;
            if (worker) {
                worker.postMessage({ type: "CB_CACHE_SHELL" });
            }
        } catch (err) {
            console.warn("cb_pos_offline: service worker registration failed", err);
        }
    },

    /** How many orders are sitting in the browser, unsent. */
    _cbPendingOrders() {
        try {
            return (this.db && this.db.get_orders && this.db.get_orders()) || [];
        } catch (err) {
            return [];
        }
    },

    _cbRefreshPendingCount() {
        if (!this.cbOffline) {
            return 0;
        }
        const count = this._cbPendingOrders().length;
        this.cbOffline.state.pending = count;
        return count;
    },

    /**
     * Push whatever is queued. Guarded by a flag because the connectivity
     * watcher and a manual click can both fire at nearly the same moment,
     * and two concurrent flushes of the same queue risk duplicate orders.
     */
    async _cbFlushQueue() {
        if (this._cbFlushing) {
            return;
        }
        if (this._cbRefreshPendingCount() === 0) {
            return;
        }

        this._cbFlushing = true;
        this.cbOffline.state.syncing = true;
        try {
            await this.push_orders();
            this.cbOffline.reportSuccess();
            const remaining = this._cbRefreshPendingCount();
            if (remaining === 0) {
                this.env.services.notification.add(
                    _t("All offline orders have been synced."),
                    { type: "success" }
                );
            }
        } catch (err) {
            // Staying quiet here is deliberate: during an outage this runs
            // repeatedly, and a toast per attempt would bury the cashier.
            // The banner already shows the state.
            this._cbRefreshPendingCount();
        } finally {
            this._cbFlushing = false;
            this.cbOffline.state.syncing = false;
        }
    },

    /**
     * @override — keep the pending counter honest after every flush attempt,
     * whichever path triggered it.
     */
    _after_flush_orders(orders) {
        const result = super._after_flush_orders(...arguments);
        this._cbRefreshPendingCount();
        return result;
    },

    /**
     * @override — a failed push means the server is unreachable; tell the
     * watchdog straight away instead of waiting for its next poll.
     */
    async _flush_orders(orders, options = {}) {
        try {
            const result = await super._flush_orders(...arguments);
            if (this.cbOffline) {
                this.cbOffline.reportSuccess();
            }
            return result;
        } catch (err) {
            if (this.cbOffline && this.cbOfflineEnabled) {
                this.cbOffline.reportFailure();
            }
            throw err;
        }
    },

    /**
     * @override — refuse to close a session that still holds unsent orders.
     * Closing would leave that revenue in a browser nobody will think to
     * reopen.
     */
    async push_orders_with_closing_popup(opts = {}) {
        if (this.cbOfflineEnabled && this.config.cb_offline_block_close) {
            const pending = this._cbRefreshPendingCount();
            if (pending > 0) {
                // One last attempt — the link may well be back by now.
                await this._cbFlushQueue();
                const stillPending = this._cbRefreshPendingCount();
                if (stillPending > 0) {
                    this.env.services.popup.add(ErrorPopup, {
                        title: _t("Unsynced Orders"),
                        body: _t(
                            "%s order(s) have not reached the server yet. " +
                                "Closing the session now would lose them.\n\n" +
                                "Restore the internet connection and wait for " +
                                "the orders to sync before closing.",
                            stillPending
                        ),
                    });
                    return false;
                }
            }
        }
        return super.push_orders_with_closing_popup(...arguments);
    },
});
