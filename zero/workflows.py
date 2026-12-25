"""Составные сценарии zero поверх проверенного учебного ядра."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import uuid

from .maps import SUBJECT_CODES, SUBJECT_MAPS, parse_current_state, parse_topic_rows
from .messages import (
    RECORD_DONE_TEXT, RECORD_DUPLICATE_TOPIC, RECORD_INVALID_NEXT,
    RECORD_MASTERY_UNSUPPORTED, RECORD_MIXED_SUBJECTS, RECORD_MULTI_SESSION,
    RECORD_NO_BLOCKS, RECORD_NO_CHANGES, RECORD_READY_NEXT,
    RECORD_SKIPPED_YAML_WARNING, START_COPY_INSTRUCTION, START_NEXT_STEP,
)
from .plan import StudyPlan, build_plan, mentor_text_lines, plan_summary_lines
from .recall_io import (
    RecallResultReport, parse_recall_items, parse_recall_result, preview_recall_text,
)
from .session import SessionReport, parse_session_result, preview_session_text

COPY_FENCE = "`" * 4
DRAFT_ID_RE = re.compile(r"^[0-9a-f]{12}$")
KEY_VALUE_RE = re.compile(r"^([a-z_]+):[ \t]*(.*)$")
LABEL_KINDS = {"RECALL_RESULT": "recall", "SESSION_RESULT": "session", "MASTERY_RESULT": "mastery"}
SCHEMA_KEYS = frozenset({
    "subject", "topic_key", "date", "outcome", "duration_min", "artifact_id",
    "artifact_type", "result", "evidence", "debt", "next_task", "recall_done",
})
SIGNATURE_KEYS = frozenset({"outcome", "duration_min", "result", "recall_done"})
SESSION_MARKER_KEYS = frozenset({"duration_min", "result", "recall_done"})


@dataclass(frozen=True)
class _Candidate:
    kind: str
    pos: int
    lines: list[str]


@dataclass
class RecordPreview:
    ok: bool = False
    draft_id: str = ""
    draft_status: str = ""
    draft_file: str = ""
    subject: str = ""
    recall_topics: list[str] = field(default_factory=list)
    session_info: str = "none"
    skipped_yaml: int = 0
    changes: list[str] = field(default_factory=list)
    diff: str = ""
    errors: list[str] = field(default_factory=list)
    base_map_sha256: str = ""
    result_map_sha256: str = ""
    updated_text: str = field(default="", repr=False)


def build_start(
    root: Path, on_date: str, minutes: int, recall_minutes: int = 10, subject: str | None = None
) -> StudyPlan:
    """Рассчитывает учебное окно через общее ядро без записи в карты."""
    return build_plan(root, on_date, minutes, recall_minutes=recall_minutes, subject=subject)


def format_start(plan: StudyPlan) -> str:
    """Форматирует один терминальный блок для ручного копирования в чат."""
    lines = [
        "start: PASS", *plan_summary_lines(plan), "write_performed: false", "",
        START_COPY_INSTRUCTION, "", f"{COPY_FENCE}text",
        *mentor_text_lines(plan), COPY_FENCE, "", START_NEXT_STEP,
    ]
    return "\n".join(lines)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _valid_iso(value: str) -> bool:
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _normalize_label(raw: str) -> str | None:
    value = raw.strip().strip("*`").strip().rstrip(":").strip()
    return value if value in LABEL_KINDS else None


def _keys_of(lines: list[str]) -> set[str]:
    return {
        m.group(1)
        for line in lines
        if (m := KEY_VALUE_RE.fullmatch(line.strip())) is not None
    }


def _classify_unlabeled(keys: set[str]) -> str | None:
    if "decision" in keys:
        return "mastery"
    if "outcome" in keys and not (keys & SESSION_MARKER_KEYS):
        return "recall"
    return "session" if keys & SESSION_MARKER_KEYS else None


def _extract_candidates(source_text: str) -> tuple[list[_Candidate], int]:
    lines = source_text.splitlines()
    consumed: set[int] = set()
    candidates: list[_Candidate] = []
    skipped_yaml = 0

    i = 0
    while i < len(lines):
        stripped = lines[i].lstrip()
        backticks = len(stripped) - len(stripped.lstrip("`"))
        if backticks < 3:
            i += 1
            continue
        info = stripped[backticks:].strip().lower()
        close_index = i + 1
        while close_index < len(lines):
            cl = lines[close_index].strip()
            cnt = len(cl) - len(cl.lstrip("`"))
            if cnt >= backticks and cl[cnt:] == "":
                break
            close_index += 1
        if close_index >= len(lines):
            consumed.update(range(i, len(lines)))
            break
        consumed.update(range(i, close_index + 1))
        if backticks >= 4:
            consumed.difference_update(range(i + 1, close_index))
            i += 1
            continue
        if info == "yaml":
            body = lines[i + 1:close_index]
            j = i - 1
            while j >= 0 and not lines[j].strip():
                j -= 1
            label_kind = LABEL_KINDS.get(_normalize_label(lines[j]) or "") if j >= 0 else None
            if label_kind is not None:
                consumed.add(j)
                candidates.append(_Candidate(label_kind, j, body))
            else:
                kind = _classify_unlabeled(_keys_of(body))
                if kind is None:
                    skipped_yaml += 1
                else:
                    candidates.append(_Candidate(kind, i, body))
        i = close_index + 1

    i = 0
    while i < len(lines):
        if i in consumed or not lines[i].strip():
            i += 1
            continue
        label = _normalize_label(lines[i])
        if label in LABEL_KINDS:
            j = i + 1
            while j < len(lines) and j not in consumed and not lines[j].strip():
                j += 1
            run = []
            while j < len(lines) and j not in consumed and lines[j].strip():
                s = lines[j].strip()
                if _normalize_label(s) is not None or not KEY_VALUE_RE.fullmatch(s):
                    break
                run.append(s)
                consumed.add(j)
                j += 1
            consumed.add(i)
            candidates.append(_Candidate(LABEL_KINDS[label], i, run))
            i = j
            continue
        run, j = [], i
        while j < len(lines) and j not in consumed and lines[j].strip():
            s = lines[j].strip()
            if _normalize_label(s) is not None or not KEY_VALUE_RE.fullmatch(s):
                break
            run.append(s)
            j += 1
        keys = _keys_of(run)
        kind = _classify_unlabeled(keys)
        if kind is not None and len(run) >= 3 and len(keys & SCHEMA_KEYS) >= 2 and keys & SIGNATURE_KEYS:
            candidates.append(_Candidate(kind, i, run))
            consumed.update(range(i, j))
            i = j
            continue
        i = max(j, i + 1)

    candidates.sort(key=lambda item: item.pos)
    return candidates, skipped_yaml


def _map_path_for(root: Path, code: str) -> Path:
    return root / "map_of_content" / SUBJECT_MAPS[SUBJECT_CODES[code]]


def build_record_preview(root: Path, source_text: str) -> RecordPreview:
    """Проверяет и собирает общий preview в памяти без записи файлов."""
    preview = RecordPreview()
    candidates, skipped_yaml = _extract_candidates(source_text)
    preview.skipped_yaml = skipped_yaml
    if not candidates:
        preview.errors.append(RECORD_NO_BLOCKS)
        return preview
    if any(c.kind == "mastery" for c in candidates):
        preview.errors.append(RECORD_MASTERY_UNSUPPORTED)

    recall_reports: list[RecallResultReport] = []
    session_reports: list[SessionReport] = []
    for c in candidates:
        body = "\n".join(c.lines)
        if c.kind == "recall":
            recall_r = parse_recall_result(body)
            recall_reports.append(recall_r)
            if not recall_r.ok:
                label = f"RECALL_RESULT #{len(recall_reports)}"
                preview.errors.extend(f"{label}: {err}" for err in recall_r.errors)
        elif c.kind == "session":
            session_r = parse_session_result(body)
            session_reports.append(session_r)
            if not session_r.ok:
                label = f"SESSION_RESULT #{len(session_reports)}"
                preview.errors.extend(f"{label}: {err}" for err in session_r.errors)
    if preview.errors:
        return preview
    if len(session_reports) > 1:
        preview.errors.append(RECORD_MULTI_SESSION)
        return preview

    subjects = {r.values["subject"] for r in recall_reports}
    if session_reports:
        subjects.add(session_reports[0].values["subject"])
    unsupported = sorted(s for s in subjects if s not in SUBJECT_CODES)
    if unsupported:
        preview.errors.append("unsupported subject: " + ", ".join(unsupported))
        return preview
    if len(subjects) != 1:
        preview.errors.append(RECORD_MIXED_SUBJECTS)
        return preview

    seen: set[str] = set()
    for r in recall_reports:
        topic = r.values["topic_key"]
        if topic in seen:
            preview.errors.append(f"{RECORD_DUPLICATE_TOPIC}: {topic}")
        seen.add(topic)
    if preview.errors:
        return preview

    code = next(iter(subjects))
    map_path = _map_path_for(root, code)
    if not map_path.is_file():
        preview.errors.append(f"subject map is missing: {map_path}")
        return preview
    original = map_path.read_text(encoding="utf-8")
    current_text: str = original
    changes: list[str] = []

    for r in recall_reports:
        v, topic = r.values, r.values["topic_key"]
        topic_dates = {row.topic_key: row.confirmed_date for row in parse_topic_rows(current_text)}
        items, item_errors = parse_recall_items(current_text, code, topic_dates)
        if item_errors:
            preview.errors.extend(item_errors)
            return preview
        item = next((row for row in items if row.topic_key == topic), None)
        if item is None:
            preview.errors.append(f"topic_key is not in recall table: {topic}")
            return preview
        last_r = item.last_recall
        if v["outcome"] in {"pass", "fail"} and last_r != "unknown" and _valid_iso(last_r) and v["date"] < last_r:
            preview.errors.append(
                f"stale RECALL_RESULT для {topic}: date {v['date']} раньше last_recall {last_r}"
            )
            continue
        single = preview_recall_text(r, map_path, current_text)
        if not single.ok:
            preview.errors.extend(f"RECALL_RESULT {topic}: {err}" for err in r.errors)
            continue
        current_text = single.updated_text
        changes.extend(f"recall {topic}: {c}" for c in single.changes)

    session_info = "none"
    if session_reports:
        sr = session_reports[0]
        sv = sr.values
        last_s = parse_current_state(current_text).get("last_confirmed_session", "unknown")
        if last_s != "unknown" and _valid_iso(last_s) and sv["date"] < last_s:
            preview.errors.append(
                f"stale SESSION_RESULT: date {sv['date']} раньше last_confirmed_session {last_s}"
            )
        else:
            sp = preview_session_text(sr, map_path, current_text)
            if not sp.ok:
                preview.errors.extend(f"SESSION_RESULT: {err}" for err in sr.errors)
            else:
                current_text = sp.updated_text
                changes.extend(f"session: {c}" for c in sp.changes)
                session_info = f"result={sv['result']}, date={sv['date']}"
    if preview.errors:
        return preview

    preview.ok = True
    preview.subject = code
    preview.recall_topics = [r.values["topic_key"] for r in recall_reports]
    preview.session_info = session_info
    preview.changes = changes
    preview.base_map_sha256 = _sha256(original)
    preview.result_map_sha256 = _sha256(current_text)
    preview.updated_text = current_text
    if current_text != original:
        preview.diff = "".join(difflib.unified_diff(
            original.splitlines(keepends=True), current_text.splitlines(keepends=True),
            fromfile=str(map_path), tofile=str(map_path),
        ))
    return preview


def _draft_paths(root: Path, draft_id: str) -> tuple[Path, Path]:
    if not DRAFT_ID_RE.fullmatch(draft_id):
        raise ValueError(f"invalid draft id: {draft_id}")
    directory = root / ".local" / "drafts"
    return directory / f"record-{draft_id}.md", directory / f"record-{draft_id}.json"


def _write_atomic(path: Path, text: str, prefix: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, prefix=prefix, suffix=".tmp", delete=False
        ) as handle:
            handle.write(text)
            temporary_name = handle.name
        os.replace(temporary_name, path)
        temporary_name = None
    finally:
        if temporary_name is not None:
            Path(temporary_name).unlink(missing_ok=True)


def _status_for(preview: RecordPreview) -> str:
    if not preview.ok:
        return "invalid"
    return "previewed" if preview.changes or preview.diff else "noop"


def _save_draft(root: Path, draft_id: str, source_text: str, preview: RecordPreview, status: str) -> None:
    md_path, meta_path = _draft_paths(root, draft_id)
    _write_atomic(md_path, source_text, ".draft-md-")
    map_path = _map_path_for(root, preview.subject) if preview.subject in SUBJECT_CODES else None
    meta = {
        "version": 1, "draft_id": draft_id, "status": status, "subject": preview.subject,
        "map_path": str(map_path) if map_path is not None else "",
        "base_map_sha256": preview.base_map_sha256, "result_map_sha256": preview.result_map_sha256,
        "errors": list(preview.errors),
    }
    _write_atomic(meta_path, json.dumps(meta, ensure_ascii=False, indent=2, sort_keys=True) + "\n", ".draft-json-")


def _load_meta(root: Path, draft_id: str) -> dict:
    md_path, meta_path = _draft_paths(root, draft_id)
    if not meta_path.is_file():
        raise ValueError(f"черновик не найден: {draft_id}")
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"повреждены метаданные черновика: {draft_id}") from exc
    if not isinstance(meta, dict) or meta.get("draft_id") != draft_id or not md_path.is_file():
        raise ValueError(f"некорректные или неполные файлы черновика: {draft_id}")
    return meta


def preview_new_record(root: Path, source_text: str) -> RecordPreview:
    draft_id = uuid.uuid4().hex[:12]
    preview = build_record_preview(root, source_text)
    preview.draft_id, preview.draft_status = draft_id, _status_for(preview)
    _save_draft(root, draft_id, source_text, preview, preview.draft_status)
    preview.draft_file = str(_draft_paths(root, draft_id)[0])
    return preview


def preview_existing_record(root: Path, draft_id: str) -> RecordPreview:
    meta = _load_meta(root, draft_id)
    if meta.get("status") == "applied":
        raise ValueError(f"черновик уже записан, повторный preview не нужен: {draft_id}")
    md_path, _ = _draft_paths(root, draft_id)
    source_text = md_path.read_text(encoding="utf-8")
    preview = build_record_preview(root, source_text)
    preview.draft_id, preview.draft_status = draft_id, _status_for(preview)
    _save_draft(root, draft_id, source_text, preview, preview.draft_status)
    preview.draft_file = str(md_path)
    return preview


def apply_record_draft(root: Path, draft_id: str) -> tuple[RecordPreview, bool]:
    meta = _load_meta(root, draft_id)
    status = str(meta.get("status"))
    errors_by_status = {
        "applied": f"черновик уже записан (защита от повтора): {draft_id}",
        "invalid": f"черновик не прошел проверку: {draft_id}",
        "noop": f"черновик не содержит изменений: {draft_id}",
    }
    if status != "previewed":
        raise ValueError(errors_by_status.get(status, f"неизвестный статус черновика {status}: {draft_id}"))

    subject = str(meta.get("subject", ""))
    if subject not in SUBJECT_CODES:
        raise ValueError(f"недопустимый предмет в черновике: {subject}")
    map_path = _map_path_for(root, subject)
    expected = Path(str(meta.get("map_path", ""))).resolve()
    if expected != map_path.resolve() or not expected.is_relative_to((root / "map_of_content").resolve()):
        raise ValueError(f"недопустимый путь карты в черновике: {expected}")

    if _sha256(map_path.read_text(encoding="utf-8")) != meta.get("base_map_sha256"):
        raise ValueError(
            f"карта изменилась после preview, повтори preview: python3 -m zero record --draft {draft_id}"
        )
    md_path, meta_path = _draft_paths(root, draft_id)
    fresh = build_record_preview(root, md_path.read_text(encoding="utf-8"))
    fresh.draft_id = draft_id
    if not fresh.ok or _sha256(fresh.updated_text) != meta.get("result_map_sha256"):
        raise ValueError(
            f"текст черновика изменился после preview, сначала повтори preview: python3 -m zero record --draft {draft_id}"
        )
    if fresh.changes or fresh.diff:
        _write_atomic(map_path, fresh.updated_text, ".record-map-")
        meta["status"] = "applied"
        _write_atomic(meta_path, json.dumps(meta, ensure_ascii=False, indent=2, sort_keys=True) + "\n", ".draft-json-")
        return fresh, True
    return fresh, False


def format_record_preview(preview: RecordPreview) -> str:
    lines = [
        f"record: {'PASS' if preview.ok else 'FAIL'}",
        f"draft_id: {preview.draft_id}", f"draft_status: {preview.draft_status}",
        f"draft_file: {preview.draft_file}", f"subject: {preview.subject or 'unknown'}",
        f"recognized_recall: {len(preview.recall_topics)}",
        "recall_topics: " + (", ".join(preview.recall_topics) or "none"),
        f"recognized_session: {1 if preview.session_info != 'none' else 0}",
        f"session_info: {preview.session_info}", f"skipped_yaml: {preview.skipped_yaml}",
    ]
    if preview.skipped_yaml > 0:
        lines.append(f"warning: {RECORD_SKIPPED_YAML_WARNING}")
    lines.append(f"errors: {len(preview.errors)}")
    lines.extend(f"error: {err}" for err in preview.errors)
    if preview.ok:
        lines.append(f"changes: {len(preview.changes)}")
        lines.extend(f"change: {c}" for c in preview.changes)
        lines.append("write_performed: false")
        if preview.changes:
            lines.append("confirmation_required: true")
            if preview.diff:
                lines.extend(("", preview.diff.rstrip("\n")))
            lines.extend(("", RECORD_READY_NEXT.format(draft_id=preview.draft_id)))
        else:
            lines.extend(("", RECORD_NO_CHANGES))
    else:
        lines.extend(("", RECORD_INVALID_NEXT.format(draft_id=preview.draft_id)))
    return "\n".join(lines)


def format_record_apply(preview: RecordPreview, write_performed: bool) -> str:
    lines = [
        "record_apply: PASS" if write_performed else "record_apply: PREVIEW",
        f"draft_id: {preview.draft_id}", f"changes: {len(preview.changes)}",
        *(f"change: {c}" for c in preview.changes),
        f"write_performed: {'true' if write_performed else 'false'}",
    ]
    if write_performed:
        lines.extend(("", RECORD_DONE_TEXT))
    return "\n".join(lines)
