# -*- coding: utf-8 -*-
"""Company-level brand defaults.

Keeps the CareerBook color pair in sync with `res.company`, which is what
Odoo's transactional email layouts and PDF document layouts read from.
"""

from odoo import models, fields

CB_NAVY = "#002244"
CB_TEAL = "#00BFA5"


class ResCompany(models.Model):
    _inherit = "res.company"

    primary_color = fields.Char(default=CB_NAVY)
    secondary_color = fields.Char(default=CB_TEAL)
