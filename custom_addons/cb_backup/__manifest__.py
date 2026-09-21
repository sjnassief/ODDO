# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — Backup Manager',
    'version': '17.0.1.0.0',
    'summary': 'Scheduled and on-demand backups of the full database + filestore.',
    'description': """
CareerBook Backup Manager
=========================

Backs up **everything** — the PostgreSQL database *and* the filestore
(attachments, images, documents) — on a schedule, without ever needing the
master password or the /web/database/manager screen.

What it does
------------
* **Backup destinations** — one or more configured targets, each with its
  own folder, format, schedule and retention policy.
* **Formats** — ``zip`` (SQL dump + filestore, restorable through Odoo's own
  database manager) or ``pg_dump -Fc`` (database only, smaller and faster).
* **Automatic rotation** — keep the last *N* backups and/or everything
  younger than *N* days; older files are pruned after each successful run.
* **Scheduled** — a daily ``ir.cron`` walks every active destination that is
  due, so hourly/daily/weekly/monthly cadences all work from one job.
* **Full audit trail** — every attempt is logged as a ``cb.backup.log``
  record with duration, size, and the error text when it fails.
* **Failure alerts** — an email goes out to a configurable list of
  recipients the moment a backup fails.
* **One-click download** — any successful backup can be downloaded straight
  from the UI.

Safety notes
------------
Restores are intentionally **not** automated: writing over a live database
is a decision that should involve a human and Odoo's own database manager.
The log record shows the exact file to restore.

Backups contain the entire database in clear text. Point the destination at
a directory that is on persistent, access-controlled storage — on Render or
Railway that means a path under the mounted disk (e.g. ``/var/lib/odoo``),
because anything else vanishes on the next deploy.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Administration/Backup',
    'license': 'LGPL-3',
    'depends': ['base', 'mail'],
    'data': [
        'security/cb_backup_security.xml',
        'security/ir.model.access.csv',
        'data/mail_template_data.xml',
        'data/ir_cron_data.xml',
        'views/cb_backup_dest_views.xml',
        'views/cb_backup_log_views.xml',
        'views/cb_backup_menus.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
