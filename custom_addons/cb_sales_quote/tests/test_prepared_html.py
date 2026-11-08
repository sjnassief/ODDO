# -*- coding: utf-8 -*-
"""The sheet, rendered the way wkhtmltopdf receives it — not the way QWeb emits it.

This file exists because of a bug that shipped
----------------------------------------------
The first version of the template put its ``<style>`` block in the page, next
to the ``div.article``. In the browser it looked perfect. In the PDF the whole
sheet came out unstyled: a navy band, a bare table, and one row.

The reason is ``ir.actions.report._prepare_html``: before wkhtmltopdf is called,
Odoo lifts ``div.header`` / ``div.footer`` out of the document and keeps **only
the ``div.article``** element, re-wrapping it in ``web.minimal_layout``.
Everything outside the article — ``div#wrapwrap``, ``main``, and any
``<style>`` a template put there — is dropped on the floor.

Moving the block inside the article fixed that, and it still printed unstyled on
a real server whose assets had not been rebuilt — and the header and the footer
never saw it in any case, because Odoo renders those as *separate documents*.

So the contract is now: **there is no stylesheet and there are no classes.**
Every declaration is an inline ``style`` attribute. Nothing can be dropped,
because nothing lives out of band. That is what these tests enforce.

Every test goes through ``_prepare_html`` and inspects what wkhtmltopdf is
actually given: the body, the header document and the footer document.
"""

import lxml.html

