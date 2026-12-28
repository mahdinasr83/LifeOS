"""Isolated demo data helper ensuring sample records never enter the real user database."""

from __future__ import annotations

from datetime import timedelta

from backend.config import Settings
from backend.core.database import DatabaseManager, utc_now
from backend.core.exceptions import ValidationError
from backend.core.timezone import format_utc_iso
from backend.modules.goals.schemas import GoalCreateRequest, GoalMilestoneCreateInput
from backend.modules.goals.service import GoalService
from backend.modules.habits.schemas import HabitCreateRequest
from backend.modules.habits.service import HabitService
from backend.modules.inbox.router import InboxCreateRequest, InboxService
from backend.modules.notes.router import NoteCreateRequest, NoteService
from backend.modules.projects.schemas import ProjectCreateRequest
from backend.modules.projects.service import ProjectService
from backend.modules.tasks.schemas import TaskCreateRequest
from backend.modules.tasks.service import TaskService


def assert_demo_mode(settings: Settings) -> None:
    """Guard preventing demo seed scripts from writing into real user storage."""
    if not settings.demo_mode and settings.env != "test":
        raise ValidationError(
            "Sample data can only be loaded when LIFEOS_DEMO_MODE=true or inside test environments.",
            code="demo_mode_required",
        )


def load_demo_dataset(db: DatabaseManager, settings: Settings) -> dict[str, int]:
    """Populate an isolated demo workspace with realistic sample entities."""
    assert_demo_mode(settings)
    now = utc_now()

    goal = GoalService(db).create_goal(
        GoalCreateRequest(
            title="تسلط بر معماری سامانه‌های محلی",
            horizon="mid_term",
            category_id="cat_study",
            importance_weight=4,
            milestones=[
                GoalMilestoneCreateInput(title="طراحی لایه داده SQLite", weight=1.0),
                GoalMilestoneCreateInput(title="تست خودکار End-to-End", weight=2.0),
            ],
        )
    )
    proj = ProjectService(db).create_project(
        ProjectCreateRequest(
            name="پروژه آزمایشی LifeOS",
            mode="advanced",
            category_id="cat_projects",
            goal_id=goal["id"],
            priority="high",
        )
    )
    TaskService(db).create_task(
        TaskCreateRequest(
            title="مرور تسک‌های روز",
            category_id="cat_work",
            priority="high",
            estimated_minutes=30,
            deadline_utc=format_utc_iso(now + timedelta(hours=6)),
            goal_id=goal["id"],
            project_id=proj["id"],
            tag_names=["برنامه‌ریزی", "روزانه"],
        )
    )
    HabitService(db).create_habit(
        HabitCreateRequest(
            title="مطالعه روزانه",
            habit_type="quantified",
            unit="دقیقه",
            target_value=30,
            category_id="cat_personal",
        )
    )
    NoteService(db).create_note(
        NoteCreateRequest(
            title="یادداشت نمونه پروژه",
            content="این یادداشت در محیط آزمایشی جداگانه ایجاد شده است.",
            linked_project_id=proj["id"],
            linked_goal_id=goal["id"],
            tags=["دمو"],
        )
    )
    InboxService(db).create_item(
        InboxCreateRequest(title="ایده جدید برای بررسی آخر هفته", item_type="idea")
    )
    return {"goals": 1, "projects": 1, "tasks": 1, "habits": 1, "notes": 1, "inbox": 1}
