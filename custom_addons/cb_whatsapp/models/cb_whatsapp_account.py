# -*- coding: utf-8 -*-
"""WhatsApp Cloud API account — prepared, not enabled.

Why this exists now
-------------------
The deep-link mode shipped in this module cannot put the conversation
*inside* Odoo: WhatsApp Web sends ``X-Frame-Options: DENY``, so Meta does
not allow it in an iframe, and no module can work around that. The only
supported way to read and write WhatsApp messages from within an application
is Meta's **Cloud API**.

Standing that up is mostly *your* work, not code:

1. A **Meta Business account** with the business verified (Meta's review can
   take several days).
2. A **phone number** registered to WhatsApp Business — it cannot already be
   in use on the normal WhatsApp app.
3. **Message templates** submitted to Meta and approved. Outside a 24-hour
   window from the customer's last message you may only send an approved
   template, not free text.
4. Per-conversation **fees** charged by Meta.

Because none of that is instant, this model holds the credentials and the
send/receive plumbing so the switch-over is a configuration step rather than
a rewrite. ``_send_via_api`` is intentionally the single unimplemented
method: everything around it — logging, templates, the compose wizard, the
chatter entries — already works and is exercised by the deep-link path.

Nothing here runs unless an account record exists and is marked active.
"""

import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class CbWhatsappAccount(models.Model):
    _name = "cb.whatsapp.account"
    _description = "CareerBook WhatsApp Cloud API Account"
    _rec_name = "name"

    name = fields.Char(required=True, default="WhatsApp Business")
    active = fields.Boolean(
        default=False,
        help="Turn on only once the Meta credentials below are complete and "
             "verified. While this is off, the module uses deep links.",
    )
    company_id = fields.Many2one(
        "res.company", default=lambda self: self.env.company, required=True,
    )

    # --- Meta credentials ---------------------------------------------
    phone_number_id = fields.Char(
        string="Phone Number ID",
        help="From Meta Business Suite > WhatsApp > API Setup. This is the "
             "numeric ID, not the phone number itself.",
    )
    business_account_id = fields.Char(string="WhatsApp Business Account ID")
    access_token = fields.Char(
        string="Access Token",
        help="A permanent System User token. Temporary tokens expire after "
             "24 hours and will break sending without warning.",
        groups="cb_whatsapp.group_cb_whatsapp_admin",
    )
    webhook_verify_token = fields.Char(
        string="Webhook Verify Token",
        help="An arbitrary secret you also enter in Meta's webhook setup, "
             "used to prove the callback really came from Meta.",
        groups="cb_whatsapp.group_cb_whatsapp_admin",
    )
    api_version = fields.Char(default="v21.0", required=True)

    # --- Status -------------------------------------------------------
    state = fields.Selection(
        selection=[
            ("draft", "Not configured"),
            ("ready", "Ready"),
            ("error", "Error"),
        ],
        default="draft", readonly=True,
    )
    last_error = fields.Text(readonly=True)

    # ==================================================================
    @api.model
    def _get_active(self):
        """The account to use, or an empty recordset for deep-link mode."""
        return self.search([
            ("active", "=", True),
            ("company_id", "=", self.env.company.id),
            ("state", "=", "ready"),
        ], limit=1)

    def _endpoint(self):
        self.ensure_one()
        return (
            f"https://graph.facebook.com/{self.api_version}/"
            f"{self.phone_number_id}/messages"
        )

    # ==================================================================
    def action_test_connection(self):
        """Validate the credentials before anyone relies on them."""
        self.ensure_one()
        missing = [
            label for label, value in (
                (_("Phone Number ID"), self.phone_number_id),
                (_("Access Token"), self.access_token),
            ) if not value
        ]
        if missing:
            self.write({
                "state": "error",
                "last_error": _("Missing: %s", ", ".join(missing)),
            })
            raise UserError(_(
                "These fields are still empty:\n\n%s", "\n".join(missing)
            ))

        try:
            import requests
            response = requests.get(
                f"https://graph.facebook.com/{self.api_version}/"
                f"{self.phone_number_id}",
                params={"access_token": self.access_token},
                timeout=15,
            )
            if response.status_code == 200:
                self.write({"state": "ready", "last_error": False})
                return {
                    "type": "ir.actions.client",
                    "tag": "display_notification",
                    "params": {
                        "title": _("WhatsApp"),
                        "message": _("Connection successful."),
                        "type": "success",
                    },
                }
            payload = response.json() if response.content else {}
            message = payload.get("error", {}).get("message", response.text)
            self.write({"state": "error", "last_error": message})
            raise UserError(_("Meta rejected the credentials:\n\n%s", message))

        except ImportError as exc:
            raise UserError(_(
                "The `requests` library is not installed on the server, so "
                "the Cloud API cannot be used. Deep-link mode is unaffected."
            )) from exc
        except UserError:
            raise
        except Exception as exc:  # noqa: BLE001
            self.write({"state": "error", "last_error": str(exc)})
            raise UserError(_("Could not reach Meta:\n\n%s", exc)) from exc

    # ==================================================================
    def _send_via_api(self, number, body, record=None):
        """Send a message server-side.

        NOT WIRED UP YET — see the module header. When enabling this, note
        that Meta only accepts free text inside the 24-hour customer service
        window; outside it the payload must reference an approved template,
        so this method will need a template-vs-text branch.
        """
        self.ensure_one()
        raise UserError(_(
            "Cloud API sending is not enabled yet.\n\n"
            "The module is currently using WhatsApp deep links, which work "
            "without a Meta account. To send from inside Odoo you first need "
            "a verified Meta Business account, a registered WhatsApp number "
            "and approved message templates."
        ))
