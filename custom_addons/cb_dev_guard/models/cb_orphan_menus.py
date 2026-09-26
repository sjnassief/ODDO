# -*- coding: utf-8 -*-
"""Hide menus belonging to modules that are installed in the database but
whose code is not on the addons path.

WHY THIS EXISTS
---------------
`deploy/excluded-addons.txt` keeps a set of AGPL-3 modules (``helpdesk_mgmt``,
``fieldservice*``, ``cb_whatsapp_helpdesk``) out of every production image.
If such a module was **already installed** in the target database before it
was excluded, the two halves disagree:

* the database still holds its menus, actions, views and ``ir_model`` rows;
* the registry has none of its models, because Odoo cannot find the code.

Odoo tolerates this — ``odoo/modules/loading.py`` logs
``"Some modules are not loaded, some dependencies or manifest may be
missing: [...]"`` and carries on — but the web client still renders the
leftover menus. Clicking one calls ``call_kw`` on a model the registry does
not have, and the user gets a raw traceback::

    KeyError: 'helpdesk.ticket'
    KeyError: 'fsm.order'

Deleting the records is not the answer: they are the module's own data, and
if the module is ever put back on the path its menus must return. So the
menus are **archived** (``active = False``), which is reversible — a later
``-u`` of that module rewrites the records from its XML and they come back
switched on.

WHAT IS NOT COVERED
-------------------
``ir.actions.actions`` has no ``active`` field, so an action reached directly
by URL (``/odoo/action-123``) can still raise. The menus are the only surface
the UI offers, which is what the reported errors came through.
"""

import logging

from odoo import api, models
from odoo.modules.module import get_modules

_logger = logging.getLogger(__name__)


class CbOrphanMenus(models.AbstractModel):
    _name = 'cb.orphan.menus'
    _description = 'Hide menus of modules missing from the addons path'

    def _register_hook(self):
        """Reconcile menus with the registry once per registry load.

        `_register_hook` is the one place that runs after every module has
        been loaded, with a usable environment, exactly once per registry
        (see `odoo/modules/loading.py`, STEP 9). Normal databases hit the
        early return below, so the steady-state cost is a single indexed
        query.
        """
        super()._register_hook()
        try:
            self.sudo()._cb_hide_orphan_menus()
        except Exception:
            # Never let housekeeping stop a registry from loading — a broken
            # cleanup that prevents boot is far worse than a stale menu.
            _logger.exception(
                "cb_dev_guard: could not reconcile menus with the addons path")

    # ------------------------------------------------------------------
    @api.model
    def _cb_hide_orphan_menus(self):
        missing = self._cb_missing_modules()
        if not missing:
            return 0

        menus = self._cb_menus_of(missing) | self._cb_menus_without_model()
        menus = menus.filtered('active')
        if not menus:
            return 0

        _logger.warning(
            "cb_dev_guard: %(modules)s %(verb)s installed in this database but "
            "%(pronoun)s code is not on the addons path (see "
            "deploy/excluded-addons.txt). Archiving %(count)s orphaned menu(s) "
            "so the web client stops offering models the registry does not "
            "have. Re-add the module to the image and upgrade it to restore "
            "them.",
            {
                'modules': ", ".join(sorted(missing)),
                'verb': "is" if len(missing) == 1 else "are",
                'pronoun': "its" if len(missing) == 1 else "their",
                'count': len(menus),
            },
        )
        menus.write({'active': False})
        # load_menus() is ormcached per user; without this the archived menus
        # keep being served to anyone with a warm cache until the next restart.
        self.env.registry.clear_cache()
        return len(menus)

    # ------------------------------------------------------------------
    @api.model
    def _cb_missing_modules(self):
        """Modules the database believes are installed but that are not
        present on disk."""
        available = set(get_modules())
        installed = self.env['ir.module.module'].sudo().search_read(
            [('state', 'in', ('installed', 'to upgrade', 'to remove'))],
            ['name'],
        )
        return {m['name'] for m in installed if m['name'] not in available}

    @api.model
    def _cb_menus_of(self, module_names):
        """Menus owned by those modules, found through their external ids.

        This catches the app's root menu as well as its children, so the
        whole app disappears from the launcher rather than leaving an empty
        tile behind.
        """
        data = self.env['ir.model.data'].sudo().search([
            ('module', 'in', list(module_names)),
            ('model', '=', 'ir.ui.menu'),
        ])
        return self.env['ir.ui.menu'].sudo().browse(data.mapped('res_id')).exists()

    @api.model
    def _cb_menus_without_model(self):
        """Safety net: any menu whose window action targets a model that is
        not in the registry.

        Covers menus created by hand, or by a module that is still installed
        but points at a model supplied by one that is not.
        """
        actions = self.env['ir.actions.act_window'].sudo().search_read(
            [('res_model', '!=', False)], ['res_model'])
        dead = {
            'ir.actions.act_window,%s' % a['id']
            for a in actions if a['res_model'] not in self.env.registry
        }
        if not dead:
            return self.env['ir.ui.menu'].sudo().browse()
        return self.env['ir.ui.menu'].sudo().search([('action', 'in', list(dead))])
