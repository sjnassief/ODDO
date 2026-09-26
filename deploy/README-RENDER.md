# نشر Odoo 17 (CareerBook) على Render — خطوة بخطوة

الملفات اللي بتعمل ده:

| الملف | وظيفته |
|---|---|
| `Dockerfile` | بيبني صورة فيها Python 3.11 + wkhtmltopdf + rtlcss + مكتبات Odoo |
| `deploy/entrypoint.sh` | بيقرأ `PORT` و `DATABASE_URL` بتوع Render ويشغّل Odoo، وأول مرة بيعمل init للداتابيز |
| `render.yaml` | Blueprint: ويب سيرفيس + PostgreSQL + Disk دائم للـ filestore |
| `.dockerignore` | بيصغّر الـ build context ويستبعد إضافات AGPL-3 من صورة الإنتاج |

---

## ⚖️ ترخيص وإشعارات قانونية

صورة الإنتاج الحالية **لا تشحن ولا تفعّل** إضافات OCA ذات ترخيص AGPL-3
(Helpdesk وField Service) ولا إضافة `cb_whatsapp_helpdesk`. الاستبعاد مكرر في
`.dockerignore` و`deploy/excluded-addons.txt` و`deploy/build-lean-addons.sh`.

لا تحذف هذا الاستبعاد ولا تثبّت هذه الإضافات في خدمة متاحة عبر الشبكة إلا بعد
نشر السورس المطابق تماماً للـ commit المنشور في مكان عام، ووضع رابط **Source
code** مجاني وبارز لكل المستخدمين. راجع `LEGAL_NOTICES.md` قبل ذلك.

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
