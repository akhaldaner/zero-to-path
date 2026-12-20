from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest

from zero.cli import main
from zero.maps import DEFAULT_ROOT, SUBJECT_CODES, SUBJECT_MAPS
from zero.plan import NO_TASK_TEXT, build_plan, format_plan

TOPIC_HEADER = "| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |"
TOPIC_SEPARATOR = "|---|---|---|---|---|---|---|---|---|---|"
RECALL_HEADER = "| topic_key | stage | last_recall | next_recall | failures | state |"
RECALL_SEPARATOR = "|---|---|---|---|---|---|"


class PlanTests(unittest.TestCase):
    def _topic_row(self, topic_key: str, confirmed_date: str) -> str:
        return (
            f"| {topic_key} | тема | L1 | unknown | unknown | unknown | mastered | "
            f"unknown | {confirmed_date} | evidence |\n"
        )

    def _recall_row(self, topic_key: str) -> str:
        return f"| {topic_key} | 0 | unknown | unknown | 0 | scheduled |\n"

    def _map_text(
        self,
        last_confirmed_session: str = "unknown",
        current_task: str = "unknown",
        next_task: str = "unknown",
        topic_rows: str = "",
        recall_rows: str = "",
    ) -> str:
        return (
            "# карта\n"
            "\n"
            "## 5. Текущий уровень и фокус\n"
            "\n"
            "current_level: L1\n"
            "current_focus: тестовый фокус\n"
            "active_source: тестовый источник\n"
            "source_location: тестовый раздел\n"
            f"current_task: {current_task}\n"
            f"next_task: {next_task}\n"
            "active_debt: none_recorded\n"
            f"last_confirmed_session: {last_confirmed_session}\n"
            "\n"
            "## 7. Таблица тем\n"
            "\n"
            f"{TOPIC_HEADER}\n"
            f"{TOPIC_SEPARATOR}\n"
            f"{topic_rows}"
            "\n"
            "## 8. Состояние повторений\n"
            "\n"
            f"{RECALL_HEADER}\n"
            f"{RECALL_SEPARATOR}\n"
            f"{recall_rows}"
        )

    def _two_due_map(self, last_confirmed_session: str = "unknown") -> str:
        return self._map_text(
            last_confirmed_session=last_confirmed_session,
            topic_rows=self._topic_row("topic-a", "2026-12-01")
            + self._topic_row("topic-b", "2026-12-05"),
            recall_rows=self._recall_row("topic-a") + self._recall_row("topic-b"),
        )

    def _root(self, directory: str, maps: dict[str, str]) -> Path:
        root = Path(directory)
        maps_dir = root / "map_of_content"
        maps_dir.mkdir()
        for code, text in maps.items():
            name = SUBJECT_MAPS[SUBJECT_CODES[code]]
            (maps_dir / name).write_text(text, encoding="utf-8")
        return root

    def _map_bytes(self, root: Path) -> dict[str, bytes]:
        return {
            path.name: path.read_bytes()
            for path in sorted((root / "map_of_content").glob("*.md"))
        }

    def test_selects_oldest_last_confirmed_session(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(
                directory,
                {
                    "PY": self._map_text(last_confirmed_session="2026-12-10"),
                    "MATH": self._map_text(last_confirmed_session="2026-12-01"),
                },
            )
            plan = build_plan(root, "2026-12-20", 30)
            self.assertEqual(plan.subject, "MATH")

    def test_unknown_session_is_oldest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(
                directory,
                {
                    "PY": self._map_text(last_confirmed_session="2026-01-01"),
                    "MATH": self._map_text(),
                },
            )
            plan = build_plan(root, "2026-12-20", 30)
            self.assertEqual(plan.subject, "MATH")

    def test_equal_session_prefers_earlier_due_recall(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(
                directory,
                {
                    "PY": self._map_text(
                        last_confirmed_session="2026-12-01",
                        topic_rows=self._topic_row("py-topic", "2026-12-10"),
                        recall_rows=self._recall_row("py-topic"),
                    ),
                    "MATH": self._map_text(
                        last_confirmed_session="2026-12-01",
                        topic_rows=self._topic_row("math-topic", "2026-12-01"),
                        recall_rows=self._recall_row("math-topic"),
                    ),
                },
            )
            plan = build_plan(root, "2026-12-20", 30)
            self.assertEqual(plan.subject, "MATH")
            self.assertEqual(plan.recall_queue[0].topic_key, "math-topic")

    def test_full_tie_is_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(
                directory, {"PY": self._map_text(), "MATH": self._map_text()}
            )
            first = build_plan(root, "2026-12-20", 30)
            second = build_plan(root, "2026-12-20", 30)
            self.assertIn(first.subject, {"PY", "MATH"})
            self.assertEqual(first.subject, second.subject)
            self.assertEqual(format_plan(first), format_plan(second))

    def test_explicit_subject_wins_and_ignores_case(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(
                directory,
                {
                    "PY": self._map_text(last_confirmed_session="2026-12-19"),
                    "MATH": self._map_text(),
                },
            )
            self.assertEqual(build_plan(root, "2026-12-20", 30).subject, "MATH")
            plan = build_plan(root, "2026-12-20", 30, subject="py")
            self.assertEqual(plan.subject, "PY")
            padded = build_plan(root, "2026-12-20", 30, subject="  py  ")
            self.assertEqual(padded.subject, "PY")

    def test_recall_queue_only_selected_subject_and_due(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(
                directory,
                {
                    "PY": self._map_text(
                        topic_rows=self._topic_row("due-one", "2026-12-10")
                        + self._topic_row("future-one", "2026-12-25"),
                        recall_rows=self._recall_row("due-one")
                        + self._recall_row("future-one"),
                    ),
                    "MATH": self._two_due_map(),
                },
            )
            plan = build_plan(root, "2026-12-20", 30, subject="PY")
            self.assertEqual(
                [item.topic_key for item in plan.recall_queue], ["due-one"]
            )
            self.assertEqual({item.subject for item in plan.recall_queue}, {"PY"})

    def test_budget_thirty_with_ten_gives_two_recalls(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": self._two_due_map()})
            plan = build_plan(root, "2026-12-20", 30, recall_minutes=10, subject="PY")
            self.assertEqual(len(plan.recall_queue), 2)
            self.assertEqual(plan.recall_budget_min, 10)
            self.assertEqual(plan.recall_used_min, 10)
            self.assertEqual(plan.main_minutes, 20)
            self.assertEqual(plan.recall_status, "selected")

    def test_zero_recall_minutes_gives_full_main_window(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": self._two_due_map()})
            plan = build_plan(root, "2026-12-20", 30, recall_minutes=0, subject="PY")
            self.assertEqual(plan.recall_queue, [])
            self.assertEqual(plan.recall_used_min, 0)
            self.assertEqual(plan.main_minutes, 30)
            self.assertEqual(plan.recall_status, "budget_below_item")

    def test_minutes_below_one_slot(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": self._two_due_map()})
            plan = build_plan(root, "2026-12-20", 3, subject="PY")
            self.assertEqual(plan.recall_budget_min, 3)
            self.assertEqual(plan.recall_queue, [])
            self.assertEqual(plan.main_minutes, 3)
            self.assertEqual(plan.recall_status, "budget_below_item")

    def test_no_due_with_enough_budget(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": self._map_text()})
            plan = build_plan(root, "2026-12-20", 30, subject="PY")
            self.assertEqual(plan.recall_queue, [])
            self.assertEqual(plan.recall_status, "no_due")
            self.assertEqual(plan.main_minutes, 30)

    def test_all_budget_spent_on_recall(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": self._two_due_map()})
            plan = build_plan(root, "2026-12-20", 10, recall_minutes=10, subject="PY")
            self.assertEqual(plan.recall_used_min, 10)
            self.assertEqual(plan.main_minutes, 0)
            text = format_plan(plan)
            self.assertIn("Новую основную работу начинать нельзя", text)
            self.assertIn("SESSION_RESULT за основное окно не формируй", text)
            self.assertNotIn("верни один честный SESSION_RESULT", text)

    def test_plan_task_prefers_current_then_next_then_phrase(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(
                directory,
                {
                    "PY": self._map_text(
                        current_task="текущая работа", next_task="следующая работа"
                    )
                },
            )
            self.assertEqual(
                build_plan(root, "2026-12-20", 30, subject="PY").plan_task,
                "текущая работа",
            )
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(
                directory, {"PY": self._map_text(next_task="следующая работа")}
            )
            self.assertEqual(
                build_plan(root, "2026-12-20", 30, subject="PY").plan_task,
                "следующая работа",
            )
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": self._map_text()})
            self.assertEqual(
                build_plan(root, "2026-12-20", 30, subject="PY").plan_task,
                NO_TASK_TEXT,
            )

    def test_invalid_dates_raise(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": self._map_text()})
            for value in ("20.12.2026", "20261220", "unknown", ""):
                with self.subTest(value=value):
                    with self.assertRaises(ValueError):
                        build_plan(root, value, 30)

    def test_invalid_minutes_and_recall_minutes_raise(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": self._map_text()})
            for minutes in (0, -1):
                with self.subTest(minutes=minutes):
                    with self.assertRaises(ValueError):
                        build_plan(root, "2026-12-20", minutes)
            with self.assertRaises(ValueError):
                build_plan(root, "2026-12-20", 30, recall_minutes=-1)

    def test_unknown_subject_and_full_name_raise(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": self._map_text()})
            for value in ("ZZ", "python"):
                with self.subTest(value=value):
                    with self.assertRaises(ValueError):
                        build_plan(root, "2026-12-20", 30, subject=value)

    def test_missing_map_and_no_maps_raise(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": self._map_text()})
            with self.assertRaises(ValueError):
                build_plan(root, "2026-12-20", 30, subject="CS")
        with tempfile.TemporaryDirectory() as directory:
            empty = self._root(directory, {})
            with self.assertRaises(ValueError):
                build_plan(empty, "2026-12-20", 30)

    def test_format_plan_contains_contract_lines(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": self._two_due_map()})
            plan = build_plan(root, "2026-12-20", 30, subject="PY")
            text = format_plan(plan)
            for line in (
                "plan: PASS",
                "date: 2026-12-20",
                "minutes: 30",
                "recall_budget_min: 10",
                "recall_status: selected",
                "recall_selected: 2",
                "recall_used_min: 10",
                "main_minutes: 20",
                "subject: PY",
                "current_focus: тестовый фокус",
                "active_source: тестовый источник",
                "source_location: тестовый раздел",
                "active_debt: none_recorded",
                "last_confirmed_session: unknown",
                "write_performed: false",
                "mentor_text:",
            ):
                self.assertIn(line, text)
            self.assertIn("topic-a", text)
            self.assertIn("topic-b", text)
            self.assertIn("RECALL_RESULT", text)
            self.assertIn("outcome: pass, fail или skip", text)
            self.assertIn("не открывай до моего ответа", text)
            self.assertIn("два вопроса на воспроизведение механизма", text)
            self.assertIn("Не присваивай mastered", text)

    def test_cli_success_lowercase_subject_and_bytes_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(
                directory, {"PY": self._two_due_map(), "MATH": self._map_text()}
            )
            before = self._map_bytes(root)
            output = StringIO()
            with redirect_stdout(output):
                code = main(
                    [
                        "--root",
                        str(root),
                        "plan",
                        "--minutes",
                        "30",
                        "--subject",
                        "py",
                        "--date",
                        "2026-12-20",
                    ]
                )
            self.assertEqual(code, 0)
            self.assertIn("plan: PASS", output.getvalue())
            self.assertIn("subject: PY", output.getvalue())
            self.assertEqual(self._map_bytes(root), before)

    def test_cli_invalid_parameters_return_two_and_keep_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": self._two_due_map()})
            before = self._map_bytes(root)
            for extra in (["--minutes", "0"], ["--minutes", "30", "--subject", "ZZ"]):
                with self.subTest(extra=extra):
                    output = StringIO()
                    errors = StringIO()
                    with redirect_stdout(output), redirect_stderr(errors):
                        code = main(["--root", str(root), "plan", *extra])
                    self.assertEqual(code, 2)
                    self.assertIn("error:", errors.getvalue())
            self.assertEqual(self._map_bytes(root), before)

    def test_repeated_plan_gives_identical_text(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": self._two_due_map()})
            first = format_plan(build_plan(root, "2026-12-20", 30, subject="PY"))
            second = format_plan(build_plan(root, "2026-12-20", 30, subject="PY"))
            self.assertEqual(first, second)

    def test_smoke_on_real_repository_does_not_write(self) -> None:
        before = self._map_bytes(DEFAULT_ROOT)
        self.assertTrue(before)
        commands = (
            ["plan", "--minutes", "30", "--date", "2026-12-20"],
            [
                "plan",
                "--minutes",
                "10",
                "--recall-minutes",
                "5",
                "--subject",
                "PY",
                "--date",
                "2026-12-20",
            ],
            ["plan", "--minutes", "3", "--date", "2026-12-20"],
        )
        for command in commands:
            with self.subTest(command=command):
                output = StringIO()
                with redirect_stdout(output):
                    code = main([*command])
                self.assertEqual(code, 0)
                self.assertIn("plan: PASS", output.getvalue())
                self.assertIn("write_performed: false", output.getvalue())
        self.assertEqual(self._map_bytes(DEFAULT_ROOT), before)


if __name__ == "__main__":
    unittest.main()
