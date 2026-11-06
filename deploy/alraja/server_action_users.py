# Server Action — نسخة قصيرة تعمل داخل الواجهة (safe_eval)

الملف ده **مش** بيتشغّل بـ `odoo-bin shell`. الكود اللي جواه بيتلزق حرفيًا في:

`الإعدادات` → `تقني` → `Actions` → `Server Actions` → `إنشاء`، وبعدين:

* **Model**: `Users` (`res.users`)
* **Action To Run**: `Execute Python Code`
* في تاب **Code**: الصق الكود اللي تحت

## ليه الكود هنا مختلف؟

أودو بينفّذ أكشنات السيرفر جوه `odoo/tools/safe_eval.py`، وده بيرفض:

| مرفوض | النتيجة لو استخدمته |
| --- | --- |
| `import ...` | `ImportError: import of "os" is not allowed` |
| أي اسم فيه `__` (`__doc__`, `__name__`) | `NameError: Access to forbidden name '__doc__'` |
| دوك-سترينج `"""..."""` | بيتحوّل لـ `__doc__` ⇒ نفس الخطأ اللي فوق |
| `open()`, `exec()`, `eval()` | مرفوضة |

عشان كده النسخة دي: بدون imports، بدون دوك-سترينج، وكلمة السر **ثابتة** بتغيّرها بعد
أول دخول.

```python
LOGIN = 'aphraim@admin.com'
NAME = 'أفرايم'
PASSWORD = 'Alraja@2026'          # غيّرها بعد أول دخول

# الحساب المرجعي: نفس مجموعات «مريم»
ref = env['res.users'].search([('login', 'ilike', 'mary%')], limit=1)
if not ref:
    ref = env['res.users'].search([('name', 'ilike', 'مريم')], limit=1)

groups = ref.groups_id.filtered(lambda g: not (g.name or '').startswith('Technical'))
if not ref:
    groups = env['res.groups']
    for xmlid in ['base.group_user', 'account.group_account_manager',
                  'stock.group_stock_manager', 'point_of_sale.group_pos_manager',
                  'sales_team.group_sale_manager']:
        found = env.ref(xmlid, raise_if_not_found=False)
        if found:
            groups = groups | found

existing = env['res.users'].with_context(active_test=False).search(
    [('login', '=', LOGIN)], limit=1)

if existing:
    existing.write({'groups_id': [(6, 0, groups.ids)]})
    result = 'موجود — الصلاحيات اتزامنت (id=%s)' % existing.id
else:
    created = env['res.users'].create({
        'login': LOGIN,
        'name': NAME,
        'password': PASSWORD,
        'groups_id': [(6, 0, groups.ids)],
    })
    result = 'اتعمل (id=%s) — كلمة السر: %s' % (created.id, PASSWORD)

action = {
    'type': 'ir.actions.client',
    'tag': 'display_notification',
    'params': {'title': 'الرجاء — المستخدمون', 'message': result,
               'type': 'success', 'sticky': True},
}
```

## قبل ما تلزقه

* لازم تكون داخل بحساب **تقني/أدمن** — موديول `cb_dev_guard` بيمنع إنشاء المستخدمين
  عن أي حساب تاني (وهتلاقي رسالة بتقول كده).
* الـ Server Action بيشتغل بصلاحيات المستخدم اللي ضغط `Run`، مش بصلاحيات الأدمن
  الأعلى — لوحات الصلاحيات في `cb_dev_guard` بتحترم ده.
* الكود مش بيتشغّل لوحده: بعد الحفظ، دوّر على زر **Run** في نموذج الأكشن (وضع
  المطوّر)، أو اربطه بأتمتة (Automation) مؤقتة، أو استدعيه من قائمة.

## لو محتاج حاجة أكبر

النسخة الكاملة (توليد كلمة سر، تقرير، `--sync`, `--dry-run`) موجودة في
`deploy/alraja/users_rpc.py` وبتشتغل من جهازك على السيرفر مباشرة — من غير أي قيود
الـ safe_eval. راجع `deploy/alraja/README.md`.
