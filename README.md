# سامانه رزرو نوبت آنلاین (کلینیک یا سالن)

یک API بک‌اند برای رزرو نوبت آنلاین کلینیک یا سالن است. کاربر عادی کسب‌وکارهای تأییدشده را می‌بیند، خدمات و زمان‌های آزاد را مشاهده می‌کند و نوبت رزرو می‌کند. مالک کسب‌وکار، اطلاعات کسب‌وکار، خدمات، ساعات کاری، تعطیلات و نوبت‌های خود را مدیریت می‌کند. ادمین بر کل سامانه نظارت دارد.

خروجی اصلی پروژه API و Swagger است.

## ۲. امکانات اصلی و نقش‌های کاربری

- احراز هویت با JWT (access/refresh) و خروج با blacklist
- سه نقش: کاربر عادی (Customer)، مالک (Owner)، ادمین (Admin)
- مدیریت کسب‌وکارها، دسته‌بندی‌ها، خدمات
- ساعات کاری هفتگی، روزهای تعطیل، بازه‌های مسدود
- محاسبه زمان‌های آزاد بر اساس تاریخ شمسی
- رزرو با قفل Redis و قید یکتای دیتابیس (جلوگیری از هم‌زمانی)
- پرداخت شبیه‌سازی‌شده، تایید، رد، لغو، تکمیل، عدم حضور
- ایمیل تأیید، یادآوری و تغییر وضعیت با Celery
- لغو خودکار نوبت‌های پرداخت‌نشده با Celery Beat
- مستندات OpenAPI/Swagger فارسی در `/api/docs/`
- پنل ادمین Django و APIهای مدیریتی ادمین

## ۳. تکنولوژی‌های استفاده‌شده

- Python 3.12، Django 5.2، Django REST Framework
- PostgreSQL 16، Redis 7
- Celery 5 و django-celery-beat
- djangorestframework-simplejwt، drf-spectacular
- django-filter، django-redis، jdatetime
- Gunicorn، pytest/pytest-django، fakeredis، Docker/Docker Compose

## ۴. پیش‌نیازها

- Docker و Docker Compose نصب‌شده

## ۵. ساختار پوشه‌ها

```
config/                  # settings, urls, celery, wsgi
apps/
  accounts/              # کاربر سفارشی، JWT، نقش‌ها، پروفایل
  common/                # jalali.py (تبدیل تاریخ)، messages.py (پیام‌های فارسی)
  businesses/            # Category, Business
  services/              # Service
  scheduling/            # WorkingHour, DayOff, BlockedTime
  appointments/          # Appointment, services.py, locks.py, tasks.py
tests/                   # تست‌ها
requirements.txt
Dockerfile
docker-compose.yml
.env.example
manage.py
README.md
```

## ۶. متغیرهای محیطی و ساخت فایل `.env`

فایل `.env` را از `.env.example` بسازید:

```bash
cp .env.example .env
```

متغیرهای مهم:

- `DEBUG`, `SECRET_KEY`, `ALLOWED_HOSTS`
- `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`
- `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `REDIS_CACHE_URL`, `REDIS_LOCK_URL`
- `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL`

## ۷. نصب و اجرا

با Docker Compose:

```bash
docker compose up --build -d
```

بدون Docker (محیط محلی):

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# PostgreSQL و Redis را جداگانه اجرا کنید و متغیرها را تنظیم کنید
python manage.py migrate
python manage.py runserver
```

## ۸. اجرای migration و ساخت superuser

```bash
docker compose exec -T backend python manage.py migrate --noinput
docker compose exec -T backend python manage.py createsuperuser
```

## ۹. Swagger و JWT

Swagger UI: `http://localhost:8000/api/docs/`

Schema: `http://localhost:8000/api/schema/` (YAML پیش‌فرض، JSON با `?format=json`)

ReDoc: `http://localhost:8000/api/redoc/`

دریافت توکن:

```bash
curl -X POST http://localhost:8000/api/v1/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"pass12345"}'
```

در Swagger روی Authorize کلیک کنید و مقدار `Bearer <access>` را وارد کنید.

## ۱۰. Redis (قفل رزرو و کش)

Redis در سه DB جدا استفاده می‌شود:

- DB 1: بروکر و نتایج Celery (`CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`)
- DB 2: کش Django (`REDIS_CACHE_URL`) برای فهرست‌ها و زمان‌های آزاد
- DB 3: قفل هم‌زمانی رزرو (`REDIS_LOCK_URL`)

کلیدهای کش:

- `businesses:list`
- `services:list:{business_id}`
- `slots:{service_id}:{gregorian_date}`

