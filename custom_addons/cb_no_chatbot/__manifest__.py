# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — No Chatbot',
    'version': '17.0.1.0.0',
    'summary': 'Switches off OdooBot, Live Chat chatbot scripts and the website chat bubble — without deleting any data',
    'description': """
CareerBook — No Chatbot
=======================

This deployment has no use for a bot talking to customers or staff, so every
chatbot in Odoo 17 is switched **off** here — and nothing is deleted:

* **OdooBot** (``mail_bot``) — ``res.users.odoobot_state`` is forced to
  ``disabled`` for every user (existing ones through the install hook, new
  ones through :meth:`res.users.create`), so no onboarding conversation is
  ever started.
* **Chatbot scripts** (Live Chat app, ``chatbot.script``) — the existing
  scripts are archived and any new one is created archived, so the bot can
  never answer a visitor.
* **Live-chat rules** (``im_livechat.channel.rule``) — the bot is detached
  from every rule; the removed links are saved in the system parameter
  ``cb_no_chatbot.saved_rule_links`` and the rules themselves stay.
* **Website chat button** (``website.channel_id``, from
  ``website_livechat``) — the website is unlinked from its live-chat
  channel, which is what makes the bubble disappear from the public pages.

Nothing is deleted: the scripts, their steps and answers, the channels, the
past conversations and the visitors all stay in the database.

Re-enabling (deliberately)
--------------------------
Set the system parameter ``cb_no_chatbot.allow`` to ``1``. The guards stop
forcing the archived state, so a script can be reactivated and attached to a
rule again, and *Website → Settings → Live Chat* gives the bubble back.

Notes
-----
* The module auto-installs, and only where both ``mail`` and ``im_livechat``
  are installed, so a database without Live Chat is left completely alone.
* It writes configuration only on install; afterwards the ``create``/``write``
  guards keep a chatbot from coming back through the UI or an import.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Administration',
    'license': 'LGPL-3',
    'depends': ['mail', 'im_livechat'],
    'auto_install': True,
    'installable': True,
    'application': False,
    'data': [],
    'post_init_hook': 'post_init_hook',
}
