-- LifeOS PRD Baseline Defaults (Migration 0002)
-- Inserts system defaults defined in PRD Sections 2, 4, 7, 14, 20, and 23.
-- Demo/sample items remain strictly separate in backend/seeds/demo_data.py.

INSERT OR IGNORE INTO categories (
    id, name, name_en, slug, color, icon, description, settings_json, is_default, sort_order, created_at, updated_at
) VALUES
    ('cat_work', 'کار و شغل', 'Work & Career', 'work', '#2563eb', 'briefcase', 'وظایف شغلی، جلسات و مسئولیت‌های کاری', '{}', 1, 1, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'),
    ('cat_study', 'دانشگاه و تحصیل', 'University & Studies', 'study', '#7c3aed', 'graduation-cap', 'کلاس‌ها، پژوهش، پروژه‌های دانشگاهی و مطالعه', '{}', 1, 2, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'),
    ('cat_personal', 'زندگی شخصی', 'Personal Life', 'personal', '#059669', 'home', 'کارهای روزمره، سلامت، خانواده و امور شخصی', '{}', 1, 3, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'),
    ('cat_projects', 'پروژه‌های جانبی و یادگیری', 'Side Projects & Learning', 'projects-learning', '#d97706', 'rocket', 'مهارت‌آموزی، پروژه‌های مستقل و خلاقیت', '{}', 1, 4, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z');

INSERT OR IGNORE INTO settings (key, value_json, section, updated_at) VALUES
    ('general.language', '"fa"', 'general', '2026-01-01T00:00:00Z'),
    ('general.timezone', '"Asia/Tehran"', 'general', '2026-01-01T00:00:00Z'),
    ('general.calendar', '"jalali"', 'general', '2026-01-01T00:00:00Z'),
    ('general.week_start', '"saturday"', 'general', '2026-01-01T00:00:00Z'),
    ('general.date_format', '"YYYY/MM/DD"', 'general', '2026-01-01T00:00:00Z'),
    ('general.time_format', '"24h"', 'general', '2026-01-01T00:00:00Z'),
    ('appearance.theme', '"light"', 'appearance', '2026-01-01T00:00:00Z'),
    ('appearance.primary_color', '"#2563eb"', 'appearance', '2026-01-01T00:00:00Z'),
    ('appearance.font_size', '"medium"', 'appearance', '2026-01-01T00:00:00Z'),
    ('appearance.menu_items', '[{"id":"dashboard","visible":true,"order":1},{"id":"calendar","visible":true,"order":2},{"id":"tasks","visible":true,"order":3},{"id":"goals","visible":true,"order":4},{"id":"projects","visible":true,"order":5},{"id":"habits","visible":true,"order":6},{"id":"notes","visible":true,"order":7},{"id":"inbox","visible":true,"order":8},{"id":"analytics","visible":true,"order":9},{"id":"ai","visible":true,"order":10},{"id":"settings","visible":true,"order":11}]', 'appearance', '2026-01-01T00:00:00Z'),
    ('schedule.daily_energy_default', '"medium"', 'schedule', '2026-01-01T00:00:00Z'),
    ('notifications.enabled', 'true', 'notifications', '2026-01-01T00:00:00Z'),
    ('notifications.sound_enabled', 'true', 'notifications', '2026-01-01T00:00:00Z'),
    ('notifications.weekly_review_day', '"friday"', 'notifications', '2026-01-01T00:00:00Z'),
    ('reports.daily_enabled', 'true', 'reports', '2026-01-01T00:00:00Z'),
    ('reports.weekly_enabled', 'true', 'reports', '2026-01-01T00:00:00Z'),
    ('reports.monthly_enabled', 'true', 'reports', '2026-01-01T00:00:00Z'),
    ('security.auto_lock_minutes', '15', 'security', '2026-01-01T00:00:00Z'),
    ('backup.auto_enabled', 'false', 'backup', '2026-01-01T00:00:00Z'),
    ('backup.keep_versions', '10', 'backup', '2026-01-01T00:00:00Z');

-- Initial editable work schedule (PRD Section 7: Sat-Wed 08:15-17:15, Thu 08:15-13:00, Fri off)
INSERT OR IGNORE INTO availability_rules (
    id, title, day_of_week, start_time_local, end_time_local,
    availability_type, rule_kind, allowed_category_id, is_active, created_at, updated_at
) VALUES
    ('avail_work_sat', 'ساعت کاری شنبه', 'saturday', '08:15', '17:15', 'reserved', 'work', 'cat_work', 1, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'),
    ('avail_work_sun', 'ساعت کاری یکشنبه', 'sunday', '08:15', '17:15', 'reserved', 'work', 'cat_work', 1, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'),
    ('avail_work_mon', 'ساعت کاری دوشنبه', 'monday', '08:15', '17:15', 'reserved', 'work', 'cat_work', 1, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'),
    ('avail_work_tue', 'ساعت کاری سه‌شنبه', 'tuesday', '08:15', '17:15', 'reserved', 'work', 'cat_work', 1, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'),
    ('avail_work_wed', 'ساعت کاری چهارشنبه', 'wednesday', '08:15', '17:15', 'reserved', 'work', 'cat_work', 1, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'),
    ('avail_work_thu', 'ساعت کاری پنجشنبه', 'thursday', '08:15', '13:00', 'reserved', 'work', 'cat_work', 1, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z');

INSERT OR IGNORE INTO ai_profiles (
    id, long_term_goals_summary, time_constraints_summary,
    scheduling_preferences_json, performance_patterns_json,
    personal_priorities_json, allowed_categories_json, updated_at
) VALUES (
    'default_ai_profile',
    '',
    '',
    '{"respect_work_hours": true, "prefer_morning_deep_work": true}',
    '{}',
    '{}',
    '["cat_work", "cat_study", "cat_personal", "cat_projects"]',
    '2026-01-01T00:00:00Z'
);
