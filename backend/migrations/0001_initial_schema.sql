-- LifeOS Initial Relational Schema (Migration 0001)
-- Stores all timestamps in UTC ISO-8601 format; Jalali dates are computed for display.

-- 1. Single-user account table
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    display_name TEXT NOT NULL DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until_utc TEXT,
    last_login_at_utc TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Supporting table: Auth sessions & CSRF binding
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    csrf_token TEXT NOT NULL,
    user_agent TEXT NOT NULL DEFAULT '',
    ip_address TEXT NOT NULL DEFAULT '127.0.0.1',
    is_locked INTEGER NOT NULL DEFAULT 0 CHECK (is_locked IN (0, 1)),
    last_activity_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked_at TEXT,
    created_at TEXT NOT NULL
);

-- 2. Application settings
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    section TEXT NOT NULL DEFAULT 'general',
    updated_at TEXT NOT NULL
);

-- 3. Life categories
CREATE TABLE IF NOT EXISTS categories (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    name_en TEXT NOT NULL DEFAULT '',
    slug TEXT NOT NULL UNIQUE,
    color TEXT NOT NULL DEFAULT '#2563eb',
    icon TEXT NOT NULL DEFAULT 'folder',
    description TEXT NOT NULL DEFAULT '',
    settings_json TEXT NOT NULL DEFAULT '{}',
    is_default INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 4. Tags
CREATE TABLE IF NOT EXISTS tags (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    color TEXT NOT NULL DEFAULT '#64748b',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 5. Goals (Short/Mid/Long-term)
CREATE TABLE IF NOT EXISTS goals (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    horizon TEXT NOT NULL CHECK (horizon IN ('short_term', 'mid_term', 'long_term')),
    category_id TEXT REFERENCES categories(id) ON DELETE SET NULL,
    parent_goal_id TEXT REFERENCES goals(id) ON DELETE SET NULL,
    start_date_utc TEXT,
    deadline_utc TEXT,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'completed', 'archived')),
    manual_progress REAL NOT NULL DEFAULT 0.0 CHECK (manual_progress >= 0.0 AND manual_progress <= 100.0),
    computed_progress REAL NOT NULL DEFAULT 0.0 CHECK (computed_progress >= 0.0 AND computed_progress <= 100.0),
    weight_manual REAL NOT NULL DEFAULT 0.2 CHECK (weight_manual >= 0.0),
    weight_tasks REAL NOT NULL DEFAULT 0.4 CHECK (weight_tasks >= 0.0),
    weight_milestones REAL NOT NULL DEFAULT 0.4 CHECK (weight_milestones >= 0.0),
    importance_weight INTEGER NOT NULL DEFAULT 3 CHECK (importance_weight BETWEEN 1 AND 5),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);

-- 6. Goal Milestones
CREATE TABLE IF NOT EXISTS goal_milestones (
    id TEXT PRIMARY KEY,
    goal_id TEXT NOT NULL REFERENCES goals(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    due_date_utc TEXT,
    is_completed INTEGER NOT NULL DEFAULT 0 CHECK (is_completed IN (0, 1)),
    weight REAL NOT NULL DEFAULT 1.0 CHECK (weight > 0.0),
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);

-- 7. Projects (Simple & Advanced)
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    category_id TEXT REFERENCES categories(id) ON DELETE SET NULL,
    goal_id TEXT REFERENCES goals(id) ON DELETE SET NULL,
    mode TEXT NOT NULL DEFAULT 'simple' CHECK (mode IN ('simple', 'advanced')),
    start_date_utc TEXT,
    end_date_utc TEXT,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('planning', 'active', 'on_hold', 'completed', 'archived')),
    priority TEXT NOT NULL DEFAULT 'medium' CHECK (priority IN ('low', 'medium', 'high', 'urgent')),
    progress REAL NOT NULL DEFAULT 0.0 CHECK (progress >= 0.0 AND progress <= 100.0),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);

-- Supporting table: Project Milestones
CREATE TABLE IF NOT EXISTS project_milestones (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    due_date_utc TEXT,
    is_completed INTEGER NOT NULL DEFAULT 0 CHECK (is_completed IN (0, 1)),
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);

