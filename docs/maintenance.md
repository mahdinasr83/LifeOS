# راهنمای نگهداری، Migration، Backup و امنیت

## سیستم Migration نسخه‌بندی‌شده
- فایل‌های Migration در `backend/migrations/` با قالب `NNNN_description.sql` نگهداری می‌شوند.
- هر Migration با شماره نسخه و Checksum SHA-256 در جدول `schema_migrations` ثبت می‌شود.
- پیش از اعمال Migration جدید روی پایگاه داده موجود، به‌طور خودکار یک نسخه پشتیبان در پوشه `backups/pre_migration/` گرفته می‌شود.
- در صورت بروز خطا هنگام Migration، تراکنش به‌طور کامل Rollback می‌شود تا هیچ داده یا ساختار ناقصی باقی نماند.

## پشتیبان‌گیری و بازیابی (Backup & Restore)
- پشتیبان‌گیری از طریق منوی **تنظیمات ← پشتیبان‌گیری** یا اندپوینت `POST /api/backup/create` انجام می‌شود.
- هر فایل Backup یک آرشیو فشرده `.zip` شامل Snapshot دیتابیس، فایل‌های پیوست مدیریت‌شده و `manifest.json` با Checksum SHA-256 است.
- پیش از هر عملیات Restore، سلامت آرشیو با `PRAGMA integrity_check` و SHA-256 بررسی شده و یک نسخه ایمنی (`pre_restore`) از دیتابیس فعلی ذخیره می‌گردد.

## عیب‌یابی و تست‌ها
```powershell
python -m pytest
python scripts/check_public_safety.py --all
```
- بررسی سلامت سرویس و دیتابیس: `GET /api/system/health` و `GET /api/system/diagnostics`.

## محافظت از مخزن عمومی گیت‌هاب (Public Git Safety)
- فایل‌های دیتابیس (`*.db`)، تنظیمات محلی (`.env`)، پوشه‌های `data/`، `backups/`، `attachments/`، `logs/` و فایل‌های کلید/DPAPI در `.gitignore` مسدود شده‌اند و داده‌های کاربر خارج از پوشه کد ذخیره می‌شوند.
- Hook محلی [pre-commit](../scripts/git-hooks/pre-commit) پیش از هر Commit اسکریپت [check_public_safety.py](../scripts/check_public_safety.py) را اجرا می‌کند.
