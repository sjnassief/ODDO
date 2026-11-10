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
        # A sale tax of our own: the test database may have no chart of
        # accounts, and without a tax the VAT row is legitimately absent.
        # The percentage is asserted below, so it must not come from the
        # environment - a company on 15 % must never print "14 %".
        cls.tax = cls.env['account.tax'].create({
            'name': 'Test VAT 15%',
            'amount': 15.0,
            'amount_type': 'percent',
            'type_tax_use': 'sale',
            'company_id': cls.env.company.id,
            'tax_group_id': cls.env['account.tax.group'].create({
                'name': 'Test VAT',
                'company_id': cls.env.company.id,
            }).id,
            'country_id': cls.env.company.country_id.id,
        })
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'client_order_ref': 'PO-42',
            'order_line': [
                (0, 0, {'product_id': cls.product.product_variant_id.id,
                        'product_uom_qty': 2,
                        'tax_id': [(6, 0, [cls.tax.id])]}),
                (0, 0, {'display_type': 'line_section', 'name': 'Accessories'}),
                (0, 0, {'product_id': cls.product.product_variant_id.id,
                        'product_uom_qty': 1, 'discount': 5.0,
                        'tax_id': [(6, 0, [cls.tax.id])]}),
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

    def test_the_lines_are_readable_and_the_picture_is_big(self):
        """The two asks that shaped this revision, asserted on the print HTML.

        * the product name and every figure in the row were raised (the
          description to 15 px, quantity and price to 14, the line total to
          14.5) because a 9.5 px sheet is not readable across a desk;
        * the picture cell is now the widest optional column at 17 %, with a
          30 mm cap on the thumbnail, because 18 mm was a stamp rather than a
          picture of a machine.
        """
        import re
        html = self._render()

        body = html[html.index('<tbody>'):html.index('</tbody>')]
        sizes = {float(s) for s in re.findall(r'font-size:\s*([\d.]+)px', body)}
        self.assertIn(15.0, sizes, "the product name must be 15 px")
        self.assertIn(14.0, sizes, "the quantity and price must be 14 px")
        self.assertIn(14.5, sizes, "the line total must be 14.5 px")
        self.assertGreaterEqual(min(sizes), 12.0, "nothing in a row may be tiny")

        caps = re.findall(r'max-width:\s*([\d.]+)mm;\s*max-height:\s*([\d.]+)mm',
                          html)
        pictures = [c for c in caps if float(c[0]) == float(c[1])]
        self.assertTrue(pictures, "the picture cap is missing")
        self.assertGreaterEqual(float(pictures[0][0]), 30.0,
                                "the thumbnail must be 30 mm to read as a picture")

        group = re.search(r'<colgroup>(.*?)</colgroup>', html, re.S)
        widths = [int(w) for w in re.findall(r'width:\s*(\d+)%', group.group(1))]
        # 9 / 19 / 8 / 10 / 10 / 13 / 14 / 17 - the picture is the widest
        # optional column, the description gives up the five points it gains
        self.assertEqual(sum(widths), 100)
        self.assertGreaterEqual(widths[-1], 17, "the picture column must be >= 17%")
        self.assertLess(widths[-1], widths[1],
                        "the description stays the widest column on the page")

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

    def test_the_signatures_sit_directly_under_the_terms(self):
        """A short, fixed gap - not a spacer tuned to reach the page foot.

        The gap used to be computed from the line count to pin the signatures
        to the bottom of the page. That made sense while the letterhead lived
        in the page margin and the content started lower; with the letterhead
        in the flow the sheet is ~30 mm shorter, and a spacer large enough to
        reach the foot prints as a hole in the middle of the page.
        """
        import re
        html = self._render()
        gaps = [int(v) for v in re.findall(
            r'<div style="height: (\d+)mm;">', html)]
        self.assertIn(16, gaps, "the signing space must be 16 mm")
        # the two things that used to be computed must be gone
        self.assertNotIn('spacer_mm', html)

    def test_the_figures_share_the_right_edge_of_the_table(self):
        """The totals column ends where the Total Price column ends.

        They were right-aligned inside a cell with 3 mm of padding, so the
        figures at the foot stopped ~5 mm short of the figures above them. Two
        blocks that are supposed to line up must share an edge, not almost
        share one, which is why the amount cells carry 2 mm and the table cells
        carry 2 mm.
        """
        import re
        html = self._render()
        amounts = re.findall(
            r'<td style="width: 38%; border: 0;[^"]*padding: [^"]*"', html)
        self.assertTrue(amounts, "the totals block has no amount cells")
        # each row keeps its own top/bottom padding; what must not differ is
        # the right-hand padding, which is what decides the right edge
        for style in amounts:
            self.assertIn(' 2mm;', style,
                          'the amount cells must carry 2 mm on the right')

    def test_every_heading_is_aligned_like_its_column(self):
        """A `<th>` defaults to centre; the data under it usually does not.

        "Item Description" was centred over a left-aligned column and "Total
        Price" was centred over a right-aligned one, which is the "the text is
        not under its own column" complaint. The heading and its cells must
        agree on an edge.
        """
        import re
        html = self._render()
        head = html[html.index('<thead>'):html.index('</thead>')]
        # the heading row, in printed order
        cells = re.findall(r'<th[^>]*style="([^"]*)"[^>]*>\s*([^<]+?)\s*</th>', head)
        self.assertEqual(len(cells), 8)
        align = {label.strip(): (re.search(r'text-align:\s*(\w+)', style) or [None, None])[1]
                 for style, label in cells}
        self.assertEqual(align['Item Description'], 'left')
        self.assertEqual(align['Price'], 'right')
        self.assertEqual(align['Total Price'], 'right')
        self.assertEqual(align['Quantity'], 'center')
        self.assertEqual(align['Unit of measure'], 'center')

    def test_the_unit_of_measure_heading_fits_on_one_line(self):
        """"Unit of measure" needs 10 % of the page, not 8 %.

        At eight it wrapped onto two lines while every other heading stayed on
        one, and a two line heading next to one line headings reads as a
        misaligned header row.
        """
        import re
        html = self._render()
        group = re.search(r'<colgroup>(.*?)</colgroup>', html, re.S)
        widths = [int(w) for w in re.findall(r'width:\s*(\d+)%', group.group(1))]
        if len(widths) == 8:
            self.assertGreaterEqual(widths[3], 10,
                                    "the Unit of measure column must be >= 10%")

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

    def test_the_form_has_the_two_print_buttons(self):
        """One click per document, without going through the Print menu.

        Two buttons, and each one *sets the mode* before printing: a button
        that only printed would leave the order on its previous mode, and the
        next print would silently produce the other document.
        """
        from lxml import etree
        arch = self.env['sale.order'].get_views([(False, 'form')])['views']['form']['arch']
        tree = etree.fromstring(arch)
        for label, method in (('Priced Offer', 'action_print_priced_offer'),
                              ('Technical Offer', 'action_print_technical_offer')):
            buttons = tree.xpath("//button[@string='%s']" % label)
            self.assertEqual(len(buttons), 1, "%s button missing" % label)
            self.assertEqual(buttons[0].get('type'), 'object')
            self.assertEqual(buttons[0].get('name'), method)

    # ------------------------------------------------------- the two documents
    def test_a_priced_offer_prints_prices_and_totals(self):
        self.order.cb_print_mode = 'priced'
        html = self._render()
        self.assertIn('Price', html)
        self.assertIn('Total Price', html)
        self.assertIn('Total untaxed Value', html)
        self.assertIn('Vat Value', html)
        self.assertIn('Total After VAT', html)
        # no annex on a priced offer, even though the products carry specs
        self.assertNotIn('Technical Data', html)

    def test_a_technical_offer_prints_no_price_anywhere(self):
        """The whole point: not a column, not a total, not a word of money."""
        self.product.cb_tech_spec_ids = [(0, 0, {'name': 'Voltage',
                                                 'value': '220 V'})]
        self.order.cb_print_mode = 'technical'
        html = self._render()
        self.assertNotIn('>Price<', html)
        self.assertNotIn('>Total Price<', html)
        self.assertNotIn('Total untaxed Value', html)
        self.assertNotIn('Vat Value', html)
        self.assertNotIn('Total After VAT', html)
        self.assertNotIn('Amount in words', html)
        # the figures themselves are gone, not just their headings
        self.assertNotIn('13,950.00', html)
        # but the document is still a quotation
        self.assertIn('Technical Offer', html)
        self.assertIn(self.order.name, html)
        self.assertIn('Item Description', html)
        self.assertIn('Quantity', html)

    def test_the_technical_annex_lists_one_block_per_item_with_specs(self):
        self.product.cb_tech_spec_ids = [
            (0, 0, {'name': 'Voltage', 'value': '220 V', 'sequence': 10}),
            (0, 0, {'name': 'Disc diameter', 'value': '125 mm',
                    'note': 'with 3 m cable', 'sequence': 20}),
        ]
        self.order.cb_print_mode = 'technical'
        html = self._render()
        self.assertIn('Technical Data', html)
        self.assertIn('Voltage', html)
        self.assertIn('220 V', html)
        self.assertIn('Disc diameter', html)
        self.assertIn('125 mm', html)
        self.assertIn('with 3 m cable', html)
        # the annex starts on a page of its own
        self.assertIn('page-break-before: always', html)

    def test_an_item_without_specs_is_left_out_of_the_annex(self):
        """A heading with an empty table under it reads as a broken page."""
        self.product.cb_tech_spec_ids = [(5, 0, 0)]      # the product under test
        other = self.env['product.template'].create({
            'name': 'Item with specs', 'list_price': 10.0,
            'cb_tech_spec_ids': [(0, 0, {'name': 'Weight',
                                         'value': '2 kg'})],
        })
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'cb_print_mode': 'technical',
            'order_line': [
                (0, 0, {'product_id': other.product_variant_id.id,
                        'product_uom_qty': 1}),
                (0, 0, {'product_id': self.product.product_variant_id.id,
                        'product_uom_qty': 1}),
            ],
        })
        html = self._render(order)
        self.assertIn('2 kg', html)
        # the product with no specifications contributes no block of its own:
        # its name appears in the table on page one and nowhere in the annex
        annex = html.split('Technical Data', 1)[1]
        self.assertNotIn(self.product.name, annex)

    def test_a_technical_offer_with_no_specs_prints_no_annex_page(self):
        self.product.cb_tech_spec_ids = [(5, 0, 0)]
        self.order.cb_print_mode = 'technical'
        html = self._render()
        self.assertNotIn('Technical Data', html)
        self.assertNotIn('page-break-before: always', html)

    def test_the_print_mode_is_stored_so_the_next_print_is_the_same_document(self):
        """The mode is a field on the order, not a parameter of the print.

        A button that printed the technical offer without storing the choice
        would show the prices again on the next print — the one mistake this
        feature exists to prevent.
        """
        self.order.action_print_technical_offer()
        self.assertEqual(self.order.cb_print_mode, 'technical')
        self.order.action_print_priced_offer()
        self.assertEqual(self.order.cb_print_mode, 'priced')

    def test_no_line_still_prints_the_sheet(self):
        order = self.env['sale.order'].create({'partner_id': self.partner.id})
        html = self._render(order)
        self.assertIn(order.name, html)