-- 8. Tasks (Overdue is never persisted; computed dynamically from deadline_utc and status)
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    category_id TEXT REFERENCES categories(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'in_progress', 'completed')),
    priority TEXT NOT NULL DEFAULT 'medium' CHECK (priority IN ('low', 'medium', 'high', 'urgent')),
    planned_start_utc TEXT,
    planned_end_utc TEXT,
    deadline_utc TEXT,
    estimated_minutes INTEGER CHECK (estimated_minutes IS NULL OR estimated_minutes > 0),
    actual_minutes INTEGER NOT NULL DEFAULT 0 CHECK (actual_minutes >= 0),
    goal_id TEXT REFERENCES goals(id) ON DELETE SET NULL,
    project_id TEXT REFERENCES projects(id) ON DELETE SET NULL,
    parent_task_id TEXT REFERENCES tasks(id) ON DELETE CASCADE,
    energy_level TEXT CHECK (energy_level IS NULL OR energy_level IN ('low', 'medium', 'high')),
    is_archived INTEGER NOT NULL DEFAULT 0 CHECK (is_archived IN (0, 1)),
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);

-- 9. Subtasks
CREATE TABLE IF NOT EXISTS subtasks (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    is_completed INTEGER NOT NULL DEFAULT 0 CHECK (is_completed IN (0, 1)),
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);

-- 10. Task Dependencies
CREATE TABLE IF NOT EXISTS task_dependencies (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    depends_on_task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    dependency_type TEXT NOT NULL DEFAULT 'finish_to_start' CHECK (dependency_type IN ('finish_to_start')),
    created_at TEXT NOT NULL,
    UNIQUE (task_id, depends_on_task_id),
    CHECK (task_id != depends_on_task_id)
);

-- 11. Task <-> Tag link
CREATE TABLE IF NOT EXISTS task_tags (
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    tag_id TEXT NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (task_id, tag_id)
);

-- 12. Recurrence rules
CREATE TABLE IF NOT EXISTS recurrence_rules (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL UNIQUE REFERENCES tasks(id) ON DELETE CASCADE,
    frequency TEXT NOT NULL CHECK (frequency IN ('daily', 'weekly', 'monthly', 'yearly', 'interval_days', 'custom')),
    interval_value INTEGER NOT NULL DEFAULT 1 CHECK (interval_value >= 1),
    days_of_week_json TEXT NOT NULL DEFAULT '[]',
    day_of_month INTEGER CHECK (day_of_month IS NULL OR day_of_month BETWEEN 1 AND 31),
    month_of_year INTEGER CHECK (month_of_year IS NULL OR month_of_year BETWEEN 1 AND 12),
    custom_pattern_json TEXT NOT NULL DEFAULT '{}',
    max_occurrences INTEGER CHECK (max_occurrences IS NULL OR max_occurrences >= 1),
    end_date_utc TEXT,
    occurrences_created INTEGER NOT NULL DEFAULT 0,
    next_occurrence_utc TEXT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Supporting table: Independent execution history for recurring task occurrences
CREATE TABLE IF NOT EXISTS recurrence_occurrences (
    id TEXT PRIMARY KEY,
    recurrence_rule_id TEXT NOT NULL REFERENCES recurrence_rules(id) ON DELETE CASCADE,
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    occurrence_at_utc TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'completed', 'skipped')),
    completed_at_utc TEXT,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

-- 13. Actual time logs & timer sessions
CREATE TABLE IF NOT EXISTS task_time_logs (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    started_at_utc TEXT NOT NULL,
    ended_at_utc TEXT,
    duration_seconds INTEGER NOT NULL DEFAULT 0 CHECK (duration_seconds >= 0),
    is_manual INTEGER NOT NULL DEFAULT 0 CHECK (is_manual IN (0, 1)),
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Supporting table: Important task change audit trail
CREATE TABLE IF NOT EXISTS task_history (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    field_name TEXT NOT NULL,
    old_value TEXT,
    new_value TEXT,
    change_source TEXT NOT NULL DEFAULT 'user' CHECK (change_source IN ('user', 'scheduler', 'ai_approved', 'system')),
    changed_at TEXT NOT NULL
);

-- 14. Calendar Events
CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    category_id TEXT REFERENCES categories(id) ON DELETE SET NULL,
    start_at_utc TEXT NOT NULL,
    end_at_utc TEXT NOT NULL,
    all_day INTEGER NOT NULL DEFAULT 0 CHECK (all_day IN (0, 1)),
    is_fixed INTEGER NOT NULL DEFAULT 1 CHECK (is_fixed IN (0, 1)),
    location TEXT NOT NULL DEFAULT '',
    recurrence_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (end_at_utc >= start_at_utc)
);

