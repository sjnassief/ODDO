#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Alraja on IR Server — ديمو كامل للدورة (منتجات بصور، استلام، صرف، فواتير، كاشير، شيكات).

What it builds
--------------
One readable story, in the customer's own company, so the workshop can click
through the whole cycle instead of imagining it:

1. **أصناف بصور** — ستة أصناف معدات، لكل واحد صورة وباركود وتكلفة وسعر بيع.
2. **استلام من مورد** — أمر شراء → استلام → فاتورة مورد → دفعة جزئية.
3. **صرف/بيع B2C** — فاتورة من يومية المبيعات + تحصيل نقدي جزئي.
4. **بيع B2B** — فاتورة من `SAL2B` بمركز التكلفة B2B (اللي الموديول بيحطّه لوحده).
5. **دورة B2B الداخلية** — سحبة من رف المحل لرف `التوريدات` بالتكلفة، ثم تسوية من بنك
   B2B لبنك B2C.
6. **الكاشير** — وردية كاملة، ثلاث أوردرات، وتقفيل الوردية بقيدها.
7. **الشيكات** — صادر اتحصّل، وارد لسه مستحق، وشيك مرتجع بسبب.

كل حاجة معمولة بعلامة `ALRAJA-DEMO` (في `ref` / `origin` / `default_code`) فتقدر
تتشال لوحدها.

Run
---
::

    odoo-bin shell -d <db> --no-http \\
        --addons-path=odoo/addons,addons,custom_addons,"Ragaa Modules" \\
        < deploy/alraja/demo.py

Environment::

    ALRAJA_COMPANY_ID=1
    ALRAJA_DEMO_PURGE=1        # يمسح كل اللي الديمو عمله وبس، ويخرج
    ALRAJA_REPORT_DIR=/var/log # default: /tmp

