# -*- coding: utf-8 -*-
"""Developer-mode gate.

Odoo activates debug mode from a plain URL parameter (``?debug=1``,
``?debug=assets``, ``?debug=tests``, …). The single choke point is
``ir.http._handle_debug``, called on every dispatch by the ``web`` module.
This override swallows any attempt to *activate* a debug mode unless the
session **belongs to the technical administrator** (``me@shadyjad.com``)
*and* has unlocked the CareerBook developer gate. Turning debug OFF stays
allowed, and a debug mode left over from an earlier session of another
account is cleared on the next request.

The session flag (``cb_dev_unlock_until``) is only a time window: who is
allowed to use it is decided on every single request, so a stolen copied
session cookie, another user in the same browser or a flag left behind by
a login switch cannot grant anything.
"""

import time

from odoo import models
from odoo.http import request
from odoo.tools.misc import str2bool

from .cb_tech_admin import is_tech_admin


class Http(models.AbstractModel):
    _inherit = 'ir.http'

    # ------------------------------------------------------------------
    # Gate state
    # ------------------------------------------------------------------
    @classmethod
    def _cb_is_tech_admin(cls, env=None):
        """Whether the current user is the technical administrator."""
        try:
            return is_tech_admin(env if env is not None else request.env)
        except Exception:
            # No env yet (early dispatch, broken session): never assume yes.
            return False

    @classmethod
    def _cb_dev_unlocked(cls, env=None):
        """Whether the current request may use gated developer features.

        Contexts without an HTTP request (CLI installs with ``odoo-bin -i``,
        cron threads, registry loads) are always considered unlocked: the
        deployment path must keep working.

        With a request, BOTH conditions are required: the technical
        administrator is logged in, and his session is inside the unlock
        window.
        """
        if not request:
            return True
        if not cls._cb_is_tech_admin(env):
            return False
        try:
            until = request.session.get('cb_dev_unlock_until') or 0
        except Exception:
            return False
        return until > time.time()

    # ------------------------------------------------------------------
    # Developer mode gate
    # ------------------------------------------------------------------
    @classmethod
    def _handle_debug(cls):
        unlocked = cls._cb_dev_unlocked()
        if not unlocked:
            # Kill a debug mode that is already in this session: it may have
            # been activated by another account in the same browser, or by
            # this account before it lost the right to use it.
            try:
                if request.session.debug:
                    request.session.debug = ''
            except Exception:
                pass
        debug = request.httprequest.args.get('debug')
        if debug is not None and not unlocked:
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
        # The lock icon is only offered to the technical administrator; for
        # anybody else there is nothing to unlock.
        info['cb_dev_tech_admin'] = self._cb_is_tech_admin(self.env)
        return info
