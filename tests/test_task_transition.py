from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import shutil
import tempfile
import unittest

from zero.cli import main
from zero.maps import (
    DEFAULT_ROOT,
    SUBJECT_CODES,
    SUBJECT_MAPS,
    audit_repository,
    parse_current_state,
)
from zero.plan import build_plan
from zero.session import apply_session, preview_session

TOPIC_HEADER = "| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |"
TOPIC_SEPARATOR = "|---|---|---|---|---|---|---|---|---|---|"
TOPIC_ROW = "| print-function | print() | L1 | [[PY-NOTE-001-print-function]] | [[PY-DRL-001-print-function-prediction]] | unknown | mastered | 2026-10-29 | 2026-10-30 | evidence |"
RECALL_HEADER = "| topic_key | stage | last_recall | next_recall | failures | state |"
RECALL_SEPARATOR = "|---|---|---|---|---|---|"
RECALL_ROW = "| print-function | 0 | unknown | unknown | 0 | scheduled |"

MAP_TEXT = (
    "# карта\n"
    "\n"
    "## 5. Текущий уровень и фокус\n"
    "\n"
    "current_level: L1\n"
    "current_focus: тестовый фокус\n"
    "active_source: тестовый источник\n"
    "source_location: тестовый раздел\n"
    "current_task: A\n"
    "next_task: B\n"
    "active_debt: none_recorded\n"
    "last_confirmed_session: unknown\n"
    "\n"
    "## 7. Таблица тем\n"
    "\n"
    f"{TOPIC_HEADER}\n"
    f"{TOPIC_SEPARATOR}\n"
    f"{TOPIC_ROW}\n"
    "\n"
    "## 8. Состояние повторений\n"
    "\n"
    f"{RECALL_HEADER}\n"
    f"{RECALL_SEPARATOR}\n"
    f"{RECALL_ROW}\n"
)


