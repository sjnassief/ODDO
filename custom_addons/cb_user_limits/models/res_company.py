# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class ResCompany(models.Model):
    _inherit = 'res.company'

    cb_user_cap = fields.Integer(
        string='User creation limit',
        default=6,
        help="How many active internal users this database may hold. Once the "
             "number is reached, members of \"Create Users (limited)\" can no "
             "longer create a user and are asked to report to the "
             "administration.\n\n"
             "Administrators (Access Rights or Settings) are not limited. "
             "Set 0 to remove the limit.",
    )
    cb_user_count = fields.Integer(
        string='Active internal users',
        compute='_compute_cb_user_count',
        help="Users this limit applies to, portal and public users excluded.",
    )

    @api.depends('cb_user_cap')
    def _compute_cb_user_count(self):
        users = self.env['res.users']
        count = users._cb_count_internal_users()
        for company in self:
            company.cb_user_count = count
