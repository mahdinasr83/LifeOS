"""AI Assistant service: vault-backed config, privacy context, offline resilience, and gated execution."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, time, timezone
from typing import Any

from backend.core.database import DatabaseManager, new_id, utc_now, utc_now_iso
from backend.core.exceptions import (
    ConflictError,
    LifeOSException,
    NotFoundError,
    ValidationError,
)
from backend.core.security import SecretVault
from backend.core.timezone import (
    DEFAULT_TIMEZONE,
    format_utc_iso,
    now_in_timezone,
    resolve_timezone,
)
from backend.modules.ai.context_builder import BuiltContext, build_ai_context
from backend.modules.ai.nl_parser import (
    parse_natural_language_locally,
    suggest_subtasks_offline,
)
from backend.modules.ai.providers import (
    DEFAULT_BASE_URLS,
    DEFAULT_MODELS,
    ProviderResult,
    invoke_llm_provider,
    validate_provider_base_url,
)
from backend.modules.ai.schemas import (
    AIApiKeyUpdateRequest,
    AIChatRequest,
    AIConfigUpdateRequest,
    AIDataScopes,
    AINLParseRequest,
    AIPreviewRequest,
    AIProfileUpdateRequest,
    AISuggestionDecisionRequest,
)
from backend.modules.analytics.service import AnalyticsService
from backend.modules.calendar.schemas import (
    ApprovedProposalItem,
    EventCreateRequest,
    RescheduleMissedRequest,
    ScheduleApplyRequest,
    ScheduleSuggestRequest,
)
from backend.modules.calendar.service import CalendarService
from backend.modules.goals.schemas import GoalUpdateRequest
from backend.modules.goals.service import GoalService
from backend.modules.notes.router import NoteCreateRequest, NoteService
from backend.modules.settings.schemas import SettingsPatchRequest
from backend.modules.settings.service import SettingsService
from backend.modules.tasks.repository import record_task_history
from backend.modules.tasks.schemas import (
    SubtaskCreateRequest,
    TaskCreateRequest,
    TaskUpdateRequest,
)
from backend.modules.tasks.service import TaskService

AI_API_KEY_SECRET_NAME = "ai_api_key"


def _mask_secret(secret: str | None) -> str:
    if not secret:
        return ""
    if len(secret) <= 8:
        return "****"
    return f"{secret[:3]}...{secret[-4:]}"


def _format_suggestion_row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "suggestion_type": row["suggestion_type"],
        "title": row["title"],
        "rationale": row["rationale"],
        "payload": json.loads(row["payload_json"] or "{}"),
        "requires_confirmation": bool(row["requires_confirmation"]),
        "status": row["status"],
        "created_at": row["created_at"],
        "resolved_at": row["resolved_at"],
    }


def _format_request_row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "provider": row["provider"],
        "model": row["model"],
        "action_type": row["action_type"],
        "prompt_summary": row["prompt_summary"],
        "sent_payload_preview": json.loads(row["sent_payload_preview_json"] or "{}"),
        "response_summary": row["response_summary"],
        "input_tokens": int(row["input_tokens"]),
        "output_tokens": int(row["output_tokens"]),
        "estimated_cost_usd": float(row["estimated_cost_usd"]),
        "status": row["status"],
        "error_message": row["error_message"],
        "created_at": row["created_at"],
    }


class AIService:
    """Coordinates privacy-aware AI assistance without ever putting API keys in DB or JS."""

    def __init__(
        self,
        db: DatabaseManager,
        vault: SecretVault,
        *,
        client_factory: Any | None = None,
    ) -> None:
        self.db = db
        self.vault = vault
        self.client_factory = client_factory

    def _safe_get_api_key(self) -> str | None:
        try:
            return self.vault.get_secret(AI_API_KEY_SECRET_NAME)
        except Exception:
            return None

    def _usage_counters(self, conn: sqlite3.Connection, tz_name: str) -> tuple[int, float]:
        local_now = now_in_timezone(tz_name)
        tz = resolve_timezone(tz_name)
        day_start = datetime.combine(local_now.date(), time.min, tzinfo=tz).astimezone(timezone.utc)
        month_start = datetime(
            local_now.year, local_now.month, 1, 0, 0, 0, tzinfo=tz
        ).astimezone(timezone.utc)

        daily_cnt = conn.execute(
            "SELECT COUNT(*) FROM ai_requests WHERE status = 'success' AND created_at >= ?;",
            (format_utc_iso(day_start),),
        ).fetchone()[0]
        monthly_cost = conn.execute(
            "SELECT COALESCE(SUM(estimated_cost_usd), 0.0) FROM ai_requests WHERE status = 'success' AND created_at >= ?;",
            (format_utc_iso(month_start),),
        ).fetchone()[0]
        return int(daily_cnt), round(float(monthly_cost), 6)

    def get_config(self) -> dict[str, Any]:
        all_settings = SettingsService(self.db).get_all()
        ai_cfg = dict(all_settings["ai"])
        tz_name = all_settings["general"]["timezone"]
        has_key = self.vault.has_secret(AI_API_KEY_SECRET_NAME)
        masked = _mask_secret(self._safe_get_api_key()) if has_key else ""
        with self.db.connection() as conn:
            daily_used, monthly_cost = self._usage_counters(conn, tz_name)

        return {
            **ai_cfg,
            "has_api_key": has_key,
            "api_key_masked": masked,
            "daily_requests_used": daily_used,
            "monthly_cost_usd": monthly_cost,
        }

    def update_config(self, payload: AIConfigUpdateRequest) -> dict[str, Any]:
        current_ai = SettingsService(self.db).get_all()["ai"]
        patch = payload.model_dump(exclude_none=True)

        next_provider = patch.get("provider", current_ai["provider"])
        if "provider" in patch and "base_url" not in patch:
            patch["base_url"] = DEFAULT_BASE_URLS.get(next_provider, "")
        if "provider" in patch and "model" not in patch:
            patch["model"] = DEFAULT_MODELS.get(next_provider, "")

        if "base_url" in patch:
            patch["base_url"] = validate_provider_base_url(next_provider, patch["base_url"])

        if "data_scopes" in patch:
            merged_scopes = dict(current_ai["data_scopes"])
            merged_scopes.update(patch["data_scopes"])
            patch["data_scopes"] = merged_scopes

        SettingsService(self.db).update_settings(SettingsPatchRequest(ai=patch))
        return self.get_config()

    def set_api_key(self, payload: AIApiKeyUpdateRequest) -> dict[str, Any]:
        self.vault.set_secret(AI_API_KEY_SECRET_NAME, payload.api_key)
        return self.get_config()

    def delete_api_key(self) -> dict[str, Any]:
        self.vault.delete_secret(AI_API_KEY_SECRET_NAME)
        return self.get_config()

    def get_profile(self) -> dict[str, Any]:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM ai_profiles WHERE id = 'default_ai_profile';"
            ).fetchone()
            cat_ids = [
                r["id"]
                for r in conn.execute("SELECT id FROM categories ORDER BY sort_order ASC;").fetchall()
            ]
        if row is None:
            now_iso = utc_now_iso()
            with self.db.transaction() as tx:
                tx.execute(
                    """
                    INSERT OR IGNORE INTO ai_profiles (
                        id, long_term_goals_summary, time_constraints_summary,
                        scheduling_preferences_json, performance_patterns_json,
                        personal_priorities_json, allowed_categories_json, updated_at
                    ) VALUES ('default_ai_profile', '', '', '{}', '{}', '{}', ?, ?);
                    """,
                    (json.dumps(cat_ids), now_iso),
                )
            with self.db.connection() as conn:
                row = conn.execute(
                    "SELECT * FROM ai_profiles WHERE id = 'default_ai_profile';"
                ).fetchone()

        return {
            "id": row["id"],
            "long_term_goals_summary": row["long_term_goals_summary"],
            "time_constraints_summary": row["time_constraints_summary"],
            "scheduling_preferences": json.loads(row["scheduling_preferences_json"] or "{}"),
            "performance_patterns": json.loads(row["performance_patterns_json"] or "{}"),
            "personal_priorities": json.loads(row["personal_priorities_json"] or "{}"),
            "allowed_categories": json.loads(row["allowed_categories_json"] or "[]"),
            "updated_at": row["updated_at"],
        }

    def update_profile(self, payload: AIProfileUpdateRequest) -> dict[str, Any]:
        current = self.get_profile()
        patch = payload.model_dump(exclude_none=True)
        now_iso = utc_now_iso()

        if "allowed_categories" in patch:
            with self.db.connection() as conn:
                valid_cats = {
                    r["id"] for r in conn.execute("SELECT id FROM categories;").fetchall()
                }
            unknown = [c for c in patch["allowed_categories"] if c not in valid_cats]
            if unknown:
                raise ValidationError(
                    f"Unknown category IDs in allowed_categories: {unknown}",
                    code="category_not_found",
                )

        merged = {
            "long_term_goals_summary": patch.get(
                "long_term_goals_summary", current["long_term_goals_summary"]
            ),
            "time_constraints_summary": patch.get(
                "time_constraints_summary", current["time_constraints_summary"]
            ),
            "scheduling_preferences": patch.get(
                "scheduling_preferences", current["scheduling_preferences"]
            ),
            "performance_patterns": patch.get(
                "performance_patterns", current["performance_patterns"]
            ),
            "personal_priorities": patch.get(
                "personal_priorities", current["personal_priorities"]
            ),
            "allowed_categories": patch.get(
                "allowed_categories", current["allowed_categories"]
            ),
        }

        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE ai_profiles SET
                    long_term_goals_summary = ?,
                    time_constraints_summary = ?,
                    scheduling_preferences_json = ?,
                    performance_patterns_json = ?,
                    personal_priorities_json = ?,
                    allowed_categories_json = ?,
                    updated_at = ?
                WHERE id = 'default_ai_profile';
                """,
                (
                    merged["long_term_goals_summary"].strip(),
                    merged["time_constraints_summary"].strip(),
                    json.dumps(merged["scheduling_preferences"], ensure_ascii=False),
                    json.dumps(merged["performance_patterns"], ensure_ascii=False),
                    json.dumps(merged["personal_priorities"], ensure_ascii=False),
                    json.dumps(merged["allowed_categories"], ensure_ascii=False),
                    now_iso,
                ),
            )
        return self.get_profile()

    def _build_context(
        self,
        *,
        action_type: str,
        task_id: str | None = None,
        target_date_local: str | None = None,
    ) -> BuiltContext:
        cfg = self.get_config()
        profile = self.get_profile()
        scopes = AIDataScopes(**cfg["data_scopes"])
        with self.db.connection() as conn:
            return build_ai_context(
                conn,
                action_type=action_type,
                allowed_categories=profile["allowed_categories"],
                scopes=scopes,
                task_id=task_id,
                target_date_local=target_date_local,
            )

    def preview_request(self, payload: AIPreviewRequest) -> dict[str, Any]:
        cfg = self.get_config()
        ctx = self._build_context(
            action_type=payload.action_type,
            task_id=payload.task_id,
            target_date_local=payload.target_date_local,
        )
        return {
            "enabled": cfg["enabled"],
            "provider": cfg["provider"],
            "model": cfg["model"],
            "action_type": payload.action_type,
            "user_message": payload.user_message,
            "allowed_categories": ctx.allowed_categories,
            "scopes_used": ctx.scopes_used,
            "estimated_input_tokens": ctx.estimated_input_tokens,
            "payload": ctx.payload,
        }

    def _check_budget_limits(self, cfg: dict[str, Any]) -> None:
        if cfg["daily_requests_used"] >= cfg["daily_request_limit"]:
            raise LifeOSException(
                "Daily AI request limit reached.",
                code="ai_quota_exceeded",
                status_code=429,
                details={
                    "daily_requests_used": cfg["daily_requests_used"],
                    "daily_request_limit": cfg["daily_request_limit"],
                },
            )
        if cfg["monthly_budget_usd"] > 0 and cfg["monthly_cost_usd"] >= cfg["monthly_budget_usd"]:
            raise LifeOSException(
                "Monthly AI estimated budget limit reached.",
                code="ai_budget_exceeded",
                status_code=429,
                details={
                    "monthly_cost_usd": cfg["monthly_cost_usd"],
                    "monthly_budget_usd": cfg["monthly_budget_usd"],
                },
            )

    def _record_request(
        self,
        *,
        provider: str,
        model: str,
        action_type: str,
        prompt_summary: str,
        sent_payload: dict[str, Any],
        response_summary: str,
        input_tokens: int,
        output_tokens: int,
        estimated_cost_usd: float,
        status: str,
        error_message: str = "",
    ) -> dict[str, Any]:
        req_id = new_id()
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO ai_requests (
                    id, provider, model, action_type, prompt_summary,
                    sent_payload_preview_json, response_summary,
                    input_tokens, output_tokens, estimated_cost_usd,
                    status, error_message, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    req_id,
                    provider,
                    model,
                    action_type,
                    prompt_summary[:300],
                    json.dumps(sent_payload, ensure_ascii=False),
                    response_summary[:1000],
                    input_tokens,
                    output_tokens,
                    estimated_cost_usd,
                    status,
                    error_message[:400],
                    now_iso,
                ),
            )
            row = conn.execute("SELECT * FROM ai_requests WHERE id = ?;", (req_id,)).fetchone()
            return _format_request_row(row)

    def _create_suggestion(
        self,
        *,
        suggestion_type: str,
        title: str,
        rationale: str,
        payload: dict[str, Any],
        requires_confirmation: bool = True,
    ) -> dict[str, Any]:
        sug_id = new_id()
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO ai_suggestions (
                    id, suggestion_type, title, rationale,
                    payload_json, requires_confirmation, status, created_at, resolved_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, NULL);
                """,
                (
                    sug_id,
                    suggestion_type,
                    title.strip()[:240],
                    rationale.strip()[:1000],
                    json.dumps(payload, ensure_ascii=False),
                    1 if requires_confirmation else 0,
                    now_iso,
                ),
            )
            row = conn.execute("SELECT * FROM ai_suggestions WHERE id = ?;", (sug_id,)).fetchone()
            return _format_suggestion_row(row)

    def _build_prompts(
        self,
        *,
        action_type: str,
        user_message: str,
        ctx: BuiltContext,
    ) -> tuple[str, str]:
        lang = ctx.payload.get("language", "fa")
        reply_lang_rule = (
            "Respond in clear Persian (Farsi) unless the user wrote in English."
            if lang == "fa"
            else "Respond in clear English unless the user wrote in Persian."
        )
        system_prompt = (
            "You are LifeOS Personal Management Assistant. "
            f"{reply_lang_rule} "
            "Never fabricate task or goal IDs; only reference IDs explicitly present in the provided JSON context. "
            "Important mutations MUST be proposed as confirmation-gated suggestions rather than assumed applied. "
            "When proposing changes, include a JSON block in your response formatted as:\n"
            '{"summary": "...", "suggestions": [{"suggestion_type": "create_task|create_event|create_note|create_subtasks|schedule_blocks|update_deadline", "title": "...", "rationale": "...", "payload": {...}}], "inbox_classifications": [{"inbox_id": "...", "category_id": "..."}]}\n'
            "Keep advice concise, realistic, and grounded in the user's constraints and energy level."
        )
        user_prompt = json.dumps(
            {
                "action_type": action_type,
                "user_message": user_message,
                "context": ctx.payload,
            },
            ensure_ascii=False,
        )
        return system_prompt, user_prompt

    def _offline_local_advisor(
        self,
        *,
        action_type: str,
        user_message: str,
        ctx: BuiltContext,
        reason: str,
    ) -> tuple[str, list[dict[str, Any]]]:
        """Deterministic offline fallback ensuring AI unavailability never breaks workflows."""
        lang = ctx.payload.get("language", "fa")
        tasks = ctx.payload.get("active_tasks", [])
        goals = ctx.payload.get("goals", [])
        projects = ctx.payload.get("projects", [])
        habits = ctx.payload.get("habits", [])
        created_suggestions: list[dict[str, Any]] = []

        if action_type == "reschedule_missed":
            plan = CalendarService(self.db).reschedule_missed(RescheduleMissedRequest(horizon_days=7))
            proposals = [
                p
                for p in plan["proposals"]
                if not p.get("category_id") or p["category_id"] in ctx.allowed_categories
            ]
            if proposals:
                sug = self._create_suggestion(
                    suggestion_type="schedule_blocks",
                    title=(
                        f"پیشنهاد جابه‌جایی {len(proposals)} تسک عقب‌افتاده"
                        if lang == "fa"
                        else f"Reschedule {len(proposals)} missed task(s)"
                    ),
                    rationale=(
                        "محاسبه خودکار بر اساس Availability و پیش‌نیازها (حالت محلی/آفلاین)."
                        if lang == "fa"
                        else "Computed deterministically respecting Availability & dependencies (local mode)."
                    ),
                    payload={
                        "proposals": [
                            {
                                "task_id": p["task_id"],
                                "start_at_utc": p["proposed_start_utc"],
                                "end_at_utc": p["proposed_end_utc"],
                                "title": p["task_title"],
                                "category_id": p.get("category_id"),
                            }
                            for p in proposals
                        ]
                    },
                )
                created_suggestions.append(sug)
            msg = (
                f"{reason} — {len(proposals)} پیشنهاد جابه‌جایی برای تأیید شما آماده شد."
                if lang == "fa"
                else f"{reason} — Prepared {len(proposals)} reschedule proposal(s) awaiting your approval."
            )
            return msg, created_suggestions

        if action_type == "daily_plan" or action_type == "weekly_plan":
            horizon = 1 if action_type == "daily_plan" else 7
            plan = CalendarService(self.db).suggest_schedule(ScheduleSuggestRequest(horizon_days=horizon))
            proposals = [
                p
                for p in plan["proposals"]
                if not p.get("category_id") or p["category_id"] in ctx.allowed_categories
            ]
            if proposals:
                sug = self._create_suggestion(
                    suggestion_type="schedule_blocks",
                    title=(
                        f"پیشنهاد زمان‌بندی {len(proposals)} تسک"
                        if lang == "fa"
                        else f"Proposed time blocks for {len(proposals)} task(s)"
                    ),
                    rationale=(
                        "برنامه‌ریزی قطعی بدون تداخل با ساعات مشغول و محدودیت‌ها."
                        if lang == "fa"
                        else "Deterministic conflict-free schedule proposal."
                    ),
                    payload={
                        "proposals": [
                            {
                                "task_id": p["task_id"],
                                "start_at_utc": p["proposed_start_utc"],
                                "end_at_utc": p["proposed_end_utc"],
                                "title": p["task_title"],
                                "category_id": p.get("category_id"),
                            }
                            for p in proposals
                        ]
                    },
                )
                created_suggestions.append(sug)
            msg = (
                f"{reason} — بر اساس موتور زمان‌بندی، {len(proposals)} بازه آزاد بدون تداخل برای تأیید پیشنهاد شد."
                if lang == "fa"
                else f"{reason} — Deterministic scheduler proposed {len(proposals)} conflict-free slot(s)."
            )
            return msg, created_suggestions

        if action_type == "task_breakdown" and ctx.payload.get("target_task"):
            target = ctx.payload["target_task"]
            steps = suggest_subtasks_offline(target["title"], target.get("description", ""), lang)
            sug = self._create_suggestion(
                suggestion_type="create_subtasks",
                title=(
                    f"خردکردن تسک «{target['title']}» به {len(steps)} زیرتسک"
                    if lang == "fa"
                    else f"Break down '{target['title']}' into {len(steps)} subtasks"
                ),
                rationale=(
                    "خردکردن تسک بزرگ به گام‌های قابل اجرا برای تأیید شما."
                    if lang == "fa"
                    else "Actionable breakdown ready for your confirmation."
                ),
                payload={"task_id": target["id"], "subtask_titles": steps},
            )
            created_suggestions.append(sug)
            return (
                (f"{reason} — {len(steps)} زیرتسک پیشنهادی آماده تأیید شد." if lang == "fa" else f"{reason} — Prepared {len(steps)} subtask suggestions."),
                created_suggestions,
            )

        if action_type == "detect_unrealistic":
            total_est = sum(int(t.get("estimated_minutes") or 30) for t in tasks)
            urgent_cnt = sum(1 for t in tasks if t.get("priority") in {"urgent", "high"})
            overloaded = total_est > 480
            if lang == "fa":
                msg = (
                    f"{reason} — مجموع زمان تخمینی تسک‌های باز: {total_est} دقیقه ({urgent_cnt} مورد فوری/مهم). "
                    + ("هشدار: بار کاری بیش از ظرفیت یک روز کاری (۸ ساعت) است." if overloaded else "حجم برنامه در محدوده متعادل قرار دارد.")
                )
            else:
                msg = (
                    f"{reason} — Open tasks total {total_est} min ({urgent_cnt} high/urgent). "
                    + ("Warning: workload exceeds an 8-hour daily capacity." if overloaded else "Workload looks realistic.")
                )
            return msg, []

        if action_type == "inbox_triage":
            items = ctx.payload.get("unprocessed_inbox", [])
            updated_cnt = 0
            with self.db.transaction() as conn:
                for it in items:
                    parsed = parse_natural_language_locally(
                        f"{it['title']} {it.get('content', '')}",
                        tz_name=ctx.payload.get("timezone", DEFAULT_TIMEZONE),
                    )
                    cat = parsed.get("category_id")
                    if cat and cat in ctx.allowed_categories:
                        conn.execute(
                            "UPDATE inbox_items SET ai_suggested_category_id = ? WHERE id = ?;",
                            (cat, it["id"]),
                        )
                        updated_cnt += 1
            msg = (
                f"{reason} — دسته‌بندی پیشنهادی برای {updated_cnt} مورد در Inbox ثبت شد."
                if lang == "fa"
                else f"{reason} — Suggested categories for {updated_cnt} unprocessed inbox item(s)."
            )
            return msg, []

        if action_type == "report":
            ov = AnalyticsService(self.db).get_overview(period="weekly")
            cur = ov["current"]
            msg = (
                f"{reason} — گزارش هفتگی محلی: {cur['completed_tasks_count']} تسک تکمیل‌شده، "
                f"{cur['overdue_tasks_count']} عقب‌افتاده، {cur['total_minutes_logged']} دقیقه ثبت‌شده."
                if lang == "fa"
                else f"{reason} — Local weekly summary: {cur['completed_tasks_count']} completed, "
                f"{cur['overdue_tasks_count']} overdue, {cur['total_minutes_logged']} logged minutes."
            )
            return msg, []

        if action_type in {"goals_analysis", "projects_analysis", "habits_analysis"}:
            if action_type == "goals_analysis":
                count_info = len(goals)
                label_fa, label_en = "هدف فعال", "active goal(s)"
            elif action_type == "projects_analysis":
                count_info = len(projects)
                label_fa, label_en = "پروژه فعال", "active project(s)"
            else:
                count_info = len(habits)
                label_fa, label_en = "عادت فعال", "active habit(s)"
            msg = (
                f"{reason} — تعداد {count_info} {label_fa} در دسته‌های مجاز شناسایی شد."
                if lang == "fa"
                else f"{reason} — Analyzed {count_info} {label_en} within permitted categories."
            )
            return msg, []

        # General offline chat summary
        msg = (
            f"{reason} — خلاصه وضعیت فعلی: {len(tasks)} تسک باز، {len(goals)} هدف فعال، {len(habits)} عادت. تمامی امکانات اصلی بدون نیاز به اینترنت فعال هستند."
            if lang == "fa"
            else f"{reason} — Current local summary: {len(tasks)} open task(s), {len(goals)} active goal(s), {len(habits)} habit(s). All core LifeOS features remain fully operational offline."
        )
        return msg, []

    def chat(self, payload: AIChatRequest) -> dict[str, Any]:
        cfg = self.get_config()
        ctx = self._build_context(
            action_type=payload.action_type,
            task_id=payload.task_id,
            target_date_local=payload.target_date_local,
        )
        prompt_summary = payload.message.strip() or f"[{payload.action_type}]"

        if not cfg["enabled"] or cfg["provider"] == "none":
            reason = (
                "دستیار AI ابری غیرفعال است (حالت مشاور محلی)"
                if ctx.payload.get("language", "fa") == "fa"
                else "External AI provider is disabled (Local advisor mode)"
            )
            reply, suggestions = self._offline_local_advisor(
                action_type=payload.action_type,
                user_message=payload.message,
                ctx=ctx,
                reason=reason,
            )
            req_log = self._record_request(
                provider=cfg["provider"],
                model=cfg["model"] or "local-advisor",
                action_type=payload.action_type,
                prompt_summary=prompt_summary,
                sent_payload=ctx.payload,
                response_summary=reply,
                input_tokens=0,
                output_tokens=0,
                estimated_cost_usd=0.0,
                status="offline",
                error_message="AI disabled or provider not configured.",
            )
            return {
                "reply": reply,
                "offline_fallback": True,
                "request": req_log,
                "created_suggestions": suggestions,
            }

        self._check_budget_limits(cfg)
        api_key = self._safe_get_api_key()
        system_prompt, user_prompt = self._build_prompts(
            action_type=payload.action_type,
            user_message=payload.message,
            ctx=ctx,
        )

        outcome: ProviderResult = invoke_llm_provider(
            provider=cfg["provider"],
            model=cfg["model"],
            base_url=cfg["base_url"],
            api_key=api_key,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            client_factory=self.client_factory,
        )

        if outcome.status != "success":
            reply, suggestions = self._offline_local_advisor(
                action_type=payload.action_type,
                user_message=payload.message,
                ctx=ctx,
                reason=(
                    "عدم دسترسی به سرویس AI؛ استفاده از مشاور محلی"
                    if ctx.payload.get("language", "fa") == "fa"
                    else "AI service unreachable; using offline local fallback"
                ),
            )
            req_log = self._record_request(
                provider=cfg["provider"],
                model=cfg["model"],
                action_type=payload.action_type,
                prompt_summary=prompt_summary,
                sent_payload=ctx.payload,
                response_summary=reply,
                input_tokens=outcome.input_tokens,
                output_tokens=outcome.output_tokens,
                estimated_cost_usd=outcome.estimated_cost_usd,
                status=outcome.status,
                error_message=outcome.error_message,
            )
            return {
                "reply": reply,
                "offline_fallback": True,
                "request": req_log,
                "created_suggestions": suggestions,
            }

        created_suggestions: list[dict[str, Any]] = []
        reply_text = outcome.reply_text
        if outcome.structured_json:
            reply_text = str(outcome.structured_json.get("summary") or outcome.reply_text)
            for item in outcome.structured_json.get("suggestions") or []:
                if not isinstance(item, dict) or not item.get("suggestion_type"):
                    continue
                created_suggestions.append(
                    self._create_suggestion(
                        suggestion_type=str(item["suggestion_type"]),
                        title=str(item.get("title") or item["suggestion_type"]),
                        rationale=str(item.get("rationale") or ""),
                        payload=dict(item.get("payload") or {}),
                        requires_confirmation=True,
                    )
                )
            # Low-risk inbox category suggestions can update ai_suggested_category_id automatically
            with self.db.transaction() as conn:
                for cls_item in outcome.structured_json.get("inbox_classifications") or []:
                    if not isinstance(cls_item, dict):
                        continue
                    inb_id = cls_item.get("inbox_id")
                    cat_id = cls_item.get("category_id")
                    if inb_id and cat_id and cat_id in ctx.allowed_categories:
                        conn.execute(
                            "UPDATE inbox_items SET ai_suggested_category_id = ? WHERE id = ?;",
                            (cat_id, inb_id),
                        )

        req_log = self._record_request(
            provider=cfg["provider"],
            model=cfg["model"],
            action_type=payload.action_type,
            prompt_summary=prompt_summary,
            sent_payload=ctx.payload,
            response_summary=reply_text,
            input_tokens=outcome.input_tokens,
            output_tokens=outcome.output_tokens,
            estimated_cost_usd=outcome.estimated_cost_usd,
            status="success",
        )
        return {
            "reply": reply_text,
            "offline_fallback": False,
            "request": req_log,
            "created_suggestions": created_suggestions,
        }

    def test_connection(self) -> dict[str, Any]:
        """Run a lightweight connectivity test against the configured AI provider & DPAPI key."""
        cfg = self.get_config()
        provider = cfg["provider"]
        model = cfg["model"] or DEFAULT_MODELS.get(provider, "")
        if provider == "none":
            return {
                "ok": False,
                "provider": provider,
                "model": model,
                "status": "offline",
                "reply": "",
                "error_message": "Select an AI provider (e.g. Google Gemini) first.",
            }

        api_key = self._safe_get_api_key()
        outcome = invoke_llm_provider(
            provider=provider,
            model=model,
            base_url=cfg["base_url"],
            api_key=api_key,
            system_prompt="Reply strictly with: OK",
            user_prompt="Connection check.",
            client_factory=self.client_factory,
        )
        self._record_request(
            provider=provider,
            model=model,
            action_type="chat",
            prompt_summary="[connection_test]",
            sent_payload={"connection_test": True},
            response_summary=outcome.reply_text or outcome.error_message,
            input_tokens=outcome.input_tokens,
            output_tokens=outcome.output_tokens,
            estimated_cost_usd=outcome.estimated_cost_usd,
            status=outcome.status,
            error_message=outcome.error_message,
        )
        return {
            "ok": outcome.status == "success",
            "provider": provider,
            "model": model,
            "status": outcome.status,
            "reply": outcome.reply_text,
            "error_message": outcome.error_message,
            "estimated_cost_usd": outcome.estimated_cost_usd,
        }

    def parse_natural_language(self, payload: AINLParseRequest) -> dict[str, Any]:
        """Parse FA/EN natural text into a confirmation-gated Task/Event/Note suggestion."""
        cfg = self.get_config()
        ctx = self._build_context(action_type="nl_parse")
        tz_name = ctx.payload.get("timezone", DEFAULT_TIMEZONE)
        lang = ctx.payload.get("language", "fa")

        parsed = parse_natural_language_locally(
            payload.text,
            target_hint=payload.target_hint,
            tz_name=tz_name,
        )
        used_offline = True

        # Optional LLM enhancement when enabled & configured
        if cfg["enabled"] and cfg["provider"] != "none":
            self._check_budget_limits(cfg)
            api_key = self._safe_get_api_key()
            sys_prompt = (
                "Convert the user's natural language into a single JSON object with keys: "
                "entity_type ('task'|'event'|'note'), title, category_id (from allowed_categories or null), "
                "priority ('low'|'medium'|'high'|'urgent'), estimated_minutes (int), deadline_utc (ISO UTC or null), "
                "start_at_utc (ISO UTC or null), end_at_utc (ISO UTC or null), description, content."
            )
            usr_prompt = json.dumps(
                {"text": payload.text, "target_hint": payload.target_hint, "context": ctx.payload},
                ensure_ascii=False,
            )
            outcome = invoke_llm_provider(
                provider=cfg["provider"],
                model=cfg["model"],
                base_url=cfg["base_url"],
                api_key=api_key,
                system_prompt=sys_prompt,
                user_prompt=usr_prompt,
                client_factory=self.client_factory,
            )
            self._record_request(
                provider=cfg["provider"],
                model=cfg["model"],
                action_type="nl_parse",
                prompt_summary=payload.text,
                sent_payload=ctx.payload,
                response_summary=outcome.reply_text or outcome.error_message,
                input_tokens=outcome.input_tokens,
                output_tokens=outcome.output_tokens,
                estimated_cost_usd=outcome.estimated_cost_usd,
                status=outcome.status,
                error_message=outcome.error_message,
            )
            if outcome.status == "success" and outcome.structured_json:
                llm_obj = outcome.structured_json
                if llm_obj.get("entity_type") in {"task", "event", "note"} and llm_obj.get("title"):
                    if llm_obj.get("category_id") not in ctx.allowed_categories:
                        llm_obj["category_id"] = None
                    parsed = llm_obj
                    used_offline = False

        entity_type = parsed["entity_type"]
        sug_type = f"create_{entity_type}"
        suggestion = self._create_suggestion(
            suggestion_type=sug_type,
            title=str(parsed.get("title") or payload.text),
            rationale=(
                "تبدیل متن طبیعی؛ نیازمند تأیید نهایی پیش از ثبت در سامانه."
                if lang == "fa"
                else "Natural-language draft awaiting your confirmation before saving."
            ),
            payload=parsed,
            requires_confirmation=True,
        )
        return {
            "parsed": parsed,
            "used_offline_parser": used_offline,
            "suggestion": suggestion,
        }

    def list_suggestions(self, *, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(max(1, min(200, limit)))
        with self.db.connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM ai_suggestions {where_sql} ORDER BY created_at DESC LIMIT ?;",
                tuple(params),
            ).fetchall()
            return [_format_suggestion_row(r) for r in rows]

    def reject_suggestion(self, suggestion_id: str) -> dict[str, Any]:
        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT * FROM ai_suggestions WHERE id = ?;", (suggestion_id,)
            ).fetchone()
            if row is None:
                raise NotFoundError("AI suggestion not found.", code="ai_suggestion_not_found")
            if row["status"] == "applied":
                raise ConflictError("Applied suggestions cannot be rejected.", code="already_applied")
            conn.execute(
                "UPDATE ai_suggestions SET status = 'rejected', resolved_at = ? WHERE id = ?;",
                (now_iso, suggestion_id),
            )
            updated = conn.execute(
                "SELECT * FROM ai_suggestions WHERE id = ?;", (suggestion_id,)
            ).fetchone()
            return _format_suggestion_row(updated)

    def approve_suggestion(
        self,
        suggestion_id: str,
        decision: AISuggestionDecisionRequest | None = None,
    ) -> dict[str, Any]:
        """Execute a user-confirmed AI suggestion safely via domain services."""
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM ai_suggestions WHERE id = ?;", (suggestion_id,)
            ).fetchone()
            if row is None:
                raise NotFoundError("AI suggestion not found.", code="ai_suggestion_not_found")
            if row["status"] != "pending":
                raise ConflictError(
                    f"Suggestion is already '{row['status']}'.",
                    code="suggestion_already_resolved",
                )

        payload = json.loads(row["payload_json"] or "{}")
        if decision and decision.edits:
            payload.update(decision.edits)

        sug_type = row["suggestion_type"]
        applied_result: Any

        if sug_type == "create_task":
            created = TaskService(self.db).create_task(
                TaskCreateRequest(
                    title=payload["title"],
                    description=payload.get("description", ""),
                    category_id=payload.get("category_id"),
                    priority=payload.get("priority", "medium"),
                    estimated_minutes=payload.get("estimated_minutes"),
                    deadline_utc=payload.get("deadline_utc"),
                    planned_start_utc=payload.get("planned_start_utc"),
                    planned_end_utc=payload.get("planned_end_utc"),
                )
            )
            with self.db.transaction() as conn:
                record_task_history(
                    conn,
                    task_id=created["id"],
                    field_name="created",
                    old_value=None,
                    new_value=created["title"],
                    change_source="ai_approved",
                )
            applied_result = created

        elif sug_type == "create_event":
            applied_result = CalendarService(self.db).create_event(
                EventCreateRequest(
                    title=payload["title"],
                    description=payload.get("description", ""),
                    category_id=payload.get("category_id"),
                    start_at_utc=payload["start_at_utc"],
                    end_at_utc=payload["end_at_utc"],
                    is_fixed=bool(payload.get("is_fixed", True)),
                )
            )

        elif sug_type == "create_note":
            applied_result = NoteService(self.db).create_note(
                NoteCreateRequest(
                    title=payload["title"],
                    content=payload.get("content", ""),
                    category_id=payload.get("category_id"),
                    tags=list(payload.get("tags") or []),
                )
            )

        elif sug_type == "create_subtasks":
            task_id = payload.get("task_id")
            titles = payload.get("subtask_titles") or []
            if not task_id or not titles:
                raise ValidationError("task_id and subtask_titles are required.", code="invalid_suggestion_payload")
            task_svc = TaskService(self.db)
            created_subs = [
                task_svc.create_subtask(
                    task_id,
                    SubtaskCreateRequest(title=str(st), sort_order=idx),
                )
                for idx, st in enumerate(titles, start=1)
            ]
            applied_result = {"task_id": task_id, "subtasks": created_subs}

        elif sug_type in {"schedule_blocks", "reschedule_task"}:
            raw_props = payload.get("proposals") or []
            items = [
                ApprovedProposalItem(
                    task_id=p["task_id"],
                    start_at_utc=p["start_at_utc"],
                    end_at_utc=p["end_at_utc"],
                    title=p.get("title"),
                    category_id=p.get("category_id"),
                )
                for p in raw_props
            ]
            applied_result = CalendarService(self.db).apply_schedule_proposals(
                ScheduleApplyRequest(proposals=items, source="ai_approved")
            )

        elif sug_type == "update_deadline":
            task_id = payload.get("task_id")
            if not task_id:
                raise ValidationError("task_id is required.", code="invalid_suggestion_payload")
            old_task = TaskService(self.db).get_task(task_id)
            updated = TaskService(self.db).update_task(
                task_id,
                TaskUpdateRequest(deadline_utc=payload.get("deadline_utc")),
            )
            with self.db.transaction() as conn:
                record_task_history(
                    conn,
                    task_id=task_id,
                    field_name="deadline_utc",
                    old_value=old_task.get("deadline_utc"),
                    new_value=updated.get("deadline_utc"),
                    change_source="ai_approved",
                )
            applied_result = updated

        elif sug_type == "update_goal":
            goal_id = payload.get("goal_id")
            if not goal_id:
                raise ValidationError("goal_id is required.", code="invalid_suggestion_payload")
            patch = {k: v for k, v in payload.items() if k != "goal_id"}
            applied_result = GoalService(self.db).update_goal(
                goal_id, GoalUpdateRequest(**patch)
            )

        else:
            applied_result = {"acknowledged": True, "payload": payload}

        now_iso = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE ai_suggestions
                SET payload_json = ?, status = 'applied', resolved_at = ?
                WHERE id = ?;
                """,
                (json.dumps(payload, ensure_ascii=False), now_iso, suggestion_id),
            )
            updated_row = conn.execute(
                "SELECT * FROM ai_suggestions WHERE id = ?;", (suggestion_id,)
            ).fetchone()

        return {
            "suggestion": _format_suggestion_row(updated_row),
            "applied_result": applied_result,
        }

    def list_history(self, *, limit: int = 50) -> dict[str, Any]:
        capped = max(1, min(200, limit))
        cfg = self.get_config()
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM ai_requests ORDER BY created_at DESC LIMIT ?;",
                (capped,),
            ).fetchall()
            totals = conn.execute(
                """
                SELECT COUNT(*) AS total_requests,
                       COALESCE(SUM(input_tokens), 0) AS total_input_tokens,
                       COALESCE(SUM(output_tokens), 0) AS total_output_tokens,
                       COALESCE(SUM(estimated_cost_usd), 0.0) AS total_cost_usd
                FROM ai_requests;
                """
            ).fetchone()
        return {
            "items": [_format_request_row(r) for r in rows],
            "summary": {
                "total_requests": int(totals["total_requests"]),
                "total_input_tokens": int(totals["total_input_tokens"]),
                "total_output_tokens": int(totals["total_output_tokens"]),
                "total_cost_usd": round(float(totals["total_cost_usd"]), 6),
                "daily_requests_used": cfg["daily_requests_used"],
                "daily_request_limit": cfg["daily_request_limit"],
                "monthly_cost_usd": cfg["monthly_cost_usd"],
                "monthly_budget_usd": cfg["monthly_budget_usd"],
            },
        }
