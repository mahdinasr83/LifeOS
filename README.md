# LifeOS

سامانه شخصی و محلی مدیریت زندگی، وظایف، تقویم شمسی/میلادی، اهداف، پروژه‌ها، عادت‌ها و یادداشت‌ها (**Local-first**, **Offline-capable**, **Windows + Local Web App**).

## وضعیت فعلی توسعه
- **نسخه فعلی:** `1.0.0` (**Sprint 10 — تکمیل دستیار هوشمند AI، کنترل حریم خصوصی، تبدیل زبان طبیعی و انتشار نسخه ۱.۰.۰**)
- **پشته فنی:** Python `3.14+`، FastAPI، SQLite (WAL + Foreign Keys)، Vanilla HTML5/CSS3/JS (PWA)، Windows Companion (`ctypes`/WinRT)

## راه‌اندازی سریع
```powershell
python run_lifeos.py
# یا اجرای همراه ویندوز (System Tray + اعلان پس از بستن مرورگر + مدیریت Backend):
python -m companion.app
```
پس از اجرا، آدرس زیر در مرورگر در دسترس است:
- رابط کاربری: `http://127.0.0.1:8420/`
- وضعیت سیستم: `http://127.0.0.1:8420/api/system/health`
- مستندات API (OpenAPI): `http://127.0.0.1:8420/docs`

## اجرای تست‌ها و بررسی امنیتی
```powershell
python -m pytest
python scripts/check_public_safety.py --all
```

## مستندات تکمیلی
- [معماری سیستم](docs/architecture.md)
- [راهنمای نصب و اجرا](docs/installation.md)
- [راهنمای نگهداری، Migration و Backup](docs/maintenance.md)
