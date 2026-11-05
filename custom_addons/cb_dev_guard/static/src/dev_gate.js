/** @odoo-module **/

import { registry } from "@web/core/registry";
import { session } from "@web/session";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

import { Component, reactive, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";

// Server-side truth lives in the HTTP session; this reactive flag mirrors
// it for the current page (session_info on boot, RPC results afterwards).
//
// NB: this MUST be `reactive`, never `useState` — `useState` is a hook and
// only works inside a component's setup(); calling it at module level
// throws at bundle load time and white-screens the whole web client.
export const gateState = reactive({
    unlocked: session.cb_dev_unlocked || false,
    // The gate belongs to one account: for everybody else the lock icon is
    // pointless (and the server refuses the call anyway).
    techAdmin: session.cb_dev_tech_admin || false,
});

export class CbDevGateDialog extends Component {
    static template = "cb_dev_gate.Dialog";
    static components = { Dialog };
    static props = { close: Function };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        // Subscribe this component to the shared reactive state.
        this.gate = useState(gateState);
        this.state = useState({ password: "", error: "", busy: false });
    }

    async unlock() {
        if (this.state.busy) {
            return;
        }
        if (!this.state.password) {
            this.state.error = _t("Enter the developer password.");
            return;
        }
        this.state.busy = true;
        this.state.error = "";
        try {
            await this.orm.call("cb.dev.gate", "action_unlock", [], {
                password: this.state.password,
            });
            gateState.unlocked = true;
            this.state.password = "";
            this.props.close();
            this.notification.add(
                _t(
                    "Developer gate unlocked — app management and developer mode are available until it expires or you lock it again."
                ),
                { type: "success" }
            );
        } catch (error) {
            this.state.error =
                error?.data?.message || error?.message || _t("Wrong password.");
        } finally {
            this.state.busy = false;
        }
    }

    async lock() {
        await this.orm.call("cb.dev.gate", "action_lock", []);
        gateState.unlocked = false;
        this.props.close();
        this.notification.add(_t("Developer gate locked."), { type: "info" });
    }

    close() {
        this.props.close();
    }
}

export class CbDevGateSystray extends Component {
    static template = "cb_dev_gate.Systray";
    static props = {};

    setup() {
        this.dialog = useService("dialog");
        // Subscribe this component to the shared reactive state.
        this.gate = useState(gateState);
        // Only the technical administrator may switch developer mode on, so
        // the "Developer Tools" block of the Settings page is not shown to
        // anybody else (see dev_gate.scss). Cosmetic: the server refuses the
        // ?debug= URL regardless of what the screen offers.
        document.body.classList.toggle(
            "cb_no_developer_tools",
            !gateState.techAdmin
        );
    }

    onClick() {
        this.dialog.add(CbDevGateDialog, {});
    }
}

export const systrayItem = {
    Component: CbDevGateSystray,
};

registry.category("systray").add("cb_dev_gate.Lock", systrayItem, { sequence: 1 });
