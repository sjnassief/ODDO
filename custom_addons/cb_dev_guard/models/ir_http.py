# -*- coding: utf-8 -*-
"""Developer-mode gate.

Odoo activates debug mode from a plain URL parameter (``?debug=1``,
``?debug=assets``, ``?debug=tests``, …). The single choke point is
``ir.http._handle_debug``, called on every dispatch by the ``web`` module.
This override swallows any attempt to *activate* a debug mode unless the
session has unlocked the CareerBook developer gate. Turning debug OFF
stays allowed.
"""

import time

from odoo import models
from odoo.http import request
from odoo.tools.misc import str2bool


class Http(models.AbstractModel):
    _inherit = 'ir.http'

    # ------------------------------------------------------------------
    # Gate state
    # ------------------------------------------------------------------
    @classmethod
    def _cb_dev_unlocked(cls):
        """Whether the current session may use gated developer features.

        Contexts without an HTTP request (CLI installs with ``odoo-bin -i``,
        cron threads, registry loads) are always considered unlocked: the
        deployment path must keep working.
        """
        if not request:
            return True
        try:
            until = request.session.get('cb_dev_unlock_until') or 0
        except Exception:
            return True
        return until > time.time()

    # ------------------------------------------------------------------
    # Developer mode gate
    # ------------------------------------------------------------------
    @classmethod
    def _handle_debug(cls):
        debug = request.httprequest.args.get('debug')
        if debug is not None and not cls._cb_dev_unlocked():
            # replicate web's mode parsing just to tell "activating" from
            # "disabling" — the value itself is left to super().
            from odoo.addons.web.models.ir_http import ALLOWED_DEBUG_MODES
            activating = any(
                mode != '' and (
                    mode in ALLOWED_DEBUG_MODES or str2bool(mode, mode)
                )
                for mode in (debug or '').split(',')
            )
            if activating:
                # Swallow the activation: the session keeps its current
                # (non-debug) mode, exactly as if the parameter was absent.
                return
        super()._handle_debug()

    # ------------------------------------------------------------------
    # Frontend state (drives the systray lock icon)
    # ------------------------------------------------------------------
    def session_info(self):
        info = super().session_info()
        info['cb_dev_unlocked'] = self._cb_dev_unlocked()
        return info
