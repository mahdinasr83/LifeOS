# معماری LifeOS

## اصول طراحی
1. **Local-first & Offline-capable:** تمام داده‌های اصلی در SQLite محلی ذخیره می‌شوند و کل رابط کاربری بدون هیچ وابستگی به CDN خارجی یا اینترنت اجرا می‌شود.
2. **امنیت دسترسی محلی:** سرور تنها روی آدرس Loopback (`127.0.0.1` / `localhost` / `::1`) گوش می‌دهد، رمز عبور با `Argon2id` هش می‌شود، کلیدهای حساس با Windows DPAPI ذخیره می‌گردند، و تمام تغییرات نشست با `X-CSRF-Token` محافظت می‌شوند.
3. **جداسازی داده نمونه از داده واقعی:** داده‌های واقعی در `%LOCALAPPDATA%\LifeOS\data` نگهداری می‌شوند. اجرای دمو با `LIFEOS_DEMO_MODE=true` در زیرپوشه مجزای `demo/` عمل می‌کند.
4. **معماری ماژولار:** ماژول‌های دامنه شامل `auth`، `settings`، `categories`، `tags`، `tasks`، `calendar`، `goals`، `projects`، `habits`، `notes`، `inbox`، `attachments`، `notifications`، `dashboard`، `analytics`، `backup` و `system` در `backend/modules/` مستقر هستند.
5. **استقلال موتور زمان‌بندی از AI:** `backend/core/scheduler_engine.py` به‌صورت کاملاً قطعی (Deterministic) با معیارهای اولویت، موعد، دسته‌بندی، قوانین `Busy / Reserved / Flexible`، وابستگی تسک‌ها و انرژی روزانه عمل می‌کند.

## زمان و تقویم
- تمام تاریخ و ساعت‌ها در پایگاه داده به‌صورت استاندارد **UTC ISO-8601 (`...Z`)** ذخیره می‌شوند.
- تبدیل به منطقه زمانی پیش‌فرض `Asia/Tehran` و تقویم شمسی/میلادی در `backend/core/timezone.py` و `backend/core/jalali.py` انجام می‌شود.
- شروع هفته به‌صورت پیش‌فرض **شنبه (`saturday`)** است.

## سرویس Windows Companion
- مؤلفه `companion/` مستقل از مرورگر بر اجرای Backend نظارت می‌کند، آیکون System Tray نمایش می‌دهد و اعلان‌های بومی ویندوز را از طریق کانال محلی محافظت‌شده با Windows DPAPI دریافت و ارسال می‌کند.
