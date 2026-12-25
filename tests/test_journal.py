from __future__ import annotations

from contextlib import contextmanager, redirect_stderr, redirect_stdout
from datetime import date, timedelta
import importlib
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from zero.cli import main
from zero.maps import DEFAULT_ROOT, SUBJECT_CODES, SUBJECT_MAPS
from zero.workflows import apply_record_draft, build_record_preview, preview_new_record

TOPIC_HEADER = "| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |"
TOPIC_SEP = "|---|---|---|---|---|---|---|---|---|---|"
RECALL_HEADER = "| topic_key | stage | last_recall | next_recall | failures | state |"
RECALL_SEP = "|---|---|---|---|---|---|"
REPO_ROOT = Path(__file__).resolve().parents[1]


def recall_block(topic: str = "topic-a", outcome: str = "pass", date: str = "2026-12-20", subject: str = "PY") -> str:
    body = f"subject: {subject}\ntopic_key: {topic}\ndate: {date}\noutcome: {outcome}\n"
    return "RECALL_RESULT\n```yaml\n" + body + "```"


def session_block( next_task: str = "следующая задача", debt: str = "none_recorded", date: str = "2026-12-20",
    result: str = "completed", subject: str = "PY", ) -> str:
    rows = [ f"subject: {subject}", f"date: {date}", "duration_min: 30", "artifact_id: unknown",
        "topic_key: unknown", f"result: {result}", "evidence: решена задача учеником",
        f"debt: {debt}", f"next_task: {next_task}", "recall_done: true", ]
    return "SESSION_RESULT\n```yaml\n" + "\n".join(rows) + "\n```"


def map_text() -> str:
    t_rows = ( "| topic-a | тема а | L1 | unknown | unknown | unknown | mastered | unknown | 2026-12-01 | ev-a |\n"
        "| topic-b | тема б | L1 | unknown | unknown | unknown | mastered | unknown | 2026-12-01 | ev-b |\n" )
    r_rows = ( "| topic-a | 1 | 2026-12-10 | 2026-12-13 | 0 | scheduled |\n"
        "| topic-b | 1 | 2026-12-10 | 2026-12-13 | 0 | scheduled |\n" )
    return (
        "# карта\n\n## 0. Мне сейчас важно\n\n- Особая пометка карты\n\n"
        "## Пример\n\ncurrent_task: ПРИМЕР_НЕ_ТРОГАТЬ\n\n"
        "## 5. Текущий уровень и фокус\n\ncurrent_level: L2\ncurrent_focus: фокус\n"
        "active_source: источник\nsource_location: 4.3\ncurrent_task: старая задача\n"
        "next_task: старая следующая\nactive_debt: none_recorded\nlast_confirmed_session: 2026-12-18\n\n"
        f"## 7. Таблица тем\n\n{TOPIC_HEADER}\n{TOPIC_SEP}\n{t_rows}\n"
        f"## 8. Состояние повторений\n\n{RECALL_HEADER}\n{RECALL_SEP}\n{r_rows}\n## 10. История\n\nстрока истории\n"
    )


@contextmanager
def make_root(subjects: tuple[str, ...] = ("PY", "MATH")):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "map_of_content").mkdir()
        for code in subjects:
            (root / "map_of_content" / SUBJECT_MAPS[SUBJECT_CODES[code]]).write_text(map_text(), encoding="utf-8")
        yield root


def map_file(root: Path, code: str) -> Path:
    return root / "map_of_content" / SUBJECT_MAPS[SUBJECT_CODES[code]]


def read_map(root: Path, code: str) -> str:
    return map_file(root, code).read_text(encoding="utf-8")


def map_bytes(root: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted((root / "map_of_content").glob("*.md"))}


def journal_lines(root: Path) -> list[str]:
    path = root / ".local" / "journal.jsonl"
    return [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] if path.is_file() else []


def journal_entries(root: Path) -> list[dict]:
    return [json.loads(line) for line in journal_lines(root)]


def run_cli(root: Path, args: list[str], stdin: str = "") -> tuple[int, str, str]:
    out, err = StringIO(), StringIO()
    with patch("sys.stdin", StringIO(stdin)), redirect_stdout(out), redirect_stderr(err):
        try:
            code = main(["--root", str(root), *args])
        except SystemExit as exc:
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


