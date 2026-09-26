# -*- coding: utf-8 -*-
"""Inventory tab.

Only loaded when ``stock`` is installed. Stock questions are *snapshot*
questions ("what is sitting there now"), so unlike the sales tabs most of this
ignores the selected period — except the movement analysis, which uses it.
"""

from datetime import timedelta

from odoo import _, fields, models
from odoo.tools import float_round

from .cb_analytics import DEAD_STOCK_DAYS


class CbAnalyticsInventory(models.AbstractModel):
    _inherit = 'cb.analytics'

    def _cb_section_inventory(self, opts):
        if not self._cb_has_model('stock.quant'):
            return {}
        return {
            'valuation': self._cb_stock_valuation(opts),
            'top_value': self._cb_stock_by_value(opts),
            'dead_stock': self._cb_dead_stock(opts),
            'negative': self._cb_negative_stock(opts),
            'below_reorder': self._cb_below_reorder(opts),
            'fastest_movers': self._cb_fastest_movers(opts),
        }

    # ------------------------------------------------------------------
    def _cb_on_hand_query(self, opts):
        """Shared fragment: quantity on hand per product, internal locations.

        Restricted to ``usage = 'internal'`` because ``stock_quant`` also holds
        the counterpart quants in virtual locations (customers, suppliers,
        inventory loss). Summing all of them nets to roughly zero.
        """
        return """
            SELECT q.product_id, SUM(q.quantity) AS qty
              FROM stock_quant q
              JOIN stock_location loc ON loc.id = q.location_id
             WHERE loc.usage = 'internal'
               AND q.company_id IN %s
             GROUP BY q.product_id
        """, [tuple(opts['company_ids'])]

    def _cb_stock_valuation(self, opts):
        """Total units and value on hand.

        Valued at the product's current cost, consistent with the margin KPI.
        This is not the accounting stock valuation (which respects the
        valuation layers); it is a management estimate and is labelled so.
        """
        sql, params = self._cb_on_hand_query(opts)
        self.env.cr.execute(sql, params)
        rows = self.env.cr.dictfetchall()
        if not rows:
            return {'product_count': 0, 'total_qty': 0.0, 'total_value': 0.0}

        products = self.env['product.product'].browse(
            [r['product_id'] for r in rows]
        ).with_company(self.env.company).exists()
        costs = {p.id: p.standard_price for p in products}

        total_qty = sum(r['qty'] or 0.0 for r in rows)
        total_value = sum((costs.get(r['product_id']) or 0.0) * (r['qty'] or 0.0)
                          for r in rows)
        return {
            'product_count': len([r for r in rows if (r['qty'] or 0.0) != 0]),
            'total_qty': float_round(total_qty, precision_digits=2),
            'total_value': float_round(total_value, precision_digits=2),
        }

    def _cb_stock_by_value(self, opts):
        """Where the working capital is tied up, biggest first."""
        sql, params = self._cb_on_hand_query(opts)
        self.env.cr.execute(sql, params)
        rows = self.env.cr.dictfetchall()
        if not rows:
            return []

        products = {
            p.id: p for p in self.env['product.product'].browse(
                [r['product_id'] for r in rows]
            ).with_company(self.env.company).exists()
        }
        valued = []
        for row in rows:
            product = products.get(row['product_id'])
            qty = row['qty'] or 0.0
            if not product or qty <= 0:
                continue
            value = product.standard_price * qty
            valued.append({
                'id': product.id,
                'name': product.display_name,
                'qty': float_round(qty, precision_digits=2),
                'uom': product.uom_id.name or '',
                'cost': float_round(product.standard_price, precision_digits=2),
                'value': float_round(value, precision_digits=2),
            })
        valued.sort(key=lambda r: r['value'], reverse=True)
        return valued[:opts['limit']]

    def _cb_dead_stock(self, opts):
        """Stock on hand with no outgoing movement for a long time.

        Capital that is not turning over. Measured on *done* outgoing moves
        (internal → anything external) rather than on sales, so donations,
        scrap and inter-company transfers count as movement too.
        """
        cutoff = fields.Date.context_today(self) - timedelta(days=DEAD_STOCK_DAYS)
        on_hand_sql, on_hand_params = self._cb_on_hand_query(opts)
        self.env.cr.execute("""
            WITH on_hand AS ({on_hand}),
            last_out AS (
                SELECT sm.product_id, MAX(sm.date) AS last_move
                  FROM stock_move sm
                  JOIN stock_location src  ON src.id  = sm.location_id
                  JOIN stock_location dest ON dest.id = sm.location_dest_id
                 WHERE sm.state = 'done'
                   AND sm.company_id IN %s
                   AND src.usage = 'internal'
                   AND dest.usage != 'internal'
                 GROUP BY sm.product_id
            )
            SELECT h.product_id, h.qty, lo.last_move
              FROM on_hand h
         LEFT JOIN last_out lo ON lo.product_id = h.product_id
             WHERE h.qty > 0
               AND (lo.last_move IS NULL OR lo.last_move < %s)
        """.format(on_hand=on_hand_sql),
            on_hand_params + [tuple(opts['company_ids']), cutoff])
        rows = self.env.cr.dictfetchall()
        if not rows:
            return []

        products = {
            p.id: p for p in self.env['product.product'].browse(
                [r['product_id'] for r in rows]
            ).with_company(self.env.company).exists()
        }
        today = fields.Date.context_today(self)
        out = []
        for row in rows:
            product = products.get(row['product_id'])
            if not product:
                continue
            qty = row['qty'] or 0.0
            last_move = row['last_move']
            out.append({
                'id': product.id,
                'name': product.display_name,
                'qty': float_round(qty, precision_digits=2),
                'uom': product.uom_id.name or '',
                'value': float_round(product.standard_price * qty, precision_digits=2),
                'last_move': str(last_move.date()) if last_move else None,
                'days_idle': (today - last_move.date()).days if last_move else None,
            })
        out.sort(key=lambda r: r['value'], reverse=True)
        return out[:opts['limit']]

    def _cb_negative_stock(self, opts):
        """Negative on-hand — always a data-quality or process fault.

        Surfaced because it silently corrupts every other stock figure,
        including the valuation above.
        """
        sql, params = self._cb_on_hand_query(opts)
        self.env.cr.execute(
            "SELECT * FROM ({sub}) s WHERE s.qty < 0 ORDER BY s.qty ASC LIMIT %s"
            .format(sub=sql), params + [opts['limit']])
        rows = self.env.cr.dictfetchall()
        products = {
            p.id: p for p in self.env['product.product'].browse(
                [r['product_id'] for r in rows]).exists()
        }
        return [{
            'id': r['product_id'],
            'name': products[r['product_id']].display_name,
            'qty': float_round(r['qty'] or 0.0, precision_digits=2),
            'uom': products[r['product_id']].uom_id.name or '',
        } for r in rows if r['product_id'] in products]

    def _cb_below_reorder(self, opts):
        """Products under their reorder point — the imminent stock-outs.

        ``stock.warehouse.orderpoint.qty_on_hand`` is a non-stored compute, so
        on-hand is recomputed here from quants rather than read from the rule.
        """
        if not self._cb_has_model('stock.warehouse.orderpoint'):
            return []
        on_hand_sql, on_hand_params = self._cb_on_hand_query(opts)
        self.env.cr.execute("""
            WITH on_hand AS ({on_hand})
            SELECT op.id                     AS orderpoint_id,
                   op.product_id,
                   op.product_min_qty        AS min_qty,
                   op.product_max_qty        AS max_qty,
                   COALESCE(h.qty, 0.0)      AS qty
              FROM stock_warehouse_orderpoint op
         LEFT JOIN on_hand h ON h.product_id = op.product_id
             WHERE op.company_id IN %s
               AND op.active IS TRUE
               AND COALESCE(h.qty, 0.0) < op.product_min_qty
             ORDER BY (op.product_min_qty - COALESCE(h.qty, 0.0)) DESC
             LIMIT %s
        """.format(on_hand=on_hand_sql),
            on_hand_params + [tuple(opts['company_ids']), opts['limit']])
        rows = self.env.cr.dictfetchall()
        products = {
            p.id: p for p in self.env['product.product'].browse(
                [r['product_id'] for r in rows]).exists()
        }
        return [{
            'id': r['product_id'],
            'name': products[r['product_id']].display_name,
            'qty': float_round(r['qty'] or 0.0, precision_digits=2),
            'min_qty': float_round(r['min_qty'] or 0.0, precision_digits=2),
            'max_qty': float_round(r['max_qty'] or 0.0, precision_digits=2),
            'shortfall': float_round((r['min_qty'] or 0.0) - (r['qty'] or 0.0),
                                     precision_digits=2),
            'uom': products[r['product_id']].uom_id.name or '',
        } for r in rows if r['product_id'] in products]

    def _cb_fastest_movers(self, opts):
        """Units shipped out during the selected period.

        Pairs with dead stock: together they say what to reorder and what to
        discount.
        """
        self.env.cr.execute("""
            SELECT sm.product_id, SUM(sm.product_qty) AS qty,
                   COUNT(*) AS moves
              FROM stock_move sm
              JOIN stock_location src  ON src.id  = sm.location_id
              JOIN stock_location dest ON dest.id = sm.location_dest_id
             WHERE sm.state = 'done'
               AND sm.company_id IN %s
               AND src.usage = 'internal'
               AND dest.usage != 'internal'
               AND sm.date::date BETWEEN %s AND %s
             GROUP BY sm.product_id
             ORDER BY 2 DESC
             LIMIT %s
        """, [tuple(opts['company_ids']), opts['date_from'], opts['date_to'],
              opts['limit']])
        rows = self.env.cr.dictfetchall()
        products = {
            p.id: p for p in self.env['product.product'].browse(
                [r['product_id'] for r in rows]).exists()
        }
        return [{
            'id': r['product_id'],
            'name': products[r['product_id']].display_name,
            'qty': float_round(r['qty'] or 0.0, precision_digits=2),
            'moves': r['moves'],
            'uom': products[r['product_id']].uom_id.name or '',
        } for r in rows if r['product_id'] in products]
