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

So the earlier tests, which asserted on the output of ``_render_qweb_html``,
were asserting on a document that never reaches the printer. Every test here
therefore goes through ``_prepare_html`` and inspects what wkhtmltopdf is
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
            'cb_quote_bilingual': True,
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
    def _prepared(self, order=None):
        order = order or self.order
        report = self.env['ir.actions.report'].search(
            [('report_name', '=', 'cb_sales_quote.report_quotation_sheet')], limit=1)
        html = report._render_qweb_html(report.report_name, order.ids)[0]
        html = html.decode() if isinstance(html, bytes) else html
        bodies, _res_ids, header, footer, _args = report._prepare_html(html)
        return bodies, header, footer

    # ------------------------------------------------------------------ tests
    def test_the_stylesheet_survives_prepare_html(self):
        """The regression that shipped: the CSS was outside the article.

        ``_prepare_html`` keeps the article only, so a ``<style>`` declared
        beside it is dropped and the PDF prints unstyled. The stylesheet has to
        live inside ``div.article`` — this is the whole test.
        """
        bodies, _header, _footer = self._prepared()
        body = bodies[0]
        self.assertIn('<style>', body,
                      'the sheet\'s stylesheet did not survive _prepare_html: '
                      'it is declared outside div.article')
        self.assertIn('.cbq-table', body)
        self.assertIn('table-layout: fixed', body)

    def test_the_stylesheet_is_a_child_of_the_article(self):
        """Stronger form of the test above: check the *tree*, not a substring.

        A ``<style>`` anywhere in the body survives a naive ``assertIn`` — even
        if it sits outside the article — while ``_prepare_html`` drops it. Walk
        the parsed tree instead, so "the stylesheet is in the body" means "the
        stylesheet is inside the element that gets printed".
        """
        body = self._prepared()[0][0]
        root = etree.fromstring(body)
        articles = root.xpath('//div[contains(@class, "article")]')
        self.assertEqual(len(articles), 1)
        stylesheets = articles[0].xpath('.//style')
        self.assertTrue(stylesheets,
                        'the <style> block is not a descendant of div.article, '
                        'so wkhtmltopdf never receives it')
        self.assertIn('.cbq-table', stylesheets[0].text or '')

    def test_every_class_used_by_the_body_is_defined_in_the_body(self):
        """A class with no rule is exactly as broken as no stylesheet at all.

        The report cannot lean on an asset bundle: the stylesheet lives in the
        template so a fresh database prints correctly before ``-u`` rebuilt
        anything. This walks the rendered body, collects every ``cbq-*`` class,
        and fails if one of them has no rule — the shape a typo takes
        (``cbq-item-titel``) or a class the author forgot to style.
        """
        import re
        body = self._prepared()[0][0]
        used = set()
        for match in re.finditer(r'class="([^"]+)"', body):
            used.update(name for name in match.group(1).split() if name.startswith('cbq'))
        self.assertTrue(used, 'no cbq-* class in the body at all')
        undefined = sorted(name for name in used
                           if not re.search(r'\.%s\b' % re.escape(name), body))
        self.assertEqual(undefined, [], 'classes with no rule: %s' % undefined)

    def test_header_and_footer_are_not_in_the_body(self):
        """``_prepare_html`` lifts them out; if they stayed the band would print
        in the flow *and* in the margin, on every page."""
        bodies, header, footer = self._prepared()
        body = bodies[0]
        self.assertNotIn('<div class="header"', body)
        self.assertNotIn('<div class="footer"', body)
        self.assertIn('Al-Rajaa Tools', header)
        self.assertIn('Al-Rajaa Tools', footer)

    def test_header_carries_no_class_dependency(self):
        """The header is a *separate document* to wkhtmltopdf.

        It never sees the body's ``<style>``, so every declaration in it must be
        inline. A header written with classes prints as black text on white,
        with a full-size logo — the exact failure this guards.
        """
        _bodies, header, _footer = self._prepared()
        self.assertIn('background-color', header)
        self.assertIn('padding', header)
        self.assertNotIn('class="cbq', header)

    def test_no_label_is_floated_over_another(self):
        """The Arabic and English halves of a label must not overlap.

        ``float: left`` on the Arabic span painted it *on top of* the English
        one when the box was narrow: "مقدم إلىBill to". Floats are checked
        directly because the damage is invisible to a DOM-less test and very
        visible on paper.
        """
        import re
        body = self._prepared()[0][0]
        stylesheet = '\n'.join(node.text or '' for node in
                               etree.fromstring(body).xpath('//style'))
        # Strip comments first: the fix is documented in a comment that quotes
        # the very declaration being forbidden.
        css = re.sub(r'/\*.*?\*/', '', stylesheet, flags=re.S)
        offenders = re.findall(r'(?:^|[;{\s])float\s*:', css)
        self.assertEqual(offenders, [],
                         'a floated label paints over its neighbour when the '
                         'box is narrower than the two of them')

    def test_the_letterhead_logo_cannot_paint_over_the_company_name(self):
        """A ``width: 1%`` cell in a ``table-layout: fixed`` band collapses.

        The logo cell was declared as 1 % of a fixed-layout table: the cell
        became 3 px wide, the 45 px picture painted outside it, and the company
        name started underneath the logo. The inner table must not be fixed.
        """
        _bodies, header, _footer = self._prepared()
        # the header is a whole document (doctype, <base>, stylesheet calls), so
        # it goes through the HTML parser — lxml.etree refuses the doctype
        root = lxml.html.fromstring(header)
        images = root.xpath('//img[@alt="Logo"]')
        self.assertTrue(images, 'no logo in the header document')
        # The *innermost* table is the one that lays out logo + name. The outer
        # band table is deliberately `fixed` — that is what keeps the three
        # columns of the letterhead at 44 / 32 / 24 % — so only the inner one is
        # subject to this rule.
        inner = root.xpath('//table[.//img[@alt="Logo"]]')[-1]
        style = (inner.get('style') or '').replace(' ', '')
        self.assertNotIn('table-layout:fixed', style,
                         'a fixed inner table makes the logo cell a few pixels '
                         'wide and the picture paints over the company name')
        # and the image is sized by height, so its ratio is kept
        self.assertIn('height', images[0].get('style') or '')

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
        """The margins are only worth anything if the report carries them."""
        report = self.env.ref('cb_sales_quote.action_report_quotation_sheet')
        paperformat = report.paperformat_id
        self.assertEqual(paperformat.format, 'A4')
        self.assertEqual(paperformat.orientation, 'Portrait')
        self.assertEqual(paperformat.margin_left, 0.0,
                         'a side margin stops the coloured band short of the '
                         'paper edge')
        self.assertEqual(paperformat.margin_right, 0.0)
        self.assertGreaterEqual(paperformat.margin_top, 26.0,
                                'the letterhead band is ~24.5 mm tall; a '
                                'shorter top margin makes it overlap row 1')
        self.assertGreaterEqual(paperformat.margin_bottom, 15.0)