def field_of(out_text: str, name: str) -> str:
    for line in out_text.splitlines():
        if line.startswith(f"{name}: "):
            return line.split(": ", 1)[1].strip()
    raise AssertionError(f"{name} missing in output: {out_text[:250]}")


def ok_preview(root: Path, source: str, **kw):
    p = preview_new_record(root, source, **kw)
    assert p.ok, p.errors
    return p


def apply_cli_ok(root: Path, draft_id: str, extra: list[str] | None = None) -> str:
    code, out_text, err = run_cli(root, ["record", "--draft", draft_id, "--write", *(extra or [])])
    assert code == 0, (code, out_text, err)
    return out_text


class M3BaseTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = self.enterContext(make_root())


class CrossSubjectRecordTests(M3BaseTest):
    def test_cross_subject_recall_and_session_apply_to_separate_maps(self):
        source = "\n\n".join([recall_block("topic-a", "pass", subject="PY"), recall_block("topic-b", "fail", subject="MATH"),
            session_block(next_task="задача MATH", debt="долг MATH", subject="MATH"), ])
        root = self.root
        before = map_bytes(root)
        p = ok_preview(root, source)
        self.assertEqual((p.draft_status, set(p.subjects), len(p.files)), ("previewed", {"PY", "MATH"}, 2))
        self.assertEqual(map_bytes(root), before)
        meta_path = root / ".local" / "drafts" / f"record-{p.draft_id}.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        self.assertEqual((meta["version"], len(meta["files"])), (2, 2))

        applied, performed = apply_record_draft(root, p.draft_id)
        self.assertTrue(applied.ok and performed)
        py_text, math_text = read_map(root, "PY"), read_map(root, "MATH")
        self.assertIn("| topic-a | 2 | 2026-12-20 | 2026-12-27 |", py_text)
        self.assertIn("current_task: старая задача", py_text)
        self.assertIn("| topic-b | 0 | 2026-12-20 | 2026-12-21 | 1 | scheduled |", math_text)
        self.assertIn(
            "current_task: задача MATH\nnext_task: unknown\nactive_debt: долг MATH\nlast_confirmed_session: 2026-12-20", math_text, )
        self.assertIn("## 0. Мне сейчас важно\n\n- Особая пометка карты", py_text)
        self.assertIn("current_task: ПРИМЕР_НЕ_ТРОГАТЬ", math_text)

    def test_two_sessions_same_subject_rejected_but_different_subjects_allowed(self):
        root = self.root
        bad = session_block(subject="PY") + "\n\n" + session_block(next_task="еще", subject="PY")
        p_bad = build_record_preview(root, bad)
        self.assertFalse(p_bad.ok)
        self.assertIn("не более одного SESSION_RESULT", "\n".join(p_bad.errors))
        good = session_block(next_task="PY-задача", subject="PY") + "\n\n" + session_block(next_task="MATH-задача", subject="MATH" )
        out_w = apply_cli_ok(root, ok_preview(root, good).draft_id)
        self.assertIn("write_performed: true", out_w)
        self.assertIn("current_task: PY-задача", read_map(root, "PY"))
        self.assertIn("current_task: MATH-задача", read_map(root, "MATH"))

    def test_same_topic_key_in_different_subjects_allowed(self):
        root = self.root
        src = recall_block("topic-a", subject="PY") + "\n\n" + recall_block("topic-a", subject="MATH")
        out_w = apply_cli_ok(root, ok_preview(root, src).draft_id)
        self.assertIn("write_performed: true", out_w)

    def test_second_map_external_change_blocks_whole_batch(self):
        src = recall_block("topic-a", subject="PY") + "\n\n" + session_block(subject="MATH")
        root = self.root
        p = ok_preview(root, src)
        math_file = map_file(root, "MATH")
        math_file.write_text(map_text().replace("current_task: старая задача", "current_task: чужая правка"), encoding="utf-8")
        edited = map_bytes(root)
        code, _, err = run_cli(root, ["record", "--draft", p.draft_id, "--write"])
        self.assertEqual((code, map_bytes(root)), (2, edited))
        self.assertIn("карта изменилась после preview", err)
        self.assertEqual(journal_entries(root), [])

    def test_tampered_second_file_map_path_rejected(self):
        src = recall_block("topic-a", subject="PY") + "\n\n" + recall_block("topic-a", subject="MATH")
        root = self.root
        p = ok_preview(root, src)
        outside = root / "outside.md"
        outside.write_text("не трогать", encoding="utf-8")
        meta_path = root / ".local" / "drafts" / f"record-{p.draft_id}.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["files"][1]["map_path"] = str(outside)
        meta_path.write_text(json.dumps(meta), encoding="utf-8")
        before = map_bytes(root)
        with self.assertRaises(ValueError):
            apply_record_draft(root, p.draft_id)
        self.assertEqual(outside.read_text(encoding="utf-8"), "не трогать")
        self.assertEqual(map_bytes(root), before)


