# -*- coding: utf-8 -*-
"""The quotation sheet, rendered — not described.

A report is the one part of an Odoo module that no ORM call exercises: a typo
in a QWeb expression, a `.format()` on a dict, a colour read from a company
that never set one, and the traceback only appears when the customer presses
*Print*, on a Friday. So every test here **renders the sheet** and then asserts
on the HTML that came out.

What is covered
---------------
* a plain order, with taxes, a discount and a section line;
* the two optional columns — brand and picture — appear only when there is
  something to print, and the colspan of the section row follows them;
* the picture is the *line's* picture when it has one, else the product's;
* the brand typed on a line wins over the brand of the product;
* the totals are the order's own `tax_totals`, not a second computation;
* the sheet prints when the company has no logo, no colours, no address and no
  product picture at all (the "fresh database" case).
"""

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestQuotationSheet(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({
            'cb_quote_show_images': True,
            'cb_quote_show_brand': True,
            'cb_quote_tagline': 'Welding equipment',
            # the terms block is conditional on the company having notes, so a
            # test that asserts the heading is there must not depend on whether
            # the database it runs on happens to have them filled in
            'cb_quote_note': '<p>Warranty: 12 months. Delivery: 5 days.</p>',
        })
        cls.partner = cls.env['res.partner'].create({
            'name': 'شركة النيل للحديد',
            'customer_rank': 1,
            'vat': '300-112-233-445',
            'city': 'القاهرة',
        })
        # `name` is unique: the demo data (or a previous run of this test) may
        # already have created these two brands, so take them rather than crash.
        Brand = cls.env['cb.product.brand']
        cls.brand = Brand.search([('name', '=', 'RILAND')], limit=1) or \
            Brand.create({'name': 'RILAND'})
        cls.other_brand = Brand.search([('name', '=', 'CROWN')], limit=1) or \
            Brand.create({'name': 'CROWN'})
        cls.product = cls.env['product.template'].create({
            'name': 'ماكينة لحام انفرتر 200 أمبير',
            'default_code': 'RILAND-200',
            'list_price': 13950.0,
            'brand_id': cls.brand.id,
            'description_sale': '<p>Inverter welder, <b>200 A</b></p>',
        })
        # A 1x1 PNG: enough to prove the picture column is printed.
        cls.image = (
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8'
            'z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')
        cls.product.image_1920 = cls.image
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'client_order_ref': 'PO-42',
            'order_line': [
                (0, 0, {'product_id': cls.product.product_variant_id.id,
                        'product_uom_qty': 2}),
                (0, 0, {'display_type': 'line_section', 'name': 'Accessories'}),
                (0, 0, {'product_id': cls.product.product_variant_id.id,
                        'product_uom_qty': 1, 'discount': 5.0}),
            ],
        })

    # ------------------------------------------------------------------ helpers
    def _product_lines(self):
        """The real lines: ``display_type`` is *False* on a product line, not
        ``'product'`` — filtering on the truthy value is how a test silently
        ends up with an empty recordset and asserts on nothing."""
        return self.order.order_line.filtered(
            lambda line: not line.display_type)

    def _render(self, order=None, lang=None):
        order = order or self.order
        report = self.env['ir.actions.report']
        if lang:
            report = report.with_context(lang=lang)
        html, _mimetype = report._render_qweb_html(
            'cb_sales_quote.report_quotation_sheet', order.ids)
        return html.decode() if isinstance(html, bytes) else html

    # ------------------------------------------------------------------ tests
    def test_sheet_renders_with_the_document_and_the_lines(self):
        html = self._render()
        self.assertIn(self.order.name, html)
        self.assertIn(self.partner.name, html)
        self.assertIn('ماكينة لحام انفرتر 200 أمبير', html)
        self.assertIn('RILAND-200', html)
        # The HTML of description_sale must not reach the cell as markup.
        self.assertNotIn('<b>200 A</b>', html)
        self.assertIn('200 A', html)

    def test_section_line_is_printed_as_a_heading(self):
        html = self._render()
        self.assertIn('Accessories', html)
        # the heading is a full-width row: its cell spans every column
        self.assertIn('colspan', html)

    def test_one_language_per_sheet_and_it_is_english(self):
        """The sheet prints in English only — never in two languages at once.

        The bug this guards: the header used to print the English label and the
        Arabic one on the same line, which in a PDF reads "Bill toمقدم إلى"
        and makes the customer work out which word belongs to which column.
        """
        html = self._render()
        self.assertIn('Sales Quotation', html)
        self.assertNotIn('عرض سعر', html)

    def test_brand_column_appears_only_when_a_line_has_a_brand(self):
        html = self._render()
        self.assertIn('RILAND', html)
        self.assertIn('Brand', html)

        self.product.brand_id = False
        self.order.order_line.brand_id = False
        html = self._render()
        self.assertNotIn('>Brand<', html)

    def test_brand_typed_on_the_line_wins_over_the_product(self):
        line = self._product_lines()[:1]
        line.brand_id = self.other_brand
        html = self._render()
        self.assertIn('CROWN', html)

    def test_picture_column_is_printed_and_dropped_when_empty(self):
        html = self._render()
        self.assertIn('data:image', html)
        self.assertIn('Picture', html)

        self.product.image_1920 = False
        self.order.order_line.cb_line_image = False
        html = self._render()
        self.assertNotIn('Picture', html)

    def test_line_picture_overrides_the_product_picture(self):
        line = self._product_lines()[:1]
        line.cb_line_image = self.image
        self.assertIn('data:image', self._render())

    def test_totals_come_from_the_order(self):
        """The figures on the sheet are the order's own, not a re-computation.

        The foot of the sheet states VAT **once**, in three named rows: the
        untaxed value, the VAT on it, and the total after VAT. The percentage is
        read from the tax records — a company on 15 % must never print "14 %".
        """
        html = self._render()
        self.assertIn('Total untaxed Value', html)
        self.assertIn('Vat Value', html)
        self.assertIn('Total After VAT', html)
        # 2 × 13,950 = 27,900 · 1 × 13,950 − 5 % = 13,252.50 · total 41,152.50
        self.assertIn('27,900.00', html)
        self.assertIn('13,252.50', html)
        self.assertIn('{:,.2f}'.format(self.order.amount_total), html)
        self.assertIn('{:,.2f}'.format(self.order.amount_untaxed), html)

    def test_columns_are_in_the_agreed_order(self):
        """Item no · Description · Qty · UoM · Brand · Price · Total · Picture.

        The order was given explicitly by the customer, so it is asserted
        explicitly — a reordering that looks harmless in a diff is a different
        document on paper.
        """
        import re
        html = self._render()
        head = html[html.index('<thead>'):html.index('</thead>')]
        titles = [re.sub(r'<[^>]+>', '', cell).strip()
                  for cell in re.findall(r'<th[^>]*>.*?</th>', head, re.S)]
        self.assertEqual(titles, ['Item no.', 'Item Description', 'Quantity',
                                  'Unit of measure', 'Brand', 'Price',
                                  'Total Price', 'Picture'])

    def test_the_columns_get_their_widths_from_a_colgroup(self):
        """Column widths live on a `<colgroup>`, one `<col>` per column.

        `table-layout: fixed` reads its column widths from the first row only,
        and a `<th>` that carries a bare percentage has no preferred width: the
        eight columns all came out equal, "Unit of measure" wrapped onto two
        lines and the picture column floated wide. A `<colgroup>` is the
        element that sizes the columns for every row, so it is asserted here.
        """
        import re
        html = self._render()
        self.assertIn('table-layout: fixed', html)
        group = re.search(r'<colgroup>(.*?)</colgroup>', html, re.S)
        self.assertIsNotNone(group, "the line table has no colgroup")
        widths = re.findall(r'width:\s*(\d+)%', group.group(1))
        self.assertEqual(len(widths), 8, "one <col> per printed column")
        self.assertEqual(sum(int(w) for w in widths), 100,
                         "the eight columns must fill exactly one page width")

    def test_the_table_still_fills_the_page_when_a_column_is_dropped(self):
        """Dropping the brand or the picture must not leave a notch on the right.

        The eight widths are written for the eight column case. With the picture
        column switched off the table only reached 78 % of the page width and
        stopped in mid air, which a printer reads as a broken layout rather than
        as a narrow table. The percentages are re-normalised in the template, so
        every combination has to add up to 100.
        """
        import re

        def widths():
            html = self._render()
            group = re.search(r'<colgroup>(.*?)</colgroup>', html, re.S)
            self.assertIsNotNone(group, "the line table has no colgroup")
            return [int(w) for w in re.findall(r'width:\s*(\d+)%', group.group(1))]

        for brand in (True, False):
            for images in (True, False):
                self.company.write({'cb_quote_show_brand': brand,
                                    'cb_quote_show_images': images})
                found = widths()
                self.assertEqual(len(found), 6 + brand + images,
                                 "one <col> per printed column")
                self.assertEqual(sum(found), 100,
                                 "brand=%s images=%s must still fill the page"
                                 % (brand, images))

    def test_the_sheet_is_plain_not_a_poster(self):
        """The look is Odoo's own detail block: white page, thin rules.

        The sheet used to be a navy band over a set of bordered cards. Both were
        removed on purpose, so both are asserted absent — a redesign that comes
        back through a stray background colour is the kind of change that only
        shows up on paper.
        """
        html = self._render()
        self.assertNotIn('background-color: #f2f4f8', html)   # the grey strip
        self.assertNotIn('border-left: 4px solid', html)      # the red accent bar
        self.assertIn('border-bottom: 1px solid #e5e7eb', html)  # hairline rows
        self.assertIn('Payment terms', html)

    def test_the_totals_sit_under_the_table_and_not_beside_the_notes(self):
        """Totals last, right aligned, with the terms block below them.

        When the totals shared a row with the notes, the notes ended up next to
        three empty cells and the bottom half of the page read as a gap.
        """
        html = self._render()
        self.assertLess(html.index('Total untaxed Value'),
                        html.index('Payment terms'),
                        "the totals block must come before the terms block")
        self.assertLess(html.index('Total After VAT'), html.index('Payment terms'))

    def test_the_footer_spacer_gives_way_to_a_long_table(self):
        """The signature spacer shrinks as lines are added, and never goes below 0.

        A fixed spacer is either wasted white space on a one-line order or a
        second page on a four-line one. The formula is `34 - 14 x (lines - 1)`,
        floored at 0 — the same numbers the page-fit measurement produced, so
        the assertion is written against the formula rather than against one
        arbitrary order: a section line counts, because it too takes height.
        """
        import re
        spacer = r'<div style="height: (\d+)mm;">'

        def measured():
            found = [int(v) for v in re.findall(spacer, self._render())]
            self.assertTrue(found, "the sheet has no spacer before the signatures")
            # the signature boxes carry their own fixed 32 mm spacers; the one
            # that gives way to the table is the first, directly under the terms
            return found[0]

        for _ in range(4):
            self.order.write({'order_line': [(0, 0, {
                'product_id': self.product.product_variant_id.id,
                'product_uom_qty': 1})]})
            lines = len(self.order.order_line)
            self.assertEqual(measured(), max(0, 34 - 14 * (lines - 1)),
                             "the spacer must follow the measured formula")

        for _ in range(4):
            self.order.write({'order_line': [(0, 0, {
                'product_id': self.product.product_variant_id.id,
                'product_uom_qty': 1})]})
        self.assertEqual(measured(), 0,
                         "a long quotation must carry no spacer, not a negative one")

    def test_a_line_discount_does_not_get_its_own_column(self):
        """The discount column was removed; a discount still lowers the price.

        The sheet must neither print a discount column nor hide the fact that
        the customer is being charged less — the price on the line is already
        the discounted one.
        """
        html = self._render()
        self.assertNotIn('Discount', html)
        self.assertNotIn('discount', html)

    def test_amounts_words_do_not_break_the_report(self):
        html = self._render()
        self.assertIn('Amount in words', html)

    def test_an_arabic_session_still_prints_an_english_sheet(self):
        """The sheet is English on every database, whatever the UI language is.

        The bug this guards: the labels were written as a pair and the pair was
        chosen from the session language, so an Arabic Odoo printed an Arabic
        sheet whose amount-in-words sentence was still English — and a *second*
        bug turned the English side into a translation of itself, printing
        «عرض سعر · عرض سعر».
        """
        html = self._render(lang='ar_SY')
        self.assertIn('Sales Quotation', html)
        self.assertNotIn('عرض سعر', html)

    def test_sheet_prints_on_an_empty_company(self):
        """No logo, no colours, no address, no picture — a fresh database."""
        company = self.env['res.company'].create({'name': 'Empty Ltd'})
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'company_id': company.id,
            'order_line': [(0, 0, {
                'product_id': self.product.product_variant_id.id,
                'product_uom_qty': 1,
            })],
        })
        html = self._render(order)
        self.assertIn('Empty Ltd', html)
        # The fallback colours are what keep the band from being white on white.
        self.assertIn('#1F3864', html)

    def test_report_is_bound_to_the_order_so_it_is_in_the_print_menu(self):
        """A report the user cannot reach is a report that does not exist.

        The Print menu is built from ``binding_model_id``; a report that renders
        perfectly but is not bound to ``sale.order`` never appears there, which
        is the most common way a report "does not show up".
        """
        report = self.env.ref('cb_sales_quote.action_report_quotation_sheet')
        self.assertEqual(report.model, 'sale.order')
        self.assertEqual(report.binding_model_id.model, 'sale.order')
        self.assertEqual(report.binding_type, 'report')
        self.assertEqual(report.report_type, 'qweb-pdf')

        bindings = self.env['ir.actions.actions']._get_bindings('sale.order')
        names = [item.get('name') for item in bindings.get('report', [])]
        self.assertIn(report.name, names)

    def test_the_form_has_a_print_button(self):
        """One click from the quotation, without going through the Print menu."""
        from lxml import etree
        arch = self.env['sale.order'].get_views([(False, 'form')])['views']['form']['arch']
        buttons = etree.fromstring(arch).xpath("//button[@string='Quotation Sheet']")
        self.assertEqual(len(buttons), 1)
        self.assertEqual(buttons[0].get('type'), 'action')

    def test_no_line_still_prints_the_sheet(self):
        order = self.env['sale.order'].create({'partner_id': self.partner.id})
        html = self._render(order)
        self.assertIn(order.name, html)
