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
        root = lxml.html.fromstring(body)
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

    def test_there_is_no_separate_header_document(self):
        """There is no `div.header`, and that is the fix, not a regression.

        The letterhead used to be a `div.header`, which Odoo renders as a
        *separate document* laid over the top margin while the body starts at
        `margin_top` regardless of how tall that header came out. When the logo
        made the header taller than the margin, the bottom of the header was
        painted on top of the first rows of the body: on a customer's sheet the
        logo landed in the middle of "Bill to".

        The margin cannot be tuned to fix that, because the height depends on
        the logo, and the logo is data. So the letterhead lives in the article,
        in normal block flow, and there is nothing left to overlap it.
        """
        bodies, header, footer = self._prepared()
        body = bodies[0]
        self.assertNotIn('<div class="header"', body)
        self.assertNotIn('<div class="footer"', body)
        # the header document Odoo builds is now the empty minimal_layout
        self.assertNotIn('Al-Rajaa Tools', header)
        self.assertNotIn('Al-Rajaa Tools', footer)
        # and the letterhead is in the sheet itself
        self.assertIn('Al-Rajaa Tools', body)
        self.assertIn('Sales Quotation', body)

    def test_the_letterhead_flows_inside_the_article(self):
        """Logo, company name, title and the rule are children of the sheet.

        Asserted on the article, not on the whole document: `_prepare_html`
        keeps the article only, so anything outside it is thrown away before
        wkhtmltopdf ever sees it.
        """
        body = self._prepared()[0][0]
        root = lxml.html.fromstring(body)
        articles = root.xpath('//div[contains(@class, "article")]')
        self.assertTrue(articles, 'the sheet was lifted out of the article')
        text = ' '.join(articles[0].itertext())
        self.assertIn('Al-Rajaa Tools', text)
        self.assertIn('Sales Quotation', text)
        # the contact line used to be the footer document; it must be in the flow
        self.assertIn('Cairo', text)

    def test_an_oversized_logo_cannot_break_the_letterhead(self):
        """A big logo must be capped, not allowed to push the sheet around.

        This is the regression behind the customer's complaint: the letterhead
        lived in `div.header`, wkhtmltopdf painted it over the top margin as
        its own document, and a logo taller than that margin was printed on top
        of "Bill to". The cap is what makes that impossible now, so it is
        asserted with a genuinely huge logo: 1600 x 400 px.
        """
        import base64
        import io
        try:
            from PIL import Image
        except ImportError:      # pragma: no cover - PIL is an Odoo dependency
            self.skipTest('PIL is not available')
        buffer = io.BytesIO()
        Image.new('RGB', (1600, 400), (31, 56, 100)).save(buffer, format='PNG')
        self.company.logo = base64.b64encode(buffer.getvalue()).decode()

        body = self._prepared()[0][0]
        root = lxml.html.fromstring(body)
        images = root.xpath('//img[@alt="Logo"]')
        self.assertTrue(images, 'the sheet dropped its logo entirely')
        style = (images[0].get('style') or '').replace(' ', '')
        # both caps, or a 1600 x 400 picture decides the letterhead's height
        self.assertIn('max-height', style)
        self.assertIn('max-width', style)
        self.assertIn('height:11mm', style)

    def test_the_letterhead_is_not_a_separate_document(self):
        """The one assertion that would have caught the overlap in review.

        If a `div.header` ever comes back, the sheet is back to two documents
        printed over each other, and the overlap returns with the first logo
        that is taller than the margin.
        """
        body = self._prepared()[0][0]
        self.assertNotIn('class="header"', body)
        self.assertNotIn('class="footer"', body)

    def test_the_sheet_is_english_only(self):
        """One language, and it is English - checked on the sheet, not on a
        header document that no longer exists."""
        # the terms block only prints when the company has notes, so it is
        # set here rather than assumed: this test is about the language of the
        # labels, not about whether the notes happen to be filled in
        self.company.cb_quote_note = '<p>Warranty: 12 months.</p>'
        body = self._prepared()[0][0]
        for label in ('Sales Quotation', 'Bill to', 'Sale Information',
                      'Item Description', 'Unit of measure', 'Total After VAT',
                      'Payment terms'):
            self.assertIn(label, body)
        for arabic in ('مقدم', 'عرض', 'الكمية'):
            self.assertNotIn(arabic, body)

    def test_the_body_is_the_article_and_carries_the_model(self):
        """``_prepare_html`` needs ``data-oe-model`` / ``data-oe-id`` to attach
        a PDF to the record; a misspelt attribute silently disables that."""
        body = self._prepared()[0][0]
        root = lxml.html.fromstring(body)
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