-- 15. Reminders (multi-stage reminders for tasks, events, habits)
CREATE TABLE IF NOT EXISTS reminders (
    id TEXT PRIMARY KEY,
    entity_type TEXT NOT NULL DEFAULT 'task' CHECK (entity_type IN ('task', 'event', 'habit', 'review')),
    entity_id TEXT NOT NULL,
    task_id TEXT REFERENCES tasks(id) ON DELETE CASCADE,
    remind_at_utc TEXT NOT NULL,
    offset_minutes INTEGER,
    channel TEXT NOT NULL DEFAULT 'both' CHECK (channel IN ('in_app', 'windows', 'both')),
    sound_enabled INTEGER NOT NULL DEFAULT 1 CHECK (sound_enabled IN (0, 1)),
    is_sent INTEGER NOT NULL DEFAULT 0 CHECK (is_sent IN (0, 1)),
    sent_at_utc TEXT,
    is_dismissed INTEGER NOT NULL DEFAULT 0 CHECK (is_dismissed IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 16. Availability weekly rules (Busy, Reserved, Flexible)
CREATE TABLE IF NOT EXISTS availability_rules (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    day_of_week TEXT NOT NULL CHECK (
        day_of_week IN ('saturday', 'sunday', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday')
    ),
    start_time_local TEXT NOT NULL,
    end_time_local TEXT NOT NULL,
    availability_type TEXT NOT NULL CHECK (availability_type IN ('busy', 'reserved', 'flexible')),
    rule_kind TEXT NOT NULL DEFAULT 'work' CHECK (
        rule_kind IN ('work', 'university', 'sleep', 'rest', 'personal', 'other')
    ),
    allowed_category_id TEXT REFERENCES categories(id) ON DELETE SET NULL,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 17. Availability temporary exceptions (leave, holidays, one-off overrides)
CREATE TABLE IF NOT EXISTS availability_exceptions (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    exception_date_local TEXT NOT NULL,
    start_time_local TEXT NOT NULL,
    end_time_local TEXT NOT NULL,
    availability_type TEXT NOT NULL CHECK (availability_type IN ('busy', 'reserved', 'flexible')),
    allowed_category_id TEXT REFERENCES categories(id) ON DELETE SET NULL,
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 18. Time blocks (Calendar scheduling blocks)
CREATE TABLE IF NOT EXISTS time_blocks (
    id TEXT PRIMARY KEY,
    task_id TEXT REFERENCES tasks(id) ON DELETE CASCADE,
    event_id TEXT REFERENCES events(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    category_id TEXT REFERENCES categories(id) ON DELETE SET NULL,
    start_at_utc TEXT NOT NULL,
    end_at_utc TEXT NOT NULL,
    block_source TEXT NOT NULL DEFAULT 'manual' CHECK (block_source IN ('manual', 'scheduler', 'ai_approved')),
    is_locked INTEGER NOT NULL DEFAULT 0 CHECK (is_locked IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (end_at_utc > start_at_utc)
);

-- 19. Habits (Independent from tasks)
CREATE TABLE IF NOT EXISTS habits (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    category_id TEXT REFERENCES categories(id) ON DELETE SET NULL,
    habit_type TEXT NOT NULL CHECK (habit_type IN ('simple', 'quantified')),
    unit TEXT NOT NULL DEFAULT '',
    target_value REAL NOT NULL DEFAULT 1.0 CHECK (target_value > 0.0),
    frequency TEXT NOT NULL DEFAULT 'daily' CHECK (frequency IN ('daily', 'weekly')),
    target_days_per_week INTEGER NOT NULL DEFAULT 7 CHECK (target_days_per_week BETWEEN 1 AND 7),
    reminder_time_local TEXT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 20. Habit logs
CREATE TABLE IF NOT EXISTS habit_logs (
    id TEXT PRIMARY KEY,
    habit_id TEXT NOT NULL REFERENCES habits(id) ON DELETE CASCADE,
    log_date_local TEXT NOT NULL,
    logged_at_utc TEXT NOT NULL,
    completed INTEGER NOT NULL DEFAULT 1 CHECK (completed IN (0, 1)),
    value REAL NOT NULL DEFAULT 0.0 CHECK (value >= 0.0),
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (habit_id, log_date_local)
);

-- 21. Notes
CREATE TABLE IF NOT EXISTS notes (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    category_id TEXT REFERENCES categories(id) ON DELETE SET NULL,
    tags_json TEXT NOT NULL DEFAULT '[]',
    linked_task_id TEXT REFERENCES tasks(id) ON DELETE SET NULL,
    linked_project_id TEXT REFERENCES projects(id) ON DELETE SET NULL,
    linked_goal_id TEXT REFERENCES goals(id) ON DELETE SET NULL,
    linked_event_id TEXT REFERENCES events(id) ON DELETE SET NULL,
    is_pinned INTEGER NOT NULL DEFAULT 0 CHECK (is_pinned IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 22. Attachments
CREATE TABLE IF NOT EXISTS attachments (
    id TEXT PRIMARY KEY,
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL DEFAULT '',
    storage_mode TEXT NOT NULL DEFAULT 'managed' CHECK (storage_mode IN ('managed', 'linked')),
    file_path TEXT NOT NULL,
    mime_type TEXT NOT NULL DEFAULT 'application/octet-stream',
    file_size_bytes INTEGER NOT NULL DEFAULT 0 CHECK (file_size_bytes >= 0),
    sha256 TEXT NOT NULL DEFAULT '',
    entity_type TEXT NOT NULL CHECK (entity_type IN ('task', 'project', 'note', 'goal', 'inbox')),
    entity_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 23. Inbox quick-capture items
CREATE TABLE IF NOT EXISTS inbox_items (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    item_type TEXT NOT NULL DEFAULT 'note' CHECK (item_type IN ('task', 'note', 'idea', 'event', 'goal')),
    status TEXT NOT NULL DEFAULT 'unprocessed' CHECK (status IN ('unprocessed', 'converted', 'archived')),
    converted_entity_type TEXT,
    converted_entity_id TEXT,
    ai_suggested_category_id TEXT REFERENCES categories(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 24. AI personal profile & privacy permissions
CREATE TABLE IF NOT EXISTS ai_profiles (
    id TEXT PRIMARY KEY,
    long_term_goals_summary TEXT NOT NULL DEFAULT '',
    time_constraints_summary TEXT NOT NULL DEFAULT '',
    scheduling_preferences_json TEXT NOT NULL DEFAULT '{}',
    performance_patterns_json TEXT NOT NULL DEFAULT '{}',
    personal_priorities_json TEXT NOT NULL DEFAULT '{}',
    allowed_categories_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL
);

-- 25. AI request logs (privacy & usage tracking)
CREATE TABLE IF NOT EXISTS ai_requests (
    id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    action_type TEXT NOT NULL,
    prompt_summary TEXT NOT NULL DEFAULT '',
    sent_payload_preview_json TEXT NOT NULL DEFAULT '{}',
    response_summary TEXT NOT NULL DEFAULT '',
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    estimated_cost_usd REAL NOT NULL DEFAULT 0.0,
    status TEXT NOT NULL CHECK (status IN ('success', 'error', 'cancelled', 'offline')),
    error_message TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

-- 26. AI suggestions (confirmation-gated for sensitive mutations)
CREATE TABLE IF NOT EXISTS ai_suggestions (
    id TEXT PRIMARY KEY,
    suggestion_type TEXT NOT NULL,
    title TEXT NOT NULL,
    rationale TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL DEFAULT '{}',
    requires_confirmation INTEGER NOT NULL DEFAULT 1 CHECK (requires_confirmation IN (0, 1)),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected', 'applied')),
    created_at TEXT NOT NULL,
    resolved_at TEXT
);

-- 27. Friday Weekly Reviews
CREATE TABLE IF NOT EXISTS weekly_reviews (
    id TEXT PRIMARY KEY,
    week_start_local TEXT NOT NULL,
    week_end_local TEXT NOT NULL,
    current_step INTEGER NOT NULL DEFAULT 1 CHECK (current_step BETWEEN 1 AND 9),
    steps_data_json TEXT NOT NULL DEFAULT '{}',
    completed_tasks_count INTEGER NOT NULL DEFAULT 0,
    overdue_tasks_count INTEGER NOT NULL DEFAULT 0,
    summary_notes TEXT NOT NULL DEFAULT '',
    is_confirmed INTEGER NOT NULL DEFAULT 0 CHECK (is_confirmed IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    confirmed_at TEXT
);

-- 28. Non-competitive Motivation & Achievements
CREATE TABLE IF NOT EXISTS achievements (
    id TEXT PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'general',
    points INTEGER NOT NULL DEFAULT 0,
    level INTEGER NOT NULL DEFAULT 1,
    badge_icon TEXT NOT NULL DEFAULT 'award',
    unlocked_at TEXT,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

-- 29. Backup & Restore history
CREATE TABLE IF NOT EXISTS backup_history (
    id TEXT PRIMARY KEY,
    backup_type TEXT NOT NULL CHECK (backup_type IN ('manual', 'scheduled', 'pre_migration', 'pre_update')),
    destination_type TEXT NOT NULL CHECK (destination_type IN ('local', 'external', 'cloud')),
    file_path TEXT NOT NULL,
    size_bytes INTEGER NOT NULL DEFAULT 0,
    sha256 TEXT NOT NULL DEFAULT '',
    includes_attachments INTEGER NOT NULL DEFAULT 1 CHECK (includes_attachments IN (0, 1)),
    status TEXT NOT NULL CHECK (status IN ('success', 'failed', 'verified', 'restored')),
    error_message TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

-- Supporting table: Persistent notification queue for browser & Windows Companion
CREATE TABLE IF NOT EXISTS notifications_queue (
    id TEXT PRIMARY KEY,
    notification_type TEXT NOT NULL CHECK (
        notification_type IN ('task', 'event', 'habit', 'overdue', 'daily_summary', 'conflict', 'weekly_review', 'system')
    ),
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    entity_type TEXT,
    entity_id TEXT,
    scheduled_for_utc TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'delivered', 'read', 'dismissed')),
    delivered_via TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    delivered_at TEXT
);

-- Performance indexes for high-frequency lookups
CREATE INDEX IF NOT EXISTS idx_sessions_token ON sessions(token_hash);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id, revoked_at);
CREATE INDEX IF NOT EXISTS idx_tasks_status_deadline ON tasks(status, deadline_utc);
CREATE INDEX IF NOT EXISTS idx_tasks_category ON tasks(category_id);
CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project_id);
CREATE INDEX IF NOT EXISTS idx_tasks_goal ON tasks(goal_id);
CREATE INDEX IF NOT EXISTS idx_tasks_parent ON tasks(parent_task_id);
CREATE INDEX IF NOT EXISTS idx_tasks_planned ON tasks(planned_start_utc, planned_end_utc);
CREATE INDEX IF NOT EXISTS idx_subtasks_task ON subtasks(task_id);
CREATE INDEX IF NOT EXISTS idx_reminders_due ON reminders(is_sent, is_dismissed, remind_at_utc);
CREATE INDEX IF NOT EXISTS idx_time_logs_task ON task_time_logs(task_id, started_at_utc);
CREATE INDEX IF NOT EXISTS idx_task_history_task ON task_history(task_id, changed_at);
CREATE INDEX IF NOT EXISTS idx_events_range ON events(start_at_utc, end_at_utc);
CREATE INDEX IF NOT EXISTS idx_time_blocks_range ON time_blocks(start_at_utc, end_at_utc);
CREATE INDEX IF NOT EXISTS idx_time_blocks_task ON time_blocks(task_id);
CREATE INDEX IF NOT EXISTS idx_availability_day ON availability_rules(day_of_week, is_active);
CREATE INDEX IF NOT EXISTS idx_availability_exc_date ON availability_exceptions(exception_date_local);
CREATE INDEX IF NOT EXISTS idx_habit_logs_habit_date ON habit_logs(habit_id, log_date_local);
CREATE INDEX IF NOT EXISTS idx_notes_category ON notes(category_id);
CREATE INDEX IF NOT EXISTS idx_notes_links ON notes(linked_task_id, linked_project_id, linked_goal_id, linked_event_id);
CREATE INDEX IF NOT EXISTS idx_attachments_entity ON attachments(entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_inbox_status ON inbox_items(status, created_at);
CREATE INDEX IF NOT EXISTS idx_ai_requests_created ON ai_requests(created_at);
CREATE INDEX IF NOT EXISTS idx_ai_suggestions_status ON ai_suggestions(status, created_at);
CREATE INDEX IF NOT EXISTS idx_notifications_pending ON notifications_queue(status, scheduled_for_utc);
