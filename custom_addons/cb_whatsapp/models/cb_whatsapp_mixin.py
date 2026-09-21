# -*- coding: utf-8 -*-
"""Shared WhatsApp / click-to-call behaviour.

Inheriting this mixin is all a model needs to gain both buttons. Keeping the
logic in one place means the number-resolution rules (which field wins, how
it is formatted, what happens when it is missing) cannot drift between CRM,
Contacts, Sales and Helpdesk.

Why numbers are formatted to E.164
----------------------------------
``wa.me`` and ``tel:`` both require an unambiguous international number.
A number stored as "0100 123 4567" is meaningless without a country, and
WhatsApp silently opens an empty "invalid number" page rather than erroring
— which looks like the button is broken. The mixin therefore resolves the
country from the record (then the partner, then the company) and refuses to
build a link it cannot make unambiguous.
"""

import logging
import re
from urllib.parse import quote

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class CbWhatsappMixin(models.AbstractModel):
    _name = "cb.whatsapp.mixin"
    _description = "CareerBook WhatsApp / Call actions"

    # ==================================================================
    # Computed helpers exposed to the views
    # ==================================================================
    cb_has_phone = fields.Boolean(
        compute="_compute_cb_phone_info",
        help="Technical: whether a usable number could be resolved. Drives "
             "the visibility of the WhatsApp and Call buttons.",
    )
    cb_phone_e164 = fields.Char(
        compute="_compute_cb_phone_info",
        help="Technical: the resolved number in E.164 form (+20100…).",
    )

    @api.depends_context("uid")
    def _compute_cb_phone_info(self):
        """Deliberately not stored.

        The source fields differ per model (``mobile``/``phone``/
        ``partner_id.phone``…), and a stored compute would need a
        ``depends`` covering all of them plus the partner's. Recomputing on
        read is cheap and always correct.
        """
        for record in self:
            number = record._cb_resolve_number()
            record.cb_phone_e164 = number or False
            record.cb_has_phone = bool(number)

    # ==================================================================
    # Number resolution — override points
    # ==================================================================
    def _cb_phone_field_priority(self):
        """Fields to try, best first.

        Mobile before landline: WhatsApp only works on a mobile, and a
        click-to-call that reaches a mobile is more likely to be answered.
        """
        return ["mobile", "phone", "partner_phone", "phone_sanitized"]

    def _cb_partner_for_phone(self):
        """The partner to fall back to when the record has no number."""
        self.ensure_one()
        for fname in ("partner_id", "commercial_partner_id", "customer_id"):
            if fname in self._fields and self[fname]:
                return self[fname]
        return self.env["res.partner"]

    def _cb_country_for_phone(self):
        """Country used to interpret a number written without a prefix."""
        self.ensure_one()
        if "country_id" in self._fields and self.country_id:
            return self.country_id
        partner = self._cb_partner_for_phone()
        if partner and partner.country_id:
            return partner.country_id
        return self.env.company.country_id

    def _cb_raw_number(self):
        """First non-empty number on the record, else on its partner."""
        self.ensure_one()
        for fname in self._cb_phone_field_priority():
            if fname in self._fields and self[fname]:
                return self[fname]

        partner = self._cb_partner_for_phone()
        if partner:
            for fname in ("mobile", "phone"):
                if fname in partner._fields and partner[fname]:
                    return partner[fname]
        return False

    def _cb_resolve_number(self):
        """Return the number in E.164, or False if it cannot be trusted."""
        self.ensure_one()
        raw = self._cb_raw_number()
        if not raw:
            return False

        country = self._cb_country_for_phone()
        try:
            # phone_validation's helper handles the awkward real-world cases
            # (00 prefixes, doubled +, national trunk digits).
            formatted = self._phone_format(
                number=raw, country=country,
                force_format="E164", raise_exception=False,
            )
        except Exception:  # noqa: BLE001 — never let a bad number break a view
            _logger.debug("cb_whatsapp: could not format %r", raw, exc_info=True)
            formatted = False

        if formatted:
            return formatted

        # Fallback: the number may already be international but unparseable
        # because phonenumbers is unavailable. Accept an explicit "+…" only —
        # guessing a country for a bare local number would silently dial the
        # wrong person.
        stripped = re.sub(r"[^\d+]", "", raw or "")
        if stripped.startswith("+") and len(stripped) > 8:
            return stripped
        return False

    # ==================================================================
    # Context for message templates
    # ==================================================================
    def _cb_template_context(self):
        """Values the placeholders in a message template can use.

        Each model adds its own in ``inherited_models.py``; this is the set
        every record can supply.
        """
        self.ensure_one()
        partner = self._cb_partner_for_phone()
        return {
            "customer_name": (partner.name if partner else "") or "",
            "record_name": self.display_name or "",
            "user_name": self.env.user.name or "",
            "company_name": self.env.company.name or "",
            "model_label": self._description or "",
        }

    def _cb_template_lang(self):
        """Prefer the customer's language — the message is for them."""
        self.ensure_one()
        partner = self._cb_partner_for_phone()
        return (partner.lang if partner and partner.lang else False) or \
            self.env.user.lang or "en_US"

    # ==================================================================
    # Link builders
    # ==================================================================
    def _cb_whatsapp_url(self, body=None):
        """Build the wa.me deep link.

        ``wa.me`` (rather than ``api.whatsapp.com``) is used because it is
        the link Meta documents for this purpose and it resolves correctly
        to the desktop app, the mobile app or web depending on the device.
        The number must carry no '+' or separators.
        """
        self.ensure_one()
        number = self.cb_phone_e164
        if not number:
            raise UserError(_(
                "No usable phone number was found on this record.\n\n"
                "Add a mobile number (with its country code, e.g. "
                "+20 100 123 4567) to the record or to its customer."
            ))

        digits = re.sub(r"\D", "", number)
        url = f"https://wa.me/{digits}"
        if body:
            url += f"?text={quote(body)}"
        return url

    def _cb_call_url(self):
        self.ensure_one()
        number = self.cb_phone_e164
        if not number:
            raise UserError(_(
                "No usable phone number was found on this record."
            ))
        return f"tel:{number}"

    # ==================================================================
    # Actions
    # ==================================================================
    def action_cb_whatsapp(self):
        """Open the compose wizard so the message can be reviewed first.

        Going straight to WhatsApp would be one click fewer, but it would
        also send whatever the template produced with no chance to correct
        a wrong name or add a sentence. The wizard is pre-filled, so the
        common path is still "glance, click Open".
        """
        self.ensure_one()
        if not self.cb_has_phone:
            raise UserError(_(
                "No usable phone number was found on this record.\n\n"
                "Add a mobile number (with its country code) to the record "
                "or to its customer first."
            ))

        return {
            "type": "ir.actions.act_window",
            "name": _("Send WhatsApp"),
            "res_model": "cb.whatsapp.compose",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_res_model": self._name,
                "default_res_id": self.id,
            },
        }

    def action_cb_call(self):
        """Open the ``tel:`` link and log the attempt.

        Returns an ``ir.actions.act_url`` with ``target: self``: the browser
        hands a ``tel:`` URL to the OS dialler without navigating away, so
        the user stays on the record.
        """
        self.ensure_one()
        url = self._cb_call_url()
        self._cb_log_interaction("call", self.cb_phone_e164)
        return {
            "type": "ir.actions.act_url",
            "url": url,
            "target": "self",
        }

    # ==================================================================
    # Chatter logging
    # ==================================================================
    def _cb_log_interaction(self, kind, number, body=None):
        """Record the touchpoint in the chatter.

        The conversation itself happens outside Odoo, so without this the
        CRM history would show a silent gap where a salesperson actually
        did reach out. Logged as a note (not a message) so it does not
        notify followers.
        """
        self.ensure_one()
        if not hasattr(self, "message_post"):
            return

        if kind == "whatsapp":
            icon, label = "fa-whatsapp", _("WhatsApp sent")
        else:
            icon, label = "fa-phone", _("Call started")

        parts = [
            f'<p><i class="fa {icon}" role="img"></i> '
            f'<b>{label}</b> &mdash; {number}</p>'
        ]
        if body:
            escaped = (
                body.replace("&", "&amp;")
                    .replace("<", "&lt;")
                    .replace(">", "&gt;")
                    .replace("\n", "<br/>")
            )
            parts.append(
                f'<blockquote style="border-inline-start:3px solid #25D366;'
                f'padding-inline-start:10px;color:#555;">{escaped}</blockquote>'
            )

        try:
            self.message_post(
                body="".join(parts),
                message_type="comment",
                subtype_xmlid="mail.mt_note",
            )
        except Exception:  # noqa: BLE001 — logging must never block the action
            _logger.warning(
                "cb_whatsapp: could not log %s on %s,%s",
                kind, self._name, self.id, exc_info=True,
            )
