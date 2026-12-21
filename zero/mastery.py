"""Предметное решение о mastered: проверка формы и запись одной строки темы.

Модуль проверяет машиночитаемую форму MASTERY_RESULT и согласованность с картой.
Предметное суждение о достаточности доказательств остается за предметным ментором.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
import difflib
import os
from pathlib import Path
import re
import tempfile

from .maps import SUBJECT_CODES, SUBJECT_MAPS, TOPIC_HEADER, TopicRow

REQUIRED_KEYS = (
    "subject",
    "topic_key",
    "level",
    "scope",
    "date",
    "decision",
    "direct_evidence",
    "independent_mode",
    "independent_result",
    "independent_evidence",
    "written_explanation",
    "limitations",
)
DECISIONS = {"mastered", "not_yet"}
INDEPENDENT_MODES = {"fresh_chat", "separate_controller"}
PASS_FAIL = {"pass", "fail"}
INITIAL_STATUSES = {"in_progress", "unverified"}
# Только эти свободные тексты попадают в evidence, поэтому им запрещены | и <br>.
EVIDENCE_TEXT_KEYS = ("direct_evidence", "independent_evidence", "limitations")
EVIDENCE_SEPARATOR = " ;; "
TOPIC_KEY_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
RESULT_LINE_RE = re.compile(r"([a-z_]+):[ \t]*(.*?)[ \t]*")
YAML_BLOCK_RE = re.compile(r"```yaml\s*\n(?P<body>.*?)\n```", re.DOTALL)
# Каноническим считается только заголовок второго уровня с номером и точным именем.
# Варианты вроде "## 99. Пример Таблица тем" или "## 7. Таблица тем и примеры" не подходят.
CANONICAL_TOPIC_HEADING_RE = re.compile(
    r"^##[ \t]+[0-9]+\.[ \t]+Таблица тем[ \t]*$", re.MULTILINE
)
CANONICAL_TOPIC_SECTION_RE = re.compile(
    r"^##[ \t]+[0-9]+\.[ \t]+Таблица тем[ \t]*\n(?P<body>.*?)(?=^##[ \t]|\Z)",
    re.MULTILINE | re.DOTALL,
)


@dataclass
class MasteryReport:
    values: dict[str, str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass
class MasteryPreview:
    report: MasteryReport
    changes: list[str] = field(default_factory=list)
    diff: str = ""
    updated_text: str = ""
    map_path: Path | None = None

    @property
    def ok(self) -> bool:
        return self.report.ok


def _extract_body(text: str, report: MasteryReport) -> str:
    blocks = list(YAML_BLOCK_RE.finditer(text))
    if not blocks:
        return text
    if len(blocks) != 1:
        report.errors.append("expected exactly one yaml block")
        return ""
    return blocks[0].group("body")


def _is_canonical_date(value: str) -> bool:
    # fromisoformat принимает и неканонические записи, поэтому сверяем обратно.
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return False
    return parsed.isoformat() == value


def _validate_value(key: str, value: str, report: MasteryReport) -> None:
    if key == "subject" and value not in SUBJECT_CODES:
        report.errors.append("invalid subject: expected PY, MATH, LIN, ENG or CS")
    elif key == "topic_key" and not TOPIC_KEY_RE.fullmatch(value):
        report.errors.append("invalid topic_key")
    elif key == "date" and not _is_canonical_date(value):
        report.errors.append("invalid date: expected YYYY-MM-DD")
    elif key == "decision" and value not in DECISIONS:
        report.errors.append("decision must be mastered or not_yet")
    elif key == "independent_mode" and value not in INDEPENDENT_MODES:
        report.errors.append(
            "independent_mode must be fresh_chat or separate_controller"
        )
    elif key == "independent_result" and value not in PASS_FAIL:
        report.errors.append("independent_result must be pass or fail")
    elif key == "written_explanation" and value not in PASS_FAIL:
        report.errors.append("written_explanation must be pass or fail")
    elif key in EVIDENCE_TEXT_KEYS:
        if "|" in value:
            report.errors.append(f"forbidden character | in {key}")
        if "<br>" in value:
            report.errors.append(f"forbidden <br> in {key}")


def _check_positive_decision(report: MasteryReport) -> None:
    values = report.values
    if values["decision"] != "mastered":
        return
    for key in ("independent_result", "written_explanation"):
        if values[key] != "pass":
            report.errors.append(f"mastered requires {key}: pass")
    for key in ("direct_evidence", "independent_evidence", "scope", "level"):
        if values[key] == "unknown":
            report.errors.append(f"mastered requires concrete {key}")


def parse_mastery_result(text: str) -> MasteryReport:
    report = MasteryReport()
    body = _extract_body(text, report)
    for raw_line in body.splitlines():
        if not raw_line.strip():
            continue
        if raw_line != raw_line.lstrip():
            report.errors.append(f"nested yaml is not supported: {raw_line.strip()}")
            continue
        line = raw_line.strip()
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
        if not value:
            report.errors.append(f"empty value: {key}")
            continue
        report.values[key] = value
        _validate_value(key, value, report)
    for key in REQUIRED_KEYS:
        if key not in report.values:
            report.errors.append(f"missing key: {key}")
    if all(key in report.values for key in REQUIRED_KEYS):
        _check_positive_decision(report)
    return report


def validate_mastery_file(path: Path) -> MasteryReport:
    return parse_mastery_result(path.read_text(encoding="utf-8"))


def format_mastery_report(report: MasteryReport) -> str:
    lines = [
        f"mastery_result: {'PASS' if report.ok else 'FAIL'}",
        f"errors: {len(report.errors)}",
    ]
    lines.extend(f"error: {error}" for error in report.errors)
    if report.ok:
        lines.append(f"subject: {report.values['subject']}")
        lines.append(f"topic_key: {report.values['topic_key']}")
        lines.append(f"decision: {report.values['decision']}")
        lines.append(f"date: {report.values['date']}")
        lines.append("write_performed: false")
    return "\n".join(lines)


def _split_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _find_canonical_topic_section(text: str) -> tuple[int, str, int, int]:
    # Возвращает число канонических заголовков, тело раздела и его границы.
    # Тело берется только из единственного строгого заголовка, поэтому ранние
    # похожие примеры в него не попадают.
    headings = list(CANONICAL_TOPIC_HEADING_RE.finditer(text))
    if len(headings) != 1:
        return len(headings), "", 0, 0
    match = CANONICAL_TOPIC_SECTION_RE.search(text)
    if match is None:
        return 1, "", len(text), len(text)
    return 1, match.group("body"), match.start("body"), match.end("body")


def _parse_canonical_rows(body: str) -> list[TopicRow]:
    rows: list[TopicRow] = []
    for line in body.splitlines():
        if not line.startswith("|"):
            continue
        cells = _split_row(line)
        is_separator = all(re.fullmatch(r"\s*-{3,}\s*", cell) for cell in cells)
        if cells == list(TOPIC_HEADER) or is_separator:
            continue
        if len(cells) != len(TOPIC_HEADER):
            continue
        rows.append(TopicRow(**dict(zip(TOPIC_HEADER, cells, strict=True))))
    return rows


def _mastery_evidence(values: dict[str, str]) -> str:
    # Детерминированная запись: только фактические значения результата.
    return (
        f"MASTERY_RESULT date={values['date']}; "
        f"independent_mode={values['independent_mode']}; "
        f"independent_result={values['independent_result']}; "
        f"written_explanation={values['written_explanation']}; "
        f"direct_evidence={values['direct_evidence']}; "
        f"independent_evidence={values['independent_evidence']}; "
        f"limitations={values['limitations']}"
    )


def _replace_topic_row_in_span(
    text: str,
    body_start: int,
    body_end: int,
    old_cells: list[str],
    new_cells: list[str],
) -> str:
    # Замена выполняется только внутри пролета канонического раздела Таблица тем.
    body = text[body_start:body_end]
    new_line = "| " + " | ".join(new_cells) + " |"
    replaced = 0
    lines: list[str] = []
    for line in body.splitlines(keepends=True):
        content = line.rstrip("\n")
        if content.startswith("|") and _split_row(content) == old_cells:
            lines.append(new_line + ("\n" if line.endswith("\n") else ""))
            replaced += 1
        else:
            lines.append(line)
    if replaced != 1:
        raise ValueError("expected exactly one topic row to replace")
    return text[:body_start] + "".join(lines) + text[body_end:]


def preview_mastery(root: Path, result_path: Path) -> MasteryPreview:
    report = validate_mastery_file(result_path)
    preview = MasteryPreview(report=report)
    if not report.ok:
        return preview

    values = report.values
    subject_name = SUBJECT_CODES[values["subject"]]
    map_path = root / "map_of_content" / SUBJECT_MAPS[subject_name]
    preview.map_path = map_path
    if not map_path.is_file():
        report.errors.append(f"subject map is missing: {map_path}")
        return preview
    original = map_path.read_text(encoding="utf-8")
    preview.updated_text = original

    count, body, body_start, body_end = _find_canonical_topic_section(original)
    if count == 0:
        report.errors.append("canonical topic table section is missing")
        return preview
    if count > 1:
        report.errors.append("more than one canonical topic table section")
        return preview

    rows = _parse_canonical_rows(body)
    matches = [row for row in rows if row.topic_key == values["topic_key"]]
    if not matches:
        report.errors.append(f"topic_key is not in topic table: {values['topic_key']}")
        return preview
    if len(matches) > 1:
        report.errors.append(
            f"duplicate topic_key in topic table: {values['topic_key']}"
        )
        return preview
    row = matches[0]
    if row.level != values["level"]:
        report.errors.append(
            f"level mismatch: result {values['level']} but map {row.level}"
        )
        return preview

    if values["decision"] == "not_yet":
        # Отрицательное заключение валидно, но карту не меняет.
        return preview

    if row.status == "mastered":
        report.errors.append(f"topic is already mastered: {row.topic_key}")
        return preview
    if row.status not in INITIAL_STATUSES:
        report.errors.append(f"cannot assign mastered from status: {row.status}")
        return preview
    if row.confirmed_date not in {"unknown", ""}:
        report.errors.append(f"confirmed_date is already filled: {row.confirmed_date}")
        return preview

    conclusion = _mastery_evidence(values)
    if row.evidence in {"unknown", ""}:
        new_evidence = conclusion
    else:
        new_evidence = row.evidence + EVIDENCE_SEPARATOR + conclusion
    old_cells = [getattr(row, name) for name in TOPIC_HEADER]
    new_cells = list(old_cells)
    new_cells[TOPIC_HEADER.index("status")] = "mastered"
    new_cells[TOPIC_HEADER.index("confirmed_date")] = values["date"]
    new_cells[TOPIC_HEADER.index("evidence")] = new_evidence
    updated = _replace_topic_row_in_span(
        original, body_start, body_end, old_cells, new_cells
    )

    preview.changes = [
        f"status: {row.status} -> mastered",
        f"confirmed_date: {row.confirmed_date} -> {values['date']}",
        f"evidence: {row.evidence} -> {new_evidence}",
    ]
    preview.updated_text = updated
    preview.diff = "".join(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            updated.splitlines(keepends=True),
            fromfile=str(map_path),
            tofile=str(map_path),
        )
    )
    return preview


def format_mastery_preview(preview: MasteryPreview) -> str:
    lines = [
        f"mastery_preview: {'PASS' if preview.ok else 'FAIL'}",
        f"errors: {len(preview.report.errors)}",
    ]
    lines.extend(f"error: {error}" for error in preview.report.errors)
    if preview.ok:
        lines.append(f"decision: {preview.report.values['decision']}")
        lines.append(f"changes: {len(preview.changes)}")
        lines.extend(f"change: {change}" for change in preview.changes)
        lines.append("write_performed: false")
        if preview.diff:
            lines.append("")
            lines.append(preview.diff.rstrip("\n"))
    return "\n".join(lines)


def apply_mastery(root: Path, result_path: Path) -> tuple[MasteryPreview, bool]:
    preview = preview_mastery(root, result_path)
    if not preview.ok or preview.map_path is None or not preview.changes:
        return preview, False
    temporary_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=preview.map_path.parent,
            prefix=".mastery-",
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


def format_mastery_apply(
    preview: MasteryPreview, write_requested: bool, write_performed: bool
) -> str:
    if not preview.ok:
        status = "FAIL"
    elif not write_requested:
        status = "PREVIEW"
    else:
        status = "PASS"
    lines = [
        f"mastery_apply: {status}",
        f"errors: {len(preview.report.errors)}",
    ]
    lines.extend(f"error: {error}" for error in preview.report.errors)
    if preview.ok:
        lines.append(f"decision: {preview.report.values['decision']}")
        lines.append(f"changes: {len(preview.changes)}")
        lines.extend(f"change: {change}" for change in preview.changes)
        if not write_requested and preview.changes:
            lines.append("confirmation_required: true")
    lines.append(f"write_performed: {'true' if write_performed else 'false'}")
    if preview.ok and not write_requested and preview.diff:
        lines.append("")
        lines.append(preview.diff.rstrip("\n"))
    return "\n".join(lines)
