from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from zero.cli import main
from zero.maps import DEFAULT_ROOT, SUBJECT_CODES, SUBJECT_MAPS
from zero.plan import UPCOMING_LIMIT, build_plan, format_plan
from zero.recall_io import parse_recall_result
from zero.session import parse_session_result
from zero.workflows import COPY_FENCE, build_start, format_start

TOPIC_HEADER = "| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |"
TOPIC_SEPARATOR = "|---|---|---|---|---|---|---|---|---|---|"
RECALL_HEADER = "| topic_key | stage | last_recall | next_recall | failures | state |"
RECALL_SEPARATOR = "|---|---|---|---|---|---|"


def extract_copy_block(text: str) -> str:
    prefix = f"{COPY_FENCE}text\n"
    suffix = f"\n{COPY_FENCE}"
    assert text.count(COPY_FENCE) == 2, text
    start = text.index(prefix) + len(prefix)
    end = text.rindex(suffix)
    return text[start:end]


class WorkflowsTests(unittest.TestCase):
    def _topic_row(self, topic_key: str, confirmed_date: str = "2026-12-01") -> str:
        return (
            f"| {topic_key} | тема | L1 | unknown | unknown | unknown | mastered | "
            f"unknown | {confirmed_date} | evidence |\n"
        )

    def _recall_row(
        self,
        topic_key: str,
        next_recall: str = "unknown",
        state: str = "scheduled",
        stage: int = 0,
        last_recall: str = "unknown",
    ) -> str:
        return (
            f"| {topic_key} | {stage} | {last_recall} | "
            f"{next_recall} | 0 | {state} |\n"
        )

    def _map_text(
        self,
        current_task: str = "unknown",
        next_task: str = "unknown",
        topic_rows: str = "",
        recall_rows: str = "",
    ) -> str:
        return (
            "# карта\n\n"
            "## 5. Текущий уровень и фокус\n\n"
            "current_level: L1\n"
            "current_focus: тестовый фокус\n"
            "active_source: тестовый источник\n"
            "source_location: тестовый раздел\n"
            f"current_task: {current_task}\n"
            f"next_task: {next_task}\n"
            "active_debt: none_recorded\n"
            "last_confirmed_session: 2026-12-19\n\n"
            "## 7. Таблица тем\n\n"
            f"{TOPIC_HEADER}\n"
            f"{TOPIC_SEPARATOR}\n"
            f"{topic_rows}\n"
            "## 8. Состояние повторений\n\n"
            f"{RECALL_HEADER}\n"
            f"{RECALL_SEPARATOR}\n"
            f"{recall_rows}"
        )

    def _root(self, directory: str, maps: dict[str, str]) -> Path:
        root = Path(directory)
        maps_dir = root / "map_of_content"
        maps_dir.mkdir()
        for code, text in maps.items():
            name = SUBJECT_MAPS[SUBJECT_CODES[code]]
            (maps_dir / name).write_text(text, encoding="utf-8")
        return root

    def _snapshot(self, root: Path) -> dict[str, bytes]:
        return {
            str(path.relative_to(root)): path.read_bytes()
            for path in sorted(root.rglob("*"))
            if path.is_file()
        }

    def test_upcoming_excludes_due_unknown_and_needs_mentor(self) -> None:
        topic_rows = (
            self._topic_row("due-yesterday")
            + self._topic_row("due-today")
            + self._topic_row("future-a")
            + self._topic_row("future-b")
            + self._topic_row("unknown-date", "unknown")
            + self._topic_row("needs-mentor")
        )
        recall_rows = (
            self._recall_row("due-yesterday", "2026-12-19")
            + self._recall_row("due-today", "2026-12-20")
            + self._recall_row("future-a", "2026-12-22")
            + self._recall_row("future-b", "2026-12-22")
            + self._recall_row("unknown-date", "unknown")
            + self._recall_row("needs-mentor", "2026-12-25", state="needs_mentor")
        )
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(
                directory,
                {
                    "PY": self._map_text(
                        topic_rows=topic_rows, recall_rows=recall_rows
                    ),
                    "MATH": self._map_text(
                        topic_rows=self._topic_row("math-future"),
                        recall_rows=self._recall_row(
                            "math-future", "2026-12-21"
                        ),
                    ),
                },
            )
            plan = build_plan(root, "2026-12-20", 30, subject="PY")
            self.assertEqual(
                [(item.topic_key, item.next_recall) for item in plan.upcoming_recall],
                [("future-a", "2026-12-22"), ("future-b", "2026-12-22")],
            )
            self.assertEqual(plan.upcoming_recall_total, 2)
            self.assertEqual(
                [item.topic_key for item in plan.recall_queue],
                ["due-yesterday", "due-today"],
            )
            self.assertEqual(plan.main_minutes, 20)

    def test_upcoming_uses_bootstrapped_date_and_limit(self) -> None:
        topic_keys = [f"future-{index}" for index in range(UPCOMING_LIMIT + 2)]
        topic_rows = "".join(self._topic_row(key, "2026-12-20") for key in topic_keys)
        recall_rows = "".join(
            self._recall_row(key, "unknown") for key in topic_keys
        )
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(
                directory,
                {"PY": self._map_text(topic_rows=topic_rows, recall_rows=recall_rows)},
            )
            plan = build_plan(root, "2026-12-20", 20, subject="PY")
            self.assertEqual(plan.recall_status, "no_due")
            self.assertEqual(plan.recall_used_min, 0)
            self.assertEqual(plan.main_minutes, 20)
            self.assertEqual(len(plan.upcoming_recall), UPCOMING_LIMIT)
            self.assertEqual(plan.upcoming_recall_total, UPCOMING_LIMIT + 2)
            for item in plan.upcoming_recall:
                self.assertEqual(item.next_recall, "2026-12-21")
            plan_text = format_plan(plan)
            self.assertIn(f"upcoming_recall_total: {UPCOMING_LIMIT + 2}", plan_text)
            summary, mentor_text = plan_text.split("mentor_text:\n", 1)
            self.assertIn("future-0 | next_recall=2026-12-21", summary)
            self.assertNotIn("future-0", mentor_text)

    def test_no_upcoming_formats_none(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": self._map_text()})
            text = format_plan(build_plan(root, "2026-12-20", 30, subject="PY"))
            self.assertIn("upcoming_recall_total: 0\nupcoming_recall:\n- none\n", text)

    def test_returned_templates_parse_with_existing_validators(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(
                directory,
                {
                    "PY": self._map_text(
                        topic_rows=self._topic_row("variables"),
                        recall_rows=self._recall_row(
                            "variables", "2026-12-20"
                        ),
                    )
                },
            )
            plan = build_start(root, "2026-12-20", 30, subject="py")
            copied = extract_copy_block(format_start(plan))
            recall_label = "RECALL_RESULT\n"
            session_label = "SESSION_RESULT\n"
            self.assertEqual(copied.count("\n" + recall_label), 1)
            self.assertIn("\n" + session_label, "\n" + copied)
            recall_part = self._first_block(copied, "RECALL_RESULT")
            session_part = self._first_block(copied, "SESSION_RESULT")
            recall_report = parse_recall_result(recall_part)
            session_report = parse_session_result(session_part)
            self.assertTrue(recall_report.ok, recall_report.errors)
            self.assertEqual(recall_report.values["topic_key"], "variables")
            self.assertTrue(session_report.ok, session_report.errors)
            self.assertEqual(session_report.values["subject"], "PY")
            self.assertEqual(session_report.values["date"], "2026-12-20")
            self.assertEqual(session_report.values["recall_done"], "true")

    def _first_block(self, text: str, label: str) -> str:
        marker = f"{label}\n```yaml\n"
        start = text.index(marker) + len(f"{label}\n")
        end = text.index("\n```", start) + len("\n```")
        return text[start:end]

    def test_session_template_without_recall_sets_false(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": self._map_text()})
            plan = build_start(
                root, "2026-12-20", 30, recall_minutes=0, subject="PY"
            )
            copied = extract_copy_block(format_start(plan))
            session_part = self._first_block(copied, "SESSION_RESULT")
            report = parse_session_result(session_part)
            self.assertTrue(report.ok, report.errors)
            self.assertEqual(report.values["recall_done"], "false")
            self.assertIn("основное окно: 30 минут", copied)

    def test_all_time_on_recall_omits_session_template(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(
                directory,
                {
                    "PY": self._map_text(
                        topic_rows=self._topic_row("due-one"),
                        recall_rows=self._recall_row(
                            "due-one", "2026-12-20"
                        ),
                    )
                },
            )
            plan = build_start(
                root, "2026-12-20", 5, recall_minutes=5, subject="PY"
            )
            self.assertEqual(plan.main_minutes, 0)
            copied = extract_copy_block(format_start(plan))
            self.assertNotIn("\nSESSION_RESULT\n", "\n" + copied)
            self.assertIn("SESSION_RESULT за основное окно не формируй", copied)

    def test_start_matches_core_and_has_single_copy_block(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(
                directory,
                {
                    "PY": self._map_text(
                        current_task="основная задача",
                        topic_rows=self._topic_row("variables"),
                        recall_rows=self._recall_row(
                            "variables", "2026-12-20"
                        ),
                    )
                },
            )
            before = self._snapshot(root)
            plan = build_start(root, "2026-12-20", 30, subject="PY")
            self.assertEqual(
                plan,
                build_plan(root, "2026-12-20", 30, subject="PY"),
            )
            output = format_start(plan)
            copied = extract_copy_block(output)
            self.assertEqual(
                copied, format_plan(plan).split("mentor_text:\n", 1)[1]
            )
            self.assertEqual(output.count(COPY_FENCE), 2)
            self.assertIn("start: PASS", output)
            self.assertIn("write_performed: false", output)
            self.assertEqual(self._snapshot(root), before)

    def test_start_repeated_gives_identical_text(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": self._map_text()})
            first = format_start(build_start(root, "2026-12-20", 30, subject="PY"))
            second = format_start(build_start(root, "2026-12-20", 30, subject="PY"))
            self.assertEqual(first, second)

    def test_cli_start_success_and_bytes_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(
                directory,
                {"PY": self._map_text(current_task="разобрать словари")},
            )
            before = self._snapshot(root)
            output = StringIO()
            with redirect_stdout(output):
                code = main(
                    [
                        "--root",
                        str(root),
                        "start",
                        "--minutes",
                        "25",
                        "--subject",
                        "py",
                        "--date",
                        "2026-12-20",
                    ]
                )
            self.assertEqual(code, 0)
            text = output.getvalue()
            self.assertIn("start: PASS", text)
            self.assertIn("subject: PY", text)
            self.assertEqual(text.count(COPY_FENCE), 2)
            self.assertEqual(self._snapshot(root), before)

    def test_cli_start_invalid_parameters_no_traceback_no_write(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": self._map_text()})
            before = self._snapshot(root)
            cases = (
                ["--minutes", "0"],
                ["--minutes", "-5"],
                ["--minutes", "30", "--recall-minutes", "-1"],
                ["--minutes", "30", "--date", "2026-2-3"],
                ["--minutes", "30", "--date", "not-a-date"],
                ["--minutes", "30", "--date", ""],
                ["--minutes", "30", "--date", "2026-02-30"],
                ["--minutes", "30", "--subject", "ZZ"],
                ["--minutes", "30", "--subject", "CS"],
            )
            for extra in cases:
                with self.subTest(extra=extra):
                    output = StringIO()
                    errors = StringIO()
                    with redirect_stdout(output), redirect_stderr(errors):
                        code = main(["--root", str(root), "start", *extra])
                    self.assertEqual(code, 2)
                    self.assertEqual(output.getvalue(), "")
                    self.assertIn("error:", errors.getvalue())
                    self.assertNotIn("Traceback", errors.getvalue())
            self.assertEqual(self._snapshot(root), before)

    def test_cli_module_subprocess_start(self) -> None:
        before = self._snapshot(DEFAULT_ROOT / "map_of_content")
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "zero",
                "start",
                "--minutes",
                "30",
                "--subject",
                "PY",
                "--date",
                "2026-12-20",
            ],
            cwd=DEFAULT_ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("start: PASS", result.stdout)
        self.assertEqual(result.stdout.count(COPY_FENCE), 2)
        self.assertEqual(
            self._snapshot(DEFAULT_ROOT / "map_of_content"), before
        )


if __name__ == "__main__":
    unittest.main()
