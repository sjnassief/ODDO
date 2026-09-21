/** @odoo-module **/
/**
 * CareerBook POS — connectivity watchdog
 * ======================================
 *
 * Owns one question: *is the server actually reachable right now?*
 *
 * `navigator.onLine` alone is not enough — it reports whether a network
 * interface exists, so it stays `true` on a wifi whose uplink is dead, which
 * is the most common real-world outage in a shop. This service therefore
 * treats `navigator.onLine === false` as a definite "offline" but confirms
 * everything else by probing a tiny server endpoint.
 *
 * It exposes a reactive state the UI can render, and fires callbacks when
 * the link is restored so the order queue can flush itself.
 */

import { registry } from "@web/core/registry";
import { reactive } from "@odoo/owl";

const PROBE_URL = "/cb_pos_offline/health";
const PROBE_TIMEOUT_MS = 8000;
const MAX_BACKOFF_MS = 5 * 60 * 1000; // 5 minutes

export const cbPosOfflineService = {
    dependencies: [],

    start() {
        const state = reactive({
            online: navigator.onLine,
            /** Orders waiting in the browser, set by the store patch. */
            pending: 0,
            /** Timestamp (ms) of the next automatic retry, or null. */
            nextRetryAt: null,
            /** True while a sync attempt is in flight. */
            syncing: false,
            /** Consecutive failures — drives the backoff curve. */
            failures: 0,
            lastSyncedAt: null,
        });

        let baseDelay = 15000;
        let timer = null;
        const listeners = new Set();

        /**
         * Probe the server. Uses a real request rather than trusting
         * `navigator.onLine`, and aborts quickly so a hung socket is treated
         * as an outage instead of blocking the retry loop.
         */
        async function probe() {
            if (!navigator.onLine) {
                return false;
            }
            const controller = new AbortController();
            const timeout = setTimeout(() => controller.abort(), PROBE_TIMEOUT_MS);
            try {
                const res = await fetch(`${PROBE_URL}?t=${Date.now()}`, {
                    method: "GET",
                    cache: "no-store",
                    signal: controller.signal,
                });
                return res.ok;
            } catch (err) {
                return false;
            } finally {
                clearTimeout(timeout);
            }
        }

        function notify(isOnline) {
            for (const cb of listeners) {
                try {
                    cb(isOnline);
                } catch (err) {
                    console.error("cb_pos_offline listener failed", err);
                }
            }
        }

        function setOnline(value) {
            if (state.online === value) {
                return;
            }
            state.online = value;
            if (value) {
                state.failures = 0;
                state.nextRetryAt = null;
            }
            notify(value);
        }

        /**
         * Exponential backoff, capped. A five-minute outage should not mean
         * 300 pointless requests, but recovery should still be detected
         * within a few minutes at worst.
         */
        function currentDelay() {
            const factor = Math.min(2 ** state.failures, MAX_BACKOFF_MS / baseDelay);
            return Math.min(baseDelay * factor, MAX_BACKOFF_MS);
        }

        function scheduleCheck() {
            clearTimeout(timer);
            const delay = currentDelay();
            state.nextRetryAt = Date.now() + delay;
            timer = setTimeout(runCheck, delay);
        }

        async function runCheck() {
            const reachable = await probe();
            if (reachable) {
                setOnline(true);
                state.nextRetryAt = null;
                // Keep a slow heartbeat so a *new* outage is noticed even
                // when the cashier is idle and issuing no requests.
                clearTimeout(timer);
                timer = setTimeout(runCheck, 30000);
            } else {
                state.failures += 1;
                setOnline(false);
                scheduleCheck();
            }
        }

        // The browser's own events are the fastest signal available; the
        // probe then confirms whether the uplink really came back.
        window.addEventListener("online", () => {
            state.failures = 0;
            runCheck();
        });
        window.addEventListener("offline", () => {
            setOnline(false);
            scheduleCheck();
        });

        return {
            state,

            /** Configure the starting retry delay from pos.config. */
            configure({ retrySeconds } = {}) {
                if (retrySeconds && retrySeconds > 0) {
                    baseDelay = retrySeconds * 1000;
                }
            },

            /** Register a callback fired on every online/offline change. */
            onChange(callback) {
                listeners.add(callback);
                return () => listeners.delete(callback);
            },

            /** Report a failed/succeeded RPC from elsewhere in the app. */
            reportFailure() {
                state.failures += 1;
                setOnline(false);
                scheduleCheck();
            },
            reportSuccess() {
                state.failures = 0;
                setOnline(true);
                state.lastSyncedAt = Date.now();
            },

            /** Force an immediate connectivity check. */
            async checkNow() {
                clearTimeout(timer);
                await runCheck();
                return state.online;
            },

            start() {
                runCheck();
            },
            stop() {
                clearTimeout(timer);
            },
        };
    },
};

registry.category("services").add("cb_pos_offline", cbPosOfflineService);