class DuplicateAndJournalTests(M3BaseTest):
    def test_duplicate_new_import_blocked_without_flag_and_allowed_with_flag(self):
        root = self.root
        src = recall_block("topic-a", "pass", date="2026-12-20", subject="PY")
        p1 = ok_preview(root, src)
        self.assertTrue(apply_record_draft(root, p1.draft_id)[1])
        self.assertIn("| topic-a | 2 | 2026-12-20 |", read_map(root, "PY"))

        p2 = preview_new_record(root, src)
        self.assertFalse(p2.ok)
        self.assertIn("повторного импорта", "\n".join(p2.errors))
        self.assertEqual(p2.draft_status, "invalid")
        code, out_text, _ = run_cli(root, ["record"], stdin=src)
        self.assertEqual(code, 1)
        self.assertIn("draft_status: invalid", out_text)

        code_p, out_p, _ = run_cli(root, ["record", "--allow-duplicate"], stdin=src)
        self.assertEqual(code_p, 2, out_p)
        self.assertIn("confirmation_required: true", out_p)
        dup_id = field_of(out_p, "draft_id")
        out_w = apply_cli_ok(root, dup_id, ["--allow-duplicate"])
        self.assertIn("write_performed: true", out_w)
        self.assertIn("| topic-a | 3 | 2026-12-20 |", read_map(root, "PY"))

        noop_src = session_block(next_task="noop-шаг", result="partial", date="2026-12-21")
        apply_record_draft(root, ok_preview(root, noop_src).draft_id)
        journal_before, map_before = len(journal_entries(root)), map_bytes(root)
        p_noop = ok_preview(root, noop_src, allow_duplicate=True)
        self.assertEqual((p_noop.draft_status, p_noop.changes), ("noop", []))
        self.assertEqual((len(journal_entries(root)), map_bytes(root)), (journal_before, map_before))

    def test_allow_duplicate_on_cli_write_for_second_prebuilt_draft(self):
        root = self.root
        src = recall_block("topic-a", "pass", date="2026-12-20", subject="PY")
        p_a, p_b = ok_preview(root, src), ok_preview(root, src)
        self.assertTrue(apply_record_draft(root, p_a.draft_id)[1])
        code_reprev, out_reprev, _ = run_cli(root, ["record", "--draft", p_b.draft_id])
        self.assertEqual(code_reprev, 1)
        self.assertIn("повторного импорта", out_reprev)

        code_allow_p, out_allow_p, _ = run_cli(root, ["record", "--draft", p_b.draft_id, "--allow-duplicate"])
        self.assertEqual(code_allow_p, 2, out_allow_p)
        self.assertIn("confirmation_required: true", out_allow_p)
        before_b = map_bytes(root)
        apply_cli_ok(root, p_b.draft_id)
        self.assertNotEqual(map_bytes(root), before_b)

    def test_journal_and_backups_created_only_on_real_write_and_local_only(self):
        root = self.root
        p_noop = ok_preview(root, recall_block("topic-a", "skip"))
        self.assertEqual(p_noop.draft_status, "noop")
        with self.assertRaises(ValueError):
            apply_record_draft(root, p_noop.draft_id)
        self.assertFalse((root / ".local" / "journal.jsonl").exists())
        self.assertFalse((root / ".local" / "backups").exists())

        src = recall_block("topic-a", "pass", subject="PY") + "\n\n" + recall_block("topic-b", "pass", subject="MATH")
        before = map_bytes(root)
        code, out_prev, _ = run_cli(root, ["record"], stdin=src)
        self.assertEqual(code, 2)
        self.assertFalse((root / ".local" / "journal.jsonl").exists())
        apply_cli_ok(root, field_of(out_prev, "draft_id"))
        entries = journal_entries(root)
        self.assertEqual(len(entries), 1)
        self.assertEqual((entries[0]["kind"], len(entries[0]["files"])), ("apply", 2))
        for item in entries[0]["files"]:
            backup_rel = str(item["backup_path"])
            self.assertTrue(backup_rel.startswith(".local/backups/"))
            self.assertEqual((root / backup_rel).read_bytes(), before[Path(item["map_path"]).name])

        gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("/.local/", gitignore)
        self.assertTrue(str(Path(".local") / "journal.jsonl").startswith(".local"))