from lxml import etree

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPreparedSheet(TransactionCase):
    """Assert on the three documents wkhtmltopdf is handed."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({
            # a logo is what the header has to lay out around; without one the
            # logo regression below has nothing to measure
            'logo': ('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4'
                     '2mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='),
            'cb_quote_show_images': True,
            'cb_quote_show_brand': True,
            'name': 'Al-Rajaa Tools',
        })
        cls.partner = cls.env['res.partner'].create({
            'name': 'Nile Steel Co.',
            'customer_rank': 1,
            'city': 'Cairo',
        })
        brand = cls.env['cb.product.brand'].search([('name', '=', 'RILAND')], limit=1)
        if not brand:
            brand = cls.env['cb.product.brand'].create({'name': 'RILAND'})
        cls.product = cls.env['product.template'].create({
            'name': 'Inverter welder 200 A',
            'default_code': 'RILAND-200',
            'list_price': 13950.0,
            'brand_id': brand.id,
        })
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'order_line': [(0, 0, {
                'product_id': cls.product.product_variant_id.id,
                'product_uom_qty': 2,
            })],
        })

    # ------------------------------------------------------------------ helpers
    def _prepared(self, order=None, lang=None):
        order = order or self.order
        report = self.env['ir.actions.report'].search(
            [('report_name', '=', 'cb_sales_quote.report_quotation_sheet')], limit=1)
        if lang:
            report = report.with_context(lang=lang)
        html = report._render_qweb_html(report.report_name, order.ids)[0]
        html = html.decode() if isinstance(html, bytes) else html
        bodies, _res_ids, header, footer, _args = report._prepare_html(html)
        return bodies, header, footer

    # ------------------------------------------------------------------ tests
    def test_no_stylesheet_is_needed_at_all(self):
        """The sheet carries **every** declaration inline.

        Two releases failed here, each time with a PDF that printed as a navy
        band over a bare table while the browser looked perfect:

        * a ``<style>`` *beside* ``div.article`` is dropped, because
          ``_prepare_html`` keeps the article element only;
        * a ``<style>`` *inside* the article still came out unstyled on a
          server whose assets had not been rebuilt, and ``div.header`` /
          ``div.footer`` never see it in any case — Odoo renders them as
          separate documents.

        So the contract is now the strong one: there is no stylesheet, and no
        class either. Nothing can be dropped, because nothing is out of band.
        """
        body = self._prepared()[0][0]
        root = etree.fromstring(body)
        self.assertEqual(root.xpath('//style'), [],
                         'a <style> block is back: it will print unstyled on '
                         'a database whose assets were not rebuilt')

    def test_every_element_is_styled_inline(self):
        """No class-based styling: a class needs a stylesheet to mean anything."""
        import re
        body = self._prepared()[0][0]
        classes = set()
        for match in re.finditer(r'class="([^"]+)"', body):
            classes.update(match.group(1).split())
        # the article keeps its Odoo class (report layout, company skin) and
        # the header/footer keep the names _prepare_html looks for. Nothing else
        # may carry a class.
        # `container` is web.html_container's own body class; not ours to judge.
        allowed = {'article', 'header', 'footer', 'page', 'topage', 'container'}
        offenders = sorted(c for c in classes
                           if c not in allowed
                           and not c.startswith('o_report_layout_')
                           and not c.startswith('o_company_'))
        self.assertEqual(offenders, [],
                         'classes with no stylesheet: %s' % offenders)

    def test_no_declaration_is_floated_or_grid_based(self):
        """wkhtmltopdf ships WebKit from 2012: floats overlap, grid is unknown.

        A ``float: left`` on a label painted it *on top of* its neighbour when
        the box was narrow — "مقدم إلىBill to". Floats are checked directly
        because the damage is invisible to a DOM-less test and very visible on
        paper.
        """
        import re
        body = self._prepared()[0][0]
        styles = re.findall(r'style="([^"]*)"', body)
        offenders = [style for style in styles
                     if re.search(r'(?:^|;)\s*float\s*:', style)
                     or re.search(r'display\s*:\s*(?:grid|flex)', style)]
        self.assertEqual(offenders, [],
                         'floats and grids do not lay out in wkhtmltopdf')

    def test_header_and_footer_are_not_in_the_body(self):
        """``_prepare_html`` lifts them out; if they stayed the band would print
        in the flow *and* in the margin, on every page."""
        bodies, header, footer = self._prepared()
        body = bodies[0]
        self.assertNotIn('<div class="header"', body)
        self.assertNotIn('<div class="footer"', body)
        self.assertIn('Al-Rajaa Tools', header)
        self.assertIn('Al-Rajaa Tools', footer)

    def test_the_letterhead_is_styled_in_the_header_document(self):
        """The header is a *separate document* to wkhtmltopdf.

        It never sees the body's styling context, so every declaration in it
        must be inline. A header written with classes prints as black text on
        white, with a full-size logo — the exact failure this guards.
        """
        _bodies, header, _footer = self._prepared()
        self.assertIn('background-color', header)
        self.assertIn('padding', header)
        self.assertNotIn('class="cbq', header)

    def test_the_letterhead_logo_cannot_paint_over_the_company_name(self):
        """The logo is sized by height, inside a cell that is wide enough.

        The first version declared the logo cell as ``width: 1 %`` inside a
        ``table-layout: fixed`` table: the cell collapsed to 3 px, the 45 px
        picture painted outside it, and the company name started underneath the
        logo. The picture must never be wider than the box that holds it.
        """
        _bodies, header, _footer = self._prepared()
        # the header is a whole document (doctype, <base>, links), so it goes
        # through the HTML parser — lxml.etree refuses the doctype
        root = lxml.html.fromstring(header)
        images = root.xpath('//img[@alt="Logo"]')
        self.assertTrue(images, 'no logo in the header document')
        style = (images[0].get('style') or '').replace(' ', '')
        self.assertIn('height', style, 'the logo must be sized by height')
        # a percentage width is what collapsed the cell: the picture is sized
        # by height with `width: auto`, and capped so a wide logo cannot push
        # the company name out of the band
        self.assertNotIn('width:1%', style)
        self.assertIn('max-width', style,
                      'an uncapped logo pushes the company name out of the band')

    def test_the_sheet_is_english_only(self):
        """One language, and it is English.

        The bug this guards printed both: "Bill toمقدم إلى" on one line, with
        the Arabic label painted over the English one. The sheet is English on
        every database now, whatever the user's interface language is.
        """
        for lang in ('en_US', 'ar_SY'):
            bodies, header, footer = self._prepared(lang=lang)
            body = bodies[0]
            self.assertIn('Bill to', body)
            self.assertIn('dir="ltr"', body)
            # the title lives in the letterhead, which is a separate document
            self.assertIn('Sales Quotation', header)
            for document in (body, header, footer):
                for arabic in ('مقدم إلى', 'عرض سعر', 'الإجمالي'):
                    self.assertNotIn(
                        arabic, document,
                        'an Arabic label survived in lang=%s: labels must be '
                        'English only' % lang)

    def test_the_body_is_the_article_and_carries_the_model(self):
        """``_prepare_html`` needs ``data-oe-model`` / ``data-oe-id`` to attach
        a PDF to the record; a misspelt attribute silently disables that."""
        body = self._prepared()[0][0]
        root = etree.fromstring(body)
        articles = root.xpath('//div[contains(@class, "article")]')
        self.assertEqual(len(articles), 1)
        self.assertEqual(articles[0].get('data-oe-model'), 'sale.order')
        self.assertEqual(articles[0].get('data-oe-id'), str(self.order.id))

    def test_paperformat_reaches_wkhtmltopdf(self):
        """A4 portrait with tight side margins, or every sheet is off-centre."""
        report = self.env['ir.actions.report'].search(
            [('report_name', '=', 'cb_sales_quote.report_quotation_sheet')], limit=1)
        self.assertTrue(report.paperformat_id, 'the report has no paperformat')
        self.assertEqual(report.paperformat_id.format, 'A4')
        self.assertEqual(report.paperformat_id.orientation, 'Portrait')
        self.assertLessEqual(report.paperformat_id.margin_left, 28)
        self.assertLessEqual(report.paperformat_id.margin_right, 28)
