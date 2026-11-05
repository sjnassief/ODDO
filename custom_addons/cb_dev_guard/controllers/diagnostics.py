# -*- coding: utf-8 -*-
"""A read-only answer to "why does this administrator see that?".

``GET /cb_dev_guard/whoami`` returns, for the account asking, the groups it
holds, which of the guarded groups it has, how many users it can actually see
(against the count on the Settings page), whether the Settings app is in its
menu tree, and whether the actions behind the Settings buttons are readable
for it.

It exists because a deployment has no shell: when a customer says "Logs in,
sees Settings, clicking Users does nothing", the alternative to this endpoint
is guessing. It is restricted to Settings administrators, it is read-only, and
it only ever describes the account making the request.
"""

import logging

from odoo import http
from odoo.http import request

from ..models.cb_limited_admin import _group_names
from ..models.cb_tech_admin import (
    TECH_ADMIN_LOGIN,
    is_settings_admin,
    is_tech_admin,
)

_logger = logging.getLogger(__name__)

#: Groups whose presence explains the whole policy.
GROUPS_TO_REPORT = (
    'base.group_user',
    'base.group_erp_manager',
    'base.group_system',
    'base.group_no_one',
    'cb_dev_guard.group_tech_admin',
    'cb_dev_guard.group_limited_admin',
    'website.group_website_designer',
)

#: The buttons of the Settings page that used to open nothing.
ACTIONS_TO_REPORT = (
    'base.action_res_users',                    # Manage Users
    'base.action_view_base_language_install',   # Add Languages
    'base.action_res_company_form',             # Manage Companies
)


class CbDiagnostics(http.Controller):

    @http.route('/cb_dev_guard/whoami', type='http', auth='user',
                methods=['GET'], csrf=False)
    def whoami(self, **kwargs):
        env = request.env
        if not is_settings_admin(env):
            return request.make_json_response(
                {'error': 'not a Settings administrator'}, status=403)

        user = env.user.sudo()
        payload = {
            'login': user.login,
            'uid': user.id,
            'is_technical_administrator': is_tech_admin(env),
            # `res.groups` has no `complete_name` in Odoo 17 (that field
            # belongs to `ir.ui.menu`): reading it here answered 500 instead
            # of the diagnosis.
            'groups': _group_names(user.groups_id),
            'checks': {},
            'settings_app': {},
            'users': {},
            'actions': {},
        }

        for xmlid in GROUPS_TO_REPORT:
            group = env.ref(xmlid, raise_if_not_found=False)
            payload['checks'][xmlid] = bool(group) and user.has_group(xmlid)

        settings_menu = env.ref('base.menu_administration',
                                raise_if_not_found=False)
        visible_menus = env['ir.ui.menu']._visible_menu_ids()
        payload['settings_app'] = {
            'menu_exists': bool(settings_menu),
            'menu_visible': bool(settings_menu) and settings_menu.id in visible_menus,
            'general_settings_menu_visible': bool(env.ref(
                'base_setup.menu_config', raise_if_not_found=False))
                and env.ref('base_setup.menu_config').id in visible_menus,
        }

        payload['users'] = {
            'visible_to_me': env['res.users'].search_count([]),
            'visible_to_me_internal': env['res.users'].search_count(
                [('share', '=', False), ('active', '=', True)]),
            'internal_with_technical_administrator': env['res.users'].sudo(
            ).search_count([('share', '=', False), ('active', '=', True)]),
            'logins_visible_to_me': sorted(
                env['res.users'].search([]).mapped('login')),
        }
        technical_user = env['res.users'].sudo().search(
            [('login', '=ilike', TECH_ADMIN_LOGIN)], limit=1)
        payload['users']['technical_administrator_visible_to_me'] = bool(
            technical_user) and technical_user in env['res.users'].search([])

        # Can this account open the record behind each Settings button?
        for xmlid in ACTIONS_TO_REPORT:
            action = env.ref(xmlid, raise_if_not_found=False)
            entry = {'exists': bool(action)}
            if action:
                try:
                    action.read(['name'])
                    entry['readable'] = True
                    entry['name'] = action.name
                except Exception as error:            # noqa: BLE001 — report it
                    entry['readable'] = False
                    entry['error'] = str(error).strip().splitlines()[0]
            payload['actions'][xmlid] = entry

        # The count shown on the Settings page, computed the same way.
        try:
            settings = env['res.config.settings'].new({})
            payload['settings_app']['active_user_count'] = getattr(
                settings, 'active_user_count', None)
            payload['settings_app']['form_creatable'] = True
        except Exception as error:                    # noqa: BLE001
            payload['settings_app']['form_creatable'] = False
            payload['settings_app']['form_error'] = str(
                error).strip().splitlines()[0]

        _logger.info("cb_dev_guard: diagnostics asked by %s", user.login)
        return request.make_json_response(payload)
