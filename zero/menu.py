"""Интерактивное русскоязычное меню поверх существующего ядра workflows/journal."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path
import re

from .bundles import render_mentor_bundle
from .doctor import format_doctor_report, run_doctor
from .journal import (
    apply_restore,
    format_restore_apply,
    format_restore_list,
    format_restore_preview,
    preview_restore,
    read_journal,
)
from .maps import SUBJECT_CODES, SUBJECT_MAPS, format_subject_show
from .messages import (
    MENU_ALLOW_DUPLICATE_PROMPT, MENU_BACK_HOME, MENU_BUNDLE_HEADER, MENU_BUNDLE_SUBJECT_PROMPT,
    MENU_CANCELLED_NO_WRITE, MENU_CHOICE_PROMPT, MENU_CONFIRM_RESTORE_PROMPT,
    MENU_CONFIRM_WRITE_PROMPT, MENU_COPY_BUNDLE_HINT, MENU_DATE_PROMPT, MENU_EOF_EXIT,
    MENU_ERROR_DATA, MENU_ERROR_DATA_READONLY, MENU_ERROR_DATA_WRITE, MENU_ERROR_NEXT,
    MENU_ERROR_TITLE, MENU_ERROR_WHAT, MENU_GOODBYE, MENU_INVALID_CHOICE, MENU_INVALID_PREVIEW_INFO,
    MENU_INVALID_RESTORE_INFO, MENU_MINUTES_PROMPT, MENU_NEXT_DEFAULT, MENU_NEXT_RESTORE,
    MENU_NO_CHANGES_INFO, MENU_NONNEG_INT_ERROR, MENU_OPTIONS, MENU_POSITIVE_INT_ERROR,
    MENU_RECORD_DRAFT_OR_PASTE, MENU_RECORD_PASTE_HINT, MENU_RECALL_MINUTES_PROMPT,
    MENU_RESTORE_ID_PROMPT, MENU_ROOT_LINE, MENU_SUBJECT_FOR_SHOW_PROMPT, MENU_SUBJECT_PROMPT,
    MENU_SUBJECT_UNKNOWN, MENU_TITLE, RECORD_DUPLICATE_IMPORT,
)
from .plan import build_plan, format_plan
from .workflows import (
    RecordPreview,
    apply_record_draft,
    build_start,
    format_record_apply,
    format_record_preview,
    format_start,
    preview_existing_record,
    preview_new_record,
)

END_MARKER = "END"
DEFAULT_MINUTES = 60
DEFAULT_RECALL_MINUTES = 15
NAME_TO_CODE = {name: code for code, name in SUBJECT_CODES.items()}


def _ask(prompt: str) -> str:
    print(prompt)
    return input()


def _normalize_subject(raw: str) -> tuple[str, str]:
    value = raw.strip()
    code = value.upper()
    if code in SUBJECT_CODES:
        return code, SUBJECT_CODES[code]
    name = value.lower()
    if name in SUBJECT_MAPS and name in NAME_TO_CODE:
        return NAME_TO_CODE[name], name
    raise ValueError(MENU_SUBJECT_UNKNOWN.format(raw=raw))


def _read_int(raw: str, default: int, positive: bool) -> int:
    text = raw.strip()
    if not text:
        return default
    try:
        value = int(text)
    except ValueError:
        template = MENU_POSITIVE_INT_ERROR if positive else MENU_NONNEG_INT_ERROR
        raise ValueError(template.format(raw=text)) from None
    if (positive and value <= 0) or (not positive and value < 0):
        template = MENU_POSITIVE_INT_ERROR if positive else MENU_NONNEG_INT_ERROR
        raise ValueError(template.format(raw=text))
    return value


def _confirm(prompt: str) -> bool:
    answer = _ask(prompt).strip()
    return answer == "yes"


def _read_pasted_lines() -> str:
    print(MENU_RECORD_PASTE_HINT)
    lines: list[str] = []
    while True:
        line = input()
        if line.strip() == END_MARKER:
            break
        lines.append(line)
    return "\n".join(lines)


def _has_duplicate_error(preview_ok: bool, errors: list[str]) -> bool:
    return (not preview_ok) and any(RECORD_DUPLICATE_IMPORT in item for item in errors)


def _offer_allow_duplicate(root: Path, draft_id: str) -> RecordPreview | None:
    if _confirm(MENU_ALLOW_DUPLICATE_PROMPT):
        return preview_existing_record(root, draft_id, allow_duplicate=True)
    return None


def _menu_start(root: Path) -> None:
    today = date.today().isoformat()
    minutes = _read_int(_ask(MENU_MINUTES_PROMPT), DEFAULT_MINUTES, positive=True)
    recall_minutes = _read_int(_ask(MENU_RECALL_MINUTES_PROMPT), DEFAULT_RECALL_MINUTES, positive=False)
    raw_subject = _ask(MENU_SUBJECT_PROMPT).strip()
    code: str | None = None
    if raw_subject:
        code, _ = _normalize_subject(raw_subject)
    on_date = _ask(MENU_DATE_PROMPT.format(today=today)).strip() or today
    plan = build_start(root, on_date, minutes, recall_minutes=recall_minutes, subject=code)
    print(format_start(plan))


def _menu_record(root: Path) -> None:
    raw_draft = _ask(MENU_RECORD_DRAFT_OR_PASTE).strip()
    preview: RecordPreview
    if raw_draft:
        preview = preview_existing_record(root, raw_draft)
    else:
        source_text = _read_pasted_lines()
        preview = preview_new_record(root, source_text)

    if _has_duplicate_error(preview.ok, preview.errors):
        print(format_record_preview(preview))
        retried = _offer_allow_duplicate(root, preview.draft_id)
        if retried is None:
            print(MENU_CANCELLED_NO_WRITE)
            return
        preview = retried

    print(format_record_preview(preview))
    if not preview.ok:
        print(MENU_INVALID_PREVIEW_INFO)
        return
    if not preview.changes:
        print(MENU_NO_CHANGES_INFO)
        return
    if _confirm(MENU_CONFIRM_WRITE_PROMPT):
        applied, performed = apply_record_draft(root, preview.draft_id)
        print(format_record_apply(applied, performed))
    else:
        print(MENU_CANCELLED_NO_WRITE)


def _menu_restore(root: Path) -> None:
    entries = read_journal(root)
    print(format_restore_list(entries))
    entry_id = _ask(MENU_RESTORE_ID_PROMPT).strip()
    if entry_id in {"", "0"}:
        print(MENU_CANCELLED_NO_WRITE)
        return
    preview = preview_restore(root, entry_id)
    print(format_restore_preview(preview))
    if not preview.ok:
        print(MENU_INVALID_RESTORE_INFO)
        return
    if not preview.has_changes:
        print(MENU_NO_CHANGES_INFO)
        return
    if _confirm(MENU_CONFIRM_RESTORE_PROMPT):
        applied, performed = apply_restore(root, entry_id)
        print(format_restore_apply(applied, performed))
    else:
        print(MENU_CANCELLED_NO_WRITE)


def _menu_show(root: Path) -> None:
    raw_subject = _ask(MENU_SUBJECT_FOR_SHOW_PROMPT).strip()
    _, name = _normalize_subject(raw_subject)
    print(format_subject_show(root, name))


def _menu_plan(root: Path) -> None:
    today = date.today().isoformat()
    minutes = _read_int(_ask(MENU_MINUTES_PROMPT), DEFAULT_MINUTES, positive=True)
    recall_minutes = _read_int(_ask(MENU_RECALL_MINUTES_PROMPT), DEFAULT_RECALL_MINUTES, positive=False)
    raw_subject = _ask(MENU_SUBJECT_PROMPT).strip()
    code: str | None = None
    if raw_subject:
        code, _ = _normalize_subject(raw_subject)
    on_date = _ask(MENU_DATE_PROMPT.format(today=today)).strip() or today
    plan = build_plan(root, on_date, minutes, recall_minutes=recall_minutes, subject=code)
    print(format_plan(plan))


def _menu_bundle(root: Path) -> None:
    raw_subject = _ask(MENU_BUNDLE_SUBJECT_PROMPT).strip()
    _, name = _normalize_subject(raw_subject)
    text = render_mentor_bundle(root, name)
    longest_run = max((len(m.group(0)) for m in re.finditer(r"`+", text)), default=0)
    fence = "`" * max(4, longest_run + 1)
    print(MENU_BUNDLE_HEADER)
    print("write_performed: false")
    print(MENU_COPY_BUNDLE_HINT)
    print()
    print(f"{fence}text")
    print(text.rstrip("\n"))
    print(fence)


def _run_safely(action: Callable[[], None], write_capable: bool, next_step: str) -> None:
    try:
        action()
        print(MENU_BACK_HOME)
    except (EOFError, KeyboardInterrupt):
        raise
    except Exception as exc:
        data_state = MENU_ERROR_DATA_WRITE if write_capable else MENU_ERROR_DATA_READONLY
        print(MENU_ERROR_TITLE)
        print(MENU_ERROR_WHAT.format(error=exc))
        print(MENU_ERROR_DATA.format(state=data_state))
        print(MENU_ERROR_NEXT.format(next_step=next_step))


def run_menu(root: Path) -> int:
    """Запускает цикл меню. Возвращает код завершения 0 для корректного выхода."""
    print(MENU_TITLE)
    print(MENU_ROOT_LINE.format(root=root))
    while True:
        try:
            print(MENU_OPTIONS)
            print(MENU_CHOICE_PROMPT)
            choice = input().strip()
            low = choice.lower()
            if low in {"0", "q", "quit", "exit", "выход"}:
                print(MENU_GOODBYE)
                return 0
            if choice == "1":
                _run_safely(lambda: _menu_start(root), False, MENU_NEXT_DEFAULT)
            elif choice == "2":
                _run_safely(lambda: _menu_record(root), True, MENU_NEXT_DEFAULT)
            elif choice == "3":
                _run_safely(lambda: _menu_restore(root), True, MENU_NEXT_RESTORE)
            elif choice == "4":
                _run_safely(lambda: _menu_show(root), False, MENU_NEXT_DEFAULT)
            elif choice == "5":
                _run_safely(lambda: _menu_plan(root), False, MENU_NEXT_DEFAULT)
            elif choice == "6":
                _run_safely(lambda: _menu_bundle(root), False, MENU_NEXT_DEFAULT)
            elif choice == "7":
                _run_safely(
                    lambda: print(format_doctor_report(run_doctor(root))),
                    False,
                    MENU_NEXT_DEFAULT,
                )
            elif not choice:
                continue
            else:
                print(MENU_INVALID_CHOICE)
        except (EOFError, KeyboardInterrupt):
            print()
            print(MENU_EOF_EXIT)
            return 0
