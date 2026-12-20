from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest

from zero.cli import main
from zero.recall_io import (
    apply_recall,
    collect_recall_queue,
    format_recall_queue,
    parse_recall_result,
    preview_recall,
)

TOPIC_HEADER = "| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |"
RECALL_HEADER = "| topic_key | stage | last_recall | next_recall | failures | state |"


class RecallIoTests(unittest.TestCase):
    def _map_text(self) -> str:
        return f"""# Python

## 5. Текущий уровень и фокус

current_task: unknown

## 7. Таблица тем

{TOPIC_HEADER}
|---|---|---|---|---|---|---|---|---|---|
| print-sep-end | sep and end | L1 | [[PY-NOTE-003-print-sep-end]] | [[PY-DRL-003-print-sep-end]] | unknown | mastered | 2026-11-28 | 2026-11-28 | evidence |
| variables | variables | L1 | [[PY-NOTE-002-variables]] | [[PY-DRL-002-variables]] | unknown | mastered | 2026-11-05 | 2026-11-05 | evidence |

## 8. Состояние повторений

{RECALL_HEADER}
|---|---|---|---|---|---|
| print-sep-end | 0 | unknown | unknown | 0 | mastery_new_schedule_required |
| variables | 1 | 2026-11-10 | 2026-12-30 | 0 | scheduled |
"""

    def _root(self, directory: str, map_text: str | None = None) -> Path:
        root = Path(directory)
        maps = root / "map_of_content"
        maps.mkdir()
        (maps / "python_map_of_content.md").write_text(
            map_text or self._map_text(), encoding="utf-8"
        )
        return root

    def _result(
        self, directory: str, outcome: str = "pass", topic_key: str = "print-sep-end"
    ) -> Path:
        path = Path(directory) / "result.md"
        path.write_text(
            f"subject: PY\ntopic_key: {topic_key}\ndate: 2026-12-20\noutcome: {outcome}\n",
            encoding="utf-8",
        )
        return path

    def test_parse_result_valid_and_invalid(self) -> None:
        good = parse_recall_result(
            "```yaml\nsubject: PY\ntopic_key: print-sep-end\ndate: 2026-12-20\noutcome: pass\n```\n"
        )
        self.assertTrue(good.ok, good.errors)
        bad = parse_recall_result(
            "subject: PY\ntopic_key: bad key!\ndate: 20.12.2026\noutcome: maybe\n"
        )
        self.assertFalse(bad.ok)
        self.assertIn("invalid topic_key", bad.errors)
        self.assertIn("invalid date: expected YYYY-MM-DD", bad.errors)
        self.assertIn("outcome must be pass, fail or skip", bad.errors)

    def test_preview_pass_does_not_write_and_changes_only_recall_fields(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            result_path = self._result(directory)
            map_path = root / "map_of_content" / "python_map_of_content.md"
            before = map_path.read_text(encoding="utf-8")
            preview = preview_recall(root, result_path)
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertEqual(map_path.read_text(encoding="utf-8"), before)
            self.assertIn("stage: 0 -> 1", preview.changes)
            self.assertIn("next_recall: unknown -> 2026-12-23", preview.changes)
            self.assertNotIn("mastered", preview.diff)

    def test_apply_write_updates_recall_row_and_preserves_topic_row(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            result_path = self._result(directory)
            preview, written = apply_recall(root, result_path)
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(written)
            after = (root / "map_of_content" / "python_map_of_content.md").read_text(
                encoding="utf-8"
            )
            self.assertIn(
                "| print-sep-end | 1 | 2026-12-20 | 2026-12-23 | 0 | scheduled |", after
            )
            self.assertIn("mastered | 2026-11-28 | 2026-11-28 | evidence |", after)
            self.assertIn(
                "| variables | 1 | 2026-11-10 | 2026-12-30 | 0 | scheduled |", after
            )

    def test_skip_and_invalid_result_do_not_write(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            map_path = root / "map_of_content" / "python_map_of_content.md"
            before = map_path.read_text(encoding="utf-8")
            _, written_skip = apply_recall(
                root, self._result(directory, outcome="skip")
            )
            self.assertFalse(written_skip)
            bad_path = Path(directory) / "bad.md"
            bad_path.write_text("subject: PY\n", encoding="utf-8")
            preview_bad, written_bad = apply_recall(root, bad_path)
            self.assertFalse(preview_bad.ok)
            self.assertFalse(written_bad)
            self.assertEqual(map_path.read_text(encoding="utf-8"), before)

    def test_unknown_stage_reads_as_zero_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            map_text = self._map_text().replace(
                "| print-sep-end | 0 | unknown | unknown | 0 | mastery_new_schedule_required |",
                "| print-sep-end | unknown | unknown | unknown | 0 | mastery_new_schedule_required |",
            )
            root = self._root(directory, map_text=map_text)
            queue = collect_recall_queue(root, "2026-12-20", budget_min=5, subject="PY")
            self.assertEqual(queue[0].stage, 0)
            self.assertEqual(queue[0].next_recall, "2026-11-29")
            map_path = root / "map_of_content" / "python_map_of_content.md"
            self.assertIn(
                "| print-sep-end | unknown | unknown | unknown | 0 |",
                map_path.read_text(encoding="utf-8"),
            )
            _, written = apply_recall(root, self._result(directory))
            self.assertTrue(written)
            after = map_path.read_text(encoding="utf-8")
            self.assertIn(
                "| print-sep-end | 1 | 2026-12-20 | 2026-12-23 | 0 | scheduled |", after
            )

    def test_unknown_topic_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            preview = preview_recall(
                root, self._result(directory, topic_key="missing-topic")
            )
            self.assertFalse(preview.ok)
            self.assertTrue(
                any("not in recall table" in error for error in preview.report.errors)
            )

    def test_queue_uses_bootstrap_budget_and_due_filter(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            queue = collect_recall_queue(root, "2026-12-20", budget_min=10)
            self.assertEqual([item.topic_key for item in queue], ["print-sep-end"])
            self.assertEqual(queue[0].next_recall, "2026-11-29")
            self.assertEqual(queue[0].last_recall, "unknown")
            text = format_recall_queue(queue, "2026-12-20", 10)
            self.assertIn("selected: 1", text)
            self.assertIn("RECALL_RESULT", text)
            self.assertIn("print-sep-end", text)

    def test_cli_recall_and_preview_apply_modes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            result_path = self._result(directory)
            output = StringIO()
            with redirect_stdout(output):
                code = main(
                    [
                        "--root",
                        str(root),
                        "recall",
                        "--budget-min",
                        "10",
                        "--date",
                        "2026-12-20",
                    ]
                )
            self.assertEqual(code, 0)
            self.assertIn("print-sep-end", output.getvalue())

            output = StringIO()
            with redirect_stdout(output):
                code = main(["--root", str(root), "apply-recall", str(result_path)])
            self.assertEqual(code, 2)
            self.assertIn("write_performed: false", output.getvalue())

            code = main(
                ["--root", str(root), "apply-recall", str(result_path), "--write"]
            )
            self.assertEqual(code, 0)
            after = (root / "map_of_content" / "python_map_of_content.md").read_text(
                encoding="utf-8"
            )
            self.assertIn("2026-12-23", after)


if __name__ == "__main__":
    unittest.main()
