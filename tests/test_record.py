from __future__ import annotations

from contextlib import contextmanager, redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from zero.cli import main
from zero.maps import DEFAULT_ROOT
from zero.plan import build_plan
from zero.session import parse_session_result
from zero.workflows import (
    apply_record_draft, build_record_preview, format_start,
    preview_new_record,
)

TOPIC_HEADER = "| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |"
TOPIC_SEP = "|---|---|---|---|---|---|---|---|---|---|"
RECALL_HEADER = "| topic_key | stage | last_recall | next_recall | failures | state |"
RECALL_SEP = "|---|---|---|---|---|---|"
PY_MAP = "python_map_of_content.md"
MATH_MAP = "math_map_of_content.md"


def recall_block(topic="variables", outcome="pass", date="2026-12-20", subject="PY", label=True):
    body = f"subject: {subject}\ntopic_key: {topic}\ndate: {date}\noutcome: {outcome}\n"
    return ("RECALL_RESULT\n" if label else "") + "```yaml\n" + body + "```"


def session_block(next_task="следующая задача", debt="none_recorded", date="2026-12-20", result="completed", subject="PY"):
    rows = [
        f"subject: {subject}", f"date: {date}", "duration_min: 30", "artifact_id: unknown",
        "topic_key: unknown", f"result: {result}", "evidence: решена задача учеником",
        f"debt: {debt}", f"next_task: {next_task}", "recall_done: true",
    ]
    return "SESSION_RESULT\n```yaml\n" + "\n".join(rows) + "\n```"


def plain_session(next_task="продолжить тему"):
    return (
        "subject: PY\ndate: 2026-12-20\nduration_min: 25\nartifact_id: unknown\n"
        "topic_key: unknown\nresult: partial\nevidence: попытка ученика\n"
        f"debt: нет\nnext_task: {next_task}\nrecall_done: true"
    )


def map_text(current_task="старая задача", next_task="старая следующая", last_session="2026-12-18", rows=None):
    t_rows = (
        "| variables | тема | L1 | unknown | unknown | unknown | mastered | unknown | 2026-12-01 | ev-v |\n"
        "| loops | тема | L1 | unknown | unknown | unknown | mastered | unknown | 2026-12-01 | ev-l |\n"
    )
    r_rows = rows or (
        "| variables | 1 | 2026-12-10 | 2026-12-13 | 0 | scheduled |\n"
        "| loops | 1 | 2026-12-10 | 2026-12-13 | 0 | scheduled |\n"
    )
    return (
        "# карта\n\n## 0. Мне сейчас важно\n\n- Уровень: L2; особая пометка\n\n"
        "## Пример\n\ncurrent_task: ПРИМЕР_НЕ_ТРОГАТЬ\n\n"
        "## 5. Текущий уровень и фокус\n\ncurrent_level: L2\ncurrent_focus: фокус\n"
        f"active_source: источник\nsource_location: 4.3\ncurrent_task: {current_task}\n"
        f"next_task: {next_task}\nactive_debt: none_recorded\nlast_confirmed_session: {last_session}\n\n"
        f"## 7. Таблица тем\n\n{TOPIC_HEADER}\n{TOPIC_SEP}\n{t_rows}\n"
        f"## 8. Состояние повторений\n\n{RECALL_HEADER}\n{RECALL_SEP}\n{r_rows}\n## 10. История\n\nстрока истории\n"
    )


@contextmanager
def make_root(maps=None):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "map_of_content").mkdir()
        for code, text in (maps or {"PY": map_text()}).items():
            name = PY_MAP if code == "PY" else MATH_MAP
            (root / "map_of_content" / name).write_text(text, encoding="utf-8")
        yield root


def map_bytes(root: Path):
    return {p.name: p.read_bytes() for p in sorted((root / "map_of_content").glob("*.md"))}


def run_cli(root: Path, args: list[str], stdin: str = ""):
    out, err = StringIO(), StringIO()
    with patch("sys.stdin", StringIO(stdin)), redirect_stdout(out), redirect_stderr(err):
        code = main(["--root", str(root), *args])
    return code, out.getvalue(), err.getvalue()


