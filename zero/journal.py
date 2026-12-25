"""Локальный журнал записей, резервные копии карт и восстановление через preview."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any
import uuid

from .messages import ( RESTORE_BACKUP_MISSING, RESTORE_ENTRY_ALREADY_REVERTED, RESTORE_ENTRY_NOT_FOUND,
    RESTORE_INVALID_ENTRY_ID, RESTORE_MAP_CHANGED, RESTORE_NO_ACTIVE_ENTRIES, RESTORE_NOT_LATEST, )

ENTRY_ID_RE = re.compile(r"^[0-9a-f]{12}$")
JOURNAL_DISPLAY_LIMIT = 10


@dataclass
class RestoreFilePreview:
    map_rel: str
    map_path: Path
    current_sha256: str
    target_sha256: str
    backup_path: Path
    diff: str
    updated_text: str = field(default="", repr=False)


@dataclass
class RestorePreview:
    ok: bool = False
    target_entry_id: str = ""
    files: list[RestoreFilePreview] = field(default_factory=list)
    diff: str = ""
    errors: list[str] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        return any(item.diff for item in self.files)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def fingerprint_result(kind: str, values: dict[str, str]) -> str:
    """Стабильный отпечаток смысловых ключей одного результата ментора."""
    payload = json.dumps({"kind": kind, "values": values}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def journal_path(root: Path) -> Path:
    return root / ".local" / "journal.jsonl"


def _write_atomic_local(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, prefix=".journal-atomic-", suffix=".tmp", delete=False) as handle:
            handle.write(text)
            temporary_name = handle.name
        os.replace(temporary_name, path)
        temporary_name = None
    finally:
        if temporary_name is not None:
            Path(temporary_name).unlink(missing_ok=True)


def read_journal(root: Path) -> list[dict[str, Any]]:
    path = journal_path(root)
    if not path.is_file():
        return []
    result: list[dict[str, Any]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"журнал поврежден в строке {number}: {exc}") from exc
        if not isinstance(item, dict):
            raise ValueError(f"журнал поврежден: строка {number} не является объектом")
        result.append(item)
    return result


def append_journal_entry(root: Path, entry: dict[str, Any]) -> None:
    line = json.dumps(entry, ensure_ascii=False, sort_keys=True)
    path = journal_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def reverted_entry_ids(entries: list[dict[str, Any]]) -> set[str]:
    result: set[str] = set()
    for item in entries:
        if item.get("kind") == "restore":
            target = item.get("reverts_entry_id")
            if isinstance(target, str) and target:
                result.add(target)
    return result


def active_apply_entries(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    reverted = reverted_entry_ids(entries)
    result: list[dict[str, Any]] = []
    for item in entries:
        entry_id = item.get("entry_id")
        if item.get("kind") == "apply" and isinstance(entry_id, str) and entry_id not in reverted:
            result.append(item)
    return result


def active_result_hashes(entries: list[dict[str, Any]]) -> set[str]:
    hashes: set[str] = set()
    for item in active_apply_entries(entries):
        raw_hashes = item.get("result_hashes")
        if isinstance(raw_hashes, list):
            for value in raw_hashes:
                if isinstance(value, str) and value:
                    hashes.add(value)
    return hashes


def find_duplicate_entries(entries: list[dict[str, Any]], result_hashes: list[str] ) -> list[tuple[str, dict[str, Any]]]:
    """Возвращает пары (отпечаток результата, активная запись журнала) для дублей."""
    duplicates: list[tuple[str, dict[str, Any]]] = []
    wanted = set(result_hashes)
    if not wanted:
        return duplicates
    for entry in active_apply_entries(entries):
        entry_hashes = entry.get("result_hashes")
        if not isinstance(entry_hashes, list):
            continue
        for value in entry_hashes:
            if isinstance(value, str) and value in wanted:
                pair = (value, entry)
                if pair not in duplicates:
                    duplicates.append(pair)
    return duplicates


def make_backups( root: Path, op_id: str, items: list[tuple[Path, str]] ) -> dict[str, str]:
    """Пишет резервные копии текста карт до их изменения. Возвращает map_rel -> rel backup."""
    if not ENTRY_ID_RE.fullmatch(op_id):
        raise ValueError(f"некорректный ID операции для бэкапа: {op_id}")
    root_resolved = root.resolve()
    backups_root = (root / ".local" / "backups").resolve()
    mapping: dict[str, str] = {}
    for map_path, original_text in items:
        resolved_map = map_path.resolve()
        if not resolved_map.is_relative_to(root_resolved):
            raise ValueError(f"карта находится вне корня репозитория: {map_path}")
        map_rel = resolved_map.relative_to(root_resolved).as_posix()
        backup_rel = f".local/backups/{op_id}/{resolved_map.name}"
        backup_path = (backups_root / f"{op_id}" / resolved_map.name).resolve()
        if not backup_path.is_relative_to(backups_root):
            raise ValueError(f"недопустимый путь бэкапа: {backup_path}")
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        with backup_path.open("x", encoding="utf-8") as handle:
            handle.write(original_text)
        mapping[map_rel] = backup_rel
    return mapping


def preview_restore(root: Path, entry_id: str) -> RestorePreview:
    """Проверяет возможность отката и собирает diff без записи файлов."""
    preview = RestorePreview(target_entry_id=entry_id)
    if not ENTRY_ID_RE.fullmatch(entry_id):
        preview.errors.append(RESTORE_INVALID_ENTRY_ID.format(entry_id=entry_id))
        return preview
    try:
        entries = read_journal(root)
    except ValueError as exc:
        preview.errors.append(str(exc))
        return preview

    active = active_apply_entries(entries)
    if not active:
        preview.errors.append(RESTORE_NO_ACTIVE_ENTRIES)
        return preview

    target: dict[str, Any] | None = None
    for item in active:
        if item.get("entry_id") == entry_id:
            target = item
            break
    if target is None:
        all_ids = { str(item.get("entry_id")) for item in entries if item.get("kind") == "apply" }
        if entry_id in all_ids:
            preview.errors.append(RESTORE_ENTRY_ALREADY_REVERTED.format(entry_id=entry_id))
        else:
            preview.errors.append(RESTORE_ENTRY_NOT_FOUND.format(entry_id=entry_id))
        return preview

    latest_id = str(active[-1].get("entry_id"))
    if entry_id != latest_id:
        preview.errors.append( RESTORE_NOT_LATEST.format(latest_id=latest_id, entry_id=entry_id) )
        return preview

    raw_files = target.get("files")
    if not isinstance(raw_files, list) or not raw_files:
        preview.errors.append(f"в записи журнала нет файлов для отката: {entry_id}")
        return preview

    root_resolved = root.resolve()
    map_root = (root / "map_of_content").resolve()
    backups_root = (root / ".local" / "backups").resolve()
    errors: list[str] = []
    file_items: list[RestoreFilePreview] = []

    for raw_file in raw_files:
        if not isinstance(raw_file, dict):
            errors.append("поврежденное описание файла в записи журнала")
            continue
        map_rel = str(raw_file.get("map_path", ""))
        map_path = (root / map_rel).resolve()
        if not map_path.is_relative_to(map_root) or map_path == map_root or not map_path.is_file():
            errors.append(f"недопустимый или отсутствующий путь карты в журнале: {map_rel}")
            continue
        current_text = map_path.read_text(encoding="utf-8")
        current_sha = _sha256_text(current_text)
        after_sha = str(raw_file.get("after_sha256", ""))
        before_sha = str(raw_file.get("before_sha256", ""))
        if current_sha != after_sha and current_sha != before_sha:
            errors.append(RESTORE_MAP_CHANGED.format(map_name=map_path.name))
            continue

        backup_rel = str(raw_file.get("backup_path", ""))
        backup_path = (root / backup_rel).resolve()
        if not backup_path.is_relative_to(backups_root) or not backup_path.is_file():
            errors.append(RESTORE_BACKUP_MISSING.format(backup_path=backup_rel))
            continue
        backup_text = backup_path.read_text(encoding="utf-8")
        if _sha256_text(backup_text) != before_sha:
            errors.append(RESTORE_BACKUP_MISSING.format(backup_path=backup_rel))
            continue

        diff_text = ""
        if current_text != backup_text:
            diff_text = "".join(difflib.unified_diff( current_text.splitlines(keepends=True),
                backup_text.splitlines(keepends=True), fromfile=str(map_path), tofile=str(map_path), ))
        file_items.append(RestoreFilePreview( map_rel=map_path.resolve().relative_to(root_resolved).as_posix(),
            map_path=map_path, current_sha256=current_sha, target_sha256=before_sha,
            backup_path=backup_path, diff=diff_text, updated_text=backup_text, ))

    if errors:
        preview.errors.extend(errors)
        return preview
    preview.files = file_items
    preview.diff = "".join(item.diff for item in file_items if item.diff)
    preview.ok = True
    return preview


def apply_restore(root: Path, entry_id: str) -> tuple[RestorePreview, bool]:
    """Применяет проверенный откат с бэкапом текущего состояния и журналом события."""
    preview = preview_restore(root, entry_id)
    if not preview.ok:
        raise ValueError("; ".join(preview.errors))
    if not preview.has_changes:
        return preview, False

    op_id = uuid.uuid4().hex[:12]
    pre_texts = {item.map_path: item.map_path.read_text(encoding="utf-8") for item in preview.files}
    backup_map = make_backups(root, op_id, [(mp, text) for mp, text in pre_texts.items()])

    done: list[Path] = []
    try:
        for item in preview.files:
            _write_atomic_local(item.map_path, item.updated_text)
            on_disk = item.map_path.read_text(encoding="utf-8")
            if _sha256_text(on_disk) != item.target_sha256:
                raise OSError(f"контрольная сумма после восстановления не совпала: {item.map_path.name}")
            done.append(item.map_path)

        entry_payload = { "version": 1, "entry_id": op_id, "kind": "restore", "created_at": datetime.now(timezone.utc).isoformat(),
            "reverts_entry_id": entry_id, "result_hashes": [], "files": [ { "map_path": item.map_rel,
                    "before_sha256": item.current_sha256, "after_sha256": item.target_sha256,
                    "backup_path": backup_map[item.map_rel], } for item in preview.files ], }
        append_journal_entry(root, entry_payload)
    except Exception:
        rollback_errors: list[str] = []
        for map_path in reversed(done):
            prev_text = pre_texts[map_path]
            try:
                _write_atomic_local(map_path, prev_text)
                if _sha256_text(map_path.read_text(encoding="utf-8")) != _sha256_text(prev_text):
                    raise OSError("контрольная сумма после отката отката не совпала")
            except Exception as rb_exc:
                rollback_errors.append(f"{map_path}: {rb_exc}")
        if rollback_errors:
            raise ValueError( "не удалось восстановить и откатить часть файлов при сбое restore. "
                f"Данные могли измениться частично. Проверь бэкапы в .local/backups/{op_id}: " + "; ".join(rollback_errors) ) from None
        raise

    return preview, True


def format_restore_list(entries: list[dict[str, Any]], limit: int = JOURNAL_DISPLAY_LIMIT) -> str:
    """Форматирует последние записи журнала (новые сверху), ничего не меняя."""
    reverted = reverted_entry_ids(entries)
    tail = entries[-limit:][::-1] if limit > 0 else []
    lines = [ "restore_journal: OK", f"entries_shown: {len(tail)}", "write_performed: false", ]
    if not tail:
        lines.append("Журнал записей пока пуст. Записи появляются после подтвержденного record --write.")
        return "\n".join(lines)
    for item in tail:
        entry_id = str(item.get("entry_id", ""))
        kind = str(item.get("kind", ""))
        raw_files = item.get("files")
        names = []
        if isinstance(raw_files, list):
            for f_item in raw_files:
                if isinstance(f_item, dict):
                    names.append(Path(str(f_item.get("map_path", ""))).name)
        if kind == "apply":
            state = "откачена" if entry_id in reverted else "активна"
            lines.append(f"entry: {entry_id} | apply | {state} | files={', '.join(names) or 'none'}")
        else:
            target = str(item.get("reverts_entry_id", ""))
            lines.append(f"entry: {entry_id} | restore (откат записи {target}) | files={', '.join(names) or 'none'}")
    return "\n".join(lines)


def format_restore_preview(preview: RestorePreview) -> str:
    lines = [ f"restore: {'PASS' if preview.ok else 'FAIL'}", f"entry_id: {preview.target_entry_id}",
        f"errors: {len(preview.errors)}", *(f"error: {err}" for err in preview.errors), "write_performed: false", ]
    if preview.ok:
        changed_count = sum(1 for item in preview.files if item.diff)
        lines.append(f"changes: {changed_count}")
        lines.extend(f"file: {item.map_path.name} -> восстановить из бэкапа" for item in preview.files)
        if preview.has_changes:
            lines.append("confirmation_required: true")
            if preview.diff:
                lines.extend(("", preview.diff.rstrip("\n")))
            lines.extend(("", ( "Карты не изменены. Для отката этой записи выполни: "
                f"python3 -m zero restore --entry {preview.target_entry_id} --write" )))
        else:
            lines.append("Изменений нет: карты уже совпадают с состоянием до записи.")
    return "\n".join(lines)


def format_restore_apply(preview: RestorePreview, write_performed: bool) -> str:
    lines = [ f"restore_apply: {'PASS' if write_performed else 'NOOP'}",
        f"entry_id: {preview.target_entry_id}", f"write_performed: {'true' if write_performed else 'false'}", ]
    if write_performed:
        lines.append(f"reverted_entry: {preview.target_entry_id}")
        lines.append("Состояние карт восстановлено из бэкапов. Сам откат также добавлен в локальный журнал.")
    else:
        lines.append("Изменений нет, файлы карт и журнал не перезаписывались.")
    return "\n".join(lines)
