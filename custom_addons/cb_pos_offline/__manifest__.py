# -*- coding: utf-8 -*-
{
    'name': 'CareerBook — POS Offline Mode',
    'version': '17.0.1.0.0',
    'summary': 'Keeps the Point of Sale selling through an internet outage, '
               'and syncs everything automatically when the link returns.',
    'description': """
CareerBook POS Offline Mode
===========================

Stock Odoo already *buffers* orders when a request fails, but the session
does not truly survive an outage:

* **Reloading the tab while offline kills the session.** The POS assets are
  fetched from the server on every load; with no network the page never
  comes back — and an unattended till, a browser crash or an accidental
  refresh is exactly when that happens.
* **Queued orders wait for a human.** They only retry when the cashier
  notices the red indicator and clicks it.
* **The outage is nearly invisible.** A small status chip is easy to miss,
  so staff keep working unaware that nothing has been recorded.

This module closes all three gaps.

What it adds
------------
* **Service worker** — precaches the POS shell and serves it from cache
  when the network is unreachable, so a reload mid-outage still opens a
  working till.
* **Automatic resync** — a watcher retries the queue on an exponential
  backoff and reacts instantly to the browser's ``online`` event. No
  clicking required.
* **Unmissable status banner** — a persistent offline bar showing how many
  orders are waiting and when the next retry happens.
* **Guarded session close** — closing a session with unsynced orders is
  blocked, so takings can never be lost by ending the day early.
* **Order-queue inspector** — see and manually flush anything still pending.

Limits (deliberate, and worth stating)
--------------------------------------
Offline mode is *local to one browser*. Orders live in that browser's
storage until they sync, so:

* clearing site data while offline loses them;
* two tills offline at once cannot see each other's stock draw-down;
* electronic payment terminals need connectivity of their own — cash and
  manual card entry keep working, integrated terminals do not.
    """,
    'author': 'CareerBook Co',
    'website': 'https://www.careerbookpro.com',
    'category': 'Sales/Point of Sale',
    'license': 'LGPL-3',
    'depends': ['point_of_sale'],
    'data': [
        'views/pos_config_views.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            'cb_pos_offline/static/src/scss/offline.scss',
            'cb_pos_offline/static/src/js/offline_service.js',
            'cb_pos_offline/static/src/js/pos_store_patch.js',
            'cb_pos_offline/static/src/js/offline_banner.js',
            'cb_pos_offline/static/src/xml/offline_banner.xml',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}
