# -*- coding: utf-8 -*-
"""XLSX and PDF rendering of any report.

Both exporters consume the same generic line shape the screen renders, so a
downloaded file always matches what the accountant was looking at — including
the active filters, which are printed in the header so a saved file can be
identified months later.
"""

import io

from odoo import _, api, models
from odoo.tools.misc import xlsxwriter


class CbAccountExport(models.AbstractModel):
    _inherit = 'cb.account.report'

    # ==================================================================
    # XLSX
    # ==================================================================
    @api.model
    def export_xlsx(self, options=None):
        """Render the report as a real spreadsheet.

        Numbers are written with `write_number`, not as preformatted strings,
        so the accountant can total a column in Excel. That is the whole point
        of an XLSX export over a CSV of rendered text.
        """
        data = self.get_report(options)
        output = io.BytesIO()
        book = xlsxwriter.Workbook(output, {'in_memory': True,
                                            'strings_to_numbers': False})
        sheet = book.add_worksheet(data['report']['name'][:31])

        money = '#,##0.00;[Red](#,##0.00)'
        fmt = {
            'title': book.add_format({'bold': True, 'font_size': 15,
                                      'font_color': '#002244'}),
            'sub': book.add_format({'font_size': 9, 'font_color': '#757575'}),
            'head': book.add_format({
                'bold': True, 'bg_color': '#002244', 'font_color': '#FFFFFF',
                'border': 1, 'align': 'center', 'valign': 'vcenter',
                'text_wrap': True}),
            'section': book.add_format({'bold': True, 'bg_color': '#E8EEF4',
                                        'top': 1, 'bottom': 1}),
            'section_num': book.add_format({'bold': True, 'bg_color': '#E8EEF4',
                                            'num_format': money,
                                            'top': 1, 'bottom': 1}),
            'subtotal': book.add_format({'bold': True}),
            'subtotal_num': book.add_format({'bold': True, 'num_format': money}),
            'total': book.add_format({'bold': True, 'top': 1, 'bottom': 6,
                                      'bg_color': '#F4F6F9'}),
            'total_num': book.add_format({'bold': True, 'num_format': money,
                                          'top': 1, 'bottom': 6,
                                          'bg_color': '#F4F6F9'}),
            'text': book.add_format({}),
            'num': book.add_format({'num_format': money}),
            'pct': book.add_format({'num_format': '0.0"%"'}),
            'date': book.add_format({'num_format': 'yyyy-mm-dd'}),
        }
        indent = {
            level: book.add_format({'indent': level})
            for level in range(0, 5)
        }

        row = 0
        sheet.write(row, 0, data['report']['name'], fmt['title'])
        row += 1
        sheet.write(row, 0, data['meta']['company_name'], fmt['sub'])
        row += 1
        sheet.write(row, 0, self._filter_summary(data), fmt['sub'])
        row += 2

        header_row = row
        sheet.write(row, 0, _("Description"), fmt['head'])
        for index, column in enumerate(data['columns']):
            sheet.write(row, index + 1, column['label'], fmt['head'])
        row += 1

        for line in data['lines']:
            css = line.get('class') or ''
            if 'cb-total' in css:
                label_fmt, num_fmt = fmt['total'], fmt['total_num']
            elif 'cb-section' in css:
                label_fmt, num_fmt = fmt['section'], fmt['section_num']
            elif 'cb-subtotal' in css:
                label_fmt, num_fmt = fmt['subtotal'], fmt['subtotal_num']
            else:
                label_fmt = indent.get(min(line.get('level', 1), 4), fmt['text'])
                num_fmt = fmt['num']

            sheet.write(row, 0, line.get('name') or '', label_fmt)
            for index, cell in enumerate(line.get('columns') or []):
                value = cell.get('value')
                unit = cell.get('unit', 'currency')
                col = index + 1
                if value is None or value == '':
                    sheet.write_blank(row, col, None, label_fmt
                                      if unit == 'text' else num_fmt)
                elif unit in ('text', 'date'):
                    sheet.write_string(row, col, str(value))
                elif unit == 'percent':
                    sheet.write_number(row, col, float(value), fmt['pct'])
                else:
                    sheet.write_number(row, col, float(value), num_fmt)
            row += 1

        # A frozen header and an autofilter make a long ledger usable; without
        # them a 5 000-row export is a scroll-and-lose-your-place exercise.
        sheet.freeze_panes(header_row + 1, 1)
        sheet.autofilter(header_row, 0, max(row - 1, header_row),
                         len(data['columns']))
        sheet.set_column(0, 0, 58)
        sheet.set_column(1, len(data['columns']), 18)

        book.close()
        output.seek(0)
        return output.read()

    # ==================================================================
    # PDF
    # ==================================================================
    @api.model
    def export_pdf(self, options=None):
        data = self.get_report(options)
        html = self.env['ir.qweb']._render(
            'cb_accounting.report_financial_document',
            {
                'data': data,
                'filter_summary': self._filter_summary(data),
                'fmt_cell': self._fmt_cell,
            },
        )
        report = self.env['ir.actions.report']
        return report._run_wkhtmltopdf(
            [html],
            landscape=len(data['columns']) > 4,
            specific_paperformat_args={
                'data-report-margin-top': 10,
                'data-report-header-spacing': 8,
            },
        )

    # ==================================================================
    # Shared helpers
    # ==================================================================
    @api.model
    def _fmt_cell(self, cell):
        """Render one cell for the PDF.

        The PDF has no client-side formatter, so money must be formatted
        server-side, with the same blank-instead-of-zero rule the screen uses.
        """
        if not cell:
            return ''
        value = cell.get('value')
        if value is None or value == '':
            return ''
        unit = cell.get('unit', 'currency')
        if unit in ('text', 'date'):
            return str(value)
        if unit == 'percent':
            return '%.1f%%' % float(value)
        if cell.get('blank'):
            return ''
        return self.env.company.currency_id.format(float(value))

    @api.model
    def _filter_summary(self, data):
        """One-line description of the filters, printed on every export.

        Without it a downloaded Trial Balance is an undated, unattributed
        column of numbers.
        """
        options = data['options']
        parts = []
        if data['report']['scope'] == 'inception':
            parts.append(_("As of %s", options['date_to']))
        else:
            parts.append('%s → %s' % (options['date_from'], options['date_to']))
        parts.append(_("All entries") if options['all_entries']
                     else _("Posted entries only"))
        if options['journal_ids']:
            journals = self.env['account.journal'].browse(options['journal_ids'])
            parts.append(_("Journals: %s", ", ".join(journals.mapped('code'))))
        if options.get('comparison') and options['comparison'] != 'none':
            parts.append(_("Compared with %s", options['comparison'].replace('_', ' ')))
        return " · ".join(parts)

    @api.model
    def export_filename(self, data):
        options = data['options']
        return "%s_%s" % (
            data['report']['name'].replace(' ', '_').replace('&', 'and'),
            options['date_to'],
        )