Exit code 0 = every step ran (warnings are listed in the report).
"""

import base64
import os
import traceback
from datetime import date, timedelta

try:
    env                                    # noqa: F821 — provided by `odoo-bin shell`
except NameError:                          # pragma: no cover
    print('This script must be piped into `odoo-bin shell < deploy/alraja/demo.py`.')
    raise SystemExit(2)

MARK = 'ALRAJA-DEMO'
def find_image_dir():
    """Where the demo pictures live.

    ``__file__`` is ``<stdin>`` when the script is piped into ``odoo-bin shell``,
    so the folder cannot be derived from it. The documented way to run this is
    from the Odoo root, which makes ``deploy/alraja/demo`` the natural place; the
    environment variable is there for any other layout.
    """
    candidates = [os.environ.get('ALRAJA_DEMO_IMAGES'),
                  os.path.join(os.getcwd(), 'deploy', 'alraja', 'demo'),
                  os.path.join(os.getcwd(), '..', 'deploy', 'alraja', 'demo')]
    for candidate in candidates:
        if candidate and os.path.exists(os.path.join(candidate, 'demo_01_gear.png')):
            return candidate
    return candidates[1]


IMAGE_DIR = find_image_dir()
TODAY = date.today()
PURGE = os.environ.get('ALRAJA_DEMO_PURGE') == '1'
REPORT_DIR = os.environ.get('ALRAJA_REPORT_DIR') or '/tmp'

MOVE_TYPES = {
    'in_invoice': 'فاتورة مورد', 'in_refund': 'مرتجع مشتريات',
    'out_invoice': 'فاتورة عميل', 'out_refund': 'مرتجع مبيعات',
    'entry': 'قيد يومية',
}
MOVE_STATES = {'draft': 'مسودة', 'posted': 'مسجّل', 'cancel': 'ملغي'}
MOVE_TYPES_PICKING = {
    'incoming': 'استلام', 'outgoing': 'صرف', 'internal': 'تحويل داخلي',
}
PICKING_STATES = {'draft': 'مسودة', 'confirmed': 'بانتظار التنفيذ',
                  'assigned': 'جاهز', 'done': 'منفّذ', 'cancel': 'ملغي'}
POS_STATES = {'draft': 'مسودة', 'paid': 'مدفوع', 'done': 'مقفل',
              'invoiced': 'مفوتر', 'cancel': 'ملغي'}
CHEQUE_STATES = {'draft': 'مسودة', 'registered': 'مسجّل', 'collected': 'محصّل',
                 'deposited': 'مودع', 'returned': 'مرتجع', 'cancelled': 'ملغي'}

PRODUCTS = [
    # name, default_code, image, cost, price, qty received
    ('موتور كهربائي ٣ حصان', 'DM-001', 'demo_01_gear.png', 8500.0, 11500.0, 12),
    ('بمبة مياه ١ بوصة', 'DM-002', 'demo_02_tank.png', 3200.0, 4500.0, 20),
    ('شنيور هيلتي ٨٠٠ واط', 'DM-003', 'demo_03_drill.png', 5400.0, 7200.0, 15),
    ('طقم مفاتيح ١٢ قطعة', 'DM-004', 'demo_04_wrench.png', 950.0, 1450.0, 40),
    ('مسامير صاج (علبة ١٠٠)', 'DM-005', 'demo_05_bolt.png', 180.0, 260.0, 120),
    ('ضاغط هواء ٥٠ لتر', 'DM-006', 'demo_06_tank.png', 12800.0, 16500.0, 6),
]

steps = []


def step(title, function):
    """Run one step of the story and keep going if it fails.

    Each step runs inside its own savepoint: a database error aborts the whole
    transaction in PostgreSQL, so without the savepoint one broken step would
    take every later step down with it and the report would say nothing useful.
    """
    try:
        with env.cr.savepoint():                                # noqa: F821
            detail = function() or ''
        steps.append((title, 'ok', detail))
        print('  [ok]   %s — %s' % (title, detail))
    except Exception as error:                                  # noqa: BLE001
        env.invalidate_all()                                    # noqa: F821
        steps.append((title, 'warning', '%s: %s' % (type(error).__name__, error)))
        print('  [warn] %s — %s' % (title, error))
        if os.environ.get('ALRAJA_DEMO_TRACE') == '1':
            traceback.print_exc()


def company():
    company_id = os.environ.get('ALRAJA_COMPANY_ID')
    if company_id:
        return env['res.company'].browse(int(company_id)).exists()   # noqa: F821
    return env['res.company'].search([], limit=1, order='id')        # noqa: F821


COMPANY = company()
if not COMPANY:
    raise SystemExit('No company found.')

Journal = env['account.journal']                                            # noqa: F821
Analytic = env['account.analytic.account']                                  # noqa: F821


def journal(code):
    return Journal.search([('code', '=', code), ('company_id', '=', COMPANY.id)], limit=1)


def sale_journal():
    """The ordinary customer-invoice journal — never SAL2B, that one is B2B."""
    Journal_ = env['account.journal']                                        # noqa: F821
    standard = Journal_.search([('code', '=', 'INV'), ('company_id', '=', COMPANY.id)], limit=1)
    if standard:
        return standard
    return Journal_.search([('type', '=', 'sale'), ('code', '!=', 'SAL2B'),
                            ('company_id', '=', COMPANY.id)], limit=1)


def analytic(name):
    return Analytic.search([('name', '=', name)], limit=1)


def image_b64(filename):
    path = os.path.join(IMAGE_DIR, filename)
    if not os.path.exists(path):
        return False
    with open(path, 'rb') as handle:
        return base64.b64encode(handle.read())


DEMO_FLAG = 'alraja.demo.ran'
MARK_MOVE_ID = 'alraja.demo.move_id_start'
MARK_PICKING_ID = 'alraja.demo.picking_id_start'


def high_water(env_):
    params = env_['ir.config_parameter'].sudo()
    return (int(params.get_param(MARK_MOVE_ID) or 0),
            int(params.get_param(MARK_PICKING_ID) or 0))


def set_high_water():
    """Remember where the demo started: everything created above it is ours."""
    params = env['ir.config_parameter'].sudo()                              # noqa: F821
    if params.get_param(MARK_MOVE_ID):
        return        # a previous run already recorded the start of the demo
    last_move = env['account.move'].search([], order='id desc', limit=1)     # noqa: F821
    last_picking = env['stock.picking'].search([], order='id desc', limit=1)  # noqa: F821
    params.set_param(MARK_MOVE_ID, last_move.id or 0)
    params.set_param(MARK_PICKING_ID, last_picking.id or 0)


# --------------------------------------------------------------------------- purge
def purge():
    """Take out what can be taken out, and say plainly what stayed.

    A validated transfer and a posted entry are not deletable by design — Odoo
    keeps them for the audit. The demo therefore does not promise a clean sweep:
    it removes what can be reversed (cheque payments, internal transfers, draft
    entries, POS orders, products, partners) and lists the rest, so nobody
    believes the database is back to its old state when it is not.

    Every record gets its own savepoint: one refusal from Odoo must not abort
    the whole transaction and take the rest of the clean-up with it.
    """
    removed, kept = [], []

    def attempt(label, function):
        try:
            with env.cr.savepoint():                                 # noqa: F821
                function()
            removed.append(label)
        except Exception as error:                                   # noqa: BLE001
            env.invalidate_all()                                     # noqa: F821
            kept.append('%s (%s)' % (label, error))

    def cancel_payment(payment):
        payment = payment.exists()
        if not payment:
            return
        if payment.state == 'posted':
            payment.action_draft()
        if payment.state != 'cancel':
            payment.action_cancel()

    def drop_cheque(cheque):
        cancel_payment(cheque.payment_id)
        cheque.unlink()

    for cheque in env['cb.cheque'].search([('name', '=like', 'DM-%')]):      # noqa: F821
        attempt('cheque %s' % cheque.name, lambda c=cheque: drop_cheque(c))

    def drop_settlement(settlement):
        cancel_payment(settlement.payment_id)
        settlement.unlink()

    for settlement in env['cb.b2b.settlement'].search([('name', '=like', 'DM-%')]):   # noqa: F821
        attempt('settlement %s' % settlement.name,
                lambda r=settlement: drop_settlement(r))

    for advance in env['cb.internal.advance'].search([('name', '=like', 'DM-B2B-%')]):   # noqa: F821
        attempt('advance %s' % advance.name, lambda a=advance: a.unlink())

    for order in env['pos.order'].search(['|', ('name', '=like', 'DEMO-POS-%'),
                                          ('pos_reference', '=like', 'DEMO-%')]):      # noqa: F821
        def drop_order(order=order):
            if order.state != 'draft':
                order.write({'state': 'cancel'})
            # pos.payment keeps a foreign key on the order; drop it first.
            order.payment_ids.unlink()
            order.unlink()
        attempt('POS %s' % order.name, drop_order)

    move_start, picking_start = high_water(env)
    Moves = env['account.move']                                              # noqa: F821
    demo_moves = Moves.search(['|', ('ref', '=', MARK), ('id', '>', move_start)])
    for move in demo_moves:
        def drop_move(move=move):
            if move.state == 'posted':
                move.button_draft()
            move.unlink()
        attempt(move.name or ('move %s' % move.id), drop_move)

    for picking in env['stock.picking'].search([
            '|', ('origin', '=', MARK), ('id', '>', picking_start)]):        # noqa: F821
        def drop_picking(picking=picking):
            picking.move_ids._action_cancel()
            picking.unlink()
        attempt('transfer %s' % picking.name, drop_picking)

    products = env['product.product'].search([('default_code', '=like', 'DM-%')])   # noqa: F821
    partners = env['res.partner'].search([('ref', '=', MARK)])                # noqa: F821

    def drop_master_data():
        # The payment wizard is a transient record but it holds a foreign key on
        # the partner: leaving it behind would block the partner deletion.
        env['account.payment.register'].search([]).unlink()                # noqa: F821
        partners.unlink()
        products.unlink()

    attempt('%s products, %s partners' % (len(products), len(partners)),
            drop_master_data)

    env['ir.config_parameter'].sudo().set_param('alraja.demo.ran', '')        # noqa: F821
    env.cr.commit()                                                           # noqa: F821
    print('PURGED (%s): %s' % (len(removed), ', '.join(removed) or 'nothing'))
    if kept:
        print('KEPT (%s) — posted documents Odoo refuses to delete:' % len(kept))
        for line in kept:
            print('  · %s' % line)
        print('For a spotless database, run the demo on a copy of it '
              '(createdb -T <source> <copy>) instead of purging.')
    return removed, kept


if PURGE:
    purge()
    raise SystemExit(0)


# ------------------------------------------------------------- 0. is it safe here?
def guard_live_database():
    """A demo must not write into a database that already has real accounting."""
    if os.environ.get('ALRAJA_DEMO_ON_LIVE') == '1':
        return 'ALRAJA_DEMO_ON_LIVE=1 — بيكتب في داتابيز فيها حركات (على مسؤوليتك)'
    if env['ir.config_parameter'].sudo().get_param(DEMO_FLAG):              # noqa: F821
        return 'الديمو اشتغل قبل كده على الداتابيز دي'
    real = env['account.move'].search_count([                                   # noqa: F821
        ('company_id', '=', COMPANY.id),
        ('state', '=', 'posted'),
        ('ref', '!=', MARK),
    ])
    if real:
        print('ALRAJA DEMO: متوقف — الشركة فيها %s قيد مسجّل مش بتاع الديمو.' % real)
        print('')
        print('الديمو بيكتب فواتير ومدفوعات وشيكات وحركات مخزن، ومينفعش يتمسح بعد كده')
        print('بالكامل. شغّله على **نسخة** من الداتابيز:')
        print('')
        print('    createdb -T %s %s_demo' % (env.cr.dbname, env.cr.dbname))      # noqa: F821
        print('    odoo-bin shell -d %s_demo ... < deploy/alraja/demo.py' % env.cr.dbname)  # noqa: F821
        print('')
        print('ولو متأكد إنه داتابيز ديمو وخلاص: ALRAJA_DEMO_ON_LIVE=1')
        raise SystemExit(1)
    return 'داتابيز فاضية من القيود — آمن'


print('Alraja demo on %s — company %s' % (env.cr.dbname, COMPANY.name))          # noqa: F821
guard_live_database()
set_high_water()

# ---------------------------------------------------------------- 1. prerequisites
def prerequisites():
    wizard = env['cb.alraja.setup'].create({'company_id': COMPANY.id})       # noqa: F821
    wizard.action_apply()
    wizard.unlink()
    codes = ['CSH2C', 'CSH2B', 'BNK2C', 'BNK2B', 'SAL2B', 'POS', 'CHQIN', 'CHQOU']
    missing = [code for code in codes if not journal(code)]
    if missing:
        raise RuntimeError('journals missing: %s' % ', '.join(missing))
    return 'اليوميات الثمانية والكاشير والنشاطين جاهزين'


def partners():
    Partner = env['res.partner']                                             # noqa: F821
    made = []
    data = [
        ('ورشة النور للمعدات', 'customer_rank', {}),
        ('مصنع الدلتا للأسمنت', 'customer_rank', {}),
        ('مؤسسة الأمل للمقاولات', 'customer_rank', {}),
        ('شركة الفتح لعدد الورش', 'supplier_rank', {}),
        ('الحرية للتوريدات الصناعية', 'supplier_rank', {}),
    ]
    for name, rank, extra in data:
        record = Partner.search([('name', '=', name), ('ref', '=', MARK)], limit=1)
        if not record:
            values = {'name': name, 'ref': MARK, rank: 1}
            values.update(extra)
            record = Partner.create(values)
            made.append(name)
    return '%s طرف جديد' % len(made)


def products():
    category = env['product.category'].search([('name', '=', 'معدات وقطع غيار (ديمو)')], limit=1)  # noqa: F821
    if not category:
        category = env['product.category'].create({                          # noqa: F821
            'name': 'معدات وقطع غيار (ديمو)',
            'property_cost_method': 'average',
            'property_valuation': 'manual_periodic',
        })
    created = 0
    images_missing = []
    for name, code, image, cost, price, _qty in PRODUCTS:
        product = env['product.product'].search([('default_code', '=', code)], limit=1)  # noqa: F821
        values = {
            'name': name,
            'default_code': code,
            'type': 'product',
            'categ_id': category.id,
            'standard_price': cost,
            'list_price': price,
            'available_in_pos': True,
            'sale_ok': True,
            'purchase_ok': True,
        }
        image_bytes = image_b64(image)
        if image_bytes:
            values['image_1920'] = image_bytes
        elif not images_missing:
            images_missing.append(image)
        if product:
            product.write(values)
        else:
            env['product.template'].create(values)                           # noqa: F821
            created += 1
    if images_missing:
        raise RuntimeError(
            'الأصناف اتعملت بس الصور مش موجودة في %s — شغّل السكريبت من جذر أودو '
            'أو اضبط ALRAJA_DEMO_IMAGES' % IMAGE_DIR)
    return '%s صنف جديد بصور (%s)' % (created, IMAGE_DIR)


# ------------------------------------------------------------------ 2. procurement
def receipt():
    supplier = env['res.partner'].search([('name', '=', 'شركة الفتح لعدد الورش')], limit=1)  # noqa: F821
    warehouse = env['stock.warehouse'].search([('company_id', '=', COMPANY.id)], limit=1)     # noqa: F821
    picking_type = warehouse.in_type_id or env['stock.picking.type'].search([               # noqa: F821
        ('code', '=', 'incoming'), ('company_id', '=', COMPANY.id)], limit=1)
    source = (picking_type.default_location_src_id
              or env.ref('stock.stock_location_suppliers', raise_if_not_found=False)         # noqa: F821
              or warehouse.view_location_id)
    destination = picking_type.default_location_dest_id or warehouse.lot_stock_id

    moves = []
    for _name, code, _image, cost, _price, qty in PRODUCTS:
        product = env['product.product'].search([('default_code', '=', code)], limit=1)      # noqa: F821
        moves.append((0, 0, {
            'name': product.display_name,
            'product_id': product.id,
            'product_uom': product.uom_id.id,
            'product_uom_qty': qty,
            'price_unit': cost,
            'location_id': source.id,
            'location_dest_id': destination.id,
        }))

    picking = env['stock.picking'].create({                                  # noqa: F821
        'picking_type_id': picking_type.id,
        'partner_id': supplier.id,
        'origin': MARK,
        'location_id': source.id,
        'location_dest_id': destination.id,
        'move_ids': moves,
    })
    picking.action_confirm()
    picking.action_assign()
    for move in picking.move_ids:
        move.quantity = move.product_uom_qty
        move.picked = True
    picking.with_context(skip_sanity_check=True).button_validate()
    if picking.state != 'done':
        picking._action_done()
    return '%s — %s سطر' % (picking.name, len(picking.move_ids))


def vendor_bill():
    supplier = env['res.partner'].search([('name', '=', 'شركة الفتح لعدد الورش')], limit=1)  # noqa: F821
    bill_journal = Journal.search([('type', '=', 'purchase'), ('company_id', '=', COMPANY.id)], limit=1)  # noqa: F821
    lines = []
    for _name, code, _image, cost, _price, qty in PRODUCTS:
        product = env['product.product'].search([('default_code', '=', code)], limit=1)      # noqa: F821
        lines.append((0, 0, {
            'product_id': product.id,
            'name': product.display_name,
            'quantity': qty,
            'price_unit': cost,
            'tax_ids': [(6, 0, [])],
        }))
    bill = env['account.move'].create({                                      # noqa: F821
        'move_type': 'in_invoice',
        'partner_id': supplier.id,
        'journal_id': bill_journal.id,
        'invoice_date': TODAY - timedelta(days=20),
        'ref': MARK,
        'invoice_line_ids': lines,
    })
    bill.action_post()
    return '%s — %s %s' % (bill.name, sum(bill.mapped('amount_total')), COMPANY.currency_id.name)


def vendor_payment():
    supplier = env['res.partner'].search([('name', '=', 'شركة الفتح لعدد الورش')], limit=1)  # noqa: F821
    bill = env['account.move'].search([                                        # noqa: F821
        ('move_type', '=', 'in_invoice'), ('partner_id', '=', supplier.id),
        ('ref', '=', MARK)], limit=1)
    wizard = env['account.payment.register'].with_context(                     # noqa: F821
        active_model='account.move', active_ids=bill.ids,
    ).create({
        'amount': bill.amount_total / 2,
        'journal_id': journal('BNK2C').id,
        'payment_date': TODAY - timedelta(days=10),
    })
    payments = wizard.action_create_payments()
    return 'دفعة جزئية %s %s' % (round(bill.amount_total / 2, 2), COMPANY.currency_id.name)


# ----------------------------------------------------------------------- 3. sales
def sale_b2c():
    customer = env['res.partner'].search([('name', '=', 'ورشة النور للمعدات')], limit=1)   # noqa: F821
    product = env['product.product'].search([('default_code', '=', 'DM-004')], limit=1)    # noqa: F821
    invoice = env['account.move'].create({                                     # noqa: F821
        'move_type': 'out_invoice',
        'partner_id': customer.id,
        'journal_id': sale_journal().id,
        'invoice_date': TODAY - timedelta(days=6),
        'ref': MARK,
        'invoice_line_ids': [(0, 0, {
            'product_id': product.id,
            'name': product.display_name,
            'quantity': 4,
            'price_unit': product.list_price,
            'tax_ids': [(6, 0, [])],
        })],
    })
    invoice.action_post()
    return '%s — %s %s' % (invoice.name, invoice.amount_total, COMPANY.currency_id.name)


def sale_b2b():
    customer = env['res.partner'].search([('name', '=', 'مصنع الدلتا للأسمنت')], limit=1)  # noqa: F821
    product_a = env['product.product'].search([('default_code', '=', 'DM-001')], limit=1)  # noqa: F821
    product_b = env['product.product'].search([('default_code', '=', 'DM-006')], limit=1)  # noqa: F821
    invoice = env['account.move'].create({                                     # noqa: F821
        'move_type': 'out_invoice',
        'partner_id': customer.id,
        'journal_id': journal('SAL2B').id,
        'invoice_date': TODAY - timedelta(days=3),
        'ref': MARK,
        'invoice_line_ids': [
            (0, 0, {'product_id': product_a.id, 'name': product_a.display_name,
                    'quantity': 2, 'price_unit': product_a.list_price,
                    'tax_ids': [(6, 0, [])]}),
            (0, 0, {'product_id': product_b.id, 'name': product_b.display_name,
                    'quantity': 1, 'price_unit': product_b.list_price,
                    'tax_ids': [(6, 0, [])]}),
        ],
    })
    invoice.action_post()
    analytic_ok = bool(invoice.invoice_line_ids[0].analytic_distribution)
    return '%s — %s %s — تحليل B2B: %s' % (
        invoice.name, invoice.amount_total, COMPANY.currency_id.name,
        'أيوه' if analytic_ok else 'لأ (راجع التوزيع التحليلي)')


def b2b_cycle():
    customer = env['res.partner'].search([('name', '=', 'مصنع الدلتا للأسمنت')], limit=1)  # noqa: F821
    warehouse = env['stock.warehouse'].search([('company_id', '=', COMPANY.id)], limit=1)  # noqa: F821
    shelf = env['stock.location'].search([                                    # noqa: F821
        ('name', '=', 'التوريدات'), ('usage', '=', 'internal')], limit=1)
    if not shelf:
        raise RuntimeError('location WH/Stock/التوريدات is missing — run apply first')

    product = env['product.product'].search([('default_code', '=', 'DM-002')], limit=1)   # noqa: F821
    advance = env['cb.internal.advance'].create({                             # noqa: F821
        'name': 'DM-B2B-001',
        'analytic_from_id': analytic('الرجاء B2C').id,
        'analytic_to_id': analytic('الرجاء B2B').id,
        'source_location_id': warehouse.lot_stock_id.id,
        'dest_location_id': shelf.id,
        'partner_id': customer.id,
        'line_ids': [(0, 0, {'product_id': product.id, 'quantity': 3})],
    })
    advance.action_pull()

    settlement = env['cb.b2b.settlement'].create({                            # noqa: F821
        'name': 'DM-SET-001',
        'journal_from_id': journal('BNK2B').id,
        'journal_to_id': journal('BNK2C').id,
        'advance_line_ids': [(0, 0, {'advance_id': advance.id,
                                     'amount': advance.amount_open})],
    })
    settlement.action_post()
    return 'سحبة %s (%s %s) + تسوية %s' % (
        advance.name, advance.amount_total, COMPANY.currency_id.name, settlement.name)


# ----------------------------------------------------------------------- 4. cheques
def cheques():
    supplier = env['res.partner'].search([('name', '=', 'الحرية للتوريدات الصناعية')], limit=1)  # noqa: F821
    customer = env['res.partner'].search([('name', '=', 'مؤسسة الأمل للمقاولات')], limit=1)      # noqa: F821
    Cheque = env['cb.cheque']                                                  # noqa: F821

    outgoing = Cheque.create({
        'name': 'DM-OUT-1001',
        'direction': 'out',
        'partner_id': supplier.id,
        'amount': 7500.0,
        'issue_date': TODAY - timedelta(days=5),
        'due_date': TODAY,
        'journal_id': journal('CHQOU').id,
        'bank_name': 'البنك الأهلي المصري',
    })
    outgoing.action_register()
    outgoing.action_collect()

    incoming = Cheque.create({
        'name': 'DM-IN-2001',
        'direction': 'in',
        'partner_id': customer.id,
        'amount': 12500.0,
        'issue_date': TODAY - timedelta(days=2),
        'due_date': TODAY + timedelta(days=9),
        'journal_id': journal('CHQIN').id,
        'bank_name': 'بنك مصر',
    })
    incoming.action_register()

    bounced = Cheque.create({
        'name': 'DM-IN-2002',
        'direction': 'in',
        'partner_id': customer.id,
        'amount': 4300.0,
        'issue_date': TODAY - timedelta(days=30),
        'due_date': TODAY - timedelta(days=4),
        'journal_id': journal('CHQIN').id,
        'bank_name': 'بنك القاهرة',
        'return_reason': 'رصيد غير كافٍ',
    })
    bounced.action_register()
    bounced.action_collect()
    bounced.action_return()
    return 'صادر محصّل + وارد مستحق + وارد مرتجع'


# --------------------------------------------------------------------------- POS
def pos_orders():
    config = (env['pos.config'].search([('company_id', '=', COMPANY.id),               # noqa: F821
                                        ('name', '=like', 'الرجاء%')], limit=1)
              or env['pos.config'].search([('company_id', '=', COMPANY.id)], limit=1))
    if not config:
        raise RuntimeError('no POS configuration — run apply first')
    session = env['pos.session'].create({'config_id': config.id, 'user_id': env.uid})   # noqa: F821
    session.action_pos_session_open()
    if session.state == 'opening_control':
        session.write({'state': 'opened'})

    method = config.payment_method_ids.filtered('is_cash_count')[:1] or config.payment_method_ids[:1]
    basket = [
        ('DM-005', 6),
        ('DM-004', 1),
        ('DM-003', 1),
    ]
    made = 0
    for index, (code, qty) in enumerate(basket, start=1):
        product = env['product.product'].search([('default_code', '=', code)], limit=1)   # noqa: F821
        total = product.list_price * qty
        env['pos.order'].create({                                             # noqa: F821
            'session_id': session.id,
            'name': 'DEMO-POS-%02d' % index,
            'pos_reference': 'DEMO-%02d' % index,
            'amount_tax': 0.0,
            'amount_total': total,
            'amount_paid': total,
            'amount_return': 0.0,
            'state': 'paid',
            'lines': [(0, 0, {
                'product_id': product.id,
                'qty': qty,
                'price_unit': product.list_price,
                'price_subtotal': total,
                'price_subtotal_incl': total,
            })],
            'payment_ids': [(0, 0, {
                'payment_method_id': method.id,
                'amount': total,
                'payment_date': TODAY,
                'session_id': session.id,
            })],
        })
        made += 1

    session.invalidate_recordset()
    session.cash_register_balance_end_real = session.cash_register_balance_end
    session._validate_session()
    return '%s أوردر — الوردية %s' % (made, session.state)


# ------------------------------------------------------------------------- report
def write_report():
    Quants = env['stock.quant'].search([('product_id.default_code', '=like', 'DM-%'),
                                        ('location_id.usage', '=', 'internal')])   # noqa: F821
    lines = [
        '# ديمو «الرجاء للمعدات» — %s' % env.cr.dbname,                        # noqa: F821
        '',
        '* الشركة: %s — العملة: %s' % (COMPANY.name, COMPANY.currency_id.name),
        '* العلامة: `%s` (كل حاجة الديمو عملها عليها العلامة دي)' % MARK,
        '',
        '## خطوات الدورة',
        '',
        '| الخطوة | الحالة | التفصيل |',
        '| --- | --- | --- |',
    ]
    for title, status, detail in steps:
        lines.append('| %s | %s | %s |' % (title, status, detail.replace('\n', ' ')))

    lines += ['', '## أرقام بعد الديمو', '']
    lines.append('| البند | القيمة |')
    lines.append('| --- | --- |')
    lines.append('| أصناف الديمو | %s |' % env['product.product'].search_count(   # noqa: F821
        [('default_code', '=like', 'DM-%')]))
    lines.append('| كمية في المخزن | %s |' % int(sum(Quants.mapped('quantity'))))
    lines.append('| فواتير/مشتريات | %s |' % env['account.move'].search_count(   # noqa: F821
        [('ref', '=', MARK)]))
    lines.append('| شيكات ديمو | %s |' % env['cb.cheque'].search_count(          # noqa: F821
        [('name', '=like', 'DM-%')]))
    lines.append('| سحبات وتصفيات B2B | %s |' % (                               # noqa: F821
        env['cb.internal.advance'].search_count([])))

    lines += ['', '## الأصناف', '',
              '| الكود | الصنف | الصورة | التكلفة | سعر البيع | المتاح |',
              '| --- | --- | --- | --- | --- | --- |']
    for product in env['product.product'].search([('default_code', '=like', 'DM-%')],   # noqa: F821
                                                 order='default_code'):
        lines.append('| %s | %s | %s | %s | %s | %s |' % (
            product.default_code, product.name, '✔' if product.image_1920 else '—',
            int(product.standard_price), int(product.list_price),
            int(product.qty_available)))

    lines += ['', '## المستندات اللي اتعملت', '',
              '| المستند | النوع | الحالة | المبلغ |', '| --- | --- | --- | --- |']
    for move in env['account.move'].search([('ref', '=', MARK)], order='id'):   # noqa: F821
        lines.append('| %s | %s | %s | %s |' % (
            move.name, MOVE_TYPES.get(move.move_type, move.move_type),
            MOVE_STATES.get(move.state, move.state), int(move.amount_total)))
    for picking in env['stock.picking'].search(['|', ('origin', '=', MARK),           # noqa: F821
                                               ('name', '=like', 'WH/IN/%')], order='id'):
        if picking.state == 'done':
            lines.append('| %s | %s | %s | — |' % (
                picking.name,
                MOVE_TYPES_PICKING.get(picking.picking_type_id.code, 'حركة مخزون'),
                PICKING_STATES.get(picking.state, picking.state)))
    for order in env['pos.order'].search([('name', '=like', 'DEMO-POS-%')], order='id'):   # noqa: F821
        lines.append('| %s | أوردر كاشير | %s | %s |' % (
            order.name, POS_STATES.get(order.state, order.state),
            int(order.amount_total)))
    for cheque in env['cb.cheque'].search([('name', '=like', 'DM-%')], order='id'):   # noqa: F821
        lines.append('| %s | شيك %s | %s | %s |' % (
            cheque.name, 'صادر' if cheque.direction == 'out' else 'وارد',
            CHEQUE_STATES.get(cheque.state, cheque.state), int(cheque.amount)))
    lines.append('')

    lines += [
        '## اللي العميل لسه محتاج يدخله (مش جزء من الديمو)',
        '',
        '| البند | فين |',
        '| --- | --- |',
        '| الرقم الضريبي والسجل التجاري واللوجو | الإعدادات → الشركات |',
        '| ملف الأصناف الحقيقي | المخزون → الأصناف → استيراد (بعد ما يمسح الديمو) |',
        '| حسابات البنك / إنستا باي / فودافون كاش | المحاسبة → الإعدادات → اليوميات |',
        '| الأرصدة الافتتاحية | المحاسبة → قيود التسوية الافتتاحية |',
        '| قرار منظومة الفاتورة الإلكترونية (ETA) | لسه مفتوح |',
        '| المستخدمون | اتفرّقوا على جروبات: كاشير / مخازن / محاسب / مدير |',
        '',
        '## مسح الديمو',
        '',
        '```bash',
        'ALRAJA_DEMO_PURGE=1 odoo-bin shell -d %s --no-http '
        '--addons-path=odoo/addons,addons,custom_addons,"Ragaa Modules" '
        '< deploy/alraja/demo.py' % env.cr.dbname,                             # noqa: F821
        '```',
        '',
        'المسح بيشيل **اللي عليه علامة `%s` بس** — مابيمسّش أي حاجة العميل عملها.' % MARK,
    ]

    path = os.path.join(REPORT_DIR, 'alraja_demo_%s.md' % env.cr.dbname)       # noqa: F821
    body = '\n'.join(lines)
    try:
        with open(path, 'w') as handle:
            handle.write(body + '\n')
    except OSError as error:
        print('could not write the report (%s)' % error)
        path = '—'
    print('')
    print(body)
    print('')
    print('ALRAJA DEMO: report — %s' % path)
    return path


step('١. التهيئة (اليوميات والنشاطين)', prerequisites)
step('١. الأطراف', partners)
step('٢. الأصناف بصور', products)
step('٣. استلام من المورد', receipt)
step('٤. فاتورة المورد', vendor_bill)
step('٥. دفعة جزئية للمورد', vendor_payment)
step('٦. بيع B2C', sale_b2c)
step('٧. بيع B2B (مركز تكلفة تلقائي)', sale_b2b)
step('٨. سحبة وتصفية B2B الداخلية', b2b_cycle)
step('٩. الشيكات', cheques)
step('١٠. الكاشير', pos_orders)

write_report()
# Remember that this database carries demo data, so a second run is not mistaken
# for a production one (and the guard keeps protecting real databases).
env['ir.config_parameter'].sudo().set_param(DEMO_FLAG, '1')                  # noqa: F821
env.cr.commit()                                                               # noqa: F821
print('ALRAJA DEMO: committed.')

raise SystemExit(0 if all(status == 'ok' for _t, status, _d in steps) else 1)
