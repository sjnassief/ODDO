# -*- coding: utf-8 -*-
"""Create the hidden technical discount product for existing POS configs."""


def post_init_hook(env):
    env["pos.config"].sudo().search([])._cb_ensure_cashier_discount_product()
