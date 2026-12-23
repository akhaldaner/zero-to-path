"""Reading, validating and applying recall changes to subject maps."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
import difflib
import os
from pathlib import Path
import re
import tempfile

from .maps import SUBJECT_CODES, SUBJECT_MAPS, parse_topic_rows
from .recall import (
    RecallItem,
    apply_recall_outcome,
    bootstrap_next_recall,
    build_due_queue,
)

REQUIRED_KEYS = ("subject", "topic_key", "date", "outcome")
OUTCOMES = {"pass", "fail", "skip"}
TOPIC_KEY_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
RESULT_LINE_RE = re.compile(r"([a-z_]+):[ \t]*(.*?)[ \t]*")
YAML_BLOCK_RE = re.compile(r"```yaml\s*\n(?P<body>.*?)\n```", re.DOTALL)
RECALL_HEADER = (
    "topic_key",
    "stage",
    "last_recall",
    "next_recall",
    "failures",
    "state",
)


@dataclass
class RecallResultReport:
    values: dict[str, str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass
class RecallPreview:
    report: RecallResultReport
    changes: list[str] = field(default_factory=list)
    diff: str = ""
    updated_text: str = ""
    map_path: Path | None = None

    @property
    def ok(self) -> bool:
        return self.report.ok


def _valid_iso_date(value: str) -> bool:
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _section(text: str, title_fragment: str) -> str:
    pattern = re.compile(
        rf"^##[^\n]*{re.escape(title_fragment)}[^\n]*\n(?P<body>.*?)(?=^##\s|\Z)",
        re.MULTILINE | re.DOTALL,
    )
    match = pattern.search(text)
    return match.group("body") if match else ""


def _split_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def parse_recall_items(
    text: str, subject: str, confirmed_dates: dict[str, str] | None = None
) -> tuple[list[RecallItem], list[str]]:
    body = _section(text, "Состояние повторений")
    errors: list[str] = []
    items: list[RecallItem] = []
    seen: set[str] = set()
    confirmed_dates = confirmed_dates or {}
    if not body:
        return [], ["recall section is missing"]

    header_found = False
    for line_number, line in enumerate(body.splitlines(), start=1):
        if not line.startswith("|"):
            continue
        cells = _split_row(line)
        is_separator = all(re.fullmatch(r"\s*-{3,}\s*", cell) for cell in cells)
        if cells == list(RECALL_HEADER):
            header_found = True
            continue
        if is_separator:
            continue
        if len(cells) != len(RECALL_HEADER):
            errors.append(f"malformed recall row at line {line_number}")
            continue
        topic_key, stage_text, last_recall, next_recall, failures_text, state = cells
        if not TOPIC_KEY_RE.fullmatch(topic_key):
            errors.append(f"invalid recall topic_key: {topic_key}")
            continue
        if topic_key in seen:
            errors.append(f"duplicate recall topic_key: {topic_key}")
            continue
        seen.add(topic_key)
        if (
            stage_text != "unknown" and not stage_text.isdigit()
        ) or not failures_text.isdigit():
            errors.append(f"invalid recall stage or failures: {topic_key}")
            continue
        for field_name, value in (
            ("last_recall", last_recall),
            ("next_recall", next_recall),
        ):
            if value != "unknown" and not _valid_iso_date(value):
                errors.append(f"invalid recall {field_name}: {topic_key}")
        if not state:
            errors.append(f"empty recall state: {topic_key}")
        items.append(
            RecallItem(
                subject=subject,
                topic_key=topic_key,
                stage=0 if stage_text == "unknown" else int(stage_text),
                last_recall=last_recall,
                next_recall=next_recall,
                failures=int(failures_text),
                state=state,
                confirmed_date=confirmed_dates.get(topic_key, "unknown"),
            )
        )
    if not header_found:
        errors.append("recall table header is missing")
    return (items if not errors else []), errors


def parse_recall_result(text: str) -> RecallResultReport:
    report = RecallResultReport()
    blocks = list(YAML_BLOCK_RE.finditer(text))
    if len(blocks) > 1:
        report.errors.append("expected at most one yaml block")
        return report
    body = blocks[0].group("body") if blocks else text
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = RESULT_LINE_RE.fullmatch(line)
        if not match:
            report.errors.append(f"invalid line: {line}")
            continue
        key, value = match.groups()
        if key in report.values:
            report.errors.append(f"duplicate key: {key}")
            continue
        if key not in REQUIRED_KEYS:
            report.errors.append(f"unknown key: {key}")
            continue
        report.values[key] = value
    for key in REQUIRED_KEYS:
        if key not in report.values:
            report.errors.append(f"missing key: {key}")
    values = report.values
    if "subject" in values and values["subject"] not in SUBJECT_CODES:
        report.errors.append(f"unsupported subject: {values['subject']}")
    if "topic_key" in values and not TOPIC_KEY_RE.fullmatch(values["topic_key"]):
        report.errors.append("invalid topic_key")
    if "date" in values and not _valid_iso_date(values["date"]):
        report.errors.append("invalid date: expected YYYY-MM-DD")
    if "outcome" in values and values["outcome"] not in OUTCOMES:
        report.errors.append("outcome must be pass, fail or skip")
    return report


def _map_path(root: Path, subject: str) -> Path:
    subject_name = SUBJECT_CODES.get(subject)
    if subject_name is None:
        raise ValueError(f"unsupported subject: {subject}")
    return root / "map_of_content" / SUBJECT_MAPS[subject_name]


def _replace_recall_row(text: str, item: RecallItem) -> str:
    body = _section(text, "Состояние повторений")
    new_line = (
        f"| {item.topic_key} | {item.stage} | {item.last_recall} | "
        f"{item.next_recall} | {item.failures} | {item.state} |"
    )
    matches = [
        line
        for line in body.splitlines()
        if line.startswith("|")
        and len(_split_row(line)) == 6
        and _split_row(line)[0] == item.topic_key
    ]
    if len(matches) != 1:
        raise ValueError(f"expected one recall row for topic_key: {item.topic_key}")
    old_line = matches[0]
    pattern = re.compile(rf"^{re.escape(old_line)}$", re.MULTILINE)
    updated, count = pattern.subn(new_line, text, count=1)
    if count != 1:
        raise ValueError(f"cannot replace recall row: {item.topic_key}")
    return updated


def preview_recall_text(
    report: RecallResultReport, map_path: Path, text: str
) -> RecallPreview:
    """Строит preview recall по уже прочитанному тексту карты."""
    preview = RecallPreview(report=report)
    if not report.ok:
        return preview

    values = report.values
    if not map_path.is_file():
        report.errors.append(f"subject map is missing: {map_path}")
        return preview
    topic_dates = {row.topic_key: row.confirmed_date for row in parse_topic_rows(text)}
    items, errors = parse_recall_items(text, values["subject"], topic_dates)
    if errors:
        report.errors.extend(errors)
        return preview
    item = next(
        (
            candidate
            for candidate in items
            if candidate.topic_key == values["topic_key"]
        ),
        None,
    )
    if item is None:
        report.errors.append(f"topic_key is not in recall table: {values['topic_key']}")
        return preview

    updated = apply_recall_outcome(item, values["outcome"], values["date"])
    field_names = ("stage", "last_recall", "next_recall", "failures", "state")
    changes = [
        f"{name}: {getattr(item, name)} -> {getattr(updated, name)}"
        for name in field_names
        if getattr(item, name) != getattr(updated, name)
    ]
    updated_text = _replace_recall_row(text, updated)
    diff = "".join(
        difflib.unified_diff(
            text.splitlines(keepends=True),
            updated_text.splitlines(keepends=True),
            fromfile=str(map_path),
            tofile=str(map_path),
        )
    )
    preview.changes = changes
    preview.diff = diff
    preview.updated_text = updated_text
    preview.map_path = map_path
    return preview


def preview_recall(root: Path, result_path: Path) -> RecallPreview:
    report = parse_recall_result(result_path.read_text(encoding="utf-8"))
    if not report.ok:
        return RecallPreview(report=report)
    map_path = _map_path(root, report.values["subject"])
    text = (
        map_path.read_text(encoding="utf-8")
        if map_path.is_file()
        else ""
    )
    return preview_recall_text(report, map_path, text)


def apply_recall(root: Path, result_path: Path) -> tuple[RecallPreview, bool]:
    preview = preview_recall(root, result_path)
    if not preview.ok or not preview.diff or preview.map_path is None:
        return preview, False
    temporary_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=preview.map_path.parent,
            prefix=".recall-",
            suffix=".tmp",
            delete=False,
        ) as handle:
            handle.write(preview.updated_text)
            temporary_name = handle.name
        os.replace(temporary_name, preview.map_path)
        temporary_name = None
    finally:
        if temporary_name is not None:
            Path(temporary_name).unlink(missing_ok=True)
    return preview, True


def format_recall_result_report(report: RecallResultReport) -> str:
    lines = [
        f"recall_result: {'PASS' if report.ok else 'FAIL'}",
        f"errors: {len(report.errors)}",
    ]
    lines.extend(f"error: {error}" for error in report.errors)
    return "\n".join(lines)


def format_recall_preview(preview: RecallPreview) -> str:
    lines = [
        f"preview-recall: {'PASS' if preview.ok else 'FAIL'}",
        f"errors: {len(preview.report.errors)}",
        f"changes: {len(preview.changes)}",
    ]
    lines.extend(f"error: {error}" for error in preview.report.errors)
    lines.extend(f"change: {change}" for change in preview.changes)
    if preview.diff:
        lines.extend(("", preview.diff.rstrip("\n")))
    lines.append("write_performed: false")
    return "\n".join(lines)


def format_recall_apply(
    preview: RecallPreview, write_requested: bool, write_performed: bool
) -> str:
    mode = "APPLY" if write_requested else "PREVIEW"
    base = format_recall_preview(preview)
    lines = base.splitlines()
    lines[0] = f"{mode}: {'PASS' if preview.ok else 'FAIL'}"
    lines[-1] = f"write_performed: {'true' if write_performed else 'false'}"
    return "\n".join(lines)


def collect_recall_items(
    root: Path, subject: str | None = None
) -> list[RecallItem]:
    """Читает темы повторения и заполняет стартовый срок из confirmed_date."""
    codes = [subject] if subject is not None else list(SUBJECT_CODES)
    items: list[RecallItem] = []
    for code in codes:
        map_path = _map_path(root, code)
        if not map_path.is_file():
            if subject is not None:
                raise ValueError(f"subject map is missing: {map_path}")
            continue
        text = map_path.read_text(encoding="utf-8")
        topic_dates = {
            row.topic_key: row.confirmed_date for row in parse_topic_rows(text)
        }
        parsed, errors = parse_recall_items(text, code, topic_dates)
        if errors:
            raise ValueError(f"invalid recall table in {map_path}: {'; '.join(errors)}")
        items.extend(bootstrap_next_recall(item) for item in parsed)
    return items


def collect_recall_queue(
    root: Path,
    on_date: str,
    budget_min: int,
    subject: str | None = None,
    item_min: int = 5,
) -> list[RecallItem]:
    if not _valid_iso_date(on_date):
        raise ValueError("date must be YYYY-MM-DD")
    items = collect_recall_items(root, subject)
    return build_due_queue(items, on_date, budget_min, item_min)


def format_recall_queue(queue: list[RecallItem], on_date: str, budget_min: int) -> str:
    lines = [
        f"recall date: {on_date}",
        f"budget_min: {budget_min}",
        f"selected: {len(queue)}",
    ]
    for index, item in enumerate(queue, start=1):
        lines.extend(
            (
                f"{index}. {item.subject} {item.topic_key} | next_recall={item.next_recall} | stage={item.stage}",
                "   Правило: сначала закрой NOTE и ответь по памяти, потом сверяйся.",
                f"   Задание: объясни письменно механизм {item.topic_key} и реши один новый небольшой пример в его scope.",
                f"   Текст для профильного чата: Проведи recall темы {item.topic_key} ({item.subject}). Не открывай NOTE до моего ответа. Дай два вопроса на воспроизведение механизма и одно задание применения в уже изученном scope. Максимум 5 минут. Проверь ответ по конкретным критериям и в конце верни один блок RECALL_RESULT с subject={item.subject}, topic_key={item.topic_key}, date={on_date} и outcome=pass, fail или skip.",
            )
        )
    if not queue:
        lines.append(
            "На выбранный бюджет due-тем нет. Новая нагрузка автоматически не добавляется."
        )
    return "\n".join(lines)
