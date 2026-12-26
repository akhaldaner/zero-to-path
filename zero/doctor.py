"""Проверка окружения и целостности данных zero (только чтение, без print/input)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import sys

from .maps import REQUIRED_DOCUMENTS, SUBJECT_MAPS, Issue, audit_repository
from .messages import (
    DOCTOR_AUDIT_BAD_ROW, DOCTOR_AUDIT_BR, DOCTOR_AUDIT_CRASH, DOCTOR_AUDIT_DUP_KEY,
    DOCTOR_AUDIT_DUP_TOPIC, DOCTOR_AUDIT_FIELD, DOCTOR_AUDIT_FORBIDDEN, DOCTOR_AUDIT_MASTERED_DATE,
    DOCTOR_AUDIT_MASTERED_EV, DOCTOR_AUDIT_MISSING_DOC, DOCTOR_AUDIT_MISSING_KEY,
    DOCTOR_AUDIT_MISSING_MAP, DOCTOR_AUDIT_OK, DOCTOR_AUDIT_OTHER, DOCTOR_AUDIT_STATUS,
    DOCTOR_AUDIT_TOPIC_KEY, DOCTOR_CHECK_FAIL_MARK, DOCTOR_CHECK_OK_MARK, DOCTOR_DOCS_MISSING,
    DOCTOR_DOCS_OK, DOCTOR_FOOTER_FIX, DOCTOR_FOOTER_NEXT, DOCTOR_GITIGNORE_FAIL, DOCTOR_GITIGNORE_OK,
    DOCTOR_HEADER_FAIL, DOCTOR_HEADER_PASS, DOCTOR_MAPS_MISSING, DOCTOR_MAPS_OK,
    DOCTOR_MODULES_MISSING, DOCTOR_MODULES_OK, DOCTOR_MORE_ISSUES, DOCTOR_PYTHON_FAIL,
    DOCTOR_PYTHON_OK, DOCTOR_SUM_AUDIT, DOCTOR_SUM_DOCS, DOCTOR_SUM_GITIGNORE, DOCTOR_SUM_MAPS,
    DOCTOR_SUM_MODULES, DOCTOR_SUM_PYTHON, DOCTOR_WARN_OTHER, DOCTOR_WARN_UNKNOWN,
    DOCTOR_WARNINGS_LABEL, DOCTOR_WARNING_LINE, DOCTOR_WRITE_LINE,
)

LOCAL_GITIGNORE_RULES = {"/.local/", ".local/", "/.local", ".local"}
CORE_MODULES = ("cli.py", "doctor.py", "journal.py", "menu.py", "messages.py", "workflows.py")


@dataclass(frozen=True)
class DoctorCheck:
    name: str
    ok: bool
    summary: str
    detail: str


@dataclass
class DoctorReport:
    checks: list[DoctorCheck] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    topic_count: int = 0

    @property
    def ok(self) -> bool:
        return bool(self.checks) and all(item.ok for item in self.checks)


def _translate_issue_message(message: str) -> str:
    if message == "required document is missing":
        return DOCTOR_AUDIT_MISSING_DOC
    if message == "required subject map is missing":
        return DOCTOR_AUDIT_MISSING_MAP
    if message.startswith("missing state key:"):
        key = message.split(":", 1)[1].strip()
        return DOCTOR_AUDIT_MISSING_KEY.format(key=key)
    if message.startswith("duplicate state key:"):
        key = message.split(":", 1)[1].strip()
        return DOCTOR_AUDIT_DUP_KEY.format(key=key)
    if message == "malformed topic table row":
        return DOCTOR_AUDIT_BAD_ROW
    if message.startswith("forbidden marker:"):
        return DOCTOR_AUDIT_FORBIDDEN.format(value=message.split(":", 1)[1].strip())
    if message == "HTML break in table row":
        return DOCTOR_AUDIT_BR
    if message == "invalid topic_key":
        return DOCTOR_AUDIT_TOPIC_KEY
    if message == "duplicate topic_key":
        return DOCTOR_AUDIT_DUP_TOPIC
    if message.startswith("invalid status:"):
        return DOCTOR_AUDIT_STATUS.format(value=message.split(":", 1)[1].strip())
    if message == "mastered without confirmed_date":
        return DOCTOR_AUDIT_MASTERED_DATE
    if message == "mastered without evidence":
        return DOCTOR_AUDIT_MASTERED_EV
    if message.startswith("invalid "):
        return DOCTOR_AUDIT_FIELD.format(message=message)
    return DOCTOR_AUDIT_OTHER.format(message=message)


def _format_issue(issue: Issue) -> str:
    return f"{issue.path}: {_translate_issue_message(issue.message)}"


def _warning_text(issue: Issue) -> str:
    if issue.message.endswith(" is unknown"):
        key = issue.message.split(" is unknown", 1)[0]
        return DOCTOR_WARN_UNKNOWN.format(path=issue.path, key=key)
    return DOCTOR_WARN_OTHER.format(path=issue.path, message=issue.message)


def run_doctor(root: Path) -> DoctorReport:
    """Выполняет read-only проверки и возвращает структуру результата без печати."""
    report = DoctorReport()

    version = sys.version_info
    version_text = f"{version.major}.{version.minor}.{version.micro}"
    py_ok = (version.major, version.minor) >= (3, 12)
    report.checks.append(DoctorCheck(
        "python_version", py_ok, DOCTOR_SUM_PYTHON,
        DOCTOR_PYTHON_OK.format(ver=version_text) if py_ok else DOCTOR_PYTHON_FAIL.format(ver=version_text),
    ))

    missing_docs = [name for name in REQUIRED_DOCUMENTS if not (root / name).is_file()]
    report.checks.append(DoctorCheck(
        "documents", not missing_docs, DOCTOR_SUM_DOCS,
        DOCTOR_DOCS_OK if not missing_docs else DOCTOR_DOCS_MISSING.format(names=", ".join(missing_docs)),
    ))

    missing_maps = [
        name for name in SUBJECT_MAPS.values()
        if not (root / "map_of_content" / name).is_file()
    ]
    report.checks.append(DoctorCheck(
        "maps", not missing_maps, DOCTOR_SUM_MAPS,
        DOCTOR_MAPS_OK if not missing_maps else DOCTOR_MAPS_MISSING.format(names=", ".join(missing_maps)),
    ))

    try:
        audit = audit_repository(root)
    except Exception as exc:
        report.checks.append(DoctorCheck(
            "audit", False, DOCTOR_SUM_AUDIT, DOCTOR_AUDIT_CRASH.format(error=exc),
        ))
    else:
        report.topic_count = audit.topic_count
        if audit.errors:
            shown = [_format_issue(item) for item in audit.errors[:10]]
            detail = "; ".join(shown)
            if len(audit.errors) > 10:
                detail += DOCTOR_MORE_ISSUES.format(count=len(audit.errors) - 10)
            report.checks.append(DoctorCheck("audit", False, DOCTOR_SUM_AUDIT, detail))
        else:
            report.checks.append(DoctorCheck(
                "audit", True, DOCTOR_SUM_AUDIT, DOCTOR_AUDIT_OK.format(topics=audit.topic_count),
            ))
        report.warnings.extend(_warning_text(item) for item in audit.warnings[:20])

    gitignore_path = root / ".gitignore"
    ignored_ok = False
    if gitignore_path.is_file():
        lines = gitignore_path.read_text(encoding="utf-8").splitlines()
        ignored_ok = any(line.strip() in LOCAL_GITIGNORE_RULES for line in lines)
    report.checks.append(DoctorCheck(
        "gitignore_local", ignored_ok, DOCTOR_SUM_GITIGNORE,
        DOCTOR_GITIGNORE_OK if ignored_ok else DOCTOR_GITIGNORE_FAIL,
    ))

    package_dir = Path(__file__).resolve().parent
    missing_modules = [name for name in CORE_MODULES if not (package_dir / name).is_file()]
    report.checks.append(DoctorCheck(
        "package_modules", not missing_modules, DOCTOR_SUM_MODULES,
        DOCTOR_MODULES_OK if not missing_modules else DOCTOR_MODULES_MISSING.format(names=", ".join(missing_modules)),
    ))

    return report


def format_doctor_report(report: DoctorReport) -> str:
    """Форматирует понятный русский итог проверки для терминала."""
    lines = [
        DOCTOR_HEADER_PASS if report.ok else DOCTOR_HEADER_FAIL,
        DOCTOR_WRITE_LINE,
    ]
    for item in report.checks:
        mark = DOCTOR_CHECK_OK_MARK if item.ok else DOCTOR_CHECK_FAIL_MARK
        lines.append(f"- [{mark}] {item.summary}: {item.detail}")
    lines.append(f"{DOCTOR_WARNINGS_LABEL} {len(report.warnings)}")
    lines.extend(f"{DOCTOR_WARNING_LINE} {text}" for text in report.warnings)
    lines.append("")
    lines.append(DOCTOR_FOOTER_NEXT if report.ok else DOCTOR_FOOTER_FIX)
    return "\n".join(lines)
