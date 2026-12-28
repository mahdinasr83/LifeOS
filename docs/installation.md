# راهنمای نصب و اجرا

## پیش‌نیازها
- سیستم‌عامل Windows 10 یا Windows 11
- Python `3.11` یا بالاتر (تست‌شده روی Python `3.14.4`)

## نصب وابستگی‌ها
```powershell
pip install -r requirements.txt
```

## متغیرهای پیکربندی اختیاری
| متغیر | توضیح | مقدار پیش‌فرض |
|---|---|---|
| `LIFEOS_HOST` | آدرس اتصال محلی (فقط Loopback) | `127.0.0.1` |
| `LIFEOS_PORT` | پورت سرور محلی | `8420` |
| `LIFEOS_DATA_DIR` | مسیر ذخیره‌سازی دیتابیس، پیوست‌ها و بکاپ | `%LOCALAPPDATA%\LifeOS\data` |
| `LIFEOS_DEMO_MODE` | جداسازی مسیر برای اجرای آزمایشی (`true`/`false`) | `false` |

## روش‌های اجرای سامانه

### ۱. اجرای سرور وب محلی
```powershell
python run_lifeos.py
```
سپس در مرورگر آدرس `http://127.0.0.1:8420/` را باز کنید. در اولین ورود، صفحه راه‌اندازی حساب تک‌کاربره نمایش داده می‌شود.

### ۲. اجرای همراه سرویس پس‌زمینه ویندوز (Windows Companion)
```powershell
python -m companion.app
```
با این دستور، آیکون LifeOS در System Tray ویندوز قرار می‌گیرد، Backend به‌صورت خودکار مدیریت می‌شود و اعلان‌ها حتی پس از بسته‌شدن مرورگر نیز نمایش داده می‌شوند.

### ۳. ساخت میانبر دسکتاپ یا فایل اجرایی ویندوز
```powershell
.\scripts\build_windows.ps1 -CreateDesktopShortcut
```

### ۴. اجرای آزمایشی با داده‌های نمونه ایزوله‌شده
```powershell
$env:LIFEOS_DEMO_MODE = "true"
python scripts/seed_demo.py
python run_lifeos.py
```
داده‌های دمو در زیرپوشه مجزای `demo/` ذخیره می‌شوند و به دیتابیس اصلی کاربر دست نمی‌زنند.