قفل رزرو: `lock:appointment:{service_id}:{start_time_utc_iso}` با `SET ... NX EX 10` و آزادسازی با token compare-and-delete (Lua با fallback).

## ۱۱. Celery (تسک‌ها و زمان‌بندی Beat) و smtp4dev

تسک‌های Celery:

- `send_booking_confirmation_email`: ایمیل تأیید رزرو
- `send_status_change_email`: ایمیل تغییر وضعیت
- `send_appointment_reminder`: یادآوری ۲۴ ساعت قبل
- `cancel_unpaid_appointment`: لغو خودکار نوبت‌های پرداخت‌نشده

زمان‌بندی Beat: تسک `cancel_unpaid_appointment` هر ۱ دقیقه اجرا می‌شود (از طریق django-celery-beat، قابل تغییر از پنل ادمین).

ایمیل‌ها در smtp4dev قابل مشاهده هستند:

- رابط وب: `http://localhost:5000`
- SMTP: پورت `25`

## ۱۲. APIهای مهم (نمونه curl)

ثبت‌نام:

```bash
curl -X POST http://localhost:8000/api/v1/auth/register/ \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"pass12345","full_name":"User"}'
```

فهرست کسب‌وکارهای تأییدشده:

```bash
curl http://localhost:8000/api/v1/businesses/
```

زمان‌های آزاد:

```bash
curl "http://localhost:8000/api/v1/services/1/slots/?date=1405-10-01"
```

رزرو نوبت:

```bash
curl -X POST http://localhost:8000/api/v1/appointments/ \
  -H "Authorization: Bearer <access>" \
  -H "Content-Type: application/json" \
  -d '{"service":1,"start_time":"2026-12-22T09:00:00+03:30"}'
```

پرداخت:

```bash
curl -X POST http://localhost:8000/api/v1/appointments/1/pay/ \
  -H "Authorization: Bearer <access>"
```

لغو:

```bash
curl -X POST http://localhost:8000/api/v1/appointments/1/cancel/ \
  -H "Authorization: Bearer <access>" \
  -H "Content-Type: application/json" \
  -d '{"cancel_reason":"busy"}'
```

گزارش ادمین:

```bash
curl http://localhost:8000/api/v1/admin/stats/ \
  -H "Authorization: Bearer <admin_access>"
```

## ۱۳. اجرای تست‌ها

```bash
docker compose exec -T backend python -m pytest -q
```

برای Redis در تست‌ها از fakeredis و برای ایمیل از locmem backend استفاده می‌شود.

## ۱۴. زبان، تقویم شمسی و منطقه زمانی

- زبان پیام‌های API فارسی است و در `apps/common/messages.py` نگه داشته می‌شود.
- کد، نام‌ها، کامنت‌ها و تست‌ها انگلیسی هستند.
- `LANGUAGE_CODE = "fa"`، `TIME_ZONE = "Asia/Tehran"`، `USE_TZ = True`.
- `jdatetime` فقط در `apps/common/jalali.py` import می‌شود.
- دیتابیس و منطق داخلی همیشه میلادی (UTC) هستند؛ شمسی فقط در مرز API است.
- ورودی تاریخ روز به شکل شمسی `YYYY-MM-DD` (مثلا `1405-10-01`).
- خروجی نوبت شامل `start_time`/`end_time` با offset `+03:30` و فیلدهای `start_time_jalali`, `end_time_jalali`, `date_jalali` است.
- `weekday` در `WorkingHour` بر اساس هفته ایرانی است (۰=شنبه ... ۶=جمعه).

## ۱۵. متوقف کردن سرویس‌ها و عیب‌یابی

متوقف کردن:

```bash
docker compose down
```

حذف volumeها (شروع تازه):

```bash
docker compose down -v
```

نکات عیب‌یابی:

- اگر migration خطا داد، `docker compose exec -T backend python manage.py migrate --noinput` را دوباره اجرا کنید.
- اگر کش مشکل داشت، Redis را پاک کنید یا کانتینر را ریستارت کنید.
- ایمیل‌ها در `http://localhost:5000` دیده می‌شوند.
- بررسی سلامت سرویس‌ها: `docker compose ps`.

## ۱۶. محدودیت‌ها و کارهای آینده

- درگاه پرداخت واقعی ندارد (پرداخت شبیه‌سازی‌شده).
- پیامک و اعلان درون‌سامانه‌ای ندارد.
- فقط منطقه زمانی ایران پشتیبانی می‌شود.
- فرانت‌اند یا اپ موبایل ندارد (فقط API و Swagger).
- گزارش‌های تحلیلی پیشرفته، چند شعبه، رزرو گروهی و کد تخفیف در نسخه اول نیستند.
