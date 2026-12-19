"""Reading and auditing canonical subject maps."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
import re

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
SUBJECT_MAPS = {
    "python": "python_map_of_content.md",
    "math": "math_map_of_content.md",
    "linux": "linux_map_of_content.md",
    "english": "english_map_of_content.md",
    "cs": "cs_map_of_content.md",
}
SUBJECT_CODES = {
    "PY": "python",
    "MATH": "math",
    "LIN": "linux",
    "ENG": "english",
    "CS": "cs",
}
REQUIRED_DOCUMENTS = ("README.md", "CORE.md", "DECISIONS.md", "ROADMAP.md")
REQUIRED_SUBJECTS = ("python",)
VALID_STATUSES = {"in_progress", "unverified", "mastered"}
ARTIFACT_TYPES = {"NOTE", "DRL", "UNT", "ADR", "EXM"}
ARTIFACT_LINK_RE = re.compile(
    r"\[\[[A-Z]{2,5}-(?:NOTE|DRL|UNT|ADR|EXM)-\d{3,}-[a-z0-9-]+\]\]"
)
STATE_KEYS = (
    "current_level",
    "current_focus",
    "active_source",
    "source_location",
    "current_task",
    "next_task",
    "active_debt",
)
TOPIC_HEADER = (
    "topic_key",
    "topic",
    "level",
    "note_id",
    "practice_id",
    "exam_id",
    "status",
    "proposed_date",
    "confirmed_date",
    "evidence",
)


@dataclass(frozen=True)
class Issue:
    severity: str
    path: str
    message: str


@dataclass(frozen=True)
class TopicRow:
    topic_key: str
    topic: str
    level: str
    note_id: str
    practice_id: str
    exam_id: str
    status: str
    proposed_date: str
    confirmed_date: str
    evidence: str


@dataclass
class AuditReport:
    issues: list[Issue] = field(default_factory=list)
    topic_count: int = 0

    @property
    def errors(self) -> list[Issue]:
        return [issue for issue in self.issues if issue.severity == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [issue for issue in self.issues if issue.severity == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors


def _section(text: str, title_fragment: str) -> str:
    pattern = re.compile(
        rf"^##[^\n]*{re.escape(title_fragment)}[^\n]*\n(?P<body>.*?)(?=^##\s|\Z)",
        re.MULTILINE | re.DOTALL,
    )
    match = pattern.search(text)
    return match.group("body") if match else ""


def parse_current_state(text: str) -> dict[str, str]:
    body = _section(text, "Текущий уровень и фокус")
    state: dict[str, str] = {}
    for line in body.splitlines():
        match = re.match(r"^([a-z_]+):\s*(.*)$", line)
        if match:
            state[match.group(1)] = match.group(2).strip()
    return state


def _split_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def parse_topic_rows(text: str) -> list[TopicRow]:
    body = _section(text, "Таблица тем")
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


def duplicate_state_keys(text: str) -> list[str]:
    body = _section(text, "Текущий уровень и фокус")
    seen: set[str] = set()
    duplicates: list[str] = []
    for line in body.splitlines():
        match = re.match(r"^([a-z_]+):\s*(.*)$", line)
        if not match:
            continue
        key = match.group(1)
        if key in seen and key not in duplicates:
            duplicates.append(key)
        seen.add(key)
    return duplicates


def malformed_topic_table_lines(text: str) -> list[int]:
    lines = text.splitlines()
    in_table = False
    malformed: list[int] = []
    for line_number, line in enumerate(lines, start=1):
        if line.startswith("##"):
            in_table = "Таблица тем" in line
            continue
        if not in_table or not line.startswith("|"):
            continue
        cells = _split_row(line)
        is_separator = all(re.fullmatch(r"\s*-{3,}\s*", cell) for cell in cells)
        if cells == list(TOPIC_HEADER) or is_separator:
            continue
        if len(cells) != len(TOPIC_HEADER):
            malformed.append(line_number)
    return malformed


def _valid_date_or_unknown(value: str) -> bool:
    if value == "unknown":
        return True
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def audit_repository(root: Path = DEFAULT_ROOT) -> AuditReport:
    report = AuditReport()
    for name in REQUIRED_DOCUMENTS:
        if not (root / name).is_file():
            report.issues.append(Issue("error", name, "required document is missing"))

    for subject in REQUIRED_SUBJECTS:
        path = root / "map_of_content" / SUBJECT_MAPS[subject]
        if not path.is_file():
            report.issues.append(
                Issue("error", str(path), "required subject map is missing")
            )

    for path in sorted((root / "map_of_content").glob("*.md")):
        text = path.read_text(encoding="utf-8")
        relative = str(path.relative_to(root))
        state = parse_current_state(text)
        for key in STATE_KEYS:
            if key not in state:
                report.issues.append(
                    Issue("error", relative, f"missing state key: {key}")
                )
        for key in duplicate_state_keys(text):
            report.issues.append(
                Issue("error", relative, f"duplicate state key: {key}")
            )
        for line_number in malformed_topic_table_lines(text):
            report.issues.append(
                Issue("error", f"{relative}:{line_number}", "malformed topic table row")
            )
        for key in ("current_task", "next_task"):
            if state.get(key) == "unknown":
                report.issues.append(Issue("warning", relative, f"{key} is unknown"))
        for forbidden in ("Dispatcher_state", "MASTER_CONFIG"):
            if forbidden in text:
                report.issues.append(
                    Issue("error", relative, f"forbidden marker: {forbidden}")
                )
        for line_number, line in enumerate(text.splitlines(), start=1):
            if line.startswith("|") and "<br>" in line:
                report.issues.append(
                    Issue(
                        "error", f"{relative}:{line_number}", "HTML break in table row"
                    )
                )

        rows = parse_topic_rows(text)
        report.topic_count += len(rows)
        seen_keys: set[str] = set()
        for row in rows:
            location = f"{relative}:{row.topic_key or 'unknown'}"
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", row.topic_key):
                report.issues.append(Issue("error", location, "invalid topic_key"))
            if row.topic_key in seen_keys:
                report.issues.append(Issue("error", location, "duplicate topic_key"))
            seen_keys.add(row.topic_key)
            if row.status not in VALID_STATUSES:
                report.issues.append(
                    Issue("error", location, f"invalid status: {row.status}")
                )
            for field_name in ("note_id", "practice_id", "exam_id"):
                value = getattr(row, field_name)
                if value != "unknown" and not ARTIFACT_LINK_RE.fullmatch(value):
                    report.issues.append(
                        Issue("error", location, f"invalid {field_name}: {value}")
                    )
            for field_name in ("proposed_date", "confirmed_date"):
                if not _valid_date_or_unknown(getattr(row, field_name)):
                    report.issues.append(
                        Issue("error", location, f"invalid {field_name}")
                    )
            if row.status == "mastered":
                if row.confirmed_date == "unknown":
                    report.issues.append(
                        Issue("error", location, "mastered without confirmed_date")
                    )
                if row.evidence in {"", "unknown"}:
                    report.issues.append(
                        Issue("error", location, "mastered without evidence")
                    )
    return report


def format_audit(report: AuditReport) -> str:
    lines = [
        f"audit: {'PASS' if report.ok else 'FAIL'}",
        f"topics: {report.topic_count}",
        f"errors: {len(report.errors)}",
        f"warnings: {len(report.warnings)}",
    ]
    for issue in report.issues:
        lines.append(f"{issue.severity}: {issue.path}: {issue.message}")
    return "\n".join(lines)


def next_artifact_id(
    root: Path, subject: str, artifact_type: str, slug: str | None = None
) -> str:
    subject = subject.upper()
    artifact_type = artifact_type.upper()
    if artifact_type not in ARTIFACT_TYPES:
        raise ValueError(f"unsupported artifact type: {artifact_type}")
    if slug is not None and not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ValueError("slug must be lowercase kebab-case")
    pattern = re.compile(
        rf"\b{re.escape(subject)}-{re.escape(artifact_type)}-(\d{{3,}})(?:-[a-z0-9-]+)?\b"
    )
    sequences: list[int] = []
    map_paths = list((root / "map_of_content").glob("*.md"))
    artifact_paths = list((root / "artifacts").rglob("*.md"))
    for path in map_paths + artifact_paths:
        for match in pattern.finditer(path.read_text(encoding="utf-8")):
            sequences.append(int(match.group(1)))
    prefix = f"{subject}-{artifact_type}-{max(sequences, default=0) + 1:03d}"
    return f"{prefix}-{slug}" if slug else prefix


def replace_state_value(text: str, key: str, value: str) -> str:
    pattern = re.compile(rf"^({re.escape(key)}):[^\n]*$", re.MULTILINE)
    updated, count = pattern.subn(
        lambda match: f"{match.group(1)}: {value}", text, count=1
    )
    if count != 1:
        raise ValueError(f"cannot update state key: {key}")
    return updated


def format_subject_show(root: Path, subject: str) -> str:
    key = subject.lower()
    if key not in SUBJECT_MAPS:
        raise ValueError(f"unknown subject: {subject}")
    path = root / "map_of_content" / SUBJECT_MAPS[key]
    if not path.is_file():
        raise FileNotFoundError(path)
    text = path.read_text(encoding="utf-8")
    state = parse_current_state(text)
    rows = parse_topic_rows(text)
    mastered = sum(row.status == "mastered" for row in rows)
    labels = (
        ("Уровень", "current_level"),
        ("Фокус", "current_focus"),
        ("Источник", "active_source"),
        ("Раздел", "source_location"),
        ("Текущая задача", "current_task"),
        ("Следующая задача", "next_task"),
        ("Долг", "active_debt"),
    )
    lines = [key.capitalize()]
    lines.extend(f"{label}: {state.get(field, 'unknown')}" for label, field in labels)
    lines.append(f"Темы: {len(rows)}; mastered: {mastered}")
    if state.get("current_task") == "unknown":
        lines.append(
            "Требуется: определить текущую задачу с ментором, не выдумывая ее по источнику."
        )
    return "\n".join(lines)
