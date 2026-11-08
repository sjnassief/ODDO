# -*- coding: utf-8 -*-
"""The brand of an item — the column the customer recognises.

A workshop sells *RILAND*, *APT*, *CROWN*: the customer does not read the
description of a welding machine, he looks for the brand on the box. Odoo's
product has no such field, and OCA's ``product_brand`` adds a whole app for it
(M2M on the template, menus, a website layer). This module needs three things
from a brand — a name, a picture and a website — so the model is here, ten
fields wide, and the sheet prints ``brand_id.name``.

It is a plain many2one rather than a selection on purpose: a shop adds a brand
while typing a quotation, from the line, and never asks a developer to extend a
list of choices.
"""

from odoo import api, fields, models


class ProductBrand(models.Model):
    _name = 'cb.product.brand'
    _description = 'Product brand'
    _order = 'sequence, name'
    _parent_store = True

    name = fields.Char('Brand', required=True, translate=True, index='trigram')
    complete_name = fields.Char(
        'Full name', compute='_compute_complete_name', recursive=True,
        store=True)
    parent_id = fields.Many2one(
        'cb.product.brand', 'Parent brand', index=True, ondelete='cascade')
    parent_path = fields.Char(index=True, unaccent=False)
    child_ids = fields.One2many('cb.product.brand', 'parent_id', 'Sub-brands')
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    image_128 = fields.Image('Logo', max_width=128, max_height=128)
    website = fields.Char('Website', help='Printed nowhere yet; kept for the '
                                          'salesperson.')
    description = fields.Text('Note', translate=True)
    product_template_ids = fields.One2many(
        'product.template', 'brand_id', 'Products')
    product_count = fields.Integer(
        'Products', compute='_compute_product_count')

    _sql_constraints = [
        ('name_uniq', 'unique(name)', 'A brand with this name already exists.'),
    ]

    @api.depends('name', 'parent_id.complete_name')
    def _compute_complete_name(self):
        for brand in self:
            brand.complete_name = ('%s / %s' % (brand.parent_id.complete_name,
                                                brand.name)
                                   if brand.parent_id else brand.name)

    def _compute_product_count(self):
        counts = dict(self.env['product.template']._read_group(
            [('brand_id', 'in', self.ids)], ['brand_id'], ['__count']))
        for brand in self:
            brand.product_count = counts.get(brand, 0)

    def action_open_products(self):
        """The *Products* smart button of the brand form."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.name,
            'res_model': 'product.template',
            'view_mode': 'tree,form',
            'domain': [('brand_id', '=', self.id)],
            'context': {'default_brand_id': self.id},
        }
