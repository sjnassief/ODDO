# -*- coding: utf-8 -*-
{
    'name': 'User Creation Limit',
    'version': '17.0.1.0.0',
    'summary': 'Let named staff create users up to a limit, without giving them Settings',
    'description': """
User Creation Limit
===================
Odoo only lets a user *create* users if they have ``Access Rights``
(``base.group_erp_manager``), and that group is practically an administrator:
its members can edit groups and escalate themselves to anything. Giving it to
two team leaders so they can add a colleague also hands them the keys.

This module adds a narrow path instead:

* a **Create Users** group that carries ``res.users`` create/write *without*
  ``Access Rights``, and the ``Users`` menu item the create button lives behind;
* a **User creation cap** on the company (6 by default). Once the number of
  active internal users reaches the cap, nobody in that group can create
  another one - they get a message telling them to ask the administration;
* a small validator so the people covered by the cap cannot edit the cap, hand
  out ``Settings`` or ``Access Rights``, or let someone else do it for them.

Access Rights holders and the superuser are not affected: an administrator can
still create users and raise the cap.
    """,
    'author': 'ALRGAA TOOLS',
    'license': 'LGPL-3',
    'category': 'Hidden/Tools',
    'depends': ['base', 'hr', 'hr_expense'],
    'post_init_hook': 'post_init_hook',
    'data': [
        'security/cb_user_limits_groups.xml',
        'security/ir.model.access.csv',
        'views/res_company_views.xml',
        'views/ir_ui_menu_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
