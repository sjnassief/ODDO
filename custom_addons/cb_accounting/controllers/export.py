# -*- coding: utf-8 -*-
"""Download endpoints for the financial reports.

`POST` rather than `GET`: the options payload carries date ranges, journal id
lists and unfold state, which overflows a URL, and Odoo's `download()` helper
posts a form so the session cookie and CSRF token travel normally.
"""

import json
import logging

from odoo import _, http
from odoo.exceptions import AccessError, UserError
from odoo.http import content_disposition, request

_logger = logging.getLogger(__name__)


class CbAccountingExportController(http.Controller):

    @http.route('/cb_accounting/export/<string:file_type>', type='http',
                auth='user', methods=['POST'], csrf=True)
    def export_report(self, file_type, options=None, **kwargs):
        """Stream a report as XLSX or PDF.

        The access check lives in `cb.account.report` itself rather than here,
        so the HTTP route and the RPC path cannot drift apart on who may read
        the ledger.
        """
        if file_type not in ('xlsx', 'pdf'):
            raise UserError(_("Unsupported export format."))

        try:
            parsed = json.loads(options or '{}')
        except ValueError:
            raise UserError(_("Malformed report options."))
        if not isinstance(parsed, dict):
            raise UserError(_("Malformed report options."))

        engine = request.env['cb.account.report']
        try:
            # get_report() performs the access check and re-validates every
            # option before it reaches SQL.
            data = engine.get_report(parsed)
        except AccessError:
            raise
        except Exception:
            _logger.exception("cb_accounting: export failed")
            raise UserError(_("The report could not be generated."))

        filename = engine.export_filename(data)

        if file_type == 'xlsx':
            content = engine.export_xlsx(parsed)
            mimetype = ('application/vnd.openxmlformats-officedocument'
                        '.spreadsheetml.sheet')
            filename = '%s.xlsx' % filename
        else:
            content = engine.export_pdf(parsed)
            mimetype = 'application/pdf'
            filename = '%s.pdf' % filename

        return request.make_response(content, headers=[
            ('Content-Type', mimetype),
            ('Content-Length', len(content)),
            ('Content-Disposition', content_disposition(filename)),
        ])
