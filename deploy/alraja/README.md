# Alraja on IR Server — الفحص والتطبيق والمستخدمين والديمو

خمسة سكريبتات بتتشغل على **داتابيز العميل** (IR Server) بعد ما الموديولات الأربعة في
`Ragaa Modules/` تتحط على السيرفر. كلهم بيتشغلوا بنفس الطريقة:

```bash
cd /opt/odoo                                   # جذر أودو
ADDONS='odoo/addons,addons,custom_addons,"Ragaa Modules"'
odoo-bin shell -d "$DB" --no-http --addons-path="$ADDONS" < deploy/alraja/<script>.py
```

| السكريبت | بيكتب في الداتابيز؟ | بيعمل إيه |
| --- | --- | --- |
| `audit.py` | **لأ** | يقرأ ويطلع تقرير: الموديولات، بيانات الشركة، الأرقام، وقائمة البنود بند بند |
| `apply.py` | أيوه (idempotent) | ينشئ الناقص بس: اليوميات، النشاطين، موقع B2B، الكاشير، التوزيع التحليلي |
| `currency_egp.py` | أيوه (لو آمن) | يحوّل عملة الشركة للجنيه — وبيرفض لو فيه قيود مسجّلة |
| `users.py` | أيوه (idempotent) | ينشئ الحسابات بصلاحيات «مريم» بالظبط |
| `demo.py` | أيوه (على داتابيز ديمو) | ديمو كامل: أصناف بصور، استلام، فواتير، كاشير، شيكات، ودورة B2B |

## الترتيب على السيرفر

```bash
# 1. الفحص (ما بيكتبش)
odoo-bin shell -d "$DB" --no-http --addons-path="$ADDONS" < deploy/alraja/audit.py

# 2. نسخة احتياطية
pg_dump -Fc "$DB" > "/var/backups/${DB}_$(date +%Y%m%d-%H%M).dump"

# 3. التطبيق
odoo-bin shell -d "$DB" --no-http --addons-path="$ADDONS" < deploy/alraja/apply.py

# 4. العملة
odoo-bin shell -d "$DB" --no-http --addons-path="$ADDONS" < deploy/alraja/currency_egp.py

# 5. المستخدمون
ALRAJA_USERS='aphraim@admin.com|أفرايم' \
  odoo-bin shell -d "$DB" --no-http --addons-path="$ADDONS" < deploy/alraja/users.py

# 6. الديمو — على نسخة من الداتابيز، مش على الحقيقية
createdb -T "$DB" "${DB}_demo"
odoo-bin shell -d "${DB}_demo" --no-http --addons-path="$ADDONS" < deploy/alraja/demo.py
```

> **كل سكريبت بيكتب لازم يعمل `commit` في الآخر**، لأن `odoo-bin shell` بيرجّع التراني
> على الخروج (`odoo/cli/shell.py:127`). التلاتة اللي بيكتبوا بيعملوا كده فعلًا.

## ١. `audit.py` — الفحص

بيطبع وبيكتب `alraja_audit_<db>_<تاريخ>.md`: الموديولات المطلوبة، بيانات الشركة (الاسم،
الرقم الضريبي، العملة، الدولة، الدليل، طريقة التكلفة)، أرقام (حسابات/يوميات/مراكز تكلفة/
حركات/أصناف/مخازن/كاشيرات)، وقائمة التهيئة بند بند: `Ready` / `Missing` / `To do by hand`.

`ALRAJA_REPORT_DIR=/var/log` · `ALRAJA_COMPANY_ID=2` · `ALRAJA_QUIET=1`.

## ٢. `apply.py` — التطبيق

بينشئ **الناقص بس**، ويخزّن الـids في `ir_config_parameter` (اللي `cb_b2b_flow` بيقرأها).
التشغيل التاني لازم يقول **0 created** — لو قال غير كده يبقى فيه حاجة بتتعمل مرتين.
`ALRAJA_DRY_RUN=1` = فحص بس بدون كتابة ولا commit.

## ٣. `currency_egp.py` — الجنيه المصري

| الحالة | اللي بيحصل |
| --- | --- |
| مفيش قيود مسجّلة | بيحوّل العملة لـ EGP (وبيحط الدولة مصر لو فاضية) ويعمل commit |
| فيه قيود مسجّلة | **بيوقف** ويشرح: أودو بيخزّن المبالغ بعملة الشركة، فتغيير العملة بعد القيود = إعادة تسمية أرقام |
| الأرقام أصلًا بالجنيه والتسمية غلط | `ALRAJA_CONFIRM=yes` — بيعيد التسمية ويكتب في التقرير إنها إعادة تسمية |

وبينبّه على مصيدة: تركيب `l10n_eg` على داتابيز شركتها مش مصرية **بيعمل شركة تانية**
اسمها «EG Company» — السكريبت بيسميها في التقرير عشان محدش يتلخبط.

## ٤. `users.py` — المستخدمون

بينسخ **جروبات** حساب مرجعي (مريم) على حساب جديد، فالحساب الجديد بيبقى بنفس الصلاحيات
بالظبط. مابيخترعش كلمة سر في السر: يا إما تبعتها، يا إما يولّدها ويطبعها **مرة واحدة**.

