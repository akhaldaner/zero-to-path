"""Составные сценарии zero поверх проверенного учебного ядра."""

from __future__ import annotations

from pathlib import Path

from .messages import START_COPY_INSTRUCTION, START_NEXT_STEP
from .plan import (
    StudyPlan,
    build_plan,
    mentor_text_lines,
    plan_summary_lines,
)

COPY_FENCE = "`" * 4


def build_start(
    root: Path,
    on_date: str,
    minutes: int,
    recall_minutes: int = 10,
    subject: str | None = None,
) -> StudyPlan:
    """Рассчитывает учебное окно через общее ядро без записи в карты."""
    return build_plan(
        root,
        on_date,
        minutes,
        recall_minutes=recall_minutes,
        subject=subject,
    )


def format_start(plan: StudyPlan) -> str:
    """Форматирует один терминальный блок для ручного копирования в чат."""
    lines = [
        "start: PASS",
        *plan_summary_lines(plan),
        "write_performed: false",
        "",
        START_COPY_INSTRUCTION,
        "",
        f"{COPY_FENCE}text",
        *mentor_text_lines(plan),
        COPY_FENCE,
        "",
        START_NEXT_STEP,
    ]
    return "\n".join(lines)
