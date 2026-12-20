"""Validation of machine-readable session results."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
import difflib
import os
from pathlib import Path
import re

from .maps import SUBJECT_CODES, SUBJECT_MAPS, replace_state_value

REQUIRED_KEYS = (
    "subject",
    "date",
    "duration_min",
    "artifact_id",
    "topic_key",
    "result",
    "evidence",
    "debt",
    "next_task",
    "recall_done",
)
OPTIONAL_KEYS = ("artifact_type", "well", "difficult", "change")
ALLOWED_KEYS = REQUIRED_KEYS + OPTIONAL_KEYS
ARTIFACT_TYPES = {"NOTE", "DRL", "UNT", "ADR", "EXM", "unknown"}
ARTIFACT_ID_RE = re.compile(r"[A-Z]{2,5}-(?:NOTE|DRL|UNT|ADR|EXM)-\d{3,}-[a-z0-9-]+")
TOPIC_KEY_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
YAML_BLOCK_RE = re.compile(r"```yaml\s*\n(?P<body>.*?)\n```", re.DOTALL)


@dataclass
class SessionReport:
    values: dict[str, str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass
class SessionPreview:
    report: SessionReport
    changes: list[str] = field(default_factory=list)
    diff: str = ""
    updated_text: str = ""
    map_path: Path | None = None

    @property
    def ok(self) -> bool:
        return self.report.ok


def _extract_body(text: str, report: SessionReport) -> str:
    blocks = list(YAML_BLOCK_RE.finditer(text))
    if not blocks:
        return text
    if len(blocks) != 1:
        report.errors.append("expected exactly one yaml block")
        return ""
    return blocks[0].group("body")


def _validate_value(key: str, value: str, report: SessionReport) -> None:
    if key == "subject" and not re.fullmatch(r"[A-Z]{2,5}", value):
        report.errors.append("invalid subject")
    elif key == "date":
        try:
            date.fromisoformat(value)
        except ValueError:
            report.errors.append("invalid date: expected YYYY-MM-DD")
    elif key == "duration_min" and value != "unknown":
        if not value.isdigit() or int(value) <= 0:
            report.errors.append(
                "invalid duration_min: expected positive integer or unknown"
            )
    elif (
        key == "artifact_id"
        and value != "unknown"
        and not ARTIFACT_ID_RE.fullmatch(value)
    ):
        report.errors.append("invalid artifact_id")
    elif key == "artifact_type" and value not in ARTIFACT_TYPES:
        report.errors.append("invalid artifact_type")
    elif (
        key == "topic_key" and value != "unknown" and not TOPIC_KEY_RE.fullmatch(value)
    ):
        report.errors.append("invalid topic_key")
    elif key == "recall_done" and value not in {"true", "false"}:
        report.errors.append("invalid recall_done: expected true or false")
    elif (
        key
        in {"result", "evidence", "debt", "next_task", "well", "difficult", "change"}
        and not value
    ):
        report.errors.append(f"empty value: {key}")


def parse_session_result(text: str) -> SessionReport:
    report = SessionReport()
    body = _extract_body(text, report)
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = re.fullmatch(r"([a-z_]+):[ \t]*(.*?)[ \t]*", line)
        if not match:
            report.errors.append(f"invalid line: {line}")
            continue
        key, value = match.groups()
        if key in report.values:
            report.errors.append(f"duplicate key: {key}")
            continue
        if key not in ALLOWED_KEYS:
            report.errors.append(f"unknown key: {key}")
            continue
        report.values[key] = value
        _validate_value(key, value, report)
    for key in REQUIRED_KEYS:
        if key not in report.values:
            report.errors.append(f"missing key: {key}")
    return report


def validate_session_file(path: Path) -> SessionReport:
    return parse_session_result(path.read_text(encoding="utf-8"))


def format_session_report(report: SessionReport) -> str:
    lines = [
        f"session_result: {'PASS' if report.ok else 'FAIL'}",
        f"errors: {len(report.errors)}",
    ]
    lines.extend(f"error: {error}" for error in report.errors)
    if report.ok:
        lines.append(f"subject: {report.values['subject']}")
        lines.append(f"date: {report.values['date']}")
        lines.append("write_performed: false")
    return "\n".join(lines)


def preview_session(root: Path, session_path: Path) -> SessionPreview:
    report = validate_session_file(session_path)
    preview = SessionPreview(report=report)
    if not report.ok:
        return preview

    subject_key = SUBJECT_CODES.get(report.values["subject"])
    if subject_key is None:
        report.errors.append(f"unsupported subject map: {report.values['subject']}")
        return preview
    map_path = root / "map_of_content" / SUBJECT_MAPS[subject_key]
    preview.map_path = map_path
    try:
        original = map_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        report.errors.append(f"subject map is missing: {map_path}")
        return preview

    updated = original
    preview.updated_text = original
    proposed = {
        "next_task": report.values["next_task"],
        "active_debt": report.values["debt"],
        # Дата фактической сессии из SESSION_RESULT, а не дата запуска команды.
        "last_confirmed_session": report.values["date"],
    }
    changes: list[str] = []
    for key, value in proposed.items():
        current = re.search(
            rf"^{re.escape(key)}:[ \t]*(.*?)[ \t]*$", updated, re.MULTILINE
        )
        if current is None:
            report.errors.append(f"missing state key in map: {key}")
            return preview
        old_value = current.group(1)
        if old_value != value:
            updated = replace_state_value(updated, key, value)
            changes.append(f"{key}: {old_value} -> {value}")

    preview.changes = changes
    preview.updated_text = updated
    if updated != original:
        preview.diff = "".join(
            difflib.unified_diff(
                original.splitlines(keepends=True),
                updated.splitlines(keepends=True),
                fromfile=str(map_path),
                tofile=str(map_path),
            )
        )
    return preview


def format_session_preview(preview: SessionPreview) -> str:
    lines = [
        f"session_preview: {'PASS' if preview.ok else 'FAIL'}",
        f"errors: {len(preview.report.errors)}",
    ]
    lines.extend(f"error: {error}" for error in preview.report.errors)
    if preview.ok:
        lines.append(f"changes: {len(preview.changes)}")
        lines.extend(f"change: {change}" for change in preview.changes)
        lines.append("write_performed: false")
        if preview.diff:
            lines.append("")
            lines.append(preview.diff.rstrip("\n"))
    return "\n".join(lines)


def _write_text_atomic(path: Path, text: str) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def apply_session(root: Path, session_path: Path) -> tuple[SessionPreview, bool]:
    preview = preview_session(root, session_path)
    if not preview.ok or preview.map_path is None or not preview.changes:
        return preview, False
    _write_text_atomic(preview.map_path, preview.updated_text)
    return preview, True


def format_session_apply(
    preview: SessionPreview, write_requested: bool, write_performed: bool
) -> str:
    if not preview.ok:
        status = "FAIL"
    elif not write_requested:
        status = "PREVIEW"
    else:
        status = "PASS"
    lines = [
        f"session_apply: {status}",
        f"errors: {len(preview.report.errors)}",
    ]
    lines.extend(f"error: {error}" for error in preview.report.errors)
    if preview.ok:
        lines.append(f"changes: {len(preview.changes)}")
        lines.extend(f"change: {change}" for change in preview.changes)
        if not write_requested:
            lines.append("confirmation_required: true")
    lines.append(f"write_performed: {'true' if write_performed else 'false'}")
    if preview.ok and not write_requested and preview.diff:
        lines.append("")
        lines.append(preview.diff.rstrip("\n"))
    return "\n".join(lines)
