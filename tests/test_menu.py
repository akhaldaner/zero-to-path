from __future__ import annotations

import ast
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from zero import messages
from zero.cli import main
from zero.maps import SUBJECT_MAPS
from zero.workflows import apply_record_draft, preview_new_record

TOPIC_HEADER = "| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |"
TOPIC_SEP = "|---|---|---|---|---|---|---|---|---|---|"
RECALL_HEADER = "| topic_key | stage | last_recall | next_recall | failures | state |"
RECALL_SEP = "|---|---|---|---|---|---|"
REPO_ROOT = Path(__file__).resolve().parents[1]


def recall_block(
    topic: str = "topic-a",
    outcome: str = "pass",
    date: str = "2026-12-20",
    subject: str = "PY",
) -> str:
    body = f"subject: {subject}\ntopic_key: {topic}\ndate: {date}\noutcome: {outcome}\n"
    return "RECALL_RESULT\n```yaml\n" + body + "```\n"


def session_block(
    next_task: str = "новая задача MATH",
    date: str = "2026-12-20",
    subject: str = "MATH",
) -> str:
    rows = [
        f"subject: {subject}",
        f"date: {date}",
        "duration_min: 30",
        "artifact_id: unknown",
        "topic_key: unknown",
        "result: completed",
        "evidence: задача решена учеником",
        "debt: none_recorded",
        f"next_task: {next_task}",
        "recall_done: true",
    ]
    return "SESSION_RESULT\n```yaml\n" + "\n".join(rows) + "\n```\n"


def map_text() -> str:
    t_rows = (
        "| topic-a | тема а | L1 | unknown | unknown | unknown | mastered | unknown | 2026-12-01 | ev-a |\n"
        "| topic-b | тема б | L1 | unknown | unknown | unknown | mastered | unknown | 2026-12-01 | ev-b |\n"
    )
    r_rows = (
        "| topic-a | 1 | 2026-12-10 | 2026-12-13 | 0 | scheduled |\n"
        "| topic-b | 1 | 2026-12-10 | 2026-12-13 | 0 | scheduled |\n"
    )
    return (
        "# карта\n\n## 0. Мне сейчас важно\n\n- Предмет: Пример\n\n"
        "## Пример\n\ncurrent_task: ПРИМЕР_НЕ_ТРОГАТЬ\n\n"
        "## 5. Текущий уровень и фокус\n\ncurrent_level: L2\ncurrent_focus: фокус\n"
        "active_source: источник\nsource_location: 4.3\ncurrent_task: старая задача\n"
        "next_task: старая следующая\nactive_debt: none_recorded\nlast_confirmed_session: 2026-12-18\n\n"
        f"## 7. Таблица тем\n\n{TOPIC_HEADER}\n{TOPIC_SEP}\n{t_rows}\n"
        f"## 8. Состояние повторений\n\n{RECALL_HEADER}\n{RECALL_SEP}\n{r_rows}\n## 10. История\n\nстрока истории\n"
    )


@contextmanager
def make_repo_root():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "map_of_content").mkdir()
        for filename in SUBJECT_MAPS.values():
            (root / "map_of_content" / filename).write_text(
                map_text(), encoding="utf-8"
            )
        for doc in ("README.md", "CORE.md", "DECISIONS.md", "ROADMAP.md"):
            (root / doc).write_text(
                f"# {doc}\n\nСинтетический документ.\n", encoding="utf-8"
            )
        (root / ".gitignore").write_text("/.local/\n", encoding="utf-8")
        yield root


def map_bytes(root: Path) -> dict[str, bytes]:
    return {
        p.name: p.read_bytes() for p in sorted((root / "map_of_content").glob("*.md"))
    }


def all_files_snapshot(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file() and ".local" not in p.parts
    }


def run_main(root: Path, args: list[str], stdin_text: str = "") -> tuple[int, str, str]:
    out, err = StringIO(), StringIO()
    with (
        patch("sys.stdin", StringIO(stdin_text)),
        redirect_stdout(out),
        redirect_stderr(err),
    ):
        try:
            code = main(["--root", str(root), *args])
        except SystemExit as exc:
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


