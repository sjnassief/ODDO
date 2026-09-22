# -*- coding: utf-8 -*-
"""Compose dialog shown before WhatsApp opens.

The extra click buys three things that matter in practice: the number can be
corrected when the record holds a bad one, the message can be adjusted
before a customer sees it, and the touchpoint gets logged. The dialog opens
pre-filled, so the normal path is still just "glance, click Open".
"""

import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class CbWhatsappCompose(models.TransientModel):
    _name = "cb.whatsapp.compose"
    _description = "Compose WhatsApp Message"

    # --- Target -------------------------------------------------------
    res_model = fields.Char(required=True, readonly=True)
    res_id = fields.Integer(required=True, readonly=True)
    record_name = fields.Char(readonly=True)

    partner_id = fields.Many2one("res.partner", readonly=True, string="Customer")
    number = fields.Char(
        string="WhatsApp Number", required=True,
        help="International format, e.g. +20 100 123 4567.",
    )
    number_warning = fields.Char(readonly=True)

    # --- Message ------------------------------------------------------
    template_id = fields.Many2one(
        "cb.whatsapp.template", string="Template",
        domain="[('id', 'in', available_template_ids)]",
    )
    available_template_ids = fields.Many2many(
        "cb.whatsapp.template", compute="_compute_available_templates",
    )
    body = fields.Text(string="Message")

    token_help = fields.Html(compute="_compute_token_help", readonly=True)

    # ==================================================================
    # Defaults
    # ==================================================================
    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)

        model = values.get("res_model") or self.env.context.get("default_res_model")
        res_id = values.get("res_id") or self.env.context.get("default_res_id")
        if not (model and res_id and model in self.env):
            return values

        record = self.env[model].browse(res_id)
        if not record.exists():
            return values

        values["record_name"] = record.display_name

        partner = record._cb_partner_for_phone() \
            if hasattr(record, "_cb_partner_for_phone") else None
        if partner:
            values["partner_id"] = partner.id

        number = record._cb_resolve_number() \
            if hasattr(record, "_cb_resolve_number") else False
        if number:
            values["number"] = number
        else:
            # Offer the raw number so the user can fix it in place, rather
            # than making them go and edit the record first.
            raw = record._cb_raw_number() \
                if hasattr(record, "_cb_raw_number") else False
            values["number"] = raw or ""
            values["number_warning"] = _(
                "This number has no country code, so WhatsApp may not "
                "recognise it. Add the country prefix (e.g. +20)."
            )

        # Pre-select the best template and render it.
        lang = record._cb_template_lang() \
            if hasattr(record, "_cb_template_lang") else None
        templates = self.env["cb.whatsapp.template"]._templates_for(model, lang)
        if templates:
            values["template_id"] = templates[0].id
            values["body"] = templates[0]._render_for(record)

        return values

    # ==================================================================
    # Computes
    # ==================================================================
    @api.depends("res_model")
    def _compute_available_templates(self):
        for wizard in self:
            if not wizard.res_model:
                wizard.available_template_ids = False
                continue
            lang = None
            record = wizard._record()
            if record and hasattr(record, "_cb_template_lang"):
                lang = record._cb_template_lang()
            wizard.available_template_ids = \
                self.env["cb.whatsapp.template"]._templates_for(
                    wizard.res_model, lang
                )

    @api.depends("res_model")
    def _compute_token_help(self):
        """List the placeholders, so authors do not have to guess."""
        tokens = self.env["cb.whatsapp.template"]._available_tokens()
        items = "".join(
            f"<code>{{{{ {key} }}}}</code> <span class='text-muted'>"
            f"{label}</span><br/>"
            for key, label in tokens.items()
        )
        html = (
            "<div class='small text-muted'>"
            "<b>Available placeholders</b><br/>" + items + "</div>"
        )
        for wizard in self:
            wizard.token_help = html

    # ==================================================================
    # Onchange
    # ==================================================================
    @api.onchange("template_id")
    def _onchange_template_id(self):
        """Re-render when a different template is picked.

        Overwrites the body unconditionally: the user explicitly asked for
        another template, so silently keeping their previous text would be
        the surprising behaviour.
        """
        if not self.template_id:
            return
        record = self._record()
        self.body = self.template_id._render_for(record)

    # ==================================================================
    # Helpers
    # ==================================================================
    def _record(self):
        self.ensure_one()
        if self.res_model and self.res_id and self.res_model in self.env:
            record = self.env[self.res_model].browse(self.res_id)
            return record if record.exists() else None
        return None

    # ==================================================================
    # Actions
    # ==================================================================
    def action_open_whatsapp(self):
        """Build the deep link, log it, and hand the URL to the browser."""
        self.ensure_one()

        import re
        digits = re.sub(r"\D", "", self.number or "")
        if len(digits) < 8:
            raise UserError(_(
                "“%s” does not look like a valid international phone "
                "number.\n\nUse the full form including the country code, "
                "for example +20 100 123 4567.", self.number or ""
            ))

        from urllib.parse import quote
        url = f"https://wa.me/{digits}"
        if self.body:
            url += f"?text={quote(self.body)}"

        record = self._record()
        icp = self.env["ir.config_parameter"].sudo()

        # Chatter entry
        if record is not None and \
                icp.get_param("cb_whatsapp.log_chatter", "1") not in ("0", "False"):
            if hasattr(record, "_cb_log_interaction"):
                record._cb_log_interaction("whatsapp", self.number, self.body)

        # Reporting log
        self.env["cb.whatsapp.message"]._log(
            "whatsapp", self.number, record=record, body=self.body,
            channel="link",
        )

        open_mode = icp.get_param("cb_whatsapp.open_mode", "new_tab")
        return {
            "type": "ir.actions.act_url",
            "url": url,
            # `new` = a new browser tab. WhatsApp Web cannot be iframed
            # (Meta sends X-Frame-Options: DENY), so there is no in-Odoo
            # option to offer here.
            "target": "new" if open_mode == "new_tab" else "self",
        }

    def action_call(self):
        """Dial the number via the OS handler."""
        self.ensure_one()
        record = self._record()
        icp = self.env["ir.config_parameter"].sudo()

        if record is not None and \
                icp.get_param("cb_whatsapp.log_calls", "1") not in ("0", "False"):
            if hasattr(record, "_cb_log_interaction"):
                record._cb_log_interaction("call", self.number)

        self.env["cb.whatsapp.message"]._log(
            "call", self.number, record=record, channel="link",
        )

        return {
            "type": "ir.actions.act_url",
            "url": f"tel:{self.number}",
            "target": "self",
        }
