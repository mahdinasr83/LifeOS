# LifeOS

سامانه شخصی و محلی مدیریت زندگی، وظایف، تقویم شمسی/میلادی، اهداف، پروژه‌ها، عادت‌ها و یادداشت‌ها (**Local-first**, **Offline-capable**, **Windows + Local Web App**).

## وضعیت فعلی توسعه
- **نسخه فعلی:** `0.4.0` (**Sprint 4 — تقویم شمسی/میلادی، Time Blocking، قوانین Availability و موتور زمان‌بندی قطعی**)
- **پشته فنی:** Python `3.14+`، FastAPI، SQLite (WAL + Foreign Keys)، Vanilla HTML5/CSS3/JS (PWA)

## راه‌اندازی سریع
```powershell
python run_lifeos.py
```
پس از اجرا، آدرس زیر در مرورگر در دسترس است:
- رابط کاربری: `http://127.0.0.1:8420/`
- وضعیت سیستم: `http://127.0.0.1:8420/api/system/health`
- مستندات API (OpenAPI): `http://127.0.0.1:8420/docs`

## اجرای تست‌ها
```powershell
pytest
```

## مستندات تکمیلی
- [معماری سیستم](docs/architecture.md)
- [راهنمای نصب و اجرا](docs/installation.md)
- [راهنمای نگهداری، Migration و Backup](docs/maintenance.md)