class TaskTransitionTests(unittest.TestCase):
    def _session_text(self, subject: str, result: str, next_task: str) -> str:
        return (
            f"subject: {subject}\n"
            "date: 2026-12-22\n"
            "duration_min: 30\n"
            f"artifact_id: {subject}-DRL-004-task-transition\n"
            "artifact_type: DRL\n"
            "topic_key: task-transition\n"
            f"result: {result}\n"
            "evidence: machine_verified; mentor_reviewed\n"
            "debt: practice debt\n"
            f"next_task: {next_task}\n"
            "recall_done: false\n"
        )

    def _root(self, directory: str, codes: tuple[str, ...] = ("PY",)) -> Path:
        root = Path(directory)
        maps = root / "map_of_content"
        maps.mkdir()
        for code in codes:
            name = SUBJECT_MAPS[SUBJECT_CODES[code]]
            (maps / name).write_text(MAP_TEXT, encoding="utf-8")
        return root

    def _session(
        self, directory: str, subject: str, result: str, next_task: str
    ) -> Path:
        path = Path(directory) / "session.md"
        path.write_text(
            self._session_text(subject, result, next_task), encoding="utf-8"
        )
        return path

    def _map_path(self, root: Path, code: str) -> Path:
        return root / "map_of_content" / SUBJECT_MAPS[SUBJECT_CODES[code]]

    def _map_bytes(self, root: Path) -> dict[str, bytes]:
        return {
            path.name: path.read_bytes()
            for path in sorted((root / "map_of_content").glob("*.md"))
        }

    def _state(self, root: Path, code: str) -> dict[str, str]:
        return parse_current_state(
            self._map_path(root, code).read_text(encoding="utf-8")
        )

    def test_completed_moves_next_task_into_current_task(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            session_path = self._session(directory, "PY", "completed", "C")
            preview, written = apply_session(root, session_path)
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(written)
            state = self._state(root, "PY")
            self.assertEqual(state["current_task"], "C")
            self.assertEqual(state["next_task"], "unknown")
            self.assertEqual(state["active_debt"], "practice debt")
            self.assertEqual(state["last_confirmed_session"], "2026-12-22")

    def test_completed_with_unknown_next_task_clears_both(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            session_path = self._session(directory, "PY", "completed", "unknown")
            preview, written = apply_session(root, session_path)
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(written)
            state = self._state(root, "PY")
            self.assertEqual(state["current_task"], "unknown")
            self.assertEqual(state["next_task"], "unknown")

    def test_not_completed_keeps_current_task(self) -> None:
        for result in ("partial", "in_progress"):
            with self.subTest(result=result):
                with tempfile.TemporaryDirectory() as directory:
                    root = self._root(directory)
                    session_path = self._session(directory, "PY", result, "C")
                    preview, written = apply_session(root, session_path)
                    self.assertTrue(preview.ok, preview.report.errors)
                    self.assertTrue(written)
                    state = self._state(root, "PY")
                    self.assertEqual(state["current_task"], "A")
                    self.assertEqual(state["next_task"], "C")
                    self.assertEqual(state["last_confirmed_session"], "2026-12-22")

    def test_result_case_is_significant(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            session_path = self._session(directory, "PY", "Completed", "C")
            preview, written = apply_session(root, session_path)
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(written)
            state = self._state(root, "PY")
            self.assertEqual(state["current_task"], "A")
            self.assertEqual(state["next_task"], "C")

    def test_build_plan_uses_transitioned_task(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            session_path = self._session(directory, "PY", "completed", "C")
            _, written = apply_session(root, session_path)
            self.assertTrue(written)
            plan = build_plan(root, "2026-12-22", 30, subject="PY")
            self.assertEqual(plan.plan_task, "C")
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            session_path = self._session(directory, "PY", "partial", "C")
            _, written = apply_session(root, session_path)
            self.assertTrue(written)
            plan = build_plan(root, "2026-12-22", 30, subject="PY")
            self.assertEqual(plan.plan_task, "A")

    def test_cli_preview_shows_current_task_diff_without_write(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            session_path = self._session(directory, "PY", "completed", "C")
            before = self._map_bytes(root)
            output = StringIO()
            with redirect_stdout(output):
                code = main(["--root", str(root), "apply-session", str(session_path)])
            self.assertEqual(code, 2)
            self.assertIn("+current_task: C", output.getvalue())
            self.assertIn("write_performed: false", output.getvalue())
            self.assertEqual(self._map_bytes(root), before)

    def test_cli_write_applies_transition(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            session_path = self._session(directory, "PY", "completed", "C")
            output = StringIO()
            with redirect_stdout(output):
                code = main(
                    ["--root", str(root), "apply-session", str(session_path), "--write"]
                )
            self.assertEqual(code, 0)
            self.assertIn("write_performed: true", output.getvalue())
            state = self._state(root, "PY")
            self.assertEqual(state["current_task"], "C")
            self.assertEqual(state["next_task"], "unknown")

    def test_cli_noop_reports_zero_changes(self) -> None:
        settled = (
            MAP_TEXT.replace("current_task: A", "current_task: C")
            .replace("next_task: B", "next_task: unknown")
            .replace("active_debt: none_recorded", "active_debt: practice debt")
            .replace(
                "last_confirmed_session: unknown", "last_confirmed_session: 2026-12-22"
            )
        )
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            self._map_path(root, "PY").write_text(settled, encoding="utf-8")
            session_path = self._session(directory, "PY", "completed", "C")
            before = self._map_bytes(root)
            output = StringIO()
            with redirect_stdout(output):
                code = main(
                    ["--root", str(root), "apply-session", str(session_path), "--write"]
                )
            self.assertEqual(code, 0)
            self.assertIn("changes: 0", output.getvalue())
            self.assertIn("write_performed: false", output.getvalue())
            self.assertEqual(self._map_bytes(root), before)

    def test_completed_without_current_task_fails_safely(self) -> None:
        without_key = MAP_TEXT.replace("current_task: A\n", "")
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            map_path = self._map_path(root, "PY")
            map_path.write_text(without_key, encoding="utf-8")
            session_path = self._session(directory, "PY", "completed", "C")
            before = map_path.read_bytes()
            preview = preview_session(root, session_path)
            self.assertFalse(preview.ok)
            self.assertIn(
                "missing state key in map: current_task", preview.report.errors
            )
            self.assertEqual(preview.changes, [])
            self.assertEqual(preview.diff, "")
            self.assertEqual(preview.updated_text, without_key)
            applied, written = apply_session(root, session_path)
            self.assertFalse(applied.ok)
            self.assertFalse(written)
            self.assertEqual(map_path.read_bytes(), before)

    def test_each_subject_writes_only_its_own_map(self) -> None:
        codes = tuple(SUBJECT_CODES)
        for code in codes:
            with self.subTest(subject=code):
                with tempfile.TemporaryDirectory() as directory:
                    root = self._root(directory, codes)
                    before = self._map_bytes(root)
                    session_path = self._session(directory, code, "completed", "C")
                    preview, written = apply_session(root, session_path)
                    self.assertTrue(preview.ok, preview.report.errors)
                    self.assertTrue(written)
                    state = self._state(root, code)
                    self.assertEqual(state["current_task"], "C")
                    self.assertEqual(state["next_task"], "unknown")
                    after = self._map_bytes(root)
                    changed = [name for name in before if before[name] != after[name]]
                    self.assertEqual(changed, [SUBJECT_MAPS[SUBJECT_CODES[code]]])

    def test_topic_and_recall_rows_are_preserved(self) -> None:
        expected = (
            MAP_TEXT.replace("current_task: A", "current_task: C")
            .replace("next_task: B", "next_task: unknown")
            .replace("active_debt: none_recorded", "active_debt: practice debt")
            .replace(
                "last_confirmed_session: unknown", "last_confirmed_session: 2026-12-22"
            )
        )
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory)
            session_path = self._session(directory, "PY", "completed", "C")
            preview, written = apply_session(root, session_path)
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(written)
            self.assertEqual(
                self._map_path(root, "PY").read_text(encoding="utf-8"), expected
            )
            self.assertIn(TOPIC_ROW, expected)
            self.assertIn(RECALL_ROW, expected)

    def _copy_real_maps(self, directory: str) -> Path:
        root = Path(directory)
        maps = root / "map_of_content"
        maps.mkdir()
        for path in sorted((DEFAULT_ROOT / "map_of_content").glob("*.md")):
            shutil.copy2(path, maps / path.name)
        return root

    def test_smoke_on_copies_of_real_maps(self) -> None:
        real_before = self._map_bytes(DEFAULT_ROOT)
        self.assertTrue(real_before)
        for code in SUBJECT_CODES:
            for result in ("completed", "partial"):
                with self.subTest(subject=code, result=result):
                    with tempfile.TemporaryDirectory() as directory:
                        root = self._copy_real_maps(directory)
                        original = self._state(root, code)
                        session_path = self._session(directory, code, result, "C")
                        preview, written = apply_session(root, session_path)
                        self.assertTrue(preview.ok, preview.report.errors)
                        self.assertTrue(written)
                        state = self._state(root, code)
                        if result == "completed":
                            self.assertEqual(state["current_task"], "C")
                            self.assertEqual(state["next_task"], "unknown")
                        else:
                            self.assertEqual(
                                state["current_task"], original["current_task"]
                            )
                            self.assertEqual(state["next_task"], "C")
                        self.assertEqual(state["last_confirmed_session"], "2026-12-22")
        self.assertEqual(self._map_bytes(DEFAULT_ROOT), real_before)

    def test_missing_canonical_next_task_not_found_in_session_example(self) -> None:
        real_map = (
            DEFAULT_ROOT / "map_of_content" / "python_map_of_content.md"
        ).read_text(encoding="utf-8")
        # Удаляем каноническую строку next_task из раздела состояния.
        # Пример SESSION_RESULT в разделе 9 остается с next_task: unknown.
        stripped = real_map.replace("next_task: unknown\n", "", 1)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            maps = root / "map_of_content"
            maps.mkdir()
            map_path = maps / "python_map_of_content.md"
            map_path.write_text(stripped, encoding="utf-8")
            before = map_path.read_bytes()
            session_path = self._session(directory, "PY", "completed", "C")
            preview = preview_session(root, session_path)
            self.assertFalse(preview.ok)
            self.assertIn("missing state key in map: next_task", preview.report.errors)
            self.assertEqual(preview.changes, [])
            self.assertEqual(preview.diff, "")
            self.assertEqual(preview.updated_text, stripped)
            applied, written = apply_session(root, session_path)
            self.assertFalse(applied.ok)
            self.assertFalse(written)
            self.assertEqual(map_path.read_bytes(), before)

    def test_early_example_does_not_capture_state_write(self) -> None:
        real_before = self._map_bytes(DEFAULT_ROOT)
        self.assertTrue(real_before)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            shutil.copytree(
                DEFAULT_ROOT,
                root,
                ignore=shutil.ignore_patterns(
                    ".git", ".local", "__pycache__", "*.tmp", ".recall-*"
                ),
            )
            map_path = root / "map_of_content" / "python_map_of_content.md"
            original_map = map_path.read_text(encoding="utf-8")
            # Канонический раздел получает current_task: A и next_task: B.
            prepared = original_map.replace(
                "current_task: unknown", "current_task: A", 1
            )
            prepared = prepared.replace("next_task: unknown", "next_task: B", 1)
            # Ранний fenced YAML пример с тем же ключом вставляется перед разделом 5.
            early_block = (
                "## Ранний пример\n"
                "\n"
                "```yaml\n"
                "next_task: unknown\n"
                "```\n"
                "\n"
            )
            marker = "## 5. Текущий уровень и фокус"
            prepared = prepared.replace(marker, early_block + marker, 1)
            map_path.write_text(prepared, encoding="utf-8")
            before_canonical = prepared.split(marker, 1)[0]

            audit_before = audit_repository(root)
            self.assertTrue(
                audit_before.ok, [issue.message for issue in audit_before.errors]
            )

            session_path = self._session(directory, "PY", "partial", "C")
            preview, written = apply_session(root, session_path)
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(written)

            state = parse_current_state(map_path.read_text(encoding="utf-8"))
            self.assertEqual(state["current_task"], "A")
            self.assertEqual(state["next_task"], "C")

            after_map = map_path.read_text(encoding="utf-8")
            after_before_canonical = after_map.split(marker, 1)[0]
            self.assertEqual(after_before_canonical, before_canonical)
            self.assertIn("```yaml\nnext_task: unknown\n```", after_before_canonical)

            audit_after = audit_repository(root)
            self.assertTrue(
                audit_after.ok, [issue.message for issue in audit_after.errors]
            )
        self.assertEqual(self._map_bytes(DEFAULT_ROOT), real_before)


if __name__ == "__main__":
    unittest.main()