class RecordRollbackTests(M3BaseTest):
    def test_second_map_failure_rolls_back_first_map_and_keeps_draft_usable(self):
        src = session_block(next_task="PY-новая", subject="PY") + "\n\n" + session_block(next_task="MATH-новая", subject="MATH" )
        root = self.root
        p = ok_preview(root, src)
        before = map_bytes(root)
        math_name, state = SUBJECT_MAPS["math"], {"failed": False}

        def fail_once_on_math(src_p, dst):
            if Path(dst).name == math_name and not state["failed"]:
                state["failed"] = True
                raise OSError("simulated second map failure")
            os.replace(src_p, dst)

        with patch("zero.workflows.os.replace", side_effect=fail_once_on_math):
            with self.assertRaises(OSError):
                apply_record_draft(root, p.draft_id)
        self.assertEqual(map_bytes(root), before)
        self.assertEqual(journal_entries(root), [])
        meta_path = root / ".local" / "drafts" / f"record-{p.draft_id}.json"
        self.assertEqual(json.loads(meta_path.read_text(encoding="utf-8"))["status"], "previewed")
        self.assertEqual(list((root / "map_of_content").glob(".record-map-*.tmp")), [])
        self.assertTrue(apply_record_draft(root, p.draft_id)[1])
        self.assertNotEqual(map_bytes(root), before)

    def test_permanent_second_map_failure_still_restores_first_map(self):
        src = recall_block("topic-a", "pass", subject="PY") + "\n\n" + recall_block("topic-b", "pass", subject="MATH")
        root = self.root
        p = ok_preview(root, src)
        before = map_bytes(root)
        math_name, real_replace = SUBJECT_MAPS["math"], os.replace

        def fail_math_always(src_p, dst):
            if Path(dst).name == math_name:
                raise OSError("math disk permanently unavailable")
            real_replace(src_p, dst)

        with patch("zero.workflows.os.replace", side_effect=fail_math_always):
            with self.assertRaises(OSError):
                apply_record_draft(root, p.draft_id)
        self.assertEqual(map_bytes(root), before)
        self.assertEqual(journal_entries(root), [])

    def test_rollback_itself_failure_reports_unrecovered_file_and_backup(self):
        src = recall_block("topic-a", "pass", subject="PY") + "\n\n" + recall_block("topic-b", "pass", subject="MATH")
        root = self.root
        p = ok_preview(root, src)
        math_name, py_name = SUBJECT_MAPS["math"], SUBJECT_MAPS["python"]
        map_dir, real_replace = root / "map_of_content", os.replace
        state = {"math_written": False}

        def fail_py_and_math_rollback(src_p, dst):
            dst_path = Path(dst)
            if dst_path.parent != map_dir:
                real_replace(src_p, dst)
                return
            if dst_path.name == py_name:
                raise OSError("second map PY write failed")
            if dst_path.name == math_name:
                if not state["math_written"]:
                    state["math_written"] = True
                    real_replace(src_p, dst)
                    return
                raise OSError("first map MATH rollback failed")
            real_replace(src_p, dst)

        with patch("zero.workflows.os.replace", side_effect=fail_py_and_math_rollback):
            with self.assertRaises(ValueError) as ctx:
                apply_record_draft(root, p.draft_id)
        message = str(ctx.exception)
        self.assertIn("откат", message.lower())
        self.assertIn(math_name, message)
        self.assertIn("backups", message)
        self.assertEqual(journal_entries(root), [])


