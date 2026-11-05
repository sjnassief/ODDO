# -*- coding: utf-8 -*-
"""Unlock/lock wizard behind the systray lock icon.

The password travels as a plain method argument (never a model field), so
it is not persisted anywhere — not in this transient's table, not in
logs. The expected value is read live from the server configuration
(``db_password``): on Railway/Render that is the database password set on
the platform, and changing it there changes the gate password on the next
deploy.
"""

import hmac
import logging
import time

from odoo import _, api, models
from odoo.exceptions import AccessError
from odoo.http import request
from odoo.tools import config

from .cb_tech_admin import TECH_ADMIN_LOCKED, TECH_ADMIN_ONLY, is_tech_admin

_logger = logging.getLogger(__name__)

MAX_FAILED_ATTEMPTS = 5
FAILURE_COOLDOWN = 15 * 60  # seconds
FAIL_WINDOW = 60 * 60  # reset the counter after an hour without failures
DEFAULT_TTL_MINUTES = 120

_FAILS_PARAM = 'cb_dev_gate.fails'  # "<count>|<lock_until>|<last_fail_ts>"


class CbDevGate(models.TransientModel):
    _name = 'cb.dev.gate'
    _description = 'CareerBook Developer Gate'

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @api.model
    def _ttl_seconds(self):
        minutes = int(
            self.env['ir.config_parameter'].sudo().get_param(
                'cb_dev_gate.ttl_minutes', DEFAULT_TTL_MINUTES)
            or DEFAULT_TTL_MINUTES
        )
        return max(1, minutes) * 60

    @api.model
    def _expected_password(self):
        # The developer password IS the database password the server runs
        # with. Never stored in the Odoo database; read live so platform
        # password changes propagate automatically.
        return config.get('db_password') or ''

    @api.model
    def _read_fails(self, now):
        """Failure counter, stored as a plain row in ir_config_parameter.

        Deliberately NOT read through the ORM: ``get_param`` is ormcache'd,
        and the write happens on an independent cursor (see _write_fails),
        which would not invalidate this process's cache. Raw SQL on the
        request cursor always sees the latest committed value.
        """
        self.env.cr.execute(
            "SELECT value FROM ir_config_parameter WHERE key = %s",
            [_FAILS_PARAM])
        row = self.env.cr.fetchone()
        if not row:
            return 0, 0.0, 0.0
        raw = (row[0] or '').split('|')
        try:
            count = int(raw[0])
            lock_until = float(raw[1])
            last_fail = float(raw[2])
        except (IndexError, ValueError):
            return 0, 0.0, 0.0
        if now - last_fail > FAIL_WINDOW:
            # stale counter from a previous burst: start over
            return 0, 0.0, 0.0
        return count, lock_until, last_fail

    @api.model
    def _write_fails(self, count, lock_until, last_fail):
        """Write the counter on an INDEPENDENT cursor and commit it right
        away: this method is called immediately before raising (wrong
        password), and a normal write would be rolled back with the
        request's transaction — exactly like a session change would."""
        value = '%d|%s|%s' % (count, lock_until, last_fail)
        with self.env.registry.cursor() as cr:
            cr.execute(
                """
                INSERT INTO ir_config_parameter
                    (key, value, create_uid, write_uid, create_date, write_date)
                VALUES (%s, %s, 1, 1, now() at time zone 'UTC', now() at time zone 'UTC')
                ON CONFLICT (key) DO UPDATE
                    SET value = EXCLUDED.value,
                        write_date = now() at time zone 'UTC'
                """,
                [_FAILS_PARAM, value])

    # ------------------------------------------------------------------
    # Actions (called from the lock systray dialog)
    # ------------------------------------------------------------------
    @api.model
    def action_unlock(self, password=''):
        # Identity first, password second: the database password alone is
        # not enough any more. Restricting the gate to one login (rather
        # than to the whole admin group) is what makes it a real lock — the
        # other administrators cannot open it at all.
        if not is_tech_admin(self.env):
            _logger.warning(
                "CareerBook dev gate: unlock refused for '%s' (developer "
                "gate belongs to the technical administrator)",
                self.env.user.login)
            raise AccessError(TECH_ADMIN_ONLY)
        if not request:
            raise AccessError(_(
                "The developer gate can only be unlocked from the "
                "web interface."))

        now = time.time()
        count, lock_until, _last = self._read_fails(now)
        if lock_until > now:
            raise AccessError(_(
                "Too many wrong attempts — try again in %d minutes."
            ) % max(1, round((lock_until - now) / 60)))

        expected = self._expected_password()
        provided = password or ''
        if not expected or not hmac.compare_digest(
                provided.encode('utf-8'), expected.encode('utf-8')):
            count += 1
            _logger.warning(
                "CareerBook dev gate: failed unlock attempt by '%s' "
                "(%d/%d)", self.env.user.login, count, MAX_FAILED_ATTEMPTS)
            if count >= MAX_FAILED_ATTEMPTS:
                self._write_fails(0, now + FAILURE_COOLDOWN, now)
            else:
                self._write_fails(count, 0, now)
            if not expected:
                raise AccessError(_(
                    "The developer gate password is not configured "
                    "(the server has no database password set)."))
            raise AccessError(_("Wrong developer password."))

        self._write_fails(0, 0, 0)
        ttl = self._ttl_seconds()
        request.session['cb_dev_unlock_until'] = now + ttl
        _logger.info(
            "CareerBook dev gate: unlocked by '%s' for %d minutes",
            self.env.user.login, ttl // 60)
        return True

    @api.model
    def action_lock(self):
        if request and not is_tech_admin(self.env):
            raise AccessError(TECH_ADMIN_LOCKED)
        if request:
            request.session['cb_dev_unlock_until'] = 0
            _logger.info(
                "CareerBook dev gate: locked by '%s'", self.env.user.login)
        return True
