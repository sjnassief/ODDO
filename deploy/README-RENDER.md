# نشر Odoo 19 (CareerBook) على Render — خطوة بخطوة

الملفات اللي بتعمل ده:

| الملف | وظيفته |
|---|---|
| `Dockerfile` | بيبني صورة فيها Python 3.11 + wkhtmltopdf + rtlcss + مكتبات Odoo |
| `deploy/entrypoint.sh` | بيقرأ `PORT` و `DATABASE_URL` بتوع Render ويشغّل Odoo، وأول مرة بيعمل init للداتابيز |
| `render.yaml` | Blueprint: ويب سيرفيس + PostgreSQL + Disk دائم للـ filestore |
| `.dockerignore` | بيصغّر الـ build context؛ Help Desk وField Service ضمن الصورة |

---

## ⚖️ ترخيص وإشعارات قانونية

صورة الإنتاج الحالية تشحن إضافات OCA ذات ترخيص AGPL-3 (Helpdesk وField
Service) وإضافة `cb_whatsapp_helpdesk` لأنها جزء من التطبيق. يجب نشر السورس
المطابق تماماً للـ commit المنشور في مكان عام، ووضع رابط **Source code**
مجاني وبارز لكل المستخدمين. راجع `LEGAL_NOTICES.md` قبل كل نشر.

واجهة CareerBook تعرض إشعار حقوق Odoo وLGPL وإخلاء عدم الانتساب. لا تحذفه أو
تخفيه عند تخصيص الواجهة.

---

## الخطوات

### 1) ارفع الكود على GitHub
الفرع الحالي اسمه `arena/01a0be46-oddo`. اعمل منه Pull Request وادمجه في `main`
(أو غيّر `branch: main` في `render.yaml` لاسم الفرع اللي هتنشر منه).

### 2) اعمل حساب على Render
https://dashboard.render.com → **Sign up with GitHub** ووافق على الوصول لريبو `sjnassief/ODDO`.

### 3) New → Blueprint
* اختار ريبو `ODDO`.
* Render هيقرأ `render.yaml` لوحده ويقولك هينشئ:
  * `oddo` (Web Service – Docker)
  * `oddo-db` (PostgreSQL)
  * Disk باسم `odoo-filestore` حجمه 10GB على `/var/lib/odoo`
* اضغط **Apply**.

### 4) استنى الـ Build
أول build بياخد **15–25 دقيقة** (تنزيل مكتبات Odoo + wkhtmltopdf). تابع من تبويب Logs.
أول تشغيل بعد الـ build بياخد كمان 3–8 دقايق وهو بيعمل `-i base,web,careerbook_theme` على داتابيز فاضية.
هتشوف في اللوج: `odoo.modules.loading: Modules loaded.`

### 5) اللينك الجاهز
`https://oddo.onrender.com` (أو الاسم اللي Render يديهولك — موجود فوق في صفحة السيرفيس).

**بيانات الدخول الافتراضية:** `admin` / `admin` — **غيّر الباسورد فورًا** من
Settings → Users → Administrator.

### 6) دومين خاص (اختياري)
Service → **Settings → Custom Domains** → ضيف `erp.careerbookpro.com`، وحط الـ CNAME
اللي Render يطلبه عند مزوّد الدومين. الـ SSL بيتعمل أوتوماتيك.

---

## متغيرات البيئة المهمة

| المتغير | الافتراضي | الوصف |
|---|---|---|
| `DATABASE_URL` | من الـ DB | Render بيحقنه تلقائيًا |
| `ODOO_INIT_MODULES` | `base,web,careerbook_theme` | موديولات أول تنصيب |
| `ODOO_UPDATE_MODULES` | قائمة موديولات CareerBook | يتحدّثوا مع كل deploy تلقائيًا (self-healing). حط `none` للإلغاء أو قائمة مخصصة |
| `ODOO_WORKERS` | `2` | 0 = وضع threaded. مع خطة standard خلّيها 2 |
| `ODOO_ADMIN_PASSWD` | generated | ماستر باسورد مدير الداتابيز |
| `ODOO_WITHOUT_DEMO` | `all` | `all` = من غير بيانات تجريبية |

---

## ملاحظات مهمة (اقراها)

1. **الرام**: Odoo محتاج ~2GB. خطة `starter` (512MB) هتعمل OOM. لو عايز تجرب ببلاش
   غيّر `plan: standard` لـ `plan: free` بس توقّع بطء وإعادة تشغيل، والخطة المجانية
   مالهاش Disk — يبقى لازم تشيل بلوك `disk` وساعتها المرفقات هتضيع مع كل deploy.
