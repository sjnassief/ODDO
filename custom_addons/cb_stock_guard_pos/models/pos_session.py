# -*- coding: utf-8 -*-
"""Expose Stock Guard data to the POS and protect session-close pickings.

The POS is offline-first: availability and the guard configuration have to be
part of the initial session payload.  The configuration is deliberately put on
``pos.config`` because that record is already consumed by the JavaScript store;
loading a fictitious extra POS model leaves the browser with no settings and
silently disables the guard.
"""

from odoo import models


class PosSession(models.Model):
    _inherit = "pos.session"

    def _cb_guard_pos_enabled(self):
        """Whether this session must create its POS pickings immediately."""
        settings = self.env["cb.stock.guard"]._guard_settings()
        return settings["enabled"] and settings["check_pos"]

    def _loader_params_product_product(self):
        """Add availability and exemption information to the POS products."""
        params = super()._loader_params_product_product()
        fields = params["search_params"]["fields"]
        for extra in (
            "type",
            "free_qty",
            "qty_available",
            "cb_allow_negative_stock",
            "cb_stock_guard_exempt",
        ):
            if extra not in fields:
                fields.append(extra)
        return params

    def _get_pos_ui_product_product(self, params):
        """Evaluate availability in the till's source location, not globally."""
        location = self.config_id.picking_type_id.default_location_src_id
        if location:
            self = self.with_context(location=location.id)
        return super()._get_pos_ui_product_product(params)

    def _get_pos_ui_pos_config(self, params):
        """Attach one small, explicit settings object to the standard config.

        The former implementation added ``cb.stock.guard.settings`` to the
        loader list even though no such model exists, while the browser looked
        for a value that was never assigned.  Consequently ``enabled`` always
        fell back to false and the keypad guard could never run.
        """
        config = super()._get_pos_ui_pos_config(params)
        settings = self.env["cb.stock.guard"]._guard_settings()
        config["cb_stock_guard_settings"] = {
            "enabled": settings["enabled"] and settings["check_pos"],
            "level": settings["level"],
            "basis": settings["basis"],
        }
        return config

    def _create_picking_at_end_of_session(self):
        """Create close-time pickings only for legacy orders without one.

        Stock Guard asks POS orders to create their picking as soon as they
        are paid, even if this company normally uses Odoo's faster
        ``update_stock_at_closing`` policy.  Calling the stock implementation
        unchanged at close would create a second picking for those orders and
        deduct inventory twice.  Existing orders made before this code was
        deployed have no individual picking, so they remain included exactly
        once when the session is closed.
        """
        self.ensure_one()
        if not self._cb_guard_pos_enabled():
            return super()._create_picking_at_end_of_session()

        lines_grouped_by_dest_location = {}
        picking_type = self.config_id.picking_type_id
        if not picking_type or not picking_type.default_location_dest_id:
            session_destination_id = self.env["stock.warehouse"]._get_partner_locations()[0].id
        else:
            session_destination_id = picking_type.default_location_dest_id.id

        for order in self._get_closed_orders():
            # Preserve core's exclusions.  A shipping-date order follows its
            # procurement route, and Anglo-Saxon invoiced orders are handled
            # when their invoice is generated.
            if (order.company_id.anglo_saxon_accounting and order.is_invoiced) or order.shipping_date:
                continue
            # New guarded orders already have their own done picking.  Only
            # historic, unpicked orders must be consolidated at close.
            if order.picking_ids.filtered(lambda picking: picking.state != "cancel"):
                continue

            destination_id = order.partner_id.property_stock_customer.id or session_destination_id
            if destination_id in lines_grouped_by_dest_location:
                lines_grouped_by_dest_location[destination_id] |= order.lines
            else:
                lines_grouped_by_dest_location[destination_id] = order.lines

        for location_dest_id, lines in lines_grouped_by_dest_location.items():
            pickings = self.env["stock.picking"]._create_picking_from_pos_order_lines(
                location_dest_id, lines, picking_type
            )
            pickings.write({"pos_session_id": self.id, "origin": self.name})
