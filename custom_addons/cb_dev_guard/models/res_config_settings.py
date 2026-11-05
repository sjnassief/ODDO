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
        web client refuses to save the Settings page while a required field is
        empty — ``Invalid fields: Customer Account``, on **every** tab, because
        all the apps of the Settings page are one record. There is no server
        side check to blame: the toast is raised by the client itself
        (``addons/web/static/src/model/relational_model/record.js``,
        ``_checkValidity``), which looks at the *record in memory*, whatever the
        field is visible or not.

        The value therefore has to be non-empty **in the record the client
        builds**, and that record is ``default_get`` + ``onchange``. Both are
        covered here and in ``onchange`` below, and ``create`` repairs the
        value once more in case the client sends it empty anyway.

        ``website`` turns the field into a computed one
        (``addons/website/models/res_config_settings.py:87``,
        ``config.website_id.auth_signup_uninvited or 'b2b'``), so it has no
        ``config_parameter`` left to read and ``default_get`` alone used to
        leave the field out of the record entirely — which is exactly the
        toast this account kept getting.
        """
        values = super().default_get(fields)
        name = 'auth_signup_uninvited'
        account = self._fields.get(name)
        if not account or (fields and name not in fields):
            return values
        if values.get(name) in self.CUSTOMER_ACCOUNT_VALUES:
            return values
        values[name] = self._cb_customer_account_fallback(account)
        return values

    def onchange(self, values, field_names, fields_spec):
        """Same value again in the record the client keeps after an onchange.

        ``default_get`` only seeds the record: every edit of the page sends the
        whole thing back through ``onchange``, and a field the client did not
        get a value for stays empty — and blocks the save — even though it is
        invisible on that tab.
        """
        result = super().onchange(values, field_names, fields_spec)
        name = 'auth_signup_uninvited'
        account = self._fields.get(name)
        if not account:
            return result
        returned = result.get('value') or {}
        if returned.get(name) in self.CUSTOMER_ACCOUNT_VALUES:
            return result
        if name in returned or (fields_spec and name in fields_spec):
            returned[name] = self._cb_customer_account_fallback(account)
            result['value'] = returned
        return result

    @api.model_create_multi
    def create(self, vals_list):
        """Last line of defence, for a client that sends the field empty.

        Only a value that is *there* and empty is repaired: adding the key to a
        save that never mentioned the field would rewrite
        ``auth_signup.invitation_scope`` (or the website's own value) on settings
        pages that do not even show it.
        """
        account = self._fields.get('auth_signup_uninvited')
        if account:
            for values in vals_list:
                if 'auth_signup_uninvited' in values \
                        and not values['auth_signup_uninvited']:
                    values['auth_signup_uninvited'] = \
                        self._cb_customer_account_fallback(account)
        return super().create(vals_list)

    #: Values `auth_signup` accepts for the *Customer Account* field.
    CUSTOMER_ACCOUNT_VALUES = ('b2b', 'b2c')

    #: Name of the system parameter the field reads when it has one.
    CUSTOMER_ACCOUNT_PARAMETER = 'auth_signup.invitation_scope'

    def _cb_customer_account_fallback(self, field):
        """A value that field can display — never ``None``, never a stranger."""
        allowed = self.CUSTOMER_ACCOUNT_VALUES

        # `website` computes the field over the current website, and its
        # selection is `website.auth_signup_uninvited or 'b2b'`.
        website_model = self.env.get('website')
        if website_model is not None:
            try:
                website = website_model.get_current_website()
                candidate = website.auth_signup_uninvited if website else False
            except Exception:                     # noqa: BLE001 — display only
                candidate = False
            if candidate in allowed:
                return candidate

        candidate = self.env['ir.config_parameter'].sudo().get_param(
            self.CUSTOMER_ACCOUNT_PARAMETER)
        if candidate in allowed:
            return candidate

        try:
            candidate = field.default(self) if field.default else False
        except Exception:                         # noqa: BLE001 — display only
            candidate = False
        return candidate if candidate in allowed else 'b2c'
