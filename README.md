# ISP Man

نظام عربي متكامل لإدارة مزودي خدمة الإنترنت والعملاء والفواتير والبلاغات.

## التشغيل محلياً

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/macOS
source .venv/bin/activate

pip install -r requirements.txt
python run.py
```

أو:

```bash
flask --app app run
```

## حساب المدير الافتراضي

عند أول تشغيل يتم إنشاء مدير من متغيرات البيئة:

- `ADMIN_USERNAME` — الافتراضي `admin`
- `ADMIN_PASSWORD` — الافتراضي `change-me-now`
- `SECRET_KEY` — يجب ضبطه في الإنتاج

غيّر كلمة المرور فوراً من الإعدادات.

## Render

أنشئ **Web Service** وليس Static Site.

Build Command:

```text
pip install -r requirements.txt
```

Start Command:

```text
gunicorn app:app --bind 0.0.0.0:$PORT
```

اضبط `SECRET_KEY` و`ADMIN_PASSWORD` كمتغيرات بيئية في Render.

### ملاحظة قاعدة البيانات

SQLite مناسبة للبيئات البسيطة، لكن نظام الملفات في Render ليس تخزيناً دائماً بعد إعادة النشر/إعادة التشغيل. للإنتاج الفعلي الذي يتطلب استمرار البيانات، استخدم PostgreSQL عبر `DATABASE_URL` أو قرصاً دائماً في Render. التطبيق يقبل `DATABASE_URL`، مع بقاء SQLite هو الافتراضي للتطوير.

## الأمان

- كلمات المرور تُخزن باستخدام Werkzeug password hashing.
- صلاحيات المدير ومدير المزود منفصلة.
- كل عمليات مدير المزود تتحقق من `provider_id` على الخادم.
- العمليات الحذفة تستخدم POST.
- لا يتم وضع كلمات المرور في المصدر.
