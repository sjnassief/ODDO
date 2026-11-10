# -*- coding: utf-8 -*-
"""The report model: the few values QWeb should not compute itself.

QWeb can do arithmetic, but a template full of ``sum(...)`` and
``'{:,.2f}'.format(...)`` is a template nobody dares to edit. Everything that
is a *decision* — which columns are printed, which taxes are shown, how a line
is titled, how an amount is written — is decided here, once, in Python; the
template only walks the result.

The totals come from ``sale.order.tax_totals``, the same structure the standard
quotation and the customer invoice print. The amounts on this sheet therefore
cannot disagree with the amounts on the invoice generated from the same order,
whatever the fiscal position, the currency or the tax grouping.
"""

import re
from datetime import date, datetime

from num2words import num2words

from odoo import api, fields, models, _
from odoo.tools import format_date as odoo_format_date
from odoo.tools import html2plaintext, is_html_empty

#: Length of the product description printed under an item, in characters.
DESCRIPTION_LIMIT = 160

#: Unit-of-measure names that are noise on a quotation sheet. Odoo's default
#: unit is "Units", printing it next to every quantity adds a column of noise.
class ReportSaleQuotationSheet(models.AbstractModel):
    _name = 'report.cb_sales_quote.report_quotation_sheet'
    _description = 'Quotation sheet (catalogue layout)'

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------
    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['sale.order'].browse(docids)
        return {
            'doc_ids': docids,
            'doc_model': 'sale.order',
            'docs': docs,
            'lines_of': self._lines_of,
            'totals_of': self._totals_of,
            'amount_words_of': self._amount_words_of,
            'show_images': self._show_images,
            'show_brand': self._show_brand,
            'is_technical': self._is_technical,
            'annex_of': self._annex_of,
            'annex_lines_of': self._annex_lines_of,
            'company_info': self._company_info,
            'labels': self._labels,
            'fmt_date': self._fmt_date,
            'address_of': self._address_of,
            'is_html_empty': is_html_empty,
        }

    # ------------------------------------------------------------------
    # Formatting helpers
    # ------------------------------------------------------------------
    @api.model
    def _money(self, currency, amount):
        """``13,950.00`` — a *number*, always.

        The currency symbol is printed once, in the table header and in the
        grand-total row, not next to every figure: a column of ``£ 13,950.00``
        is wider than the figures it holds and the customer reads the number,
        not the symbol.

        ``monetary`` formatting (Odoo's ``format_amount``) is deliberately not
        used here: it inserts non-breaking spaces and, in Arabic, a
        left-to-right mark that wkhtmltopdf renders as a gap inside the number.
        """
        currency.ensure_one()
        return ('{:,.%df}' % currency.decimal_places).format(amount or 0.0)

    @api.model
    def _quantity(self, line):
        """``2`` for two units, ``1.5`` for a metre and a half."""
        quantity = line.product_uom_qty
        if float(quantity).is_integer():
            return '{:,.0f}'.format(quantity)
        return '{:,.2f}'.format(quantity).rstrip('0').rstrip('.')

    @api.model
    def _fmt_date(self, value, lang_code=False):
        """A date as the reader writes it: 07/10/2026 in English/US,
        \u0661\u0660/\u0660\u0667/\u0662\u0660\u0662\u0666 in Arabic, if the language asks for it.

        ``format_date`` is *not* available inside a QWeb report context (Odoo
        only adds it to the email templates and the EDI exports), which is why
        every date of this sheet goes through this helper instead of
        ``t-out="format_date(...)"`` — that expression raises *'NoneType'
        object is not callable* at print time.
        """
        if not value:
            return ''
        if isinstance(value, datetime):
            value = fields.Datetime.context_timestamp(self, value).date()
        elif isinstance(value, str):
            return value
        return odoo_format_date(self.env, value, lang_code=lang_code)

    @api.model
    def _address_of(self, partner):
        """The partner's postal address on one line, or an empty string."""
        if not partner:
            return ''
        return ' · '.join(
            part.strip()
            for part in partner._display_address(without_company=False).split('\n')
            if part.strip())

    # ------------------------------------------------------------------
    # The two documents
    # ------------------------------------------------------------------
    def _is_technical(self, doc):
        """True when this order prints as a *technical offer*.

        The sheet is built once, in the template, and this flag removes the
        price columns and the totals block from it. Everything else — the
        letterhead, the customer, the terms, the signatures, the pictures — is
        identical in the two documents, which is the point: a customer who asks
        for the technical offer first and the price later receives the *same*
        document twice, not two documents that disagree.
        """
        doc.ensure_one()
        return doc.cb_print_mode == 'technical'

    def _annex_lines_of(self, doc):
        """The item blocks of the *Technical Data* annex.

        Only items that actually carry specifications are listed: a heading
        with an empty table under it reads as a page that failed to load.
        """
        rows = []
        number = 0
        for line in self._report_lines(doc):
            if line.display_type:
                continue
            number += 1
            product = line.product_id
            specs = product.product_tmpl_id.cb_tech_spec_ids if product else None
            if not specs:
                continue
            rows.append({
                'number': number,
                'line': line,
                'product': product,
                'title': (product.display_name if product
                          else (line.name or '')),
                'brand': line.brand_id.name if line.brand_id else '',
                'reference': product.default_code or '',
                'description': self._annex_description_of(line, product),
                'specs': [{'name': spec.name, 'value': spec.value,
                           'note': spec.note} for spec in specs],
                'image': line.cb_image_256,
            })
        return rows

    def _annex_description_of(self, line, product):
        """The long description, for the annex only.

        The table on page one is given a hard 160-character cut so that every
        row keeps the same height; here there is no such constraint, because
        each item owns its own block. The full text is printed — that is what
        *technical data* means — and it is still converted to plain text, since
        ``description_sale`` is HTML and a ``<p>`` inside a table cell is not a
        description.
        """
        candidates = []
        if product and product.description_sale:
            candidates.append(product.description_sale)
        if line.name and (not product or line.name not in (product.display_name or '')):
            candidates.append(line.name)
        for candidate in candidates:
            text = ' '.join(html2plaintext(candidate).split())
            if text:
                return text
        return ''

    def _annex_of(self, doc):
        """Whether the annex prints at all, for this order."""
        doc.ensure_one()
        return bool(self._annex_lines_of(doc))

    # ------------------------------------------------------------------
    # Lines
    # ------------------------------------------------------------------
    def _report_lines(self, doc):
        """The lines the standard quotation prints, down payments included."""
        if hasattr(doc, '_get_order_lines_to_report'):
            return doc._get_order_lines_to_report()
        return doc.order_line

    def _lines_of(self, doc):
        """One dictionary per printable line, already titled and formatted.

        ``kind`` is the only branch the template needs:

        ``section``
            A heading line (``display_type == 'line_section'``). The customer
            groups a quotation by *welding machines* and *consumables*, and a
            sheet that drops the headings silently reorders his list.
        ``note``
            A free note line (``display_type == 'line_note'``).
        ``product``
            Everything else.
        """
        currency = doc.currency_id
        rows = []
        number = 0
        for line in self._report_lines(doc):
            if line.display_type == 'line_section':
                rows.append({'kind': 'section', 'line': line,
                             'title': line.name or '', 'number': 0})
                continue
            if line.display_type == 'line_note':
                rows.append({'kind': 'note', 'line': line,
                             'title': line.name or '', 'number': 0})
                continue
            number += 1
            product = line.product_id
            uom = line.product_uom.name if line.product_uom else ''
            rows.append({
                'kind': 'product',
                'line': line,
                'number': number,
                'title': product.name if product else (line.name or ''),
                'reference': product.default_code or '',
                'uom': uom,
                'note': self._description_of(line, product),
                'brand': line.brand_id.name if line.brand_id else '',
                'quantity': self._quantity(line),
                # the unit price *before* tax: the VAT is stated once, on the
                # totals block at the foot of the sheet, not per line
                'price_unit': self._money(currency, line.price_unit),
                'subtotal': self._money(currency, line.price_subtotal),
                'image': line.cb_image_256,
            })
        return rows

    def _description_of(self, line, product):
        """A short, plain-text description — never HTML inside a table cell.

        ``description_sale`` is an HTML field, so printing it raw would inject a
        ``<p>`` inside a ``<td>`` and change the row height from one product to
        the next. ``html2plaintext`` plus a hard cut keeps every row the same
        shape; the full text stays one click away in Odoo itself.
        """
        candidates = []
        if product and product.description_sale:
            candidates.append(product.description_sale)
        if line.name and (not product or line.name not in (product.display_name or '')):
            candidates.append(line.name)
        for candidate in candidates:
            text = ' '.join(html2plaintext(candidate).split())
            if text:
                return (text[:DESCRIPTION_LIMIT] + '…'
                        if len(text) > DESCRIPTION_LIMIT else text)
        return ''

    # ------------------------------------------------------------------
    # The two optional columns
    # ------------------------------------------------------------------
    def _show_images(self, doc):
        """Print the picture column only when there is a picture to print.

        A table that reserves 14 % of its width for empty grey squares looks
        broken; a table that drops the column looks deliberate.
        """
        doc.ensure_one()
        if not doc.company_id.cb_quote_show_images:
            return False
        return any(line.cb_image_256 for line in self._report_lines(doc))

    def _show_brand(self, doc):
        doc.ensure_one()
        if not doc.company_id.cb_quote_show_brand:
            return False
        return any(line.brand_id for line in self._report_lines(doc))

    # ------------------------------------------------------------------
    # Totals
    # ------------------------------------------------------------------
    def _totals_of(self, doc):
        """The three figures at the foot of the sheet, already formatted.

        ``sale.order.tax_totals`` is the same dictionary the standard quotation
        and the customer invoice render, so these figures cannot disagree with
        the invoice raised from the same order. Its shape is not obvious: the
        amounts live under ``amount_untaxed`` / ``amount_total``, and the tax
        rows under **``groups_by_subtotal``** (singular "subtotal" in the key,
        while the docstring above it in Odoo says the plural). The older
        ``tax_amount_total`` key no longer exists.

        The sheet states VAT **once**, on this block — the lines carry the price
        before tax, and this is where the tax is added on top of them:

        ``untaxed``
            "Total untaxed Value" — the sum of the lines.
        ``vat``
            "Vat Value 14 %" — the tax. The percentage is taken from the tax
            records, never written into the template: a company on 15 % must not
            print a sheet that claims 14 %.
        ``total``
            "Total After VAT 14 %" — untaxed + VAT, which is the order's own
            total.

        :return: ``{'untaxed': str, 'vat': str, 'total': str,
                    'vat_rate': str, 'has_vat': bool}``
        """
        doc.ensure_one()
        currency = doc.currency_id
        totals = doc.tax_totals or {}
        taxes = self._flatten_taxes(totals, currency) if totals else []

        untaxed = totals.get('amount_untaxed', doc.amount_untaxed) if totals \
            else doc.amount_untaxed
        total = totals.get('amount_total', doc.amount_total) if totals \
            else doc.amount_total
        vat = total - untaxed
        return {
            'untaxed': self._money(currency, untaxed),
            'vat': self._money(currency, vat),
            'total': self._money(currency, total),
            'vat_rate': self._vat_rate(taxes),
            'has_vat': bool(taxes),
        }

    @api.model
    def _vat_rate(self, taxes):
        """The tax percentage as a string, read from the tax groups.

        A single group ("VAT 15 %") gives ``'15'``. Two groups at different
        rates give a range (``'14, 15'``) rather than a plausible-looking lie,
        because the totals row must not claim one rate when the order carries
        two. With no tax at all it returns ``''`` and the template drops the
        percentage instead of printing "14 %" over a sheet that has no VAT.

        Odoo formats the group amount but not the rate, so the rate is recovered
        from the group's own label (``tax_group_name``, e.g. "VAT 15%"), which is
        the one place the number survives into ``tax_totals``.
        """
        rates = []
        for label in taxes:
            rates.extend(re.findall(r'(\d+(?:\.\d+)?)\s*%', label.get('name') or ''))
        if not rates:
            return ''
        # de-duplicate, keep the order Odoo gave them in
        seen = []
        for rate in rates:
            if rate not in seen:
                seen.append(rate)
        return ', '.join(seen)

    @api.model
    def _flatten_taxes(self, totals, currency, lang_code=False):
        """One row per tax group, across every subtotal.

        ``groups_by_subtotal`` is keyed by subtotal title, and the same 14 %
        group appears in several of them (the half of the order that got a
        discount, the half that did not). Summing the groups is what the
        customer expects to read: *VAT 14% — 5,352.62*, once, not the same line
        twice because of a subtotal the sheet never prints.
        """
        merged = {}
        for groups in (totals.get('groups_by_subtotal') or {}).values():
            for group in groups:
                key = group.get('tax_group_name') or _('Tax')
                key = key.strip()
                row = merged.setdefault(key, {'name': key,
                                              'base': 0.0, 'amount': 0.0})
                row['base'] += group.get('tax_group_base_amount', 0.0) or 0.0
                row['amount'] += group.get('tax_group_amount', 0.0) or 0.0
        return [{
            'name': row['name'],
            'base': self._money(currency, row['base']),
            'amount': self._money(currency, row['amount']),
        } for row in merged.values()]

    # ------------------------------------------------------------------
    # Amount in words
    # ------------------------------------------------------------------
    def _amount_words_of(self, doc):
        """The total in words, in English.

        This does the conversion itself instead of calling
        ``res.currency.amount_to_text``, which resolves the language through
        ``tools.get_lang(env).iso_code`` — a code like ``'ar_SY'`` that
        ``num2words`` does not know — and then silently falls back to English.
        Spelling it out here means the words always match the sheet.

        Anything that fails returns ``''``: a report never raises, and the
        template hides the block when there is nothing to print.
        """
        doc.ensure_one()
        try:
            currency = doc.currency_id
            decimals = currency.decimal_places
            # NB: the middle part must not be unpacked into `_` — that name is
            # the translation function, and shadowing it turns `_('and')` into
            # "TypeError: 'str' object is not callable" a few lines below.
            integer, _sep, fraction = ('%.*f' % (decimals, doc.amount_total)).partition('.')
            unit = currency.currency_unit_label or currency.name
            words = '%s %s' % (num2words(int(integer), lang='en').title(), unit)
            subunit_value = int(fraction or 0)
            if subunit_value:
                subunit = currency.currency_subunit_label or ''
                words += ' %s %s %s' % (
                    _('and'), num2words(subunit_value, lang='en').title(), subunit)
        except Exception:                      # noqa: BLE001 — a report never fails
            return ''
        words = ' '.join(words.split())
        # A currency with no words rule comes back as the amount with no letters
        # in it at all. Printing "Amount in words: 32,775.00" is worse than
        # printing nothing: the label then promises something it does not
        # deliver.
        if not any(ch.isalpha() for ch in words):
            return ''
        return words

    # ------------------------------------------------------------------
    # Labels
    # ------------------------------------------------------------------
    def _labels(self, doc):
        """The fixed labels, in English.

        The sheet prints in **one language**, and that language is English. It
        used to print both at once, which in a PDF reads "Bill to" and "مقدم
        إلى" on the same line and leaves the customer to work out which word
        belongs to which column.

        These are plain strings, not a pair of languages. Every label is also
        written out as a literal in the template, so the sheet can be restyled —
        or translated — by editing the words in one place.

        Product names are never touched: an item stored in Arabic keeps its
        Arabic name, because that is the product's own name, not a label.
        """
        return {
            'sheet': 'Sales Quotation',
            'technical_sheet': 'Technical Offer',
            'bill_to': 'Bill to',
            'sale_info': 'Sale Information',
            'quotation_no': 'Quotation No.',
            'date': 'Date',
            'validity': 'Valid until',
            'salesperson': 'Salesperson',
            'payment_terms': 'Payment terms',
            'terms': 'Payment terms',
            'customer_ref': 'Customer ref.',
            # --- the columns, in the order they are printed -------------------
            'number': 'Item no.',
            'item': 'Item Description',
            'quantity': 'Quantity',
            'uom': 'Unit of measure',
            'brand': 'Brand',
            'unit_price': 'Price',
            'total': 'Total Price',
            'picture': 'Picture',
            # --- the foot of the sheet ---------------------------------------
            'total_untaxed': 'Total untaxed Value',
            'vat_value': 'Vat Value',
            'total_after_vat': 'Total After VAT',
            'in_words': 'Amount in words',
            'notes': 'Notes',
            'terms_heading': 'Payment terms',
            'signature': 'Signature & stamp',
            'customer_signature': 'Customer acceptance',
            'page': 'Page',
            'of': 'of',
            'vat': 'Tax ID',
            'phone': 'Phone',
            'email': 'E-mail',
            'website': 'Website',
            'currency': 'Currency',
            'empty': 'No line on this quotation.',
            # --- the technical annex -----------------------------------------
            'annex': 'Technical Data',
            'annex_intro': 'The technical data below belongs to the items on '
                           'the previous page and forms part of this offer.',
            'spec_specification': 'Specification',
            'model': 'Model',
            'spec_value': 'Value',
            'item_no': 'Item no.',
            'annex_none': 'No item on this offer has technical data.',
            'quantity_short': 'Qty',
            'thank_you': 'Thank you for your business.',
        }

    # ------------------------------------------------------------------
    # Letterhead
    # ------------------------------------------------------------------
    def _company_info(self, company):
        company.ensure_one()
        partner = company.partner_id
        address = ''
        if partner:
            address = ' · '.join(
                part.strip()
                for part in partner._display_address(without_company=True).split('\n')
                if part.strip())
        return {
            'phone': company.phone or '',
            'mobile': company.mobile or '',
            'email': company.email or '',
            'website': company.website or '',
            'vat': company.vat or '',
            'address': address,
            'tagline': company.cb_quote_tagline or '',
        }
