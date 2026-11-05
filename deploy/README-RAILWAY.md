# تشغيل Odoo على Railway — خطوة بخطوة

> ✅ **لو أنت على خطة مدفوعة بـ ٤ جيجا رام / ٤ كور CPU** (زي اللي مؤكدة
> حالياً): ده أكتر من كفاية. اتعمل تست حقيقي (Odoo + Postgres حقيقيين، مش
> محاكاة) في نفس البيئة دي بكل الـ ٣١ تطبيق مع بعض (CRM، مبيعات، مخازن،
> تصنيع، محاسبة، موارد بشرية، مشاريع، بوابة، متجر إلكتروني... إلخ) —
> الـ Registry اتحمل في أقل من دقيقة والذاكرة والمعالج كانوا مرتاحين جداً.
> يعني الإعداد الحالي (lean mode) هيشتغل عندك من غير أي تعديل ومن غير أي
> قلق على الأداء.
>
> ⚠️ لو أنت لسه على **الخطة المجانية** (نص جيجا رام فقط): Odoo محتاج جيجا
> على الأقل عشان يفتح، والأغلب إنه هيقفل لوحده بخطأ `Out of memory` أو
> `Application failed to respond`. ده حد الخطة مش عيب في الإعداد — الملفات
> هنا متظبطة على أقل استهلاك ممكن (lean mode) عشان تقلل الفرق، لكن لو وقف
> لازم تترقّى لخطة مدفوعة.

---

## الخطوات

### ١) ارفع الكود على GitHub
الفرع الحالي اسمه `arena/01a0be46-oddo`. ادمجه في `main` أو انشر منه مباشرة.

### ٢) اعمل حساب على Railway
https://railway.com → **Login with GitHub**

### ٣) اعمل مشروع جديد
* **New Project** → **Deploy from GitHub repo** → اختار `ODDO`
* Railway هيلاقي `railway.json` و `Dockerfile` لوحده ويبدأ يبني

### ٤) ضيف قاعدة بيانات
* جوه نفس المشروع: **+ New** → **Database** → **Add PostgreSQL**
* Railway بيربطها تلقائياً ويحقن `DATABASE_URL` في خدمة الويب

### ٥) ظبط المتغيرات
روح على خدمة الـ Odoo → تبويب **Variables** وضيف:

| المتغير | القيمة |
|---|---|
| `ODOO_ADMIN_PASSWD` | أي باسورد قوي من اختيارك |
| `ODOO_WORKERS` | `0` |
| `ODOO_LEAN` | `1` |
| `ODOO_CB_ADMINS` | اختياري — لوجينات الأدمن العاديين مفصولة بفاصلة |

`DATABASE_URL` و `PORT` بيتحطوا تلقائياً — متلمسهمش.

**`ODOO_CB_ADMINS` — مين يفتح Settings غير المطوّر؟**
`me@shadyjad.com` (المطوّر) مفتوح له كل حاجة دايمًا. أي حساب تاني عايزه يفتح
Settings **بحدود**، حط الـ login بتاعه هنا:

```
ODOO_CB_ADMINS=mariem@admin.com,ops@example.com
```

الموديول بيقرأ المتغير ده مع كل تشغيل وبيدي الحساب مجموعة
**CareerBook Administrator** (يعني Settings + Users & Companies)، وبيمنعه من
Apps، القوائم التقنية، وضع المطوّر، إنشاء/حذف يوزرز، صلاحيات الغير، وكلمات سر
الغير، والـWebsite. مفيش أي سكربت على الداتابيز — نفس الصورة بتشتغل في أي
مشروع، ولو حبيت تشيل الحساب: شيله من هنا (المجموعة بتتشال يدويًا من صفحة
اليوزر) أو قفل الخاصية كلها بـ `ODOO_CB_LIMITED_ADMIN=0`.

### ٦) افتح اللينك
Settings → **Networking** → **Generate Domain**
هيديك لينك زي `https://oddo-production.up.railway.app`

**أول تشغيل بياخد ١٥-٢٥ دقيقة** (بناء الصورة) + ٣-٨ دقايق (تجهيز قاعدة البيانات).
تعرف إنه خلص لما تشوف في الـ Logs: `Modules loaded.`

**الدخول:** `admin` / `admin` — **غيّر الباسورد فوراً**.

> ℹ️ وقت أول تشغيل، الموقع هيعرض صفحة **"Odoo is being set up…"** بدل خطأ
> 502 — دي صفحة مؤقتة من السيرفر نفسه بتتحدث لوحدها لما أودو يخلص تسطيب.

---

## ⚠️ التخزين — مهم جداً

Railway بيمسح ملفات الحاوية مع كل نشر جديد. يعني **أي صورة أو مرفق هيضيع**.

الحل: Settings → **Volumes** → **Add Volume** → المسار: `/var/lib/odoo`
التكلفة: `$0.15` لكل جيجا في الشهر (يعني ٣ جيجا ≈ ٤٥ سنت).

### لو الفوليوم مش موجود بيحصل إيه بالظبط

