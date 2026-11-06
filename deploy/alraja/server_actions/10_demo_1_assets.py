# =====================================================================
#  الرجاء للمعدات — الديمو (١ من ٦): اليوميات + الأطراف + الأصناف بالصور
#  Server Action · Model: Partners · Action To Run: Execute Python Code
#  شغّله مرة واحدة، وبعده 11 → 15 بالترتيب.
# =====================================================================
# صور الأصناف (128×128، مضغوطة عشان تتحط في الأكشن) — base64
IMAGES = {
    'DM-001': (
        'iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAMAAACdt4HsAAAAYFBMVEX///////7+///9/v71'
        '9/i1xtNUg6UkbqIna5shYJEcZJgdW4seWIccV4ccVYQbVIIbUoAjUHcaUH0ZTXoZSnYgRWkS'
        'TX0XR3MXRnEWRXAWQ24RRXIWQm0VQGsVP2kJPm1cm2FnAAAChUlEQVR42s2WDbebIAyGMyER'
        '/LYqrnOb//9fLoC13R1Yue6c7W0Poid5koBR4edFwY+L+g8A3y8Kvl3UdcD9oq4Dvh5onp9j'
        'TEeAeV3v83xf1yMCzHGtRP2y9ETrgVEUMI4rAeAwIACt4xgFjCFZ92VFkCD5D8gn7mJAYcA4'
        'L6RGFEIA8IC9oiXsHwMsaGNn1h34wHNcEgDDosDGBg/wc7UMQcAQ0lhJH9u6+jxkPwZNw4Ab'
        '74ANDTZ5cDnQeksAzANx8ExIynOSnIPIkC+eBdwWkr5uKvK8ID+XtIRygFtAvAd+8XMnvx28'
        'DyHbEKBjAIQA3VmA0egKB7Ql2HR4OVCbIKD7U7du2wUmEOG2HCtfDhiHAF3XGL+NGWwDA0wT'
        'NA0CWqOEeN6Drh+EMm0Q0IbEAHiRzSHTJmgaBnAJEn3xfilQcgkJACaUlXm2c9uUEf8WmrCq'
        'lgEuth0Mn0YMY4CmrrgMgYbz4PSrOmYHdVSV0aqr605p9o/qAFBXTVux2ubAv4bqSOU+RHUM'
        'OCEoL+pvAWqTrPoFoGtFmCpqd4CuSUKyJLX6ASjRNWyaQGr2LEFrXSrJ5781sBBvM8iAanbe'
        'ANad3yHCvUcYfqaGjMpXgCAi2fMTsCewU3ifwyvgC+AkUE68GVMviaYkgOYMGGB/hDRNSP0k'
        'RSLAPcE5NHIO9HiepQCyzX53E9lJQFEUDrA7i9O3EpXsbAGFy0Buek7eAooXAEiUXDn6g5ud'
        'AKiXDLawKHfBWYAqtjVI1QeA8P3gXyWnusEDlFJF/ukMlHIAdea++9hK3D0PgOKPkOQMMv58'
        'UTsgd580afEx9wD3GVUUOaWKfaw8wCJStTk+AJ/Wvwf8AgEAwnHLoCLfAAAAAElFTkSuQmCC'
    ),
    'DM-002': (
        'iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAMAAACdt4HsAAAAYFBMVEX////+///9/v36/Pvx'
        '9fff5uSauKpWknYlhVYfglMrfFYcc0kbckgZckcYbUUYbEQXcEYXaEIVaEENZTsTZD0VYT0T'
        'XjoRWzgQWDYRVjUQVTQPVjUPUzMPUjMJVDENTS/lFgHeAAACUElEQVR42s2WiZKjIBBA2+by'
        'wBh1NGZnx/z/X26D5hDwYLK1s6/KqpDqfjaHAHy9Cfy84LfHdQM/Gn553Dbwoz3BdVQbBARu'
        'kcNNwCri+unG+4JRsFVCgsHhMm5VMHgEBJKLFfgRwTDUfU7DJR3or/xSBwQXh6EfFQ93gKux'
        'd8MvnqAfcwAMAqDGru/7PYEEFq6AobiNRL8jEAmGBQlwOxoLA/QuNI0IW4jhNdwTdFsCtKup'
        '+77AIsfuoAAZt7B7G4T5oOrLQtC5fM6Ce7oFZ4GdhEX4qiDhC3ASeNEBwTAJ2FLA/p2gvsxj'
        'cLQLHw4PwWsNLJkH8cNjQwAJsw72Mo0BQePwIvDWIYjGwxe0/4EA1wSJqH1B7VC16xsKiLZy'
        '4wOCnK1vaQcEZFArJ4MI5NdQeZzaU/hgLNqTHx0QVKeqDdIE8is4vclfE+hoyllwNuimjabR'
        'NtUKdJvLaPLWGqAsS92sHadbMNUWlEwCrSsBLBoQRalJoHVxzjlOW9Z8BMKzsQ5C3hRazwJq'
        'Mv5IROBsvw9JfjaCorACELm5lAglr0jXE2rs10CCojCC0go62SkjuKkvZS40wCIFNyWkkjaX'
        'ypAiugJlHpJIpEcemUj1KkBzg1lcZzBaYIcf9ytfESAdIYJOEY7zPZPjYUFhx8CDHRVkRUoV'
        '0PsFs0XYQujnfhfKjARZNgnivyYjyLKnwOzbaJey3cGPzMJS8EYFWcoxWkBlpg/BWca/nk5a'
        'kz8JslRyTGLSE2QiLZ6CrExVJFP6Q0AjGck97yH4Lj8v+APIr6xBAKHTBAAAAABJRU5ErkJg'
        'gg=='
    ),
    'DM-003': (
        'iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAMAAACdt4HsAAAAYFBMVEX///////79///+/f33'
        '+PnZy8OreFivWSCkWyqkUhqUShmORxeFRh2LRBaIQxWHQhWFQRSDQBSBPxN/PhJ7PBJ+Ow55'
        'OA51OBBzNxBxNQ9uNA5pNBFpMQ1nMA1lLgtjLQvpB2hyAAACHElEQVR42sWWi5KCMAxFw+ZB'
        'QVFQiwqK//+XW8rDx9gIOLN7BmYEk0OuUhFuXwLNl3wvuGrUHrUELgrXLmZzuYZrNMH1Ip5z'
        'c1kkqG8CHr7ViwRVw+ihSpugCtMwtQArNZUiODcM7vJEXwh+ECD6MME5yGmMcFbQBX0EVXAK'
        'crwMEU4KuqCPoAqOYaohglJzVASHaoiwXNBHOGiCQ5jzEOFQhot0QR9BqVEF5RhhmWBfjhE0'
        'wT7Irhwi7BV0gY+ASwVFH+GH7U4R7IIU1nDkYLFFuAqKILttaTBCkGobLioUQZEXa4IIzT7X'
        'BLmGZQBaF1oJbBU27mMEthutRhVkpbSCTBVsFDLrBGIzrQYyjZ3BVqChCzYpoclXywWrnElt'
        'd4KVimW2eoUuSFtBOkmQvseKE7znSZBmNoARm79/J+sU4G2ZEX6L+O3tO2bjW70gE4LZkGSj'
        'YMVAOBeg+wSGMHJOdxJw8gQRmNVd4A7RxfD7ZMOTwC17EZJ2Z3H5aILoRVDDWlpJzbU7wCmC'
        '9FHAtWvtBeQ2mipIkqSbwI+PLgCL3z6PYFLXPAii7txD05QJXgTo9+lf5ChIWoF/ivonGfXg'
        'LAEQM/mbnIZXH29veZqgvyzTyMcIkjwK5q+mV0G7PrrFgH5R4N9OgDi3O0I0gyBOeP7l3T+f'
        'xAtiRxJz94sw4/rEJml7vSB2KWQmbv74LmgVc+kbB8Fi/l/wC2TU095aAF/YAAAAAElFTkSu'
        'QmCC'
    ),
    'DM-004': (
        'iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAMAAACdt4HsAAAAYFBMVEX////9/f77+vvs6++3'
        'q8OEa5l3Qp9uQ5FwOZlpOI9kNIhgMoNdMn9dMIBcL35aLn1ZLXpWLHdWK3dUK3NSKXFVJHpQ'
        'KG9OJ2xMJmlLJWdJJGZHI2JFImBEIV9EGmRBHlwOUAIeAAACeklEQVR42qXXDXOCMAwG4LRp'
        '+FbUoqA4+v//5dJSdO7WTPD1LOwufRY+du3AfRj4knK/fzn+SpEAnu2++Ovu24DROTKIhkY3'
        'CsA9ldFZAyHYuDFZBun5PYJWHC0KMCZycwY0eIAP6FJlIyTnNzxVaQ4fIHe3FHD7O1dHPE+H'
        'cBfGDYnCFDDwFSi1ACAA178z+A7Uzw4ShUlg8pcwC3xCrk8BQypXnAUeFNpbqiwJ9L4F5d8j'
        'Hmnqk0CfymUiNb+JYKZkVZ8GWMhN6J+myyag7yaL/PvrqROK4CKkbzyQD1KNBHQRuHUS0AlZ'
        'OpBqROASAbsRsBHoRcAKeQBCJODYReAoAad0FuByFIrgKMTWERAiAYfTDHQHCTgIOVUREPIW'
        '0G4E2gicRKAVEoHzXqiRgP0hdtBIwD6d3QMQimAnpC39mpCfG6FGBHYtd4D1frcVqNvcmOxQ'
        'i0Atpj2fW7liAarVeQGq3Xl19tUTqPy1rk3WBgF8N3tCWB1NrZ8bgNrvhvw6rpeBx7i2h23S'
        'H+F9T7kAda7jMvoY/MKs/ushq5cOcr0sxLyhAoWogoNaVhag9AAYMjmSaXjgO3pH8kfeaBKo'
        'NMAXAWU5A2jJEscGwPFZA0A5WQGoePICKLgOxhmyV8zJGCJnrojMDG8CGojQ6vCEGTDYaONf'
        'DvESXjv4EfXem/AAyt9AZMI+V70DZOHhaY3+w09xzr990AuA/l+D8MH5lN+CVYDmif4bBx7/'
        'vQdUFgwURRGADWGgKJ5AvGNqPnvjT+E38EEHRYZKrZ6uVPYASrOlAfTzZ6DIjF7ZgtKYFU+A'
        'CVqZLE6MHSw/rkj2q4P1iR1kH+Zj4BtDj8uY41OIDgAAAABJRU5ErkJggg=='
    ),
    'DM-005': (
        'iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAMAAACdt4HsAAAAYFBMVEX////9/P3x7u/Lqq+j'
        'Y2uvOESvMz+TP0ipLjqaKzaSKzWSJzKRJzKQJjGOJTCNJTCKIy6HIi2FISyAICp/HymKFyR7'
        'HSh5HCZ3HCZ2GiRzGiRyGSRxGSNyEBtwGCJtGCKBdFXiAAAB+UlEQVR42sWVgbaaMAxA0zRY'
        'QEBQQdnG4///cikU53vU1MK2d1FPe5rck1IMMO4EPnYCv3ayX/BzJ/BjJ28IelnQB/m4S6th'
        'wZ16yQB3mW4gPXRCANwCDMgCYT0guA4EAUEncjsjC65ChCy4DBq2CK6OS2+UYsHFzb2Cq4du'
        'OSMuwApu86zzxfoEXWMcBLaC3M1OPgNc1vCdV7BCAQ2eYI/g3L8UnP+F4LzmtaBZB3sEzX8W'
        'NGturwR9vQ72COr2Lwi8UHvyCOoVp5bQMRWilhkL1tEeAStyByn7KNdmnhW+WK+gfmxm+jO1'
        'bu4NhZNEY9AKCiFEFhStbSiyoJIp0QqEAChFcj5S3eZCREBQFi0GBIUMl8ACIQCOQUhcfUNQ'
        'vSPIs2jyZ0FWttFU2SywD3lWGR2NqTObC7aaihCiUVTZ3ElwRH6BxAKYLYJjgq7ngK8VvSQp'
        'PwmU/cG5g/AYw7tKjssWrAANaSQiJIVkeKAxUjByEoHRhjvACGS0ihYYTThq7iEsQD3q0A35'
        'IqBpC+4LmsJHm2TPgg0sgvRZEHWMnJpBms4CPjt7fPZyvCNI04cANfLHXjgPUUUK7IsIH68k'
        'FVNBuvEm0vcL0j8CpeL7ASSL4JDpLQXo9CFIEx1dgtIJJ06Cgx0kFEniEuEwk0bjEhfBZr5f'
        '8BufQLxVkMhH7QAAAABJRU5ErkJggg=='
    ),
    'DM-006': (
        'iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAMAAACdt4HsAAAAYFBMVEX////+///9/v78/f37'
        '+/zy9fjk6OmuwMCQnZ9giolDe3kreXVCb24oaWYlZGEjZmMjXlwiXFogXFogV1UbVVQdU1In'
        'T08eT04dTEscSkkcRkYdQkIYQ0IYPj4YPT0KNTXwp0L1AAACrklEQVR42sWXi3ajIBBARx4D'
        'KNZojYl5/v9f7oCJDQJJbHbPXs0p2pnbIQJSuHwIfCw4f0hCcHzCW4LrExKC05JzafJE0adI'
        'cLgiZMF3BBclsrwpWFfBYclFScwgMYo+xILDMFqjExh7GN4RjFeT+RqluY6vBePZAvAkAOa8'
        'G8dQAuOC/VWBSFcgmLrSMDsF8bHgpAqeFhQgFVGe9i8EwOEZeAgE+yXPBMyPpiA8EuxeVqBO'
        'uzcFTEiPuF8DlsQwBoLdkruAyQfYTeAG7z4IzwoKKZcGEkTRsWA7TgIRCuSnApEVbBd83wSQ'
        '7MI2Ii94rEEU8AsBFMI7hGDzY0wIvpfsswOJBFH09z8Q7D4VbBXLCYp3BO2YX1BAbdtI0C1o'
        'eyuAJaElrW+X8dAu2fS5RRVNv4nCYwEZNunX41ciPyVoN12fpEvkt7D5kL8m+FrPo+Ar0+tn'
        'dJMBvKyzejVl71O9oCslrEaY/keAIFYDWM8CK2mc0gyaTubXD+6nX/CZzp+5WXZO0DQNCdxv'
        'UIK4D2JBfZL+3QASOSDdp5MHPS3Krm4aEtQNCbgwVqOlzxG1RbdHsZZaWtEtbbQ0dGmskQ81'
        'lBsnqGsvADUAWA2DOho7qEFbY1yGoqb0P8DQPd/ZWdBQshdUJMAB0RgclMtUR03JA1Wk0LX1'
        'RdEF1ZQXcKBy3V9Ew5AaAFop7bpAVmW0oKYwUj+ud4GAFYunPL+R84SCWzj7SaFi/cndQRsk'
        'UbBwtQwFHKVEd/D7PpO9GouzoPZfokI63YFTE8UqAQ0ZSnHbWV8I7YReT49QsH42zYJqErh1'
        '+zbgGbvPiBeCigRVVdXlLyuoKdkLKsn52mx6trOgahQUqwWgXP4kqCol2SpFwYQqHwV1aZ79'
        'sxZB+816yrwJSLGSe94s+C3/X/AHywzB/bxuAwoAAAAASUVORK5CYII='
    ),
}


