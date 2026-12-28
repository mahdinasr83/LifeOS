# راهنمای نگهداری، Migration و Backup

## سیستم Migration نسخه‌بندی‌شده
- فایل‌های Migration در `backend/migrations/` با قالب `NNNN_description.sql` قرار می‌گیرند.
- هر Migration پس از اعمال، با شماره نسخه و Checksum SHA-256 در جدول `schema_migrations` ثبت می‌شود.
- پیش از اعمال Migration جدید روی پایگاه داده موجود، به‌صورت خودکار یک نسخه پشتیبان SQLite (با استفاده از Online Backup API) در پوشه `backups/pre_migration/` ذخیره می‌شود.
- هر فایل Migration در یک تراکنش اتمیک (`BEGIN IMMEDIATE ... COMMIT`) اجرا می‌شود و در صورت بروز خطا به‌طور کامل Rollback می‌گردد.
- هرگز فایل Migration اعمال‌شده را ویرایش نکنید؛ برای تغییرات بعدی همیشه فایل جدید با شماره نسخه بعدی بسازید.

## تست سلامت دیتابیس و نسخه
- وضعیت سلامت و نسخه دیتابیس از مسیر `GET /api/system/health` و `GET /api/system/version` قابل بررسی است.

## محافظت از مخزن عمومی گیت‌هاب (Public Git Safety)
- فایل‌های دیتابیس (`*.db`)، فایل‌های تنظیمات محلی (`.env`)، پوشه‌های `data/`، `backups/`، `attachments/`، `logs/` و کلیدهای خصوصی در `.gitignore` مسدود شده‌اند و داده‌های کاربر خارج از پوشه کد (`%LOCALAPPDATA%\LifeOS\data`) ذخیره می‌شوند.
- پیش از هر Commit، اسکریپت `python scripts/check_public_safety.py --staged` (به‌صورت خودکار از طریق `.git/hooks/pre-commit`) فایل‌های آماده‌شده را از نظر کلید API، مسیر شخصی و فایل‌های حساس بررسی می‌کند.