def draft_id_of(out_text: str) -> str:
    return re.search(r"draft_id: ([0-9a-f]{12})", out_text).group(1)


class RecordWorkflowTests(unittest.TestCase):
    def test_combined_preview_and_write_merges_both_sections(self):
        text = (
            "Комментарий ментора.\n" + recall_block("variables", "pass") + "\nПояснение.\n"
            + recall_block("loops", "fail") + "\n" + session_block(next_task="новая следующая", debt="DEBT-1") + "\nКонец."
        )
        with make_root() as root:
            pmap = root / "map_of_content" / PY_MAP
            before = pmap.read_bytes()
            before_s = before.decode("utf-8")
            p = preview_new_record(root, text)
            self.assertTrue(p.ok, p.errors)
            self.assertEqual((p.draft_status, p.subject, p.recall_topics), ("previewed", "PY", ["variables", "loops"]))
            for marker in ("--- ", "+++ "):
                self.assertEqual(sum(1 for line in p.diff.splitlines() if line.startswith(marker)), 1)
            self.assertEqual(pmap.read_bytes(), before)

            _, performed = apply_record_draft(root, p.draft_id)
            self.assertTrue(performed)
            updated = pmap.read_text(encoding="utf-8")
            self.assertIn("current_task: новая следующая\nnext_task: unknown\nactive_debt: DEBT-1\nlast_confirmed_session: 2026-12-20", updated)
            self.assertIn("| variables | 2 | 2026-12-20 | 2026-12-27 |", updated)
            self.assertIn("| loops | 0 | 2026-12-20 | 2026-12-21 | 1 | scheduled |", updated)
            self.assertIn(before_s.split("## 5.", 1)[0], updated)
            self.assertIn(before_s.split("## 7.", 1)[1].split("## 8.", 1)[0], updated)
            with self.assertRaises(ValueError):
                apply_record_draft(root, p.draft_id)
            self.assertEqual(pmap.read_text(encoding="utf-8"), updated)

    def test_only_recall_and_only_session_batches(self):
        with make_root() as root:
            p = preview_new_record(root, recall_block("variables"))
            self.assertTrue(p.ok and p.session_info == "none")
        with make_root() as root:
            p = preview_new_record(root, session_block())
            self.assertTrue(p.ok and p.recall_topics == [])
            _, performed = apply_record_draft(root, p.draft_id)
            self.assertTrue(performed)
            self.assertIn("| variables | 1 | 2026-12-10 | 2026-12-13 |", (root / "map_of_content" / PY_MAP).read_text(encoding="utf-8"))

    def test_recognition_variants_prose_and_skipped_yaml(self):
        source = (
            "Примечание: outcome здесь слово в прозе.\n"
            "**RECALL_RESULT**:\n\nsubject: PY\ntopic_key: variables\ndate: 2026-12-20\noutcome: pass\n\n"
            "```yaml\nsubject: PY\ntopic_key: loops\ndate: 2026-12-20\noutcome: skip\n```\n"
            + plain_session() + "\n\n```yaml\nlevel: L2\nprerequisites: []\n```\n"
        )
        with make_root() as root:
            p = preview_new_record(root, source)
            self.assertTrue(p.ok, p.errors)
            self.assertEqual(p.recall_topics, ["variables", "loops"])
            self.assertNotEqual(p.session_info, "none")
            self.assertEqual(p.skipped_yaml, 1)
            code, out_text, _ = run_cli(root, ["record", "--draft", p.draft_id])
            self.assertEqual(code, 2)
            self.assertIn("skipped_yaml: 1", out_text)
            self.assertIn("warning:", out_text)

    def test_missing_key_and_empty_labeled_block_fail_whole_batch(self):
        source = recall_block() + "\n\nRECALL_RESULT\ntopic_key: loops\ndate: 2026-12-20\n\n" + session_block()
        with make_root() as root:
            before = map_bytes(root)
            code, out_text, _ = run_cli(root, ["record"], stdin=source)
            self.assertEqual(code, 1)
            for s in ("record: FAIL", "RECALL_RESULT #2: missing key: outcome", "draft_status: invalid"):
                self.assertIn(s, out_text)
            self.assertEqual(map_bytes(root), before)
            code_w, _, err_w = run_cli(root, ["record", "--draft", draft_id_of(out_text), "--write"])
            self.assertEqual((code_w, map_bytes(root)), (2, before))
            self.assertIn("error:", err_w)

        with make_root() as root:
            p2 = build_record_preview(root, "RECALL_RESULT\n```yaml\ntopic_key: loops\noutcome: pass\n```")
            self.assertFalse(p2.ok)
            self.assertEqual(p2.skipped_yaml, 0)
            for key in ("date", "subject"):
                self.assertIn(f"missing key: {key}", "\n".join(p2.errors))
        with make_root() as root:
            p3 = build_record_preview(root, "RECALL_RESULT\nСлово без ключей\n")
            self.assertFalse(p3.ok)
            self.assertIn("missing key:", "\n".join(p3.errors))

    def test_no_result_blocks_reports_error(self):
        with make_root() as root:
            for text in ("", "Ментор объяснил тему: цикл for."):
                code, out_text, _ = run_cli(root, ["record"], stdin=text)
                self.assertEqual(code, 1)
                self.assertIn("результатные блоки не найдены", out_text)
                self.assertIn("draft_status: invalid", out_text)

    def test_batch_scope_rejections(self):
        cases = [
            (session_block() + "\n\n" + session_block(next_task="другая"), "не более одного SESSION_RESULT"),
            (recall_block("variables", "pass") + "\n\n" + recall_block("variables", "fail"), "несколько результатов для одной темы"),
            (recall_block() + "\n\n" + session_block(subject="MATH"), "разные предметы"),
            ("MASTERY_RESULT\n```yaml\ndecision: mastered\n```", "MASTERY_RESULT"),
            ("```yaml\ndecision: not_yet\n```", "MASTERY_RESULT"),
            ("SESSION_RESULT\n```yaml\nsubject: ZZ\n```", None),
        ]
        for source, expected in cases:
            with self.subTest(source=source[:30]), make_root({"PY": map_text(), "MATH": map_text()}) as root:
                before = map_bytes(root)
                p = build_record_preview(root, source)
                self.assertFalse(p.ok)
                if expected:
                    self.assertIn(expected, "\n".join(p.errors))
                self.assertEqual(map_bytes(root), before)

    def test_stale_dates_blocked_and_skip_exempt(self):
        with make_root() as root:
            p1 = build_record_preview(root, session_block(date="2026-12-17"))
            self.assertFalse(p1.ok)
            self.assertIn("stale SESSION_RESULT", "\n".join(p1.errors))
            p2 = build_record_preview(root, recall_block("variables", "pass", date="2026-12-09"))
            self.assertFalse(p2.ok)
            self.assertIn("stale RECALL_RESULT", "\n".join(p2.errors))
            self.assertTrue(build_record_preview(root, recall_block("variables", "skip", date="2026-12-09")).ok)
            self.assertTrue(build_record_preview(root, recall_block("variables", "pass", date="2026-12-10")).ok)

    def test_noop_draft_not_written(self):
        noop = (
            "SESSION_RESULT\nsubject: PY\ndate: 2026-12-18\nduration_min: unknown\n"
            "artifact_id: unknown\ntopic_key: unknown\nresult: partial\nevidence: повтор\n"
            "debt: none_recorded\nnext_task: старая следующая\nrecall_done: false"
        )
        with make_root() as root:
            before = map_bytes(root)
            code, out_text, _ = run_cli(root, ["record"], stdin=noop)
            self.assertEqual((code, "draft_status: noop" in out_text), (0, True))
            code_w, _, _ = run_cli(root, ["record", "--draft", draft_id_of(out_text), "--write"])
            self.assertEqual((code_w, map_bytes(root)), (2, before))

    def test_cli_two_processes_eof_write_and_double_apply_guard(self):
        source = recall_block() + "\n\n" + session_block()
        with make_root() as root:
            pmap = root / "map_of_content" / PY_MAP
            before = pmap.read_bytes()
            cmd = [sys.executable, "-m", "zero", "--root", str(root), "record"]
            p1 = subprocess.run(cmd, cwd=DEFAULT_ROOT, input=source, capture_output=True, text=True, timeout=30)
            self.assertEqual(p1.returncode, 2, p1.stderr)
            self.assertIn("record: PASS", p1.stdout)
            self.assertIn("Вставь скопированный текст", p1.stderr)
            self.assertEqual(pmap.read_bytes(), before)
            did = draft_id_of(p1.stdout)

            p2 = subprocess.run([*cmd, "--draft", did, "--write"], cwd=DEFAULT_ROOT, capture_output=True, text=True, timeout=30)
            self.assertEqual(p2.returncode, 0, p2.stderr)
            self.assertIn("write_performed: true", p2.stdout)
            after = pmap.read_bytes()
            self.assertIn("| variables | 2 | 2026-12-20 |", after.decode("utf-8"))

            p3 = subprocess.run([*cmd, "--draft", did, "--write"], cwd=DEFAULT_ROOT, capture_output=True, text=True, timeout=30)
            self.assertEqual(p3.returncode, 2)
            self.assertIn("защита от повтора", p3.stderr)
            self.assertEqual(pmap.read_bytes(), after)

    def test_cli_write_without_draft_and_bad_ids_rejected(self):
        with make_root() as root:
            before = map_bytes(root)
            code, _, err = run_cli(root, ["record", "--write"], stdin=recall_block())
            self.assertEqual(code, 2)
            self.assertIn("проверенному черновику", err)
            self.assertFalse((root / ".local").exists())
            for bad in ("../../etc/passwd", "zzzz", "a" * 40):
                self.assertEqual(run_cli(root, ["record", "--draft", bad, "--write"])[0], 2)
            self.assertEqual(map_bytes(root), before)

    def test_edited_md_requires_fresh_preview(self):
        with make_root() as root:
            p = preview_new_record(root, session_block(next_task="первая версия"))
            md = Path(p.draft_file)
            md.write_text(md.read_text(encoding="utf-8").replace("первая версия", "вторая версия"), encoding="utf-8")
            pmap = root / "map_of_content" / PY_MAP
            before = pmap.read_bytes()
            code, _, err = run_cli(root, ["record", "--draft", p.draft_id, "--write"])
            self.assertEqual((code, pmap.read_bytes()), (2, before))
            self.assertIn("текст черновика изменился после preview", err)
            code_p, out_p, _ = run_cli(root, ["record", "--draft", p.draft_id])
            self.assertEqual(code_p, 2)
            self.assertIn("вторая версия", out_p)
            apply_record_draft(root, p.draft_id)
            self.assertIn("current_task: вторая версия", pmap.read_text(encoding="utf-8"))

    def test_map_changed_after_preview_blocks_write(self):
        with make_root() as root:
            p = preview_new_record(root, session_block())
            pmap = root / "map_of_content" / PY_MAP
            pmap.write_text(pmap.read_text(encoding="utf-8").replace("current_task: старая задача", "current_task: внешняя правка"), encoding="utf-8")
            code, _, err = run_cli(root, ["record", "--draft", p.draft_id, "--write"])
            self.assertEqual(code, 2)
            self.assertIn("карта изменилась после preview", err)
            self.assertIn("внешняя правка", pmap.read_text(encoding="utf-8"))

    def test_tampered_map_path_rejected(self):
        with make_root() as root:
            p = preview_new_record(root, session_block())
            outside = root / "outside-test.md"
            outside.write_text("не трогать", encoding="utf-8")
            mp = root / ".local/drafts" / f"record-{p.draft_id}.json"
            meta = json.loads(mp.read_text(encoding="utf-8"))
            meta["map_path"] = str(outside)
            mp.write_text(json.dumps(meta), encoding="utf-8")
            with self.assertRaises(ValueError):
                apply_record_draft(root, p.draft_id)
            self.assertEqual(outside.read_text(encoding="utf-8"), "не трогать")

    def test_fault_injection_os_replace_failure_keeps_state(self):
        with make_root() as root:
            p = preview_new_record(root, session_block())
            pmap = root / "map_of_content" / PY_MAP
            before = pmap.read_bytes()

            def fail_map(src, dst):
                if Path(dst) == pmap:
                    raise OSError("simulated replace failure")
                os.replace(src, dst)

            with patch("zero.workflows.os.replace", side_effect=fail_map):
                with self.assertRaises(OSError):
                    apply_record_draft(root, p.draft_id)
            self.assertEqual(pmap.read_bytes(), before)
            self.assertEqual(list(pmap.parent.glob(".record-map-*.tmp")), [])
            mp = root / ".local/drafts" / f"record-{p.draft_id}.json"
            self.assertEqual(json.loads(mp.read_text(encoding="utf-8"))["status"], "previewed")
            self.assertTrue(apply_record_draft(root, p.draft_id)[1])

    def test_core_does_not_use_input_or_print_and_helpers_valid(self):
        self.assertTrue(parse_session_result(session_block()).ok)
        with make_root() as root:
            out = StringIO()
            with patch("builtins.input", side_effect=AssertionError("input called")), redirect_stdout(out):
                p = preview_new_record(root, session_block())
                apply_record_draft(root, p.draft_id)
            self.assertEqual(out.getvalue(), "")

    def test_real_map_copy_keeps_topics_and_section_zero(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copytree(DEFAULT_ROOT / "map_of_content", root / "map_of_content")
            pmap = root / "map_of_content" / PY_MAP
            before = pmap.read_text(encoding="utf-8")
            before_s0 = before.split("## 1.", 1)[0]
            before_topics = before.split("## 7.", 1)[1].split("## 8.", 1)[0]
            source = recall_block("variables", "pass", "2026-12-23") + "\n" + session_block(date="2026-12-23", result="partial")
            p = preview_new_record(root, source)
            self.assertTrue(p.ok, p.errors)
            apply_record_draft(root, p.draft_id)
            after = pmap.read_text(encoding="utf-8")
            self.assertTrue(after.startswith(before_s0))
            self.assertEqual(after.split("## 7.", 1)[1].split("## 8.", 1)[0], before_topics)
            self.assertIn("| variables | 1 | 2026-12-23 |", after)

    def test_non_yaml_code_examples_outer_wrapper_and_unclosed_fence(self):
        fake = (
            "```text\nRECALL_RESULT\nsubject: PY\ntopic_key: fake\noutcome: pass\n```\n"
            "```python\nSESSION_RESULT\nsubject: PY\nresult: fake\n```\n"
        )
        fence = "`" * 4
        inner = recall_block("variables") + "\n\n" + session_block()
        with make_root() as root:
            p = build_record_preview(root, fake + f"{fence}text\n{inner}\n{fence}\n")
            self.assertTrue(p.ok, p.errors)
            self.assertEqual(p.recall_topics, ["variables"])

        adjacent = (
            "RECALL_RESULT\nsubject: PY\ntopic_key: variables\ndate: 2026-12-20\noutcome: skip\n"
            "SESSION_RESULT\n" + plain_session().replace("duration_min: 25", "duration_min: unknown").replace("debt: нет", "debt: none_recorded")
        )
        with make_root() as root:
            p2 = build_record_preview(root, adjacent)
            self.assertTrue(p2.ok, p2.errors)
            self.assertEqual(p2.recall_topics, ["variables"])
            broken = "```yaml\nsubject: PY\ntopic_key: variables\ndate: 2026-12-20\noutcome: pass\n"
            p3 = build_record_preview(root, broken)
            self.assertFalse(p3.ok)
            self.assertEqual(p3.errors, ["результатные блоки не найдены во вставленном тексте"])

    def test_start_footer_uses_record_command(self):
        with make_root() as root:
            text = format_start(build_plan(root, "2026-12-20", 30, subject="PY"))
            self.assertIn("python3 -m zero record", text)


if __name__ == "__main__":
    unittest.main()