MARK = 'ALRAJA-DEMO'
COMPANY = env['res.company'].search([], limit=1, order='id')
lines = []

# علامة عالية: بنسجّل آخر قيد/حركة قبل الديمو، فالمسح بعد كده يعرف حدود الديمو
params = env['ir.config_parameter'].sudo()
if not params.get_param('alraja.demo.move_start'):
    last_move = env['account.move'].search([], order='id desc', limit=1)
    last_picking = env['stock.picking'].search([], order='id desc', limit=1)
    params.set_param('alraja.demo.move_start', last_move.id or 0)
    params.set_param('alraja.demo.picking_start', last_picking.id or 0)

# ١) اليوميات والنشاطين والكاشير — من معالج الإعداد اللي في الموديول
if 'cb.alraja.setup' in env:
    wizard = env['cb.alraja.setup'].create({'company_id': COMPANY.id})
    wizard.action_apply()
    wizard.unlink()
    lines.append('اليوميات والكاشير: جاهزين')
else:
    lines.append('تحذير: موديول cb_alraja_setup مش مركّب — اليوميات مش هتتعمل')

codes = ['CSH2C', 'CSH2B', 'BNK2C', 'BNK2B', 'SAL2B', 'POS', 'CHQIN', 'CHQOU']
missing = []
for code in codes:
    found = env['account.journal'].search([('code', '=', code),
                                           ('company_id', '=', COMPANY.id)], limit=1)
    if not found:
        missing.append(code)
