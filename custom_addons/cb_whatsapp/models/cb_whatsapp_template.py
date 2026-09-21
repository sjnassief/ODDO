# -*- coding: utf-8 -*-
"""Reusable WhatsApp message templates.

Deliberately *not* ``mail.template``: those render QWeb with full access to
the record, which is powerful but means any user who can edit a template can
execute arbitrary expressions server-side. A WhatsApp template is a short
plain-text message written by sales staff, so it uses a closed set of
``{{ placeholder }}`` tokens instead — no expression evaluation, nothing to
inject.
"""

import logging
import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

#: Only these tokens are substituted. Anything else is left as literal text,
#: which makes a typo visible to the author rather than silently blank.
_TOKEN_RE = re.compile(r"\{\{\s*([a-z_][a-z0-9_]*)\s*\}\}")


class CbWhatsappTemplate(models.Model):
    _name = "cb.whatsapp.template"
    _description = "CareerBook WhatsApp Template"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    model_id = fields.Many2one(
        "ir.model", string="Applies To", ondelete="cascade",
        domain=[("transient", "=", False)],
        help="Leave empty to make this template available everywhere.",
    )
    model_name = fields.Char(
        related="model_id.model", store=True, readonly=True, string="Model Name",
    )

    lang = fields.Selection(
        selection="_lang_selection",
        string="Language",
        help="Shown when the customer's language matches. Leave empty for "
             "any language.",
    )

    body = fields.Text(
        required=True,
        help="The message text. Use {{ placeholders }} — see the list below.",
    )

    note = fields.Char(string="Internal Note")

    @api.model
    def _lang_selection(self):
        """All known languages, not just the installed ones.

        ``res.lang.get_installed()`` would be the obvious choice, but it
        makes the field's valid values depend on database state: the Arabic
        starter templates ship with ``lang="ar_001"`` and would fail to load
        on a database where Arabic has not been activated yet. Listing every
        language keeps the data importable, and an unused language simply
        never matches a customer.
        """
        langs = self.env["res.lang"].with_context(active_test=False).search([])
        return [(lang.code, lang.name) for lang in langs]

    # ==================================================================
    # Validation
    # ==================================================================
    @api.constrains("body")
    def _check_body_length(self):
        """WhatsApp deep links break well before this, but a very long URL
        is truncated by some browsers — fail loudly instead."""
        for tmpl in self:
            if tmpl.body and len(tmpl.body) > 4000:
                raise ValidationError(_(
                    "The message is too long (%s characters). WhatsApp links "
                    "become unreliable beyond about 4000.", len(tmpl.body)
                ))

    # ==================================================================
    # Rendering
    # ==================================================================
    @api.model
    def _available_tokens(self):
        """Documented placeholders, for the help text and the wizard."""
        return {
            "customer_name": _("The customer's name"),
            "record_name": _("Name of the current record"),
            "user_name": _("Your name"),
            "company_name": _("Your company's name"),
            "opportunity": _("Opportunity name (CRM)"),
            "expected_revenue": _("Expected revenue (CRM)"),
            "order_name": _("Order reference (Sales)"),
            "amount": _("Total amount"),
            "amount_due": _("Amount still due (Invoices)"),
            "due_date": _("Due date (Invoices)"),
            "ticket_name": _("Ticket subject (Helpdesk)"),
            "ticket_number": _("Ticket number (Helpdesk)"),
        }

    def _render_for(self, record):
        """Substitute tokens using the record's own context.

        Unknown tokens are left untouched on purpose: a template author who
        writes ``{{ custmer_name }}`` sees their typo in the preview instead
        of an unexplained blank in a message to a client.
        """
        self.ensure_one()
        values = record._cb_template_context() if record else {}

        def replace(match):
            key = match.group(1)
            if key in values and values[key] not in (None, False):
                return str(values[key])
            return match.group(0)

        return _TOKEN_RE.sub(replace, self.body or "")

    # ==================================================================
    # Lookup
    # ==================================================================
    @api.model
    def _templates_for(self, model_name, lang=None):
        """Templates usable for a model, best match first.

        Ordering matters: a template written for this exact model in the
        customer's own language should be the one pre-selected.
        """
        domain = [
            "|", ("model_name", "=", model_name), ("model_name", "=", False),
        ]
        templates = self.search(domain)

        def rank(tmpl):
            return (
                0 if tmpl.model_name == model_name else 1,
                0 if (lang and tmpl.lang == lang) else (1 if not tmpl.lang else 2),
                tmpl.sequence,
            )

        return templates.sorted(rank)