def menu_stdin(*lines: str) -> str:
    return "\n".join(lines) + "\n"


def field_of(out_text: str, name: str) -> str:
    for line in out_text.splitlines():
        if line.startswith(f"{name}: "):
            return line.split(": ", 1)[1].strip()
    raise AssertionError(f"{name} missing in output: {out_text[:300]}")


class M4BaseTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = self.enterContext(make_repo_root())


class DoctorTests(M4BaseTest):
    def test_doctor_cli_pass_read_only_and_core_ast_clean(self):
        before = all_files_snapshot(self.root)
        with patch(
            "builtins.input", side_effect=AssertionError("doctor must not call input")
        ):
            code, out, err = run_main(self.root, ["doctor"])
        self.assertEqual(code, 0, out + err)
        self.assertIn("doctor: PASS", out)
        self.assertIn("write_performed: false", out)
        self.assertNotIn("(", out)
        self.assertNotIn(")", out)
        self.assertNotIn("Traceback", out + err)
        self.assertEqual(err, "")
        self.assertEqual(all_files_snapshot(self.root), before)

        doctor_py = REPO_ROOT / "zero" / "doctor.py"
        self.assertTrue(doctor_py.is_file(), "zero/doctor.py must exist")
        tree = ast.parse(doctor_py.read_text(encoding="utf-8"))
        calls = {
            node.func.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        self.assertNotIn("print", calls)
        self.assertNotIn("input", calls)

    def test_doctor_pure_core_functions_run_without_stdout(self):
        self.assertTrue(
            (REPO_ROOT / "zero" / "doctor.py").is_file(), "zero/doctor.py must exist"
        )
        import importlib

        doctor_mod = importlib.import_module("zero.doctor")
        out = StringIO()
        with (
            patch("builtins.input", side_effect=AssertionError("input called")),
            redirect_stdout(out),
        ):
            report = doctor_mod.run_doctor(self.root)
            rendered = doctor_mod.format_doctor_report(report)
        self.assertTrue(report.ok, rendered)
        self.assertIn("doctor: PASS", rendered)
        self.assertEqual(out.getvalue(), "")

    def test_doctor_explains_corrupt_map_and_gitignore_in_russian(self):
        math_map = self.root / "map_of_content" / SUBJECT_MAPS["math"]
        math_map.write_text(
            map_text().replace("current_level: L2", "broken_key: L2"), encoding="utf-8"
        )
        (self.root / ".gitignore").write_text("# пусто\n", encoding="utf-8")
        before = all_files_snapshot(self.root)
        code, out, err = run_main(self.root, ["doctor"])
        self.assertEqual(code, 1, out + err)
        self.assertIn("doctor: FAIL", out)
        self.assertIn("current_level", out)
        self.assertIn("ключ", out)
        self.assertIn(".gitignore", out)
        self.assertIn("/.local/", out)
        self.assertIn("write_performed: false", out)
        self.assertNotIn("Traceback", out + err)
        self.assertEqual(err, "")
        self.assertEqual(all_files_snapshot(self.root), before)

    def test_doctor_missing_document_explained_without_traceback(self):
        (self.root / "DECISIONS.md").rename(self.root / "DECISIONS.saved")
        code, out, err = run_main(self.root, ["doctor"])
        self.assertEqual(code, 1, out + err)
        self.assertIn("doctor: FAIL", out)
        self.assertIn("DECISIONS.md", out)
        self.assertIn("отсутствует", out)
        self.assertNotIn("Traceback", out + err)
        self.assertEqual(err, "")


class MenuEntryAndNavigationTests(M4BaseTest):
    def test_menu_opens_on_no_subcommand_and_exits_on_0_q_and_eof(self):
        before = map_bytes(self.root)
        code, out, err = run_main(self.root, [], stdin_text="0\n")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Меню zero", out)
        self.assertIn("1. Начать занятие", out)
        self.assertIn("7. Проверить систему", out)
        self.assertIn("Выход из меню", out)
        self.assertNotIn("Traceback", out + err)

        self.assertEqual(run_main(self.root, [], stdin_text="q\n")[0], 0)
        code_eof, out_eof, _ = run_main(self.root, [], stdin_text="")
        self.assertEqual(code_eof, 0, out_eof)
        self.assertIn("Выход", out_eof)
        self.assertNotIn("Traceback", out_eof)
        self.assertEqual(map_bytes(self.root), before)

    def test_subprocess_python_dash_m_zero_without_command_opens_menu(self):
        before = map_bytes(self.root)
        env = dict(os.environ, PYTHONPATH=str(REPO_ROOT))
        proc = subprocess.run(
            [sys.executable, "-m", "zero", "--root", str(self.root)],
            input="0\n",
            text=True,
            capture_output=True,
            env=env,
            cwd=REPO_ROOT,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("Меню zero", proc.stdout)
        self.assertEqual(map_bytes(self.root), before)

    def test_direct_cli_preserved_and_doctor_in_help(self):
        code_help, out_help, _ = run_main(self.root, ["--help"])
        self.assertEqual(code_help, 0)
        self.assertIn("doctor", out_help)
        self.assertIn("record", out_help)

        code_audit, out_audit, _ = run_main(self.root, ["audit"])
        self.assertEqual((code_audit, "audit: PASS" in out_audit), (0, True))
        code_start, out_start, _ = run_main(self.root, ["start", "--minutes", "30"])
        self.assertEqual((code_start, "start: PASS" in out_start), (0, True))

    def test_menu_invalid_choice_doctor_item_and_ctrl_c_exit(self):
        code, out, err = run_main(self.root, [], stdin_text=menu_stdin("99", "7", "0"))
        self.assertEqual(code, 0, out + err)
        self.assertIn("Неизвестный пункт меню", out)
        self.assertIn("doctor: PASS", out)
        self.assertIn("Выход из меню", out)
        self.assertNotIn("Traceback", out + err)

        out_c = StringIO()
        with (
            patch("builtins.input", side_effect=KeyboardInterrupt),
            redirect_stdout(out_c),
        ):
            code_c = main(["--root", str(self.root)])
        self.assertEqual(code_c, 0)
        self.assertNotIn("Traceback", out_c.getvalue())

    def test_menu_item_1_start_outputs_terminal_block_without_writes(self):
        before = map_bytes(self.root)
        stdin_text = menu_stdin("1", "", "", "PY", "2026-12-20", "0")
        code, out, err = run_main(self.root, [], stdin_text=stdin_text)
        self.assertEqual(code, 0, out + err)
        self.assertIn("start: PASS", out)
        self.assertIn("minutes: 60", out)
        self.assertIn("recall_budget_min: 15", out)
        self.assertIn("write_performed: false", out)
        self.assertIn("Скопируй", out)
        self.assertIn(("`" * 4) + "text", out)
        self.assertIn("Выход из меню", out)
        self.assertEqual(map_bytes(self.root), before)
        self.assertFalse((self.root / ".local" / "journal.jsonl").exists())


class MenuRecordAndRestoreTests(M4BaseTest):
    def _cross_source(self) -> str:
        return (
            recall_block("topic-a", "pass", date="2026-12-20", subject="PY").rstrip(
                "\n"
            )
            + "\n\n"
            + recall_block("topic-b", "fail", date="2026-12-20", subject="MATH").rstrip(
                "\n"
            )
        )

    def test_menu_record_paste_end_diff_and_exact_yes_writes_maps_and_journal(self):
        src = self._cross_source()
        lines = ["2", "", *src.split("\n"), "END", "yes", "0"]
        before = map_bytes(self.root)
        code, out, err = run_main(self.root, [], stdin_text=menu_stdin(*lines))
        self.assertEqual(code, 0, out + err)
        self.assertIn("record: PASS", out)
        self.assertIn("subjects: MATH, PY", out)
        self.assertIn("confirmation_required: true", out)
        self.assertIn("record_apply: PASS", out)
        self.assertIn("journal_entry_id:", out)
        self.assertIn("Выход из меню", out)

        py_map = (self.root / "map_of_content" / SUBJECT_MAPS["python"]).read_text(
            encoding="utf-8"
        )
        math_map = (self.root / "map_of_content" / SUBJECT_MAPS["math"]).read_text(
            encoding="utf-8"
        )
        self.assertIn("| topic-a | 2 | 2026-12-20 |", py_map)
        self.assertIn("| topic-b | 0 | 2026-12-20 |", math_map)
        self.assertNotEqual(map_bytes(self.root), before)
        journal = self.root / ".local" / "journal.jsonl"
        self.assertTrue(journal.is_file())
        self.assertEqual(len(journal.read_text(encoding="utf-8").splitlines()), 1)

    def test_menu_record_cancel_keeps_maps_and_journal_untouched(self):
        src = self._cross_source()
        for answer in ("no", "YES", "да", ""):
            before = map_bytes(self.root)
            lines = ["2", "", *src.split("\n"), "END", answer, "0"]
            code, out, err = run_main(self.root, [], stdin_text=menu_stdin(*lines))
            self.assertEqual(code, 0, out + err)
            self.assertIn("confirmation_required: true", out)
            self.assertNotIn("record_apply:", out)
            self.assertIn("не выполнялась", out)
            self.assertIn("Выход из меню", out)
            self.assertEqual(map_bytes(self.root), before)
        self.assertFalse((self.root / ".local" / "journal.jsonl").exists())

    def test_menu_record_invalid_text_does_not_ask_confirm_and_recovers(self):
        lines = ["2", "", "просто проза без результатов", "END", "0"]
        before = map_bytes(self.root)
        code, out, err = run_main(self.root, [], stdin_text=menu_stdin(*lines))
        self.assertEqual(code, 0, out + err)
        self.assertIn("record: FAIL", out)
        self.assertIn("Выход из меню", out)
        self.assertNotIn("Traceback", out + err)
        self.assertEqual(map_bytes(self.root), before)
        self.assertFalse((self.root / ".local" / "journal.jsonl").exists())

    def test_menu_record_duplicate_offers_allow_duplicate_and_respects_choice(self):
        src = recall_block("topic-a", "pass", date="2026-12-20", subject="PY")
        p1 = preview_new_record(self.root, src)
        apply_record_draft(self.root, p1.draft_id)
        maps_after_first = map_bytes(self.root)

        lines_no = ["2", "", *src.split("\n"), "END", "no", "0"]
        code_no, out_no, _ = run_main(self.root, [], stdin_text=menu_stdin(*lines_no))
        self.assertEqual(code_no, 0, out_no)
        self.assertIn("record: FAIL", out_no)
        self.assertNotIn("record_apply: PASS", out_no)
        self.assertEqual(map_bytes(self.root), maps_after_first)

        lines_yes = ["2", "", *src.split("\n"), "END", "yes", "yes", "0"]
        code_yes, out_yes, err_yes = run_main(
            self.root, [], stdin_text=menu_stdin(*lines_yes)
        )
        self.assertEqual(code_yes, 0, out_yes + err_yes)
        self.assertIn("record_apply: PASS", out_yes)
        py_map = (self.root / "map_of_content" / SUBJECT_MAPS["python"]).read_text(
            encoding="utf-8"
        )
        self.assertIn("| topic-a | 3 | 2026-12-20 |", py_map)

    def test_menu_record_existing_draft_by_id_and_unknown_draft_error(self):
        p = preview_new_record(self.root, recall_block("topic-a", "pass"))
        code, out, err = run_main(
            self.root, [], stdin_text=menu_stdin("2", p.draft_id, "yes", "0")
        )
        self.assertEqual(code, 0, out + err)
        self.assertIn("record_apply: PASS", out)

        before = map_bytes(self.root)
        code_bad, out_bad, err_bad = run_main(
            self.root, [], stdin_text=menu_stdin("2", "ffffffffffff", "0")
        )
        self.assertEqual(code_bad, 0, out_bad + err_bad)
        self.assertIn("что произошло", out_bad)
        self.assertIn("что сделать дальше", out_bad)
        self.assertIn("Выход из меню", out_bad)
        self.assertNotIn("Traceback", out_bad + err_bad)
        self.assertEqual(map_bytes(self.root), before)

    def test_menu_restore_lists_previews_and_reverts_only_on_yes(self):
        src = (
            recall_block("topic-a", "pass", date="2026-12-20", subject="PY")
            + "\n"
            + recall_block("topic-b", "fail", date="2026-12-20", subject="MATH")
        )
        original = map_bytes(self.root)
        p = preview_new_record(self.root, src)
        apply_record_draft(self.root, p.draft_id)
        after_apply = map_bytes(self.root)
        journal = self.root / ".local" / "journal.jsonl"
        entry_id = json.loads(journal.read_text(encoding="utf-8").splitlines()[0])[
            "entry_id"
        ]

        code_no, out_no, _ = run_main(
            self.root, [], stdin_text=menu_stdin("3", entry_id, "no", "0")
        )
        self.assertEqual(code_no, 0, out_no)
        self.assertIn("restore: PASS", out_no)
        self.assertEqual(map_bytes(self.root), after_apply)

        code_yes, out_yes, err_yes = run_main(
            self.root, [], stdin_text=menu_stdin("3", entry_id, "yes", "0")
        )
        self.assertEqual(code_yes, 0, out_yes + err_yes)
        self.assertIn("restore_apply: PASS", out_yes)
        self.assertIn("Выход из меню", out_yes)
        self.assertEqual(map_bytes(self.root), original)


class MenuStatusBundleAndErrorsTests(M4BaseTest):
    def test_menu_item_4_show_and_item_5_plan_read_only(self):
        before = map_bytes(self.root)
        code, out, err = run_main(self.root, [], stdin_text=menu_stdin("4", "PY", "0"))
        self.assertEqual(code, 0, out + err)
        self.assertIn("Уровень: L2", out)
        self.assertIn("Выход из меню", out)

        code_p, out_p, err_p = run_main(self.root, [], stdin_text=menu_stdin("5", "", "", "", "2026-12-20", "0"))
        self.assertEqual(code_p, 0, out_p + err_p)
        self.assertIn("plan: PASS", out_p)
        self.assertIn("minutes: 60", out_p)
        self.assertIn("recall_budget_min: 15", out_p)
        self.assertEqual(map_bytes(self.root), before)

    def test_menu_item_6_bundle_terminal_block_without_creating_files(self):
        before_files = all_files_snapshot(self.root)
        code, out, err = run_main(self.root, [], stdin_text=menu_stdin("6", "MATH", "0"))
        self.assertEqual(code, 0, out + err)
        self.assertIn("MENTOR_BUNDLE", out)
        self.assertIn("write_performed: false", out)
        self.assertIn("Скопируй", out)
        self.assertIn("`" * 4, out)
        self.assertIn("Выход из меню", out)
        self.assertEqual(all_files_snapshot(self.root), before_files)
        self.assertFalse((self.root / ".local" / "mentor-math.md").exists())

    def test_menu_error_handler_explains_error_without_traceback(self):
        before = map_bytes(self.root)
        code, out, err = run_main(
            self.root, [], stdin_text=menu_stdin("1", "не_число", "0")
        )
        self.assertEqual(code, 0, out + err)
        self.assertIn("что произошло", out)
        self.assertIn("что сделать дальше", out)
        self.assertIn("Выход из меню", out)
        self.assertNotIn("Traceback", out + err)
        self.assertEqual(err, "")
        self.assertEqual(map_bytes(self.root), before)


class MenuEndToEndAndMessagesTests(M4BaseTest):
    def test_subprocess_menu_full_cycle_start_record_doctor_and_restore(self):
        env = dict(os.environ, PYTHONPATH=str(REPO_ROOT))
        before_py = (self.root / "map_of_content" / SUBJECT_MAPS["python"]).read_bytes()

        src = recall_block("topic-a", "pass", date="2026-12-20", subject="PY").rstrip(
            "\n"
        )
        first_stdin = menu_stdin(
            "1", "60", "15", "PY", "2026-12-20",
            "2", "", *src.split("\n"), "END", "yes",
            "7", "0",
        )
        p1 = subprocess.run(
            [sys.executable, "-m", "zero", "--root", str(self.root)],
            input=first_stdin,
            text=True,
            capture_output=True,
            env=env,
            cwd=REPO_ROOT,
            timeout=60,
        )
        self.assertEqual(p1.returncode, 0, p1.stderr + p1.stdout)
        self.assertIn("start: PASS", p1.stdout)
        self.assertIn("record_apply: PASS", p1.stdout)
        self.assertIn("doctor: PASS", p1.stdout)
        self.assertNotIn("Traceback", p1.stderr + p1.stdout)
        py_after = (self.root / "map_of_content" / SUBJECT_MAPS["python"]).read_bytes()
        self.assertNotEqual(py_after, before_py)
        entry_id = field_of(p1.stdout, "journal_entry_id")

        second_stdin = menu_stdin("3", entry_id, "yes", "7", "0")
        p2 = subprocess.run(
            [sys.executable, "-m", "zero", "--root", str(self.root)],
            input=second_stdin,
            text=True,
            capture_output=True,
            env=env,
            cwd=REPO_ROOT,
            timeout=60,
        )
        self.assertEqual(p2.returncode, 0, p2.stderr + p2.stdout)
        self.assertIn("restore_apply: PASS", p2.stdout)
        self.assertIn("doctor: PASS", p2.stdout)
        self.assertEqual(
            (self.root / "map_of_content" / SUBJECT_MAPS["python"]).read_bytes(),
            before_py,
        )

    def test_new_ui_strings_centralized_in_messages(self):
        for name in (
            "MENU_TITLE",
            "MENU_OPTIONS",
            "MENU_GOODBYE",
            "MENU_CONFIRM_WRITE_PROMPT",
            "MENU_RECORD_PASTE_HINT",
            "DOCTOR_HEADER_PASS",
            "DOCTOR_HEADER_FAIL",
        ):
            value = getattr(messages, name, None)
            self.assertIsNotNone(value, f"messages.{name} должен существовать")
            self.assertIsInstance(value, str)

    def test_menu_options_show_cli_commands_and_no_parens_in_dialogs(self):
        code, out, err = run_main(self.root, [], stdin_text=menu_stdin("0"))
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("(", out)
        self.assertNotIn(")", out)

        options = getattr(messages, "MENU_OPTIONS", "")
        self.assertIsInstance(options, str)
        expected = {
            1: "[python3 -m zero start]",
            2: "[python3 -m zero record]",
            3: "[python3 -m zero restore]",
            4: "[python3 -m zero show]",
            5: "[python3 -m zero plan]",
            6: "[python3 -m zero bundle mentor]",
            7: "[python3 -m zero doctor]",
        }
        option_lines = [line for line in options.splitlines() if line[:2] in tuple(f"{i}." for i in range(1, 8))]
        self.assertEqual(len(option_lines), 7, options)
        for num, suffix in expected.items():
            line = next(line for line in option_lines if line.startswith(f"{num}. "))
            self.assertTrue(line.endswith(suffix), f"{line} должна заканчиваться на {suffix}")

        for name in dir(messages):
            if name.startswith(("MENU_", "DOCTOR_")):
                value = getattr(messages, name)
                if isinstance(value, str):
                    self.assertNotIn("(", value, f"{name} содержит круглую скобку")
                    self.assertNotIn(")", value, f"{name} содержит круглую скобку")


if __name__ == "__main__":
    unittest.main()
