# -*- coding: utf-8 -*-
"""Outbound WhatsApp / call log.

Every WhatsApp opened and every call started is recorded here as well as in
the record's chatter. The chatter entry is for the person working the
account; this table is for reporting — "how many times did we actually
contact this lead", "who is following up and who is not".

It is also the table the Cloud API will write into when it is enabled, which
is why it carries delivery-state fields that the deep-link mode leaves at
``sent``.
"""

from odoo import _, api, fields, models


class CbWhatsappMessage(models.Model):
    _name = "cb.whatsapp.message"
    _description = "CareerBook WhatsApp / Call Log"
    _order = "create_date desc, id desc"
    _rec_name = "display_name"

    # --- What ---------------------------------------------------------
    kind = fields.Selection(
        selection=[("whatsapp", "WhatsApp"), ("call", "Call")],
        required=True, default="whatsapp", index=True,
    )
    body = fields.Text(string="Message")
    number = fields.Char(string="Number", required=True, index=True)

    # --- Who / where --------------------------------------------------
    partner_id = fields.Many2one("res.partner", string="Customer", index=True)
    user_id = fields.Many2one(
        "res.users", string="Sent By", default=lambda self: self.env.user,
        index=True,
    )
    company_id = fields.Many2one(
        "res.company", default=lambda self: self.env.company, index=True,
    )

    # Generic link to the originating record. A reference field rather than
    # a m2o per model, so adding the buttons to a new model needs no schema
    # change here.
    res_model = fields.Char(string="Model", index=True)
    res_id = fields.Many2oneReference(
        string="Record ID", model_field="res_model", index=True,
    )
    resource_ref = fields.Reference(
        selection="_referenceable_models", compute="_compute_resource_ref",
        string="Record", readonly=True,
    )

    # --- Delivery -----------------------------------------------------
    # Deep-link mode can only ever prove "we opened the chat", so it stops at
    # `sent`. The remaining states exist for the Cloud API path.
    state = fields.Selection(
        selection=[
            ("sent", "Opened / Sent"),
            ("delivered", "Delivered"),
            ("read", "Read"),
            ("failed", "Failed"),
        ],
        default="sent", required=True, index=True,
    )
    channel = fields.Selection(
        selection=[
            ("link", "Deep link"),
            ("api", "Cloud API"),
        ],
        default="link", required=True,
        help="How the message left Odoo. 'Deep link' opens WhatsApp in the "
             "browser or desktop app; 'Cloud API' sends it server-side.",
    )
    error = fields.Text(readonly=True)

    display_name = fields.Char(compute="_compute_display_name_custom", store=False)

    # ==================================================================
    @api.model
    def _referenceable_models(self):
        """Models that can carry these buttons — i.e. those using the mixin."""
        models_ = self.env["ir.model"].sudo().search([
            ("transient", "=", False),
        ])
        result = []
        for model in models_:
            if model.model in self.env and \
                    "cb.whatsapp.mixin" in getattr(
                        self.env[model.model], "_inherit_module", []) or \
                    (model.model in self.env and
                     hasattr(self.env[model.model], "_cb_resolve_number")):
                result.append((model.model, model.name))
        return result or [("res.partner", "Contact")]

    @api.depends("res_model", "res_id")
    def _compute_resource_ref(self):
        for msg in self:
            if msg.res_model and msg.res_id and msg.res_model in self.env:
                msg.resource_ref = f"{msg.res_model},{msg.res_id}"
            else:
                msg.resource_ref = False

    @api.depends("kind", "partner_id", "number", "create_date")
    def _compute_display_name_custom(self):
        for msg in self:
            who = msg.partner_id.name or msg.number or ""
            verb = _("WhatsApp") if msg.kind == "whatsapp" else _("Call")
            msg.display_name = f"{verb} — {who}"

    # ==================================================================
    @api.model
    def _log(self, kind, number, record=None, body=None, channel="link",
             state="sent"):
        """Create a log line. Never raises — logging must not block sending."""
        vals = {
            "kind": kind,
            "number": number,
            "body": body,
            "channel": channel,
            "state": state,
        }
        if record is not None and record:
            vals["res_model"] = record._name
            vals["res_id"] = record.id
            partner = record._cb_partner_for_phone() \
                if hasattr(record, "_cb_partner_for_phone") else None
            if partner:
                vals["partner_id"] = partner.id
        return self.sudo().create(vals)

    @api.model
    def log_from_ui(self, kind, number, res_model=None, res_id=None, body=None):
        """RPC entry point for the field widget.

        A thin, explicitly-named wrapper around ``_log``: calling the
        underscore-prefixed internal directly from JS would couple the
        front-end to a private signature, and Odoo blocks RPC to methods
        starting with an underscore anyway.
        """
        record = None
        if res_model and res_id and res_model in self.env:
            candidate = self.env[res_model].browse(res_id)
            if candidate.exists():
                # check_access_rule via a read: never log against a record
                # the caller cannot see.
                try:
                    candidate.read(["id"])
                    record = candidate
                except Exception:  # noqa: BLE001
                    record = None

        entry = self._log(kind, number, record=record, body=body)

        if record is not None and hasattr(record, "_cb_log_interaction"):
            icp = self.env["ir.config_parameter"].sudo()
            param = "cb_whatsapp.log_calls" if kind == "call" \
                else "cb_whatsapp.log_chatter"
            if icp.get_param(param, "1") not in ("0", "False"):
                record._cb_log_interaction(kind, number, body)

        return entry.id

    def action_open_record(self):
        """Jump from the log back to the lead / order / ticket."""
        self.ensure_one()
        if not (self.res_model and self.res_id):
            return False
        return {
            "type": "ir.actions.act_window",
            "res_model": self.res_model,
            "res_id": self.res_id,
            "view_mode": "form",
            "target": "current",
        }