2. **الـ Disk إجباري** على أي خطة مدفوعة، لأن ملفات Odoo (صور/مرفقات) بتتخزن على
   الديسك مش في الداتابيز.
3. **`--proxy-mode`** مفعّل في الـ entrypoint عشان Render بيقف قدام السيرفر كـ reverse proxy
   (لولاه الروابط والـ redirects هتطلع `http://` غلط).
4. **قاعدة البيانات مقفولة** بـ `--no-database-list` و `--db-filter`، يعني مفيش حد يقدر
   يوصل لصفحة Database Manager.
5. **الفري تير للداتابيز بينتهي بعد 30 يوم** عند Render — لو هتستخدمه خد backup.

---

## تجربة محلية بنفس الصورة

```bash
docker build -t oddo .
docker run -d --name oddo-db -e POSTGRES_USER=odoo -e POSTGRES_PASSWORD=odoo \
  -e POSTGRES_DB=odoo postgres:16
docker run --rm -p 8069:8069 --link oddo-db \
  -e DATABASE_URL="postgres://odoo:odoo@oddo-db:5432/odoo" -e PORT=8069 oddo
# افتح http://localhost:8069
```

---

## الصفحة بتطلع "بايظة" (من غير ألوان/تنسيق) أو `AssetsLoadingError`

الحالة دي ليها سببين بس، والاتنين مش في الكود — في **حالة الداتابيز**:

1. **الـ SCSS فشل في الترجمة.** Odoo بيبلع الخطأ ويقدّم ملف CSS بديل فيه
   `body::before { content: "A css error occured ..." }` — يعني الصفحة بتطلع
   من غير أي تنسيق، ومفيش خطأ ظاهر في المتصفح (Status 200).
2. **الـ bundle فاضي بالنسبة للداتابيز دي.** محتوى الـ bundle بيتقرأ من
   manifests الموديولات **المحمّلة في الـ registry**، وموديولات Website بتشيل
   أي موديول متسجّل تحت تصنيف "Theme" من كل الـ bundles بتاعة الموقع إلا لو هو
   `theme_id` بتاع الموقع. ساعتها `/web/assets/.../<bundle>.min.css` بيرجّع
   **404**، والمتصفح بيقول `AssetsLoadingError`.

عشان تعرف السبب بالظبط من غير تخمين، الـ entrypoint بيشغّل فحص تلقائي بعد أي
تحديث للموديولات (`deploy/asset_check.py`) وبيكتب في اللوج سطر لكل bundle:

```
>> asset check: ok   web.assets_frontend                                    712 stylesheets
>> asset check: FAIL careerbook_theme   NOT LOADED in this registry -> its stylesheets are dropped from every bundle
>> asset check: FAIL web.assets_frontend [RTL]                               96 stylesheets, compile failed -> ...
      | Error: Undefined variable: "$o-gray-200".
```

| المتغير | المعنى |
|---|---|
| `ODOO_ASSET_CHECK=0` | اقفل الفحص خالص (أسرع بوت) |
| `ODOO_ASSET_CHECK=1` | شغّله في كل بوت، مش بس بعد تحديث الموديولات |
| `ODOO_ASSET_CHECK_TIMEOUT` | أقصى مدة بالثواني (افتراضي 600) |

الفحص **مش بيمنع البوت** مهما حصل: بيسجّل ويسيب السيرفر يشتغل.

### لو الفحص مش متاح (بوت قديم) — تشخيص يدوي سريع

1. من **Settings → Apps** اتأكد إن `careerbook_theme` و `cb_landing` حالتهم
   **Installed** (لو واحدة منهم `To Upgrade` يبقى الـ pass بتاع التحديث فشل،
   واللوج هيقول `!! Pass 1/2 UPDATE FAILED`).
2. من **Settings → Apps** دوّر على التصنيف: `careerbook_theme` لازم يكون
   **Administration** مش **Theme**.
3. اعمل deploy جديد (الـ pass بيعيد تحديث موديولات CareerBook كل بوت)، وبعدين
   افتح المتصفح على **incognito** أو استخدم `Ctrl+Shift+R` لأن روابط الـ assets
   متخزنة بـ `immutable`.
4. لو الـ bundle معيّن لسه 404: التحديث محتاج يمسّ الموديول صاحب الـ bundle
   نفسه. ضيفه لـ `ODOO_UPDATE_MODULES` مرة واحدة، مثال:
   `ODOO_UPDATE_MODULES=careerbook_theme,cb_landing,web_editor,website`
   وبعد ما يظبط شيل المتغير (أو رجّعه لـ `none`).
