# تشغيل Odoo على Railway — خطوة بخطوة

> ⚠️ **اقرا ده الأول:** الخطة المجانية في Railway بتديك **نص جيجا رام** فقط.
> Odoo محتاج جيجا على الأقل عشان يفتح. **الأغلب إنه هيقفل لوحده** ويديك
> خطأ زي `Out of memory` أو `Application failed to respond`.
>
> ده مش عيب في الإعداد — ده حد الخطة. الملفات هنا متظبطة على **أقل استهلاك
> ممكن** عشان تجرب بنفسك، ولو وقف تحوّل لخطة Hobby بضغطة زرار ونفس الملفات
> هتشتغل من غير أي تعديل.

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

`DATABASE_URL` و `PORT` بيتحطوا تلقائياً — متلمسهمش.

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

---

## إزاي تخلي الفاتورة أقل

الملفات دي متظبطة بالفعل على أقل استهلاك، وده اللي عملناه:

| التظبيط | الفايدة |
|---|---|
| `--workers=0` | كل worker زيادة بياخد ٣٠٠-٥٠٠ ميجا. الوضع ده بيشغّل عملية واحدة بس |
| `lean_addons` | بدل ما يفحص ٥٧٦ موديول، بيفحص ٧ بس (توفير ~٢٥٠ ميجا) |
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
| **Help Desk** | `helpdesk_mgmt` | من مجتمع OCA (مجاني ومفتوح المصدر بالكامل)، بديل Enterprise Helpdesk |
| **Field Service** | `fieldservice` + `fieldservice_stock/sale/account/maintenance` + `base_territory` | من مجتمع OCA، بديل Enterprise Field Service |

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
