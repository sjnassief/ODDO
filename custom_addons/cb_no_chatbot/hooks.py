# -*- coding: utf-8 -*-
"""CareerBook — keep every chatbot switched off, without deleting anything.

Three different "chatbots" live in an Odoo 17 database, and they are all
disabled here:

* **OdooBot** (``mail_bot``) — the bot in Discuss. Its per-user state is
  forced to ``disabled`` so no onboarding/conversation is ever started.
* **Chatbot scripts** (``chatbot.script``, Live Chat app) — every existing
  script is archived and new ones are born archived.
* **Live-chat rules / website button** (``im_livechat.channel.rule`` and
  ``website.channel_id``) — the bot is detached from every rule and the
  website is unlinked from its live-chat channel, which is what makes the
  bubble disappear from the public site.

Nothing is deleted. Text, steps, answers, channels, conversations and
visitors all stay in the database; only the ``active`` flags and the
links are changed, so everything can be put back.

Switching it back on
--------------------
Set the system parameter ``cb_no_chatbot.allow`` to ``1`` (Settings →
Technical → System Parameters) and the guards below stop forcing the
archived state: you can then reactivate a script and attach it to a rule
again. The website button comes back from *Website → Settings → Live Chat*
once you pick a channel again.
"""

import json
import logging

_logger = logging.getLogger(__name__)

#: When set to "1" the guards stop forcing the "off" state.
ALLOW_PARAM = 'cb_no_chatbot.allow'

#: Backup of the chatbot ⇄ live-chat-rule links removed by the install hook,
#: as a JSON object ``{"<rule id>": <chatbot script id>}``.
SAVED_RULES_PARAM = 'cb_no_chatbot.saved_rule_links'


def chatbots_allowed(env):
    """Whether the operator explicitly re-enabled chatbots for this database."""
    return env['ir.config_parameter'].sudo().get_param(ALLOW_PARAM) == '1'


# ---------------------------------------------------------------------------
# Individual steps (each one is a no-op when the related app is absent)
# ---------------------------------------------------------------------------
def _archive_scripts(env):
    if 'chatbot.script' not in env:
        return 0
    scripts = env['chatbot.script'].sudo().with_context(active_test=False).search(
        [('active', '=', True)])
    if scripts:
        _logger.info(
            "CareerBook: archiving %d chatbot script(s): %s",
            len(scripts), ', '.join(scripts.mapped('title')))
        scripts.write({'active': False})
    return len(scripts)


def _detach_rules(env):
    if 'im_livechat.channel.rule' not in env:
        return 0
    Rule = env['im_livechat.channel.rule'].sudo()
    rules = Rule.search([('chatbot_script_id', '!=', False)])
    if not rules:
        return 0
    # remember the links first: the scripts themselves are untouched, only the
    # association goes away, and this lets it be restored by hand.
    mapping = {}
    for rule in rules:
        mapping[str(rule.id)] = rule.chatbot_script_id.id
    env['ir.config_parameter'].sudo().set_param(
        SAVED_RULES_PARAM, json.dumps(mapping, sort_keys=True))
    _logger.info(
        "CareerBook: detaching the chatbot from %d live-chat rule(s) "
        "(previous links saved in %s)", len(rules), SAVED_RULES_PARAM)
    rules.write({
        'chatbot_script_id': False,
        'chatbot_only_if_no_operator': False,
    })
    return len(rules)


def _detach_websites(env):
    """Unlink the live-chat channel from every website: this is the bubble."""
    if 'website' not in env or 'channel_id' not in env['website']._fields:
        return 0
    websites = env['website'].sudo().search([('channel_id', '!=', False)])
    for website in websites:
        _logger.info(
            "CareerBook: removing the live-chat channel %r from website %r",
            website.channel_id.name, website.name)
    if websites:
        websites.write({'channel_id': False})
    return len(websites)


def _disable_odoobot(env):
    if 'odoobot_state' not in env['res.users']._fields:
        return 0
    users = env['res.users'].sudo().with_context(active_test=False).search(
        [('odoobot_state', 'not in', ('disabled', False))])
    if users:
        _logger.info("CareerBook: switching OdooBot off for %d user(s)",
                     len(users))
        users.write({'odoobot_state': 'disabled'})
    return len(users)


def disable_all_chatbots(env):
    """Run every step. Idempotent, safe to call more than once."""
    if chatbots_allowed(env):
        _logger.info(
            "CareerBook: chatbots are allowed (%s=1), nothing to disable",
            ALLOW_PARAM)
        return
    total = (_archive_scripts(env) + _detach_rules(env)
             + _detach_websites(env) + _disable_odoobot(env))
    if total:
        _logger.info("CareerBook: chatbots are off (%d item(s) updated, "
                     "nothing deleted)", total)


def post_init_hook(env):
    disable_all_chatbots(env)