`ir.attachment` بيسيب **الصف** في Postgres والـ**بايتس** على الديسك في
`/var/lib/odoo/filestore/<db>/<xx>/<sha1>`. من غير فوليوم، الحاوية بتقوم
بـ filestore **فاضي** والصفوف موجودة، فأودو بيحاول يقرأ ملف مش موجود ويرمي:

```
FileNotFoundError: [Errno 2] No such file or directory:
  '/var/lib/odoo/filestore/railway/d0/d09086a0794cf3070f12e742f27126254b4e2b5a'
```

وده بيضرب حاجتين:

* `/web/image/...` → **500** لكل صورة/لوجو/فافيكون/أفاتار مرفوع،
* `/web/assets/<version>/<bundle>.min.css` → **500** كذلك، لأن الـbundles
  المترجمة نفسها attachments. المتصفح بيقول `AssetsLoadingError` والصفحة
  بتظهر **من غير أي تنسيق** (وده كان سبب اللاندنج واللوج إن البايظين).

### الفحص والإصلاح التلقائي

الـ entrypoint بقى بيشغّل `deploy/filestore_check.py` في كل بوت (Pass 1.4):

```
>> filestore: 1,284 attachment(s) in the database, 1,284 missing from the disk (96 compiled assets, 1,188 uploads)
>> filestore: deleted 1,284 unreachable attachment row(s) — 96 compiled asset(s) will be rebuilt on the next page view
>> filestore: 1,188 upload(s) were already lost; they now show the default placeholder instead of a 500.
```

* صفوف **الـassets** المكسورة بتتحذف دايمًا — أودو بيعيد بناءها من الموديولات
  في أول زيارة، وده اللي بيرجّع التنسيق.
* المرفقات التانية بتتحذف بس لو الديسك باين إنه اتمسح (أكتر من نصّها ناقص) أو
  لو حطيت `ODOO_FILESTORE_REPAIR=1`؛ غير كده بتتبلّغ بس.
* قايمة اللي اتحذف بتتكتب في `/var/lib/odoo/filestore-repair-<db>.json`.
* `ODOO_FILESTORE_CHECK=0` بيقفل الفحص، و `ODOO_FILESTORE_REPAIR=0` بيخليه
  يبلّغ من غير حذف.

> الصور اللي كانت مرفوعة قبل ما تضيف الفوليوم **ضاعت خلاص** (مكانها على الديسك
> اللي اتمسح). بعد الإصلاح هتظهر Placeholder بدل 500، وترفع اللوجو/الفافيكون
> تاني مرة واحدة وبعدها مش هيتأثروا بأي نشر.

---

## إزاي تخلي الفاتورة أقل

الملفات دي متظبطة بالفعل على أقل استهلاك، وده اللي عملناه:

| التظبيط | الفايدة |
|---|---|
| `--workers=0` | كل worker زيادة بياخد ٣٠٠-٥٠٠ ميجا. الوضع ده بيشغّل عملية واحدة بس |
| `lean_addons` | بدل ما يفحص كل الـ٥٧٦ موديول، بيفحص مجموعة التطبيقات المطلوبة فقط (مع Help Desk وField Service) |
| `--max-cron-threads=1` | خيط واحد للمهام المجدولة بدل ٢ |
| `--db_maxconn=8` | اتصالات أقل بقاعدة البيانات |
| `--without-demo=all` | من غير بيانات تجريبية |

### عايز تضيف تطبيقات؟
افتح `deploy/lean-addons.txt` وضيف اسم الموديول سطر لوحده، أو شيل `#` من قدام
موديول موجود:

```
crm
sale_management
account
```

المتطلبات بتتحل تلقائياً — مش محتاج تكتب `mail` أو `web`.
كل تطبيق بتضيفه بيزود الرام شوية.

**عايز كل الموديولات؟** حط المتغير `ODOO_LEAN=0`.

### التطبيقات المفعّلة دلوقتي (كلها اختيارية من Settings → Apps)

القايمة الحالية في `deploy/lean-addons.txt` فيها كل التطبيقات اللي اتطلبت،
كلها **مضافة للـ path بس** — يعني ظاهرة في Apps وتقدر تتحكم في تسطيبها/شيلها
بنفسك من غير ما تلمس الكود:

| التطبيق | الموديول التقني | ملاحظة |
|---|---|---|
| المخازن | `stock` | |
| الحسابات / الفواتير | `account` | |
| التوطين المصري (شجرة حسابات + ضرائب مصر) | `l10n_eg` | مربوط تلقائياً بـ Accounting؛ الفوترة الإلكترونية لمصلحة الضرائب (`l10n_eg_edi_eta`) غير مفعّلة افتراضياً — تحتاج بيانات اعتماد بوابة ETA |
| المشتريات | `purchase` | |
| نقاط البيع | `point_of_sale` | |
| CRM | `crm` | |
| المبيعات | `sale_management` | |
| الموارد البشرية | `hr` | |
| Timesheet | `hr_timesheet` | |
| المصاريف | `hr_expense` | |
| الإجازات | `hr_holidays` | |
| المشاريع | `project` | |
| التصنيع (MRP) | `mrp` | يغطي BoMs وأوامر التصنيع ومراكز العمل — هو نفسه MRP II في Community |
| الصيانة | `maintenance` | |
| الإصلاحات | `repair` | |
| المكافآت (Gamification) | `gamification` | تحديات ونقاط وميداليات للموظفين |
| برامج الولاء | `loyalty` | كوبونات ونقاط عملاء |
| التسويق (Email Marketing) | `mass_mailing` | بديل الـ Community لموديول Marketing Automation الخاص بـ Enterprise |
| الموقع الإلكتروني | `website` | |
| Help Desk (OCA AGPL-3) | `helpdesk_mgmt` | متاح في صورة الإنتاج وقابل للتثبيت من Apps |
| Field Service (OCA AGPL-3) | `fieldservice` + `fieldservice_stock/sale/account/maintenance` + `base_territory` | متاح في صورة الإنتاج وقابل للتثبيت من Apps |

