"""Планирование одного скользящего учебного окна.

Модуль только читает карты. Записи файлов, временных файлов, изменения карт
и сетевых операций здесь нет. Правила выбора предмета и расчета recall
берутся из готового ядра, своей логики расписания модуль не содержит.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .maps import SUBJECT_CODES, SUBJECT_MAPS, parse_current_state
from .recall import RecallItem, SubjectWindow, select_next_subject
from .recall_io import collect_recall_items, collect_recall_queue

ITEM_MIN = 5
UPCOMING_LIMIT = 5
UNKNOWN = "unknown"
NO_TASK_TEXT = "уточнить фактическую текущую задачу с ментором"


@dataclass(frozen=True)
class StudyPlan:
    on_date: str
    minutes: int
    recall_budget_min: int
    subject: str
    current_focus: str
    active_source: str
    source_location: str
    current_task: str
    next_task: str
    active_debt: str
    last_confirmed_session: str
    plan_task: str
    recall_queue: list[RecallItem]
    recall_status: str
    recall_used_min: int
    main_minutes: int
    upcoming_recall: list[RecallItem] = field(default_factory=list)
    upcoming_recall_total: int = 0


def _checked_date(on_date: str) -> str:
    # fromisoformat принимает и неканонические записи, поэтому сверяем обратно.
    try:
        parsed = date.fromisoformat(on_date)
    except ValueError:
        raise ValueError("date must be YYYY-MM-DD")
    if parsed.isoformat() != on_date:
        raise ValueError("date must be YYYY-MM-DD")
    return on_date


def _checked_minutes(minutes: int) -> int:
    if minutes <= 0:
        raise ValueError("minutes must be positive")
    return minutes


def _checked_recall_minutes(recall_minutes: int) -> int:
    if recall_minutes < 0:
        raise ValueError("recall_minutes must not be negative")
    return recall_minutes


def _checked_subject(subject: str | None) -> str | None:
    if subject is None:
        return None
    code = subject.strip().upper()
    if code not in SUBJECT_CODES:
        raise ValueError(f"unsupported subject: {subject}")
    return code


def _map_path(root: Path, code: str) -> Path:
    return root / "map_of_content" / SUBJECT_MAPS[SUBJECT_CODES[code]]


def _state_value(state: dict[str, str], key: str) -> str:
    value = state.get(key, "")
    if not value:
        return UNKNOWN
    return value


def _earliest_due(root: Path, code: str, on_date: str) -> str:
    # Бюджет в один слот дает первую тему отсортированной очереди.
    queue = collect_recall_queue(
        root, on_date, ITEM_MIN, subject=code, item_min=ITEM_MIN
    )
    if not queue:
        return UNKNOWN
    return queue[0].next_recall


def _upcoming_recalls(
    root: Path, code: str, on_date: str
) -> tuple[list[RecallItem], int]:
    future = [
        item
        for item in collect_recall_items(root, code)
        if item.state != "needs_mentor"
        and item.next_recall != UNKNOWN
        and item.next_recall > on_date
    ]
    future.sort(key=lambda item: (item.next_recall, item.topic_key))
    return future[:UPCOMING_LIMIT], len(future)


def _select_subject(root: Path, on_date: str, subject: str | None) -> str:
    if subject is not None:
        path = _map_path(root, subject)
        if not path.is_file():
            raise ValueError(f"subject map is missing: {path}")
        return subject

    windows: list[SubjectWindow] = []
    for code in SUBJECT_CODES:
        path = _map_path(root, code)
        if not path.is_file():
            continue
        state = parse_current_state(path.read_text(encoding="utf-8"))
        windows.append(
            SubjectWindow(
                subject=code,
                last_confirmed_session=_state_value(state, "last_confirmed_session"),
                earliest_due_recall=_earliest_due(root, code, on_date),
            )
        )
    if not windows:
        raise ValueError("no subject map is available")
    return select_next_subject(windows).subject


def build_plan(
    root: Path,
    on_date: str,
    minutes: int,
    recall_minutes: int = 10,
    subject: str | None = None,
) -> StudyPlan:
    on_date = _checked_date(on_date)
    minutes = _checked_minutes(minutes)
    recall_minutes = _checked_recall_minutes(recall_minutes)
    code = _select_subject(root, on_date, _checked_subject(subject))

    map_path = _map_path(root, code)
    state = parse_current_state(map_path.read_text(encoding="utf-8"))

    recall_budget_min = min(recall_minutes, minutes)
    recall_queue = collect_recall_queue(
        root, on_date, recall_budget_min, subject=code, item_min=ITEM_MIN
    )
    recall_used_min = len(recall_queue) * ITEM_MIN
    main_minutes = minutes - recall_used_min

    if recall_queue:
        recall_status = "selected"
    elif recall_budget_min < ITEM_MIN:
        recall_status = "budget_below_item"
    else:
        recall_status = "no_due"

    current_task = _state_value(state, "current_task")
    next_task = _state_value(state, "next_task")
    if current_task != UNKNOWN:
        plan_task = current_task
    elif next_task != UNKNOWN:
        plan_task = next_task
    else:
        plan_task = NO_TASK_TEXT

    upcoming_recall, upcoming_recall_total = _upcoming_recalls(
        root, code, on_date
    )

    return StudyPlan(
        on_date=on_date,
        minutes=minutes,
        recall_budget_min=recall_budget_min,
        subject=code,
        current_focus=_state_value(state, "current_focus"),
        active_source=_state_value(state, "active_source"),
        source_location=_state_value(state, "source_location"),
        current_task=current_task,
        next_task=next_task,
        active_debt=_state_value(state, "active_debt"),
        last_confirmed_session=_state_value(state, "last_confirmed_session"),
        plan_task=plan_task,
        recall_queue=recall_queue,
        recall_status=recall_status,
        recall_used_min=recall_used_min,
        main_minutes=main_minutes,
        upcoming_recall=upcoming_recall,
        upcoming_recall_total=upcoming_recall_total,
    )


def mentor_text_lines(plan: StudyPlan) -> list[str]:
    lines = [
        f"Предмет: {plan.subject} ({SUBJECT_CODES[plan.subject]}). Дата окна: {plan.on_date}.",
        f"Общий бюджет окна: {plan.minutes} минут. На recall разрешено: {plan.recall_budget_min} минут.",
        f"Фокус: {plan.current_focus}",
        f"Источник: {plan.active_source}",
        f"Раздел источника: {plan.source_location}",
        f"Текущая задача: {plan.current_task}",
        f"Следующая задача: {plan.next_task}",
        f"Активный долг: {plan.active_debt}",
        f"Последняя подтвержденная сессия: {plan.last_confirmed_session}",
        "Сначала я отвечаю по памяти. NOTE и конспекты не открывай до моего ответа.",
        "Не присваивай mastered и не подменяй фактические исходы задуманными.",
    ]

    if plan.recall_queue:
        lines.append(
            f"Recall в этом окне: {len(plan.recall_queue)} тем, по 5 минут на тему."
        )
        for number, item in enumerate(plan.recall_queue, start=1):
            lines.extend(
                (
                    f"{number}. Тема {item.topic_key}, срок {item.next_recall}, 5 минут.",
                    "   Дай два вопроса на воспроизведение механизма и одно небольшое применение в уже изученном scope.",
                    "   После моего ответа верни отдельный блок RECALL_RESULT с фактическими значениями. Напиши RECALL_RESULT отдельной строкой, затем один блок yaml. Допустимые значения в поле outcome: pass, fail или skip. В образце показан pass, подставь фактический:",
                    "RECALL_RESULT",
                    "```yaml",
                    f"subject: {plan.subject}",
                    f"topic_key: {item.topic_key}",
                    f"date: {plan.on_date}",
                    "outcome: pass",
                    "```",
                )
            )
    elif plan.recall_status == "budget_below_item":
        lines.append(
            "На recall выделено меньше одного слота в 5 минут, поэтому recall в этом окне не проводится."
        )
    else:
        lines.append("Due-тем на эту дату нет, recall в этом окне не проводится.")

    if plan.main_minutes > 0:
        lines.extend(
            (
                f"После recall основное окно: {plan.main_minutes} минут по задаче: {plan.plan_task}",
                "По итогу основного окна верни один честный SESSION_RESULT с фактическими результатами.",
                "Перед блоком напиши SESSION_RESULT отдельной строкой и оформи результат одним блоком yaml. Заполни все поля фактически, не оставляй unknown там, где результат уже известен:",
                "SESSION_RESULT",
                "```yaml",
                f"subject: {plan.subject}",
                f"date: {plan.on_date}",
                "duration_min: unknown",
                "artifact_id: unknown",
                "topic_key: unknown",
                "result: unknown",
                "evidence: unknown",
                "debt: none_recorded",
                "next_task: unknown",
                f"recall_done: {'true' if plan.recall_queue else 'false'}",
                "```",
            )
        )
    else:
        lines.extend(
            (
                "Все окно уходит на recall. Новую основную работу начинать нельзя.",
                f"Основная задача показана только как состояние: {plan.plan_task}",
                "SESSION_RESULT за основное окно не формируй.",
            )
        )
    return lines


def plan_summary_lines(plan: StudyPlan) -> list[str]:
    lines = [
        f"date: {plan.on_date}",
        f"minutes: {plan.minutes}",
        f"recall_budget_min: {plan.recall_budget_min}",
        f"recall_status: {plan.recall_status}",
        f"recall_selected: {len(plan.recall_queue)}",
        f"recall_used_min: {plan.recall_used_min}",
        f"main_minutes: {plan.main_minutes}",
        f"subject: {plan.subject}",
        f"current_focus: {plan.current_focus}",
        f"active_source: {plan.active_source}",
        f"source_location: {plan.source_location}",
        f"current_task: {plan.current_task}",
        f"next_task: {plan.next_task}",
        f"active_debt: {plan.active_debt}",
        f"last_confirmed_session: {plan.last_confirmed_session}",
        f"upcoming_recall_total: {plan.upcoming_recall_total}",
        "upcoming_recall:",
    ]
    if plan.upcoming_recall:
        lines.extend(
            f"- {item.topic_key} | next_recall={item.next_recall} | stage={item.stage}"
            for item in plan.upcoming_recall
        )
    else:
        lines.append("- none")
    return lines


def format_plan(plan: StudyPlan) -> str:
    lines = [
        "plan: PASS",
        *plan_summary_lines(plan),
        "write_performed: false",
        "",
        "mentor_text:",
        *mentor_text_lines(plan),
    ]
    return "\n".join(lines)