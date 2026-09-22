/** @odoo-module **/
/**
 * CareerBook — WhatsApp & Call field widget
 * =========================================
 *
 * A drop-in replacement for the stock `phone` widget that adds a WhatsApp
 * button beside the existing Call link:
 *
 *     <field name="mobile" widget="cb_phone"/>
 *
 * Why a widget rather than only header buttons:
 * a record often holds several numbers (the lead's mobile, the lead's
 * landline, the customer's number). Header buttons can only act on whichever
 * one the server picks first, whereas this puts the two actions directly on
 * the number the user is actually looking at.
 *
 * The WhatsApp link opens in a new tab on purpose. WhatsApp Web sends
 * `X-Frame-Options: DENY`, so Meta does not permit it inside an iframe —
 * there is no in-Odoo panel option to offer, and pretending otherwise would
 * just produce a blank frame.
 */

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { PhoneField, phoneField } from "@web/views/fields/phone/phone_field";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { _t } from "@web/core/l10n/translation";

export class CbPhoneField extends PhoneField {
    static template = "cb_whatsapp.CbPhoneField";
    static props = {
        ...standardFieldProps,
        placeholder: { type: String, optional: true },
    };

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
    }

    get rawValue() {
        return this.props.record.data[this.props.name] || "";
    }

    /**
     * Digits only, as wa.me requires. Returns "" when the number cannot be
     * trusted, which hides the button rather than opening a broken chat.
     */
    get whatsappDigits() {
        const value = this.rawValue.trim();
        if (!value) {
            return "";
        }

        const digits = value.replace(/\D/g, "");

        // A number with no country code would send the message to whoever
        // owns that number in the *sender's* country. Better to show nothing
        // than to message a stranger, so require either a leading '+' or a
        // length that can only be international.
        const hasPlus = value.trim().startsWith("+");
        const hasIntlPrefix = value.trim().startsWith("00");

        if (!hasPlus && !hasIntlPrefix && digits.length < 11) {
            return "";
        }
        if (hasIntlPrefix) {
            return digits.replace(/^00/, "");
        }
        return digits;
    }

    get showWhatsapp() {
        return Boolean(this.whatsappDigits);
    }

    /**
     * Explains why the button is absent, so a missing country code looks
     * like a data problem rather than a broken feature.
     */
    get whatsappTitle() {
        return _t("Send a WhatsApp message");
    }

    get callTitle() {
        return _t("Call this number");
    }

    onWhatsappClick(ev) {
        ev.stopPropagation();
        ev.preventDefault();

        const digits = this.whatsappDigits;
        if (!digits) {
            this.notification.add(
                _t(
                    "This number has no country code, so WhatsApp cannot " +
                        "identify it. Add the international prefix, e.g. +20."
                ),
                { type: "warning" }
            );
            return;
        }

        // Open the compose dialog when the record is saved, so the message
        // can be templated and logged. On an unsaved record there is nothing
        // to log against, so go straight to WhatsApp.
        const record = this.props.record;
        if (record.resId && !record.dirty) {
            this.action.doAction({
                type: "ir.actions.act_window",
                name: _t("Send WhatsApp"),
                res_model: "cb.whatsapp.compose",
                view_mode: "form",
                views: [[false, "form"]],
                target: "new",
                context: {
                    default_res_model: record.resModel,
                    default_res_id: record.resId,
                    default_number: this.rawValue,
                },
            });
        } else {
            window.open(`https://wa.me/${digits}`, "_blank", "noopener");
        }
    }

    onCallClick(ev) {
        // Let the browser handle the tel: href natively — it hands off to
        // the OS dialler without navigating the page. We only log it.
        ev.stopPropagation();

        const record = this.props.record;
        if (record.resId) {
            this.orm
                .call("cb.whatsapp.message", "log_from_ui", [
                    "call",
                    this.rawValue,
                    record.resModel,
                    record.resId,
                ])
                .catch(() => {
                    // A failed log must never stop the call from connecting.
                });
        }
    }
}

export const cbPhoneField = {
    ...phoneField,
    component: CbPhoneField,
    displayName: _t("Phone (WhatsApp & Call)"),
    supportedTypes: ["char"],
    extractProps: ({ attrs }) => ({
        placeholder: attrs.placeholder,
    }),
};

registry.category("fields").add("cb_phone", cbPhoneField);
registry.category("fields").add("form.cb_phone", cbPhoneField);
