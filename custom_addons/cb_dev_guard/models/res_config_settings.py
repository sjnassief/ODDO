# -*- coding: utf-8 -*-
"""What the Settings page shows a limited administrator.

Two numbers on that page are computed with ``sudo`` on purpose in Odoo
(``addons/base_setup/models/res_config_settings.py``), so they ignore the
record rule that hides the technical administrator:

    active_user_count = self.env['res.users'].sudo().search_count(
        [('share', '=', False)])

The customer sees "2 Active Users" for a database with one. The count is
recomputed here without the technical administrator, and only for the
accounts that are not technical administrators themselves.
"""

from odoo import api, models

from .cb_tech_admin import TECH_ADMIN_LOGIN, is_tech_admin


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    @api.depends('company_id')
    def _compute_active_user_count(self):
        # ``active_user_count`` lives in `base_setup`, which is auto-installed
        # with every database; when it is absent this method is never called.
        try:
            super()._compute_active_user_count()
        except AttributeError:
            return
        if is_tech_admin(self.env):
            return
        count = self.env['res.users'].sudo().search_count([
            ('share', '=', False),
            ('login', 'not ilike', TECH_ADMIN_LOGIN),
        ])
        for record in self:
            record.active_user_count = count

    # ------------------------------------------------------------------
    # "Invalid fields: Customer Account"
    # ------------------------------------------------------------------
    @api.model
    def default_get(self, fields):
        """Never hand the web client an unusable *Customer Account* value.

        ``auth_signup`` declares ``auth_signup_uninvited`` as
        ``required="True"`` (``sale`` re-declares it the same way), and the
        client refuses to save the Settings page while a required field is
        empty — ``Invalid fields: Customer Account``, on **every** tab, because
        all the apps of the Settings page are one record. Odoo's own code reads
        that value straight from the system parameter and does not validate it,
        so an empty or unknown ``auth_signup.invitation_scope`` reaches the
        client untouched. This override coerces it back to a value the radio can
        show, after ``cb.limited.admin`` has already repaired the stored
        parameter — belt and braces, because the parameter stays editable by
        hand from the interface.

        ``website`` re-declares the field as *computed* (``config_parameter =
        False``); there it computes its own fallback ('b2b'), so this override
        must not invent a value for it.
        """
        values = super().default_get(fields)
        name = 'auth_signup_uninvited'
        account = self._fields.get(name)
        if not account or (fields and name not in fields):
            return values
        if values.get(name) in self.CUSTOMER_ACCOUNT_VALUES:
            return values
        if values.get(name) is None and account.compute:
            return values                  # `website`: the compute decides
        values[name] = self._cb_customer_account_fallback(account)
        return values

    #: Values `auth_signup` accepts for the *Customer Account* field.
    CUSTOMER_ACCOUNT_VALUES = ('b2b', 'b2c')

    def _cb_customer_account_fallback(self, field):
        """A value that field can display: its own default, else 'b2c'."""
        default = field.default(self) if field.default else 'b2c'
        return default if default in self.CUSTOMER_ACCOUNT_VALUES else 'b2c'
