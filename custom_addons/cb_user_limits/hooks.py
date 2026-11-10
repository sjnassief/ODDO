# -*- coding: utf-8 -*-
"""Give the two named people the creator group.

Done in a post-install hook rather than in XML for two reasons:

* the usernames are not known when the module is written, and a `<record>` with
  a hard-coded login would create a user with an unusable password on a
  database where the name is spelled differently;
* a hook can say what it did. The upgrade log then either shows the two logins
  it granted the group to, or the exact command to run for the accounts that
  do exist - which is what the customer had to do by hand in the past.
"""

import logging

_logger = logging.getLogger(__name__)

#: Logins or names to look for. Comparison is case-insensitive and matches a
#: substring, so `mariam`, `Mariam Hassan` and `mariam@alrgaa.com` all hit.
CANDIDATES = ('mariam', 'efraim', 'ephraim')


def grant_creator_group(env):
    group = env.ref('cb_user_limits.group_user_creator', raise_if_not_found=False)
    if not group:
        return
    Users = env['res.users'].with_context(active_test=False)
    found = Users.browse()
    for candidate in CANDIDATES:
        domain = ['|', ('login', '=ilike', candidate), ('name', '=ilike', candidate)]
        user = Users.search(domain, limit=1)
        if not user:
            domain = ['|', ('login', 'ilike', candidate), ('name', 'ilike', candidate)]
            user = Users.search(domain, limit=1)
        if user:
            found |= user

    if not found:
        _logger.info(
            "cb_user_limits: no account found for %s. Add the group "
            "\"Create Users (limited)\" to them by hand in Settings > Users.",
            ', '.join(CANDIDATES),
        )
        return

    missing = found - found.filtered(lambda u: group in u.groups_id)
    if missing:
        missing.write({'groups_id': [(4, group.id)]})
    _logger.info(
        "cb_user_limits: \"Create Users (limited)\" granted to %s",
        ', '.join('%s (%s)' % (u.name, u.login) for u in found),
    )
