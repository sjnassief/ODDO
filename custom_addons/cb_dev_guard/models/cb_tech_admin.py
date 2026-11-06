# -*- coding: utf-8 -*-
"""Identity of the CareerBook technical administrator.

One single account — ``me@shadyjad.com`` — owns the developer gate:

* it is the only user who can unlock the gate (even with the database
  password, any other administrator is refused);
* it is the only user who can turn developer mode on;
* it is the only user who can install / remove / update apps;
* it is the only user who can rewrite record rules or access rights;
* its ``res.users`` record is invisible to every other user (including the
  other administrators), while it keeps seeing all of them.

The login is deliberately **hard-coded**: a configuration value or a
security group would be editable by any other administrator, which would
make the whole protection self-defeating. Renaming that login is therefore
blocked in the UI too (see ``models/res_users.py``) — it can only be
changed from the server with a direct SQL update.
"""

from odoo.http import request

TECH_ADMIN_LOGIN = 'me@shadyjad.com'

# Raised whenever a non-technical administrator reaches a protected feature.
TECH_ADMIN_ONLY = (
    "CareerBook security\n"
    "This action is reserved to the technical administrator.\n\n"
    "أمان CareerBook\n"
    "هذا الإجراء مقصور على المسؤول التقني (Tech Admin) فقط."
)

# Raised when a limited administrator reaches a switch that is his to lose.
LIMITED_ADMIN_ONLY = (
    "CareerBook\n"
    "This is reserved to the technical administrator. Settings "
    "administrators keep the configuration screens, but not the switches "
    "that can undo the protection (apps, groups, users, website).\n\n"
    "CareerBook\n"
    "هذا الإجراء مقصور على المسؤول التقني. مسؤولو الإعدادات يحتفظون بشاشات "
    "التهيئة، لكن ليس بالمفاتيح التي تُلغي الحماية: التطبيقات، الصلاحيات، "
    "المستخدمون، الموقع."
)

# Raised by the developer gate (unlock, debug mode, app management).
TECH_ADMIN_LOCKED = (
    "CareerBook developer gate\n"
    "Developer mode and app management are locked, and only the technical "
    "administrator can unlock them.\n\n"
    "بوابة المطور في CareerBook\n"
    "وضع المطور وإدارة التطبيقات مقفولان، ولا يفتحهما إلا المسؤول التقني."
)


def is_tech_admin(env):
    """Whether the *current* user of ``env`` is the technical administrator.

    Compares logins (case-insensitively) instead of ids or group membership:
    the answer stays correct even if the account is archived or if the id
    changes during a database restore.
    """
    # ``sudo`` on purpose: this helper is called from record-rule evaluation
    # as well, where a rule-restricted read of a ``res.users`` field could
    # re-enter the rule ; and a restricted read would hide the very account
    # we are looking for from everybody else.
    login = (env.user.sudo().login or '').strip().lower()
    return bool(login) and login == TECH_ADMIN_LOGIN


def tech_admin_ids(env):
    """Ids of the technical administrator account(s), archived ones included.

    Runs with ``sudo`` on purpose: the account is filtered out of every
    ordinary ``res.users`` search by the record rule installed with this
    module, so a plain search would come back empty for exactly the users
    this helper is meant to protect the account from.
    """
    return env['res.users'].sudo().with_context(active_test=False).search(
        [('login', '=ilike', TECH_ADMIN_LOGIN)]).ids


def is_settings_admin(env):
    """Whether the current user is an administrator of the Settings app.

    Group-based on purpose: it covers every current and future
    administrator without a list of logins to maintain.
    """
    user = env.user.sudo()
    return bool(user.has_group('base.group_system')
                or user.has_group('base.group_erp_manager'))



# ----------------------------------------------------------------------
# Access policy — how much a Settings administrator keeps
# ----------------------------------------------------------------------
#: System parameter holding the policy: ``open`` (default) or ``strict``.
#: Readable and writable from Settings → Technical → Parameters, so a project
#: can go back to the locked-down behaviour without a code change or a deploy.
ACCESS_POLICY_PARAM = 'cb_dev_guard.access_policy'

#: Everything the Settings administrator keeps: the Settings app in full, the
#: permissions, the security configuration — but still no Apps menu, no
#: developer mode, no user creation/deletion.
ACCESS_POLICY_OPEN = 'open'

#: The 17.0.1 policy: Settings administrators lose the website groups, the
#: Technical Features group, app management and the security configuration.
ACCESS_POLICY_STRICT = 'strict'

_STRICT_VALUES = ('strict', '0', 'false', 'off', 'no', 'disabled')
_OPEN_VALUES = ('open', '1', 'true', 'on', 'yes', 'enabled', '')


def access_policy(env):
    """``open`` or ``strict`` — never raises, for use in hot paths."""
    try:
        value = env['ir.config_parameter'].sudo().get_param(
            ACCESS_POLICY_PARAM, ACCESS_POLICY_OPEN)
    except Exception:                      # noqa: BLE001 — policy is best effort
        return ACCESS_POLICY_OPEN
    text = str(value or '').strip().lower()
    if text in _STRICT_VALUES:
        return ACCESS_POLICY_STRICT
    return ACCESS_POLICY_OPEN


def is_open_policy(env):
    """Whether Settings administrators keep every permission (the default)."""
    return access_policy(env) == ACCESS_POLICY_OPEN


def is_restricted_admin(env):
    """A Settings administrator the **strict** policy still limits.

    Used by the overrides that used to call ``is_limited_admin`` directly: in
    ``open`` mode they must all stand down, while the developer gate, the
    Apps/Technical menus and the user create/delete rules keep working —
    those are not permissions, they are the two things the module is for.
    """
    return is_limited_admin(env) and not is_open_policy(env)


def is_limited_admin(env):
    """Whether the current *request* comes from a limited administrator.

    A limited administrator is any Settings administrator but the technical
    one. The check is request-scoped: command-line runs (``odoo-bin -i/-u``
    in the deploy entrypoint), cron jobs and module data loading must keep
    creating users and groups, which they do without an HTTP request.
    """
    if not request:
        return False
    if env.su:
        return False
    if is_tech_admin(env):
        return False
    return is_settings_admin(env)