lines.append('اليوميات الناقصة: %s' % (', '.join(missing) or 'مفيش'))

# ٢) الأطراف
PARTNERS = [
    ('ورشة النور للمعدات', 'customer_rank'),
    ('مصنع الدلتا للأسمنت', 'customer_rank'),
    ('مؤسسة الأمل للمقاولات', 'customer_rank'),
    ('شركة الفتح لعدد الورش', 'supplier_rank'),
    ('الحرية للتوريدات الصناعية', 'supplier_rank'),
]
made_partners = 0
for name, rank in PARTNERS:
    found = env['res.partner'].search([('name', '=', name), ('ref', '=', MARK)], limit=1)
    if not found:
        env['res.partner'].create({'name': name, 'ref': MARK, rank: 1})
        made_partners += 1
lines.append('أطراف جديدة: %s' % made_partners)

# ٣) التصنيف والأصناف بصورها
category = env['product.category'].search([('name', '=', 'معدات وقطع غيار (ديمو)')], limit=1)
if not category:
    category = env['product.category'].create({
        'name': 'معدات وقطع غيار (ديمو)',
        'property_cost_method': 'average',
        'property_valuation': 'manual_periodic',
    })

PRODUCTS = [
    ('موتور كهربائي ٣ حصان', 'DM-001', 8500.0, 11500.0),
    ('بمبة مياه ١ بوصة', 'DM-002', 3200.0, 4500.0),
    ('شنيور هيلتي ٨٠٠ واط', 'DM-003', 5400.0, 7200.0),
    ('طقم مفاتيح ١٢ قطعة', 'DM-004', 950.0, 1450.0),
    ('مسامير صاج (علبة ١٠٠)', 'DM-005', 180.0, 260.0),
    ('ضاغط هواء ٥٠ لتر', 'DM-006', 12800.0, 16500.0),
]
made_products = 0
images_failed = []
for name, code, cost, price in PRODUCTS:
    values = {
        'name': name,
        'default_code': code,
        'type': 'product',
        'categ_id': category.id,
        'standard_price': cost,
        'list_price': price,
        'available_in_pos': True,
        'sale_ok': True,
        'purchase_ok': True,
    }
    if code in IMAGES:          # الصور اختيارية — لو شلت الديكشنري الأصناف تتعمل عادي
        values['image_1920'] = IMAGES[code]
    found = env['product.product'].search([('default_code', '=', code)], limit=1)
    try:
        if found:
            found.write(values)
        else:
            env['product.template'].create(values)
            made_products += 1
    except Exception:
        # صورة اتلصقت ناقصة/مقلوبة ماينفعش توقّع الست أصناف كلها
        if 'image_1920' not in values:
            raise
        values.pop('image_1920')
        images_failed.append(code)
        if found:
            found.write(values)
        else:
            env['product.template'].create(values)
            made_products += 1
lines.append('أصناف جديدة: %s — بصور: %s' % (made_products, len(PRODUCTS) - len(images_failed)))
if images_failed:
    lines.append('صور مش اتقرأت: %s (ارفعها من واجهة الصنف)' % ', '.join(images_failed))
lines.append('الشركة: %s — العملة: %s' % (COMPANY.name, COMPANY.currency_id.name))

# ٤) النتيجة على الشاشة
action = {
    'type': 'ir.actions.client',
    'tag': 'display_notification',
    'params': {
        'title': 'الرجاء — ديمو ١/٦',
        'message': '<br/>'.join(lines),
        'type': 'success',
        'sticky': True,
    },
}
