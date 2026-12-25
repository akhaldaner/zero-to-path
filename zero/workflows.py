"""Составные сценарии zero поверх проверенного учебного ядра."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import uuid

from .maps import SUBJECT_CODES, SUBJECT_MAPS, parse_current_state, parse_topic_rows
from .journal import (
    append_journal_entry, find_duplicate_entries, make_backups, fingerprint_result,
    read_journal,
)
from .messages import (
    RECORD_DONE_TEXT, RECORD_DUPLICATE_IMPORT, RECORD_DUPLICATE_TOPIC, RECORD_INVALID_NEXT,
    RECORD_MASTERY_UNSUPPORTED, RECORD_MULTI_SESSION, RECORD_NO_BLOCKS, RECORD_NO_CHANGES,
    RECORD_READY_NEXT, RECORD_SKIPPED_YAML_WARNING, START_COPY_INSTRUCTION, START_NEXT_STEP,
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
class RecordFilePreview:
    subject: str
    map_path: Path
    base_sha256: str
    result_sha256: str
    updated_text: str = field(default="", repr=False)
    diff: str = ""
    changes: list[str] = field(default_factory=list)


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
    subjects: list[str] = field(default_factory=list)
    files: list[RecordFilePreview] = field(default_factory=list)
    result_hashes: list[str] = field(default_factory=list)
    dates: list[str] = field(default_factory=list)
    journal_entry_id: str = ""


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


def build_record_preview(root: Path, source_text: str, allow_duplicate: bool = False) -> RecordPreview:
    """Проверяет и собирает общий preview пачки в памяти без записи файлов."""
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

    session_counts: dict[str, int] = {}
    for sr in session_reports:
        subj = sr.values["subject"]
        session_counts[subj] = session_counts.get(subj, 0) + 1
    if any(count > 1 for count in session_counts.values()):
        preview.errors.append(RECORD_MULTI_SESSION)
        return preview

    subjects_set = {r.values["subject"] for r in recall_reports}
    for sr in session_reports:
        subjects_set.add(sr.values["subject"])
    unsupported = sorted(s for s in subjects_set if s not in SUBJECT_CODES)
    if unsupported:
        preview.errors.append("unsupported subject: " + ", ".join(unsupported))
        return preview
    codes = sorted(subjects_set)

    seen: set[tuple[str, str]] = set()
    for r in recall_reports:
        key = (r.values["subject"], r.values["topic_key"])
        if key in seen:
            preview.errors.append(f"{RECORD_DUPLICATE_TOPIC}: {key[0]}:{key[1]}")
        seen.add(key)
    if preview.errors:
        return preview

    result_hashes = [ fingerprint_result("recall", r.values) for r in recall_reports
    ] + [fingerprint_result("session", s.values) for s in session_reports]
    preview.result_hashes = result_hashes
    preview.dates = sorted({r.values["date"] for r in recall_reports} | {s.values["date"] for s in session_reports})

    if result_hashes and not allow_duplicate:
        try:
            journal_entries = read_journal(root)
        except ValueError as exc:
            preview.errors.append(f"локальный журнал поврежден, запись заблокирована: {exc}")
            return preview
        dup_pairs = find_duplicate_entries(journal_entries, result_hashes)
        if dup_pairs:
            details = ", ".join(f"{h[:10]}... (журнал {str(entry.get('entry_id', ''))})" for h, entry in dup_pairs )
            preview.errors.append( f"{RECORD_DUPLICATE_IMPORT}: {details}. "
                "Для осознанного повтора повтори с флагом --allow-duplicate" )
            return preview

    file_results: list[RecordFilePreview] = []
    all_changes: list[str] = []
    session_infos: list[str] = []

    for code in codes:
        map_path = _map_path_for(root, code)
        if not map_path.is_file():
            preview.errors.append(f"subject map is missing: {map_path}")
            return preview
        original = map_path.read_text(encoding="utf-8")
        current_text = original
        local_changes: list[str] = []

        code_recalls = [r for r in recall_reports if r.values["subject"] == code]
        for r in code_recalls:
            v, topic = r.values, r.values["topic_key"]
            topic_dates = {row.topic_key: row.confirmed_date for row in parse_topic_rows(current_text)}
            items, item_errors = parse_recall_items(current_text, code, topic_dates)
            if item_errors:
                preview.errors.extend(item_errors)
                return preview
            item = next((row for row in items if row.topic_key == topic), None)
            if item is None:
                preview.errors.append(f"topic_key is not in recall table: {code}:{topic}")
                continue
            last_r = item.last_recall
            if v["outcome"] in {"pass", "fail"} and last_r != "unknown" and _valid_iso(last_r) and v["date"] < last_r:
                preview.errors.append(f"stale RECALL_RESULT для {code}:{topic}: date {v['date']} раньше last_recall {last_r}" )
                continue
            single = preview_recall_text(r, map_path, current_text)
            if not single.ok:
                preview.errors.extend(f"RECALL_RESULT {code}:{topic}: {err}" for err in r.errors)
                continue
            current_text = single.updated_text
            local_changes.extend(f"recall {topic}: {c}" for c in single.changes)

        code_sessions = [s for s in session_reports if s.values["subject"] == code]
        for sr in code_sessions:
            sv = sr.values
            last_s = parse_current_state(current_text).get("last_confirmed_session", "unknown")
            if last_s != "unknown" and _valid_iso(last_s) and sv["date"] < last_s:
                preview.errors.append(f"stale SESSION_RESULT ({code}): date {sv['date']} раньше last_confirmed_session {last_s}" )
            else:
                sp = preview_session_text(sr, map_path, current_text)
                if not sp.ok:
                    preview.errors.extend(f"SESSION_RESULT ({code}): {err}" for err in sr.errors)
                else:
                    current_text = sp.updated_text
                    local_changes.extend(f"session: {c}" for c in sp.changes)
                    session_infos.append(f"{code}: result={sv['result']}, date={sv['date']}")

        file_diff = ""
        if current_text != original:
            file_diff = "".join(difflib.unified_diff(original.splitlines(keepends=True), current_text.splitlines(keepends=True),
                fromfile=str(map_path), tofile=str(map_path), ))
        file_results.append(RecordFilePreview(
            subject=code, map_path=map_path, base_sha256=_sha256(original), result_sha256=_sha256(current_text),
            updated_text=current_text, diff=file_diff, changes=local_changes, ))
        all_changes.extend(f"{code} {c}" for c in local_changes)

    if preview.errors:
        return preview

    preview.ok = True
    preview.subjects = codes
    preview.subject = codes[0]
    preview.recall_topics = [r.values["topic_key"] for r in recall_reports]
    preview.session_info = "; ".join(session_infos) or "none"
    preview.changes = all_changes
    preview.files = file_results
    preview.diff = "".join(f.diff for f in file_results if f.diff)
    if len(file_results) == 1:
        preview.base_map_sha256 = file_results[0].base_sha256
        preview.result_map_sha256 = file_results[0].result_sha256
        preview.updated_text = file_results[0].updated_text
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


def _save_draft(
    root: Path, draft_id: str, source_text: str, preview: RecordPreview, status: str, allow_duplicate: bool = False) -> None:
    md_path, meta_path = _draft_paths(root, draft_id)
    _write_atomic(md_path, source_text, ".draft-md-")
    first_file = preview.files[0] if preview.files else None
    files_meta = [ { "subject": f.subject, "map_path": str(f.map_path),
            "base_map_sha256": f.base_sha256, "result_map_sha256": f.result_sha256, } for f in preview.files ]
    meta = { "version": 2, "draft_id": draft_id, "status": status, "subject": preview.subject,
        "map_path": str(first_file.map_path) if first_file is not None else "",
        "base_map_sha256": first_file.base_sha256 if first_file is not None else "",
        "result_map_sha256": first_file.result_sha256 if len(preview.files) == 1 and first_file is not None else "",
        "files": files_meta, "subjects": list(preview.subjects),
        "result_hashes": list(preview.result_hashes), "dates": list(preview.dates),
        "allow_duplicate": bool(allow_duplicate), "errors": list(preview.errors), }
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
    if meta.get("version", 1) not in (1, 2):
        raise ValueError(f"неподдерживаемая версия черновика: {meta.get('version')}")
    return meta


def preview_new_record(root: Path, source_text: str, allow_duplicate: bool = False) -> RecordPreview:
    draft_id = uuid.uuid4().hex[:12]
    preview = build_record_preview(root, source_text, allow_duplicate=allow_duplicate)
    preview.draft_id, preview.draft_status = draft_id, _status_for(preview)
    _save_draft(root, draft_id, source_text, preview, preview.draft_status, allow_duplicate)
    preview.draft_file = str(_draft_paths(root, draft_id)[0])
    return preview


def preview_existing_record(root: Path, draft_id: str, allow_duplicate: bool = False) -> RecordPreview:
    meta = _load_meta(root, draft_id)
    if meta.get("status") == "applied":
        raise ValueError(f"черновик уже записан, повторный preview не нужен: {draft_id}")
    effective_allow = allow_duplicate or bool(meta.get("allow_duplicate"))
    md_path, _ = _draft_paths(root, draft_id)
    source_text = md_path.read_text(encoding="utf-8")
    preview = build_record_preview(root, source_text, allow_duplicate=effective_allow)
    preview.draft_id, preview.draft_status = draft_id, _status_for(preview)
    _save_draft(root, draft_id, source_text, preview, preview.draft_status, effective_allow)
    preview.draft_file = str(md_path)
    return preview


def _validated_meta_files(root: Path, meta: dict) -> list[dict[str, str]]:
    raw_files = meta.get("files")
    if meta.get("version", 1) == 1 or raw_files is None:
        raw_files = [{ "subject": meta.get("subject", ""), "map_path": meta.get("map_path", ""),
            "base_map_sha256": meta.get("base_map_sha256", ""), "result_map_sha256": meta.get("result_map_sha256", ""), }]
    if not isinstance(raw_files, list) or not raw_files:
        raise ValueError(f"в черновике нет списка карт для записи: {meta.get('draft_id')}")

    map_root = (root / "map_of_content").resolve()
    validated: list[dict[str, str]] = []
    for item in raw_files:
        if not isinstance(item, dict):
            raise ValueError("некорректная запись карты в метаданных черновика")
        subj = str(item.get("subject", ""))
        if subj not in SUBJECT_CODES:
            raise ValueError(f"недопустимый предмет в черновике: {subj}")
        canonical = _map_path_for(root, subj).resolve()
        raw_path = Path(str(item.get("map_path", ""))).resolve()
        if raw_path != canonical or not canonical.is_relative_to(map_root):
            raise ValueError(f"недопустимый путь карты в черновике: {raw_path}")
        validated.append({"subject": subj, "map_path": str(canonical), "base_map_sha256": str(item.get("base_map_sha256", "")),
            "result_map_sha256": str(item.get("result_map_sha256", "")), })

    top_subject = str(meta.get("subject", ""))
    top_map_raw = str(meta.get("map_path", ""))
    if top_map_raw:
        if top_subject not in SUBJECT_CODES or Path(top_map_raw).resolve() != _map_path_for(root, top_subject).resolve():
            raise ValueError(f"недопустимый путь карты в черновике: {top_map_raw}")
    return validated


def apply_record_draft(root: Path, draft_id: str, allow_duplicate: bool = False) -> tuple[RecordPreview, bool]:
    meta = _load_meta(root, draft_id)
    status = str(meta.get("status"))
    errors_by_status = { "applied": f"черновик уже записан (защита от повтора): {draft_id}",
        "invalid": f"черновик не прошел проверку: {draft_id}", "noop": f"черновик не содержит изменений: {draft_id}", }
    if status != "previewed":
        raise ValueError(errors_by_status.get(status, f"неизвестный статус черновика {status}: {draft_id}"))

    meta_files = _validated_meta_files(root, meta)
    effective_allow = allow_duplicate or bool(meta.get("allow_duplicate"))

    original_texts: dict[Path, str] = {}
    for mf in meta_files:
        map_path = Path(mf["map_path"])
        current_text = map_path.read_text(encoding="utf-8")
        if _sha256(current_text) != mf["base_map_sha256"]:
            raise ValueError(
                f"карта изменилась после preview ({map_path.name}), повтори preview: python3 -m zero record --draft {draft_id}")
        original_texts[map_path] = current_text

    md_path, meta_path = _draft_paths(root, draft_id)
    fresh = build_record_preview(root, md_path.read_text(encoding="utf-8"), allow_duplicate=effective_allow)
    fresh.draft_id = draft_id
    fresh_hashes = [f.result_sha256 for f in fresh.files]
    meta_hashes = [mf["result_map_sha256"] for mf in meta_files]
    if not fresh.ok or fresh_hashes != meta_hashes:
        if not fresh.ok and any(RECORD_DUPLICATE_IMPORT in err for err in fresh.errors):
            raise ValueError("; ".join(fresh.errors))
        raise ValueError(
            f"текст черновика изменился после preview, сначала повтори preview: python3 -m zero record --draft {draft_id}")

    to_write = [f for f in fresh.files if f.result_sha256 != f.base_sha256]
    if not to_write:
        return fresh, False

    op_id = uuid.uuid4().hex[:12]
    make_backups(root, op_id, [(f.map_path, original_texts[f.map_path]) for f in to_write])

    done_maps: list[Path] = []
    meta_touched = False
    meta_original = meta_path.read_text(encoding="utf-8")
    try:
        for f in to_write:
            _write_atomic(f.map_path, f.updated_text, ".record-map-")
            done_maps.append(f.map_path)
            on_disk = f.map_path.read_text(encoding="utf-8")
            if _sha256(on_disk) != f.result_sha256:
                raise OSError(f"контрольная сумма записанной карты не совпала: {f.map_path.name}")

        meta["status"] = "applied"
        meta["journal_entry_id"] = op_id
        _write_atomic(meta_path, json.dumps(meta, ensure_ascii=False, indent=2, sort_keys=True) + "\n", ".draft-json-")
        meta_touched = True

        root_resolved = root.resolve()
        backups_root = (root / ".local" / "backups").resolve()
        journal_files = []
        for f in to_write:
            map_rel = f.map_path.resolve().relative_to(root_resolved).as_posix()
            backup_rel = (backups_root / op_id / f.map_path.name).resolve().relative_to(root_resolved).as_posix()
            journal_files.append({ "map_path": map_rel, "before_sha256": f.base_sha256,
                "after_sha256": f.result_sha256, "backup_path": backup_rel, })
        append_journal_entry(root, {
            "version": 1, "entry_id": op_id, "kind": "apply", "created_at": datetime.now(timezone.utc).isoformat(),
            "draft_id": draft_id, "subjects": list(fresh.subjects), "dates": list(fresh.dates),
            "result_hashes": list(fresh.result_hashes), "files": journal_files, })
        fresh.journal_entry_id = op_id
    except Exception as exc:
        rollback_errors: list[str] = []
        for map_path in reversed(done_maps):
            prev_text = original_texts[map_path]
            try:
                _write_atomic(map_path, prev_text, ".record-map-")
                if _sha256(map_path.read_text(encoding="utf-8")) != _sha256(prev_text):
                    raise OSError("контрольная сумма после отката не совпала")
            except Exception as rb_exc:
                rollback_errors.append(f"{map_path.name}: {rb_exc}")
        if meta_touched:
            try:
                _write_atomic(meta_path, meta_original, ".draft-json-")
            except Exception as meta_exc:
                rollback_errors.append(f"метаданные черновика: {meta_exc}")
        if rollback_errors:
            raise ValueError( "Сбой при записи пакета карт, автоматический откат частично не удался. "
                f"Данные могли измениться частично. Исходные копии лежат в .local/backups/{op_id} "
                "по именам карт. Не повторяй запись до ручной проверки: " + "; ".join(rollback_errors) ) from exc
        raise
    return fresh, True


def format_record_preview(preview: RecordPreview) -> str:
    lines = [
        f"record: {'PASS' if preview.ok else 'FAIL'}",
        f"draft_id: {preview.draft_id}", f"draft_status: {preview.draft_status}",
        f"draft_file: {preview.draft_file}", f"subject: {preview.subject or 'unknown'}",
        f"subjects: {', '.join(preview.subjects) if preview.subjects else 'none'}",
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
    if write_performed and preview.journal_entry_id:
        lines.append(f"journal_entry_id: {preview.journal_entry_id}")
    if write_performed:
        lines.extend(("", RECORD_DONE_TEXT))
    return "\n".join(lines)
