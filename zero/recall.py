"""Чистое ядро повторений: расчет сроков, очередь и результаты.

Модуль не читает и не пишет файлы. Все данные приходят аргументами.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, timedelta

INTERVALS_DAYS = (1, 3, 7, 14, 30)

# Условные значения для сортировки. Даты в формате YYYY-MM-DD сравниваются
# как строки в том же порядке, что и по календарю.
OLDEST_DATE = ""
LATEST_DATE = "9999-12-31"


@dataclass(frozen=True)
class RecallItem:
    subject: str
    topic_key: str
    stage: int = 0
    last_recall: str = "unknown"
    next_recall: str = "unknown"
    failures: int = 0
    state: str = "schedule_unknown"
    confirmed_date: str = "unknown"


@dataclass(frozen=True)
class SubjectWindow:
    subject: str
    last_confirmed_session: str = "unknown"
    earliest_due_recall: str = "unknown"


def _shift_day(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def bootstrap_next_recall(item: RecallItem) -> RecallItem:
    """Назначить первый срок после подтвержденной даты, если срока еще нет."""
    if item.state == "needs_mentor":
        return item
    if item.next_recall != "unknown":
        return item
    if item.confirmed_date == "unknown":
        return item
    return replace(item, next_recall=_shift_day(item.confirmed_date, INTERVALS_DAYS[0]))


def is_recall_due(item: RecallItem, on_date: str) -> bool:
    """Проверить, наступил ли срок повторения на указанную дату."""
    if item.state == "needs_mentor":
        return False
    if item.next_recall == "unknown":
        return False
    return date.fromisoformat(item.next_recall) <= date.fromisoformat(on_date)


def build_due_queue(
    items: list[RecallItem], on_date: str, budget_min: int, item_min: int = 5
) -> list[RecallItem]:
    """Отобрать просроченные темы в пределах бюджета времени."""
    if budget_min < 0:
        raise ValueError("budget_min must not be negative")
    if item_min <= 0:
        raise ValueError("item_min must be positive")

    due = [item for item in items if is_recall_due(item, on_date)]
    due.sort(key=_queue_key)
    limit = budget_min // item_min
    return due[:limit]


def _queue_key(item: RecallItem) -> tuple[str, str, str, str]:
    # unknown в confirmed_date считается самым старым значением.
    if item.confirmed_date == "unknown":
        confirmed = OLDEST_DATE
    else:
        confirmed = item.confirmed_date
    return (item.next_recall, confirmed, item.subject, item.topic_key)


def apply_recall_outcome(item: RecallItem, outcome: str, on_date: str) -> RecallItem:
    """Обновить тему по результату повторения: pass, fail или skip."""
    if outcome not in {"pass", "fail", "skip"}:
        raise ValueError(f"unknown outcome: {outcome}")
    if outcome == "skip":
        return item

    if outcome == "pass":
        new_stage = min(item.stage + 1, len(INTERVALS_DAYS) - 1)
        return replace(
            item,
            stage=new_stage,
            failures=0,
            last_recall=on_date,
            next_recall=_shift_day(on_date, INTERVALS_DAYS[new_stage]),
            state="scheduled",
        )

    new_stage = max(item.stage - 1, 0)
    new_failures = item.failures + 1
    if new_failures >= 3:
        return replace(
            item,
            stage=new_stage,
            failures=new_failures,
            last_recall=on_date,
            next_recall="unknown",
            state="needs_mentor",
        )
    return replace(
        item,
        stage=new_stage,
        failures=new_failures,
        last_recall=on_date,
        next_recall=_shift_day(on_date, 1),
        state="scheduled",
    )


def select_next_subject(candidates: list[SubjectWindow]) -> SubjectWindow:
    """Выбрать предмет, который дольше всего не получал учебного окна."""
    if not candidates:
        raise ValueError("candidates must not be empty")
    return min(candidates, key=_subject_key)


def _subject_key(window: SubjectWindow) -> tuple[str, str, str]:
    # unknown в last_confirmed_session считается самым старым значением.
    if window.last_confirmed_session == "unknown":
        session = OLDEST_DATE
    else:
        session = window.last_confirmed_session
    # unknown в earliest_due_recall считается наименее срочным значением.
    if window.earliest_due_recall == "unknown":
        due = LATEST_DATE
    else:
        due = window.earliest_due_recall
    return (session, due, window.subject)