```bash
ALRAJA_USERS='aphraim@admin.com|أفرايم,mariam@admin.com|مريم' \
ALRAJA_REFERENCE_USER=mariam@admin.com \
ALRAJA_PASSWORD='...' ALRAJA_SYNC_GROUPS=1 \
  odoo-bin shell -d "$DB" ... < deploy/alraja/users.py
```

لو مفيش «مريم» في الداتابيز، بيرجع لصلاحيات محاسب/مخازن/كاشير/مبيعات الافتراضية
وبيقول كده في التقرير.

## ٥. `demo.py` — الديمو

قصة كاملة يتابعها العميل بالضغط، وفي الآخر تقرير فيه **اللي ناقص عليه**:

1. أصناف بصور (الصور في `deploy/alraja/demo/*.png`) + باركود وتكلفة وسعر بيع.
2. استلام من مورد → فاتورة مورد → دفعة جزئية (الفاتورة تفضل مفتوحة).
3. بيع B2C من يومية مبيعات عادية.
4. بيع B2B من `SAL2B` — ومركز التكلفة بيتحط **تلقائي** (الموديول بيعمله).
5. دورة B2B: سحبة من رف المحل لرف `التوريدات` بالتكلفة ⇒ تسوية من بنك B2B لبنك B2C.
6. الكاشير: وردية، ٣ أوردرات، وتقفيل بقيده.
7. الشيكات: صادر محصّل، وارد مستحق، وارد مرتجع.

**الحماية:** لو الشركة فيها قيود مسجّلة مش بتاعة الديمو، السكريبت **بيوقف** ويقول شغّله
على نسخة: `createdb -T <db> <db>_demo`. للتجاوز: `ALRAJA_DEMO_ON_LIVE=1`.

**المسح:** `ALRAJA_DEMO_PURGE=1` بيشيل اللي ينفع يتمسح بس، وبيسرد اللي فضل — لأن أودو
بيمنع حذف حركة مخزون منتهية أو قيد مسجّل (وده صح). للداتابيز النضيفة: اشتغل على نسخة
وامسحها بعد كده.

## لو مش معاك شِل على السيرفر

`odoo-bin shell` محتاج تيرمنال على السيرفر. لو الوصول متاح من المتصفح بس، فيه طريقين:

**١. من جهازك بالـ RPC (مُختبر، والأفضل):**

```bash
python3 deploy/alraja/users_rpc.py \
    --url https://odoo16.shadyjad.com --db <الداتابيز> \
    --login me@shadyjad.com --password '...' \
    --users 'aphraim@admin.com|أفرايم'

python3 deploy/alraja/currency_egp_rpc.py \
    --url https://odoo16.shadyjad.com --db <الداتابيز> \
    --login me@shadyjad.com --password '...'
```

`--dry-run` يقول اللي هيعمله من غير ما يكتب. السكريبتين محتاجين Python 3 على جهازك
وبس — مفيش أي حاجة تتركّب على السيرفر.

> **تحذير من `cb_dev_guard`:** الموديول بيسحب صلاحية إنشاء المستخدمين من كل
> الأدمنز ما عدا الحساب التقني `me@shadyjad.com` (مجموعة «CareerBook Technical
> Administrator»). السكريبت بيقول الكلام ده بنفسه لو دخلت بحساب تاني.

**٢. Server Action في الواجهة** — الأكشنات الجاهزة كلها في
`deploy/alraja/server_actions/` (تم اختبارها فعليًا بـ`ir.actions.server.run()`):

`00_users.py` · `01_currency_egp.py` · `10_demo_1_assets.py` · `11_demo_2_purchase.py`
· `12_demo_3_sales.py` · `13_demo_4_b2b.py` · `14_demo_5_cheques.py` ·
`15_demo_6_pos.py` · `19_demo_purge.py` — التفاصيل في
`deploy/alraja/server_actions/README.md`.


أودو بينفّذ الكود جوه `safe_eval`، فممنوع `import` وممنوع أي اسم فيه `__` — وحتى
دوك-سترينج (`"""..."""`) بيتحوّل لـ `__doc__` وبيترفض:

```
NameError: Access to forbidden name '__doc__'
```

يعني **سكريبتات الشِل مش هتشتغل هناك** أبدًا. لو مفيش غير المتصفح، استخدم النسخة
القصيرة اللي في `deploy/alraja/server_action_users.py` (بدون imports وبدون
دوك-سترينج، بتشتغل جوه الـ Server Action).

## اللي السكريبتات مش بتعمله أبدًا

تغيير عملة شركة فيها قيود · إعادة تحميل دليل الحسابات · تغيير طريقة التكلفة ·
`uninstall` لأي موديول. الأربعة دول على داتابيز فيها حركات = فقدان بيانات، فبيتقروا في
التقرير كـ«يدوي» وخلاص.

## ليه `CSH2C` مش `CSHB2C`

`account.journal.code` في أودو ١٧ هو `fields.Char(size=5)`
(`addons/account/models/account_journal.py:80`) و`Char.convert_to_cache` **بتقص
بصمت**. يعني `CSHB2C` و`CSHB2B` الاتنين بيتخزنوا `CSHB2`، والبحث عن التاني بيلاقي
الأول ⇒ نشاط B2B بيبقى من غير خزنة ومحدش بيشتكي. عشان كده كل الأكواد ٥ حروف،
والموديول بيرفض أي كود أطول، وفيه اختبار بيتأكد إن الخزنتين والبنكين سجلات مختلفة.