### ⚖️ تنبيه ترخيص AGPL

إضافات OCA المذكورة أعلاه وإضافة `cb_whatsapp_helpdesk` موجودة في صورة
Docker الإنتاجية لأن التطبيق يعتمد عليها. يجب إبقاء السورس المطابق تماماً
للـ commit المنشور متاحاً للعامة ووضع رابط **Source code** مجاني وبارز
للمستخدمين، كما هو موضح في `LEGAL_NOTICES.md`.

**ملحوظة عن Odoo Studio:** مفيش بديل حقيقي له — Studio تطبيق مملوك لـ Odoo
Enterprise فقط ومربوط بأصول Enterprise الداخلية، ومفيش موديول مجتمعي (OCA)
بيعمل نفس الوظيفة (بناء شاشات/حقول بالسحب والإفلات من غير كود). لو محتاج تخصيص
شبيه، الطريق البديل في Community هو موديولات مخصصة زي `careerbook_theme` —
قوللي أي تخصيص عايزه وهعمله كموديول جاهز.

**ملحوظة عن Marketing Automation:** نفس الموضوع — Enterprise فقط. الموديول
البديل المتاح في Community هو `mass_mailing` (Email Marketing) اللي مفعّل
فعلاً، وبيغطي حملات الإيميل والـ UTM tracking. لو محتاج "رحلة عميل" آلية
بخطوات (trigger → wait → action) فعلاً زي Marketing Automation، محتاجين إما
Enterprise أو نبني موديول مخصص فوق `mail`/`mass_mailing` — قوللي لو عايز
كده وهبدأ فيه.

⚠️ **تنبيه استهلاك الرام:** كل موديول إضافي بياخد رام وقت التسطيب والتشغيل.
القايمة الحالية (~٥٠ موديول) أكبر بكتير من الـ ٧ الأصليين، فمرجّح إنك
هتحتاج خطة Railway أعلى من الـ Free/Hobby الأساسية (على الأقل ١-٢ جيجا رام)
عشان التسطيب الأول (`ODOO_INIT_MODULES`) يخلص من غير ما يتقتل بـ
Out of memory. لو حابب تقلل الاستهلاك، امسح من `deploy/lean-addons.txt` أي
تطبيق مش هتستخدمه دلوقتي.

### لو عايز توفر أكتر
حط قاعدة البيانات على **Neon** بدل Railway (مجانية دائماً، من غير بطاقة):
1. اعمل حساب على https://neon.tech وانشئ مشروع
2. انسخ الـ connection string
3. في Railway: امسح خدمة Postgres، وضيف متغير `DATABASE_URL` بالقيمة من Neon

**بيوفر حوالي ٤ دولار في الشهر.**

---

## حط حد للصرف (مهم)

عشان متتفاجئش بفاتورة:
Workspace **Settings** → **Usage** → **Set Usage Limit**

الحد الأدنى ١٠ دولار. لما توصله، الخدمات بتقف بدل ما تكمل تحاسب.

---

## لو وقف — إيه السبب؟

| الخطأ في الـ Logs | السبب | الحل |
|---|---|---|
| `Out of memory` / `Killed` | الرام خلصت | حوّل لـ Hobby، أو قلل الموديولات في `lean-addons.txt` |
| `Application failed to respond` | لسه بيجهّز | استنى، أول تشغيل بياخد ٨ دقايق |
| `could not connect to server` | قاعدة البيانات مش متربطة | اتأكد إن `DATABASE_URL` موجود في Variables |
| المرفقات بتضيع بعد النشر | مفيش Volume | ضيف Volume على `/var/lib/odoo` |

---

## ملفات الإعداد

| الملف | وظيفته |
|---|---|
| `Dockerfile` | بناء الصورة + تجهيز شجرة الموديولات المختصرة |
| `deploy/entrypoint.sh` | قراءة `PORT` و `DATABASE_URL` وتشغيل Odoo بأقل استهلاك |
| `deploy/lean-addons.txt` | قايمة الموديولات المطلوبة (عدّل هنا) |
| `deploy/build-lean-addons.sh` | بيحل المتطلبات ويبني الشجرة وقت البناء |
| `railway.json` | إعدادات Railway |
| `render.yaml` | إعدادات Render (لو حبيت تجرب هناك) |