class RestoreTests(M3BaseTest):
    def test_restore_without_flags_lists_last_10_read_only(self):
        root = self.root
        ids: list[str] = []
        for day in range(1, 13):
            date_str = (date(2026, 12, 20) + timedelta(days=day)).isoformat()
            src = session_block(next_task=f"task-{day}", result="partial", date=date_str, subject="PY")
            out_w = apply_cli_ok(root, ok_preview(root, src).draft_id)
            ids.append(field_of(out_w, "journal_entry_id"))
        self.assertEqual(len(journal_entries(root)), 12)
        maps_before = map_bytes(root)
        journal_before = (root / ".local" / "journal.jsonl").read_bytes()
        code, out_text, _ = run_cli(root, ["restore"])
        self.assertEqual(code, 0)
        self.assertIn("write_performed: false", out_text)
        self.assertIn(ids[-1], out_text)
        self.assertIn(ids[-10], out_text)
        self.assertNotIn(ids[0], out_text)
        self.assertNotIn(ids[1], out_text)
        self.assertEqual((map_bytes(root), (root / ".local" / "journal.jsonl").read_bytes()), (maps_before, journal_before))

    def _apply_cross_batch(self, root: Path) -> str:
        src = ( recall_block("topic-a", "pass", date="2026-12-20", subject="PY") + "\n\n"
            + session_block(next_task="m", subject="MATH", date="2026-12-20") )
        return field_of(apply_cli_ok(root, ok_preview(root, src).draft_id), "journal_entry_id")

    def test_restore_preview_then_write_reverts_all_maps_and_appends_journal(self):
        root = self.root
        original_bytes = map_bytes(root)
        entry_id = self._apply_cross_batch(root)
        after_apply = map_bytes(root)
        self.assertNotEqual(after_apply, original_bytes)
        lines_before = len(journal_lines(root))

        code_p, out_p, _ = run_cli(root, ["restore", "--entry", entry_id])
        self.assertEqual(code_p, 2, out_p)
        self.assertIn("confirmation_required: true", out_p)
        self.assertEqual(map_bytes(root), after_apply)

        code_w, out_w, err_w = run_cli(root, ["restore", "--entry", entry_id, "--write"])
        self.assertEqual(code_w, 0, (out_w, err_w))
        self.assertIn("write_performed: true", out_w)
        self.assertEqual(map_bytes(root), original_bytes)
        self.assertEqual(len(journal_lines(root)), lines_before + 1)
        self.assertEqual([item["kind"] for item in journal_entries(root)], ["apply", "restore"])
        _, out_list, _ = run_cli(root, ["restore"])
        self.assertIn("откачена", out_list)

    def test_reimport_after_restore_is_not_treated_as_active_duplicate(self):
        root = self.root
        src = session_block(next_task="повтор после отката", result="partial", date="2026-12-20")
        apply_record_draft(root, ok_preview(root, src).draft_id)
        entries = journal_entries(root)
        self.assertEqual(len(entries), 1)
        entry_id = str(entries[0]["entry_id"])
        code_r, out_r, err_r = run_cli(root, ["restore", "--entry", entry_id, "--write"])
        self.assertEqual(code_r, 0, (out_r, err_r))
        self.assertTrue(preview_new_record(root, src).ok)

    def test_restore_only_latest_active_entry_lifo_guard(self):
        root = self.root
        apply_record_draft(root, ok_preview(root, session_block(next_task="шаг А", result="partial", date="2026-12-20" )).draft_id)
        pb = ok_preview(root, session_block(next_task="шаг Б", result="partial", date="2026-12-21"))
        apply_cli_ok(root, pb.draft_id)
        apply_ids = [e["entry_id"] for e in journal_entries(root) if e["kind"] == "apply"]
        self.assertEqual(len(apply_ids), 2)
        id_a, id_b = apply_ids

        code_old, out_old, _ = run_cli(root, ["restore", "--entry", id_a])
        self.assertEqual(code_old, 1)
        self.assertIn(id_b, out_old)
        self.assertEqual(run_cli(root, ["restore", "--entry", id_b, "--write"])[0], 0)
        self.assertEqual(run_cli(root, ["restore", "--entry", id_a, "--write"])[0], 0)
        self.assertIn("current_task: старая задача", read_map(root, "PY"))

    def test_restore_refuses_externally_modified_map(self):
        root = self.root
        entry_id = self._apply_cross_batch(root)
        py_map = map_file(root, "PY")
        py_map.write_text(py_map.read_text(encoding="utf-8") + "\nручная правка\n", encoding="utf-8")
        before, lines_before = map_bytes(root), len(journal_lines(root))
        code_w, _, err_w = run_cli(root, ["restore", "--entry", entry_id, "--write"])
        self.assertEqual((code_w, map_bytes(root), len(journal_lines(root))), (2, before, lines_before))
        self.assertIn("error:", err_w)

    def test_restore_fault_injection_rolls_back_partial_restore(self):
        root = self.root
        entry_id = self._apply_cross_batch(root)
        applied_bytes = map_bytes(root)
        jm = importlib.import_module("zero.journal")
        math_name, state, real_replace = SUBJECT_MAPS["math"], {"failed": False}, os.replace

        def fail_math_restore_once(src_p, dst):
            if Path(dst).name == math_name and not state["failed"]:
                state["failed"] = True
                raise OSError("restore map 2 failed")
            real_replace(src_p, dst)

        lines_before = len(journal_lines(root))
        with patch("zero.journal.os.replace", side_effect=fail_math_restore_once):
            with self.assertRaises(OSError):
                jm.apply_restore(root, entry_id)
        self.assertEqual(map_bytes(root), applied_bytes)
        self.assertEqual(len(journal_lines(root)), lines_before)
        self.assertTrue(jm.apply_restore(root, entry_id)[1])

    def test_restore_write_without_entry_and_core_no_print_or_input(self):
        root = self.root
        code, _, err = run_cli(root, ["restore", "--write"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)
        self.assertEqual(journal_lines(root), [])
        jm = importlib.import_module("zero.journal")
        out = StringIO()
        with patch("builtins.input", side_effect=AssertionError("input called")), redirect_stdout(out):
            preview_new_record(root, recall_block("topic-a", "skip"))
            rp = jm.preview_restore(root, "0123456789ab")
        self.assertIsNotNone(rp)
        self.assertEqual(out.getvalue(), "")


class EndToEndJournalCliTests(unittest.TestCase):
    def test_subprocess_on_copy_of_real_maps_full_cycle_and_audit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            shutil.copytree(DEFAULT_ROOT / "map_of_content", root / "map_of_content")
            for doc in ("pyproject.toml", "README.md", "CORE.md", "DECISIONS.md", "ROADMAP.md"):
                shutil.copy2(DEFAULT_ROOT / doc, root / doc)
            py_map, math_map = map_file(root, "PY"), map_file(root, "MATH")
            before_py, before_math = py_map.read_bytes(), math_map.read_bytes()

            math_topic, in_recall = None, False
            for line in math_map.read_text(encoding="utf-8").splitlines():
                if line.startswith("## ") and "Состояние повторений" in line:
                    in_recall = True
                    continue
                if in_recall and line.startswith("## "):
                    break
                if in_recall and line.startswith("| ") and not line.startswith("| topic_key"):
                    math_topic = line.split("|")[1].strip()
                    break
            self.assertIsNotNone(math_topic)
            src = (session_block(next_task="синтетическая задача PY", date="2026-12-20", subject="PY", result="partial")
                + "\n\n" + recall_block(str(math_topic), "pass", date="2026-12-20", subject="MATH"))
            env = dict(os.environ, PYTHONPATH=str(REPO_ROOT))
            base = [sys.executable, "-m", "zero", "--root", str(root)]

            def run_sub(extra: list[str], stdin_text: str = "") -> subprocess.CompletedProcess[str]:
                return subprocess.run(base + extra, input=stdin_text or None, text=True, capture_output=True, env=env)

            p1 = run_sub(["record"], src)
            self.assertEqual(p1.returncode, 2, p1.stderr + p1.stdout)
            self.assertEqual(py_map.read_bytes(), before_py)
            w1 = run_sub(["record", "--draft", field_of(p1.stdout, "draft_id"), "--write"])
            self.assertEqual(w1.returncode, 0, w1.stderr + w1.stdout)
            self.assertNotEqual(py_map.read_bytes(), before_py)
            entry_id = field_of(w1.stdout, "journal_entry_id")

            self.assertEqual(run_sub(["record"], src).returncode, 1)
            ls = run_sub(["restore"])
            self.assertEqual((ls.returncode, entry_id in ls.stdout), (0, True))
            rw = run_sub(["restore", "--entry", entry_id, "--write"])
            self.assertEqual(rw.returncode, 0, rw.stderr + rw.stdout)
            self.assertEqual((py_map.read_bytes(), math_map.read_bytes()), (before_py, before_math))
            audit = run_sub(["audit"])
            self.assertEqual((audit.returncode, "audit: PASS" in audit.stdout), (0, True))


if __name__ == "__main__":
    unittest.main()
