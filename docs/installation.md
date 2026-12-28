# راهنمای نصب و اجرا

## پیش‌نیازها
- سیستم‌عامل Windows (ویندوز ۱۰ یا ۱۱)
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

## اجرای سرور
```powershell
python run_lifeos.py
```
