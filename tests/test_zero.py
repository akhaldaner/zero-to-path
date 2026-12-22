from __future__ import annotations

from contextlib import chdir, redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest

from zero.bundles import create_mentor_bundle
from zero.cli import main
from zero.generation import create_note
from zero.maps import (
    DEFAULT_ROOT,
    SUBJECT_CODES,
    SUBJECT_MAPS,
    audit_repository,
    duplicate_state_keys,
    format_subject_show,
    malformed_topic_table_lines,
    next_artifact_id,
    parse_topic_rows,
    replace_state_value,
)
from zero.recall import (
    INTERVALS_DAYS,
    RecallItem,
    SubjectWindow,
    apply_recall_outcome,
    bootstrap_next_recall,
    build_due_queue,
    is_recall_due,
    select_next_subject,
)
from zero.session import apply_session, parse_session_result, preview_session
from zero.verification import (
    format_verification,
    require_examples_from_map,
    verify_note,
)


class RepositoryTests(unittest.TestCase):
    def test_current_repository_audit_passes(self) -> None:
        report = audit_repository(DEFAULT_ROOT)
        self.assertTrue(report.ok, [issue.message for issue in report.errors])
        self.assertEqual(report.topic_count, 15)

    def test_show_exposes_current_focus(self) -> None:
        output = format_subject_show(DEFAULT_ROOT, "python")
        self.assertIn("Уровень: L2", output)
        self.assertIn("4.3", output)
        self.assertIn("mastered: 3", output)

    def test_next_id_uses_existing_sequence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "map_of_content").mkdir()
            (root / "map_of_content" / "python_map_of_content.md").write_text(
                "PY-NOTE-001-print-function\n"
                "PY-NOTE-002-variables\n"
                "PY-NOTE-003-print-sep-end\n",
                encoding="utf-8",
            )
            self.assertEqual(next_artifact_id(root, "PY", "NOTE"), "PY-NOTE-004")
            self.assertEqual(
                next_artifact_id(root, "py", "note", "input-returns-str"),
                "PY-NOTE-004-input-returns-str",
            )

    def test_next_id_has_no_999_limit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "map_of_content").mkdir()
            (root / "map_of_content" / "python_map_of_content.md").write_text(
                "PY-NOTE-999-old\nPY-NOTE-1000-newer\n",
                encoding="utf-8",
            )
            self.assertEqual(next_artifact_id(root, "PY", "NOTE"), "PY-NOTE-1001")

    def test_topic_table_accepts_any_hyphen_separator(self) -> None:
        text = """## 7. Таблица тем

| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |
|--------------|--------------|--------------|--------------|--------------|--------------|--------------|--------------|--------------|--------------|
| print-function | print() | L1 | [[PY-NOTE-001-print-function]] | [[PY-DRL-001-print-function-prediction]] | unknown | mastered | 2026-10-29 | 2026-10-30 | evidence |
"""
        self.assertEqual(len(parse_topic_rows(text)), 1)

    def test_audit_requires_obsidian_artifact_links(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "map_of_content").mkdir()
            for name in ("README.md", "CORE.md", "DECISIONS.md", "ROADMAP.md"):
                (root / name).write_text("# test\n", encoding="utf-8")
            (root / "map_of_content" / "python_map_of_content.md").write_text(
                """## 5. Текущий уровень и фокус

current_level: L1
current_focus: test
active_source: test
source_location: test
current_task: unknown
next_task: unknown
active_debt: none_recorded

## 7. Таблица тем

| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |
|---|---|---|---|---|---|---|---|---|---|
| input | input | L1 | PY-NOTE-004-input | unknown | unknown | in_progress | unknown | unknown | evidence |
""",
                encoding="utf-8",
            )
            report = audit_repository(root)
            self.assertFalse(report.ok)
            self.assertTrue(
                any(
                    issue.message.startswith("invalid note_id")
                    for issue in report.errors
                )
            )

    def test_cli_next_id(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            result = main(["--root", str(DEFAULT_ROOT), "next-id", "PY", "DRL"])
        self.assertEqual(result, 0)
        self.assertEqual(output.getvalue().strip(), "PY-DRL-004")

    def _audit_root(self, directory: str, map_text: str) -> Path:
        root = Path(directory)
        maps = root / "map_of_content"
        maps.mkdir()
        for name in ("README.md", "CORE.md", "DECISIONS.md", "ROADMAP.md"):
            (root / name).write_text("# test\n", encoding="utf-8")
        (maps / "python_map_of_content.md").write_text(map_text, encoding="utf-8")
        return root

    def test_audit_rejects_malformed_topic_row(self) -> None:
        map_text = """## 5. Текущий уровень и фокус

current_level: L1
current_focus: test
active_source: test
source_location: test
current_task: unknown
next_task: unknown
active_debt: none_recorded

## 7. Таблица тем

| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |
|---|---|---|---|---|---|---|---|---|---|
| broken | row |
"""
        with tempfile.TemporaryDirectory() as directory:
            report = audit_repository(self._audit_root(directory, map_text))
        self.assertFalse(report.ok)
        self.assertTrue(
            any(issue.message == "malformed topic table row" for issue in report.errors)
        )

    def test_audit_rejects_duplicate_state_key(self) -> None:
        map_text = """## 5. Текущий уровень и фокус

current_level: L1
current_focus: test
active_source: test
source_location: test
current_task: first
current_task: second
next_task: unknown
active_debt: none_recorded

## 7. Таблица тем

| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |
|---|---|---|---|---|---|---|---|---|---|
"""
        with tempfile.TemporaryDirectory() as directory:
            report = audit_repository(self._audit_root(directory, map_text))
        self.assertFalse(report.ok)
        self.assertTrue(
            any(
                issue.message == "duplicate state key: current_task"
                for issue in report.errors
            )
        )


class GenerationTests(unittest.TestCase):
    def _root_with_map(self, directory: str) -> Path:
        root = Path(directory)
        (root / "map_of_content").mkdir()
        (root / "map_of_content" / "python_map_of_content.md").write_text(
            "PY-NOTE-003-print-sep-end\n",
            encoding="utf-8",
        )
        return root

    def test_new_note_creates_draft_and_advances_sequence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root_with_map(directory)
            first = create_note(root, "PY", "input-returns-str", "L1")
            second = create_note(root, "PY", "int-str-conversion", "L1")
            self.assertEqual(first.name, "PY-NOTE-004-input-returns-str.md")
            self.assertEqual(second.name, "PY-NOTE-005-int-str-conversion.md")
            self.assertIn("status: draft", first.read_text(encoding="utf-8"))
            self.assertIn(
                "verification_status: pending", first.read_text(encoding="utf-8")
            )

    def test_new_note_does_not_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root_with_map(directory)
            path = create_note(root, "PY", "input-returns-str", "L1")
            path.write_text("student work", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                create_note(root, "PY", "input-returns-str", "L1")
            self.assertEqual(path.read_text(encoding="utf-8"), "student work")

    def test_new_note_relative_root_is_not_duplicated(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            root.mkdir()
            self._root_with_map(str(root))
            with chdir(directory):
                path = create_note(Path("repo"), "PY", "input-returns-str", "L1")
            expected = root / "artifacts" / "PY" / path.name
            self.assertTrue(expected.is_file())
            self.assertEqual(
                path, Path("repo/artifacts/PY/PY-NOTE-004-input-returns-str.md")
            )


class WorkflowTests(unittest.TestCase):
    MAP_TEXT = """## 5. Текущий уровень и фокус

current_level: L1
current_focus: integration
active_source: test
source_location: test
current_task: unknown
next_task: unknown
active_debt: none_recorded
last_confirmed_session: unknown

## 7. Таблица тем

| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |
|---|---|---|---|---|---|---|---|---|---|
"""

    SESSION_TEXT = """subject: PY
date: 2026-12-22
duration_min: 30
artifact_id: PY-NOTE-004-integration-check
artifact_type: NOTE
topic_key: integration-check
result: completed
evidence: machine_verified; mentor_reviewed
debt: integration debt
well: explained mechanism
difficult: none_recorded
change: none_recorded
next_task: run integration recall
recall_done: false
"""

    def _workflow_root(self, directory: str) -> Path:
        root = Path(directory)
        maps = root / "map_of_content"
        maps.mkdir()
        (maps / "python_map_of_content.md").write_text(self.MAP_TEXT, encoding="utf-8")
        for name in ("README.md", "CORE.md", "DECISIONS.md", "ROADMAP.md"):
            (root / name).write_text("# test\n", encoding="utf-8")
        return root

    def test_full_learning_workflow(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._workflow_root(directory)
            note_path = create_note(root, "PY", "integration-check", "L1")
            note_path.write_text(
                """# PY-NOTE-004-integration-check

```python zero:run
print('workflow ok')
```

```text zero:stdout
workflow ok
```
""",
                encoding="utf-8",
            )
            verification = verify_note(note_path)
            self.assertTrue(
                verification.ok, [result.message for result in verification.results]
            )

            session_path = Path(directory) / "session.md"
            session_path.write_text(self.SESSION_TEXT, encoding="utf-8")
            validation = parse_session_result(session_path.read_text(encoding="utf-8"))
            self.assertTrue(validation.ok, validation.errors)
            planned = preview_session(root, session_path)
            self.assertTrue(planned.ok, planned.report.errors)
            self.assertIn("+current_task: run integration recall", planned.diff)
            preview, preview_written = apply_session(root, session_path)
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(preview_written)
            self.assertIn(
                "current_task: run integration recall",
                (root / "map_of_content" / "python_map_of_content.md").read_text(
                    encoding="utf-8"
                ),
            )
            self.assertIn(
                "active_debt: integration debt",
                (root / "map_of_content" / "python_map_of_content.md").read_text(
                    encoding="utf-8"
                ),
            )

            audit = audit_repository(root)
            self.assertTrue(audit.ok, [issue.message for issue in audit.errors])


class BundleTests(unittest.TestCase):
    MAP_TEXT = """## 5. Текущий уровень и фокус

current_level: L1
current_focus: bundle
active_source: test
source_location: test
current_task: unknown
next_task: unknown
active_debt: none_recorded

## 7. Таблица тем

| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |
|---|---|---|---|---|---|---|---|---|---|
"""

    def _bundle_root(self, directory: str) -> Path:
        root = Path(directory)
        maps = root / "map_of_content"
        maps.mkdir()
        (maps / "python_map_of_content.md").write_text(self.MAP_TEXT, encoding="utf-8")
        for name in ("README.md", "CORE.md", "DECISIONS.md", "ROADMAP.md"):
            (root / name).write_text("# test\n", encoding="utf-8")
        return root

    def test_mentor_bundle_contains_core_and_subject_map(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._bundle_root(directory)
            path = create_mentor_bundle(root, "python")
            text = path.read_text(encoding="utf-8")
            self.assertIn("# MENTOR_BUNDLE", text)
            self.assertIn("bundle_type: mentor", text)
            self.assertIn("subject: python", text)
            self.assertIn("# CORE.md", text)
            self.assertIn("# python_map_of_content.md", text)
            self.assertIn("current_focus: bundle", text)
            self.assertIn(
                "repository: https://github.com/akhaldaner/zero-to-path", text
            )
            self.assertIn("Ты получаешь MENTOR_BUNDLE", text)

    def test_mentor_bundle_refuses_to_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._bundle_root(directory)
            create_mentor_bundle(root, "python")
            with self.assertRaises(FileExistsError):
                create_mentor_bundle(root, "python")

    def test_mentor_bundle_rejects_unknown_subject(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._bundle_root(directory)
            with self.assertRaises(ValueError):
                create_mentor_bundle(root, "chemistry")

    def test_failed_mentor_bundle_leaves_no_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._bundle_root(directory)
            (root / "README.md").unlink()
            with self.assertRaises(ValueError):
                create_mentor_bundle(root, "python")
            self.assertFalse((root / ".local" / "mentor-python.md").exists())

    def test_cli_bundle_mentor_creates_local_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._bundle_root(directory)
            output = StringIO()
            with redirect_stdout(output):
                result = main(["--root", str(root), "bundle", "mentor", "python"])
            self.assertEqual(result, 0)
            expected = root / ".local" / "mentor-python.md"
            self.assertTrue(expected.is_file())
            self.assertIn(f"created: {expected}", output.getvalue())


class VerificationTests(unittest.TestCase):
    def _write_note(self, directory: str, body: str) -> Path:
        path = Path(directory) / "note.md"
        path.write_text(body, encoding="utf-8")
        return path

    def test_successful_output_passes(self) -> None:
        body = """# Note

```python zero:run
print('Ada', 'Lovelace')
```

```text zero:stdout
Ada Lovelace
```
"""
        with tempfile.TemporaryDirectory() as directory:
            report = verify_note(self._write_note(directory, body))
        self.assertTrue(report.ok, [result.message for result in report.results])

    def test_wrong_expected_output_fails(self) -> None:
        body = """```python zero:run
print('a', 'b', 'c', sep='', end='')
print('a', 'b', 'c', sep='', end='')
```

```text zero:stdout
abcdef
```
"""
        with tempfile.TemporaryDirectory() as directory:
            report = verify_note(self._write_note(directory, body))
        self.assertFalse(report.ok)
        self.assertIn("stdout expected", report.results[0].message)

    def test_expected_error_passes(self) -> None:
        body = """```python zero:expect_error
print('a', 'b', sep=1)
```

```text zero:stdout
```

```text zero:stderr_last
TypeError: sep must be None or a string, not int
```
"""
        with tempfile.TemporaryDirectory() as directory:
            report = verify_note(self._write_note(directory, body))
        self.assertTrue(report.ok, [result.message for result in report.results])

    def test_wrong_error_message_fails(self) -> None:
        body = """```python zero:expect_error
print('a', sep='-', 'b')
```

```text zero:stdout
```

```text zero:stderr_last
TypeError: invented message
```
"""
        with tempfile.TemporaryDirectory() as directory:
            report = verify_note(self._write_note(directory, body))
        self.assertFalse(report.ok)
        self.assertIn("stderr_last expected", report.results[0].message)

    def test_unmarked_python_block_fails(self) -> None:
        body = """```python
print('unverified')
```
"""
        with tempfile.TemporaryDirectory() as directory:
            report = verify_note(self._write_note(directory, body))
        self.assertFalse(report.ok)
        self.assertIn("expected exactly one zero mode", report.results[0].message)

    def test_skip_requires_and_accepts_reason(self) -> None:
        valid = """```python zero:skip reason=student_input
name = input()
```
"""
        invalid = """```python zero:skip
name = input()
```
"""
        with tempfile.TemporaryDirectory() as directory:
            valid_report = verify_note(self._write_note(directory, valid))
            invalid_report = verify_note(self._write_note(directory, invalid))
        self.assertTrue(valid_report.ok)
        self.assertEqual(len(valid_report.skipped), 1)
        self.assertFalse(invalid_report.ok)


class SessionTests(unittest.TestCase):
    VALID_BODY = """subject: PY
date: 2026-12-22
duration_min: 30
artifact_id: PY-DRL-004-nested-conditions
artifact_type: DRL
topic_key: nested-conditions
result: completed
evidence: machine_verified; mentor_reviewed
debt: none_recorded
well: explained mechanism
difficult: none_recorded
change: none_recorded
next_task: independent transfer
recall_done: false
"""

    def test_valid_session_result_passes(self) -> None:
        report = parse_session_result(self.VALID_BODY)
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(report.values["subject"], "PY")
        self.assertEqual(report.values["artifact_type"], "DRL")

    def test_session_result_rejects_missing_and_unknown_keys(self) -> None:
        missing = parse_session_result(
            self.VALID_BODY.replace("date: 2026-12-22\n", "")
        )
        unknown = parse_session_result(self.VALID_BODY + "unexpected_key: value\n")
        self.assertIn("missing key: date", missing.errors)
        self.assertIn("unknown key: unexpected_key", unknown.errors)

    def test_session_result_rejects_invalid_values(self) -> None:
        body = self.VALID_BODY.replace("date: 2026-12-22", "date: 22.12.2026")
        body = body.replace("recall_done: false", "recall_done: no")
        report = parse_session_result(body)
        self.assertIn("invalid date: expected YYYY-MM-DD", report.errors)
        self.assertIn("invalid recall_done: expected true or false", report.errors)

    def test_session_result_rejects_duplicate_key(self) -> None:
        report = parse_session_result(self.VALID_BODY + "subject: CS\n")
        self.assertIn("duplicate key: subject", report.errors)

    def test_session_result_rejects_multiple_yaml_blocks(self) -> None:
        text = f"```yaml\n{self.VALID_BODY}```\n\n```yaml\n{self.VALID_BODY}```\n"
        report = parse_session_result(text)
        self.assertIn("expected exactly one yaml block", report.errors)

    def test_cli_validate_session_does_not_write(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "session.md"
            path.write_text(f"```yaml\n{self.VALID_BODY}```\n", encoding="utf-8")
            output = StringIO()
            with redirect_stdout(output):
                result = main(["validate-session", str(path)])
            self.assertEqual(result, 0)
            self.assertIn("session_result: PASS", output.getvalue())
            self.assertIn("write_performed: false", output.getvalue())

    def _preview_root(
        self, directory: str, last_confirmed_session: str = "unknown"
    ) -> tuple[Path, Path]:
        root = Path(directory)
        maps = root / "map_of_content"
        maps.mkdir()
        map_path = maps / "python_map_of_content.md"
        map_path.write_text(
            "## 5. Текущий уровень и фокус\n"
            "\n"
            "current_level: L2\n"
            "current_focus: test\n"
            "current_task: unknown\n"
            "next_task: unknown\n"
            "active_debt: none_recorded\n"
            f"last_confirmed_session: {last_confirmed_session}\n",
            encoding="utf-8",
        )
        return root, map_path

    def _write_preview_session(self, directory: str, next_task: str, debt: str) -> Path:
        body = self.VALID_BODY.replace(
            "next_task: independent transfer", f"next_task: {next_task}"
        )
        body = body.replace("debt: none_recorded", f"debt: {debt}")
        path = Path(directory) / "session.md"
        path.write_text(body, encoding="utf-8")
        return path

    def test_preview_session_shows_safe_state_diff_without_write(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, map_path = self._preview_root(directory)
            session_path = self._write_preview_session(
                directory, "independent transfer", "practice debt"
            )
            original = map_path.read_text(encoding="utf-8")
            preview = preview_session(root, session_path)
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertEqual(len(preview.changes), 3)
            self.assertIn("-current_task: unknown", preview.diff)
            self.assertIn("+current_task: independent transfer", preview.diff)
            self.assertIn("next_task: unknown", preview.updated_text)
            self.assertIn("-active_debt: none_recorded", preview.diff)
            self.assertIn("+active_debt: practice debt", preview.diff)
            self.assertIn("-last_confirmed_session: unknown", preview.diff)
            self.assertIn("+last_confirmed_session: 2026-12-22", preview.diff)
            self.assertEqual(map_path.read_text(encoding="utf-8"), original)

    def test_preview_session_allows_noop_without_diff(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, map_path = self._preview_root(
                directory, last_confirmed_session="2026-12-22"
            )
            session_path = self._write_preview_session(
                directory, "unknown", "none_recorded"
            )
            original = map_path.read_text(encoding="utf-8")
            preview = preview_session(root, session_path)
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertEqual(preview.changes, [])
            self.assertEqual(preview.diff, "")
            self.assertEqual(map_path.read_text(encoding="utf-8"), original)

    def test_preview_session_rejects_invalid_result_without_diff(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, map_path = self._preview_root(directory)
            session_path = self._write_preview_session(
                directory, "independent transfer", "practice debt"
            )
            session_path.write_text(
                session_path.read_text(encoding="utf-8").replace(
                    "date: 2026-12-22", "date: 22.12.2026"
                ),
                encoding="utf-8",
            )
            original = map_path.read_text(encoding="utf-8")
            preview = preview_session(root, session_path)
            self.assertFalse(preview.ok)
            self.assertEqual(preview.changes, [])
            self.assertEqual(preview.diff, "")
            self.assertEqual(map_path.read_text(encoding="utf-8"), original)

    def test_cli_preview_session_prints_diff_and_write_flag(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _ = self._preview_root(directory)
            session_path = self._write_preview_session(
                directory, "independent transfer", "practice debt"
            )
            output = StringIO()
            with redirect_stdout(output):
                result = main(
                    ["--root", str(root), "preview-session", str(session_path)]
                )
            self.assertEqual(result, 0)
            self.assertIn("session_preview: PASS", output.getvalue())
            self.assertIn("changes: 3", output.getvalue())
            self.assertIn("write_performed: false", output.getvalue())
            self.assertIn("+current_task: independent transfer", output.getvalue())
            self.assertIn("+last_confirmed_session: 2026-12-22", output.getvalue())

    def test_apply_session_function_writes_safe_state(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, map_path = self._preview_root(directory)
            session_path = self._write_preview_session(
                directory, "independent transfer", "practice debt"
            )
            original = map_path.read_text(encoding="utf-8")
            preview, write_performed = apply_session(root, session_path)
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(write_performed)
            updated = map_path.read_text(encoding="utf-8")
            self.assertIn("current_task: independent transfer", updated)
            self.assertIn("next_task: unknown", updated)
            self.assertIn("active_debt: practice debt", updated)
            self.assertIn("last_confirmed_session: 2026-12-22", updated)
            self.assertNotEqual(updated, original)

    def test_apply_session_without_write_requires_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, map_path = self._preview_root(directory)
            session_path = self._write_preview_session(
                directory, "independent transfer", "practice debt"
            )
            original = map_path.read_text(encoding="utf-8")
            output = StringIO()
            with redirect_stdout(output):
                result = main(["--root", str(root), "apply-session", str(session_path)])
            self.assertEqual(result, 2)
            self.assertIn("session_apply: PREVIEW", output.getvalue())
            self.assertIn("confirmation_required: true", output.getvalue())
            self.assertIn("write_performed: false", output.getvalue())
            self.assertEqual(map_path.read_text(encoding="utf-8"), original)

    def test_cli_apply_session_with_write_updates_map(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, map_path = self._preview_root(directory)
            session_path = self._write_preview_session(
                directory, "independent transfer", "practice debt"
            )
            output = StringIO()
            with redirect_stdout(output):
                result = main(
                    ["--root", str(root), "apply-session", str(session_path), "--write"]
                )
            self.assertEqual(result, 0)
            self.assertIn("session_apply: PASS", output.getvalue())
            self.assertIn("write_performed: true", output.getvalue())
            updated = map_path.read_text(encoding="utf-8")
            self.assertIn("current_task: independent transfer", updated)
            self.assertIn("next_task: unknown", updated)
            self.assertIn("active_debt: practice debt", updated)
            self.assertIn("last_confirmed_session: 2026-12-22", updated)

    def test_cli_apply_session_with_write_allows_noop(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, map_path = self._preview_root(
                directory, last_confirmed_session="2026-12-22"
            )
            session_path = self._write_preview_session(
                directory, "unknown", "none_recorded"
            )
            original = map_path.read_text(encoding="utf-8")
            output = StringIO()
            with redirect_stdout(output):
                result = main(
                    ["--root", str(root), "apply-session", str(session_path), "--write"]
                )
            self.assertEqual(result, 0)
            self.assertIn("changes: 0", output.getvalue())
            self.assertIn("write_performed: false", output.getvalue())
            self.assertEqual(map_path.read_text(encoding="utf-8"), original)

    def test_apply_session_rejects_invalid_result_before_write(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, map_path = self._preview_root(directory)
            session_path = self._write_preview_session(
                directory, "independent transfer", "practice debt"
            )
            session_path.write_text(
                session_path.read_text(encoding="utf-8").replace(
                    "date: 2026-12-22", "date: 22.12.2026"
                ),
                encoding="utf-8",
            )
            original = map_path.read_text(encoding="utf-8")
            output = StringIO()
            with redirect_stdout(output):
                result = main(
                    ["--root", str(root), "apply-session", str(session_path), "--write"]
                )
            self.assertEqual(result, 1)
            self.assertIn("session_apply: FAIL", output.getvalue())
            self.assertIn("write_performed: false", output.getvalue())
            self.assertEqual(map_path.read_text(encoding="utf-8"), original)

    def test_cli_preview_keeps_map_bytes_identical(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, map_path = self._preview_root(directory)
            session_path = self._write_preview_session(
                directory, "independent transfer", "practice debt"
            )
            original_bytes = map_path.read_bytes()
            output = StringIO()
            with redirect_stdout(output):
                result = main(
                    ["--root", str(root), "preview-session", str(session_path)]
                )
            self.assertEqual(result, 0)
            self.assertIn("changes: 3", output.getvalue())
            self.assertEqual(map_path.read_bytes(), original_bytes)

    def test_cli_apply_writes_session_date_not_run_date(self) -> None:
        # Дата сессии в прошлом и заведомо не совпадает с днем запуска команды.
        with tempfile.TemporaryDirectory() as directory:
            root, map_path = self._preview_root(directory)
            session_path = self._write_preview_session(
                directory, "independent transfer", "practice debt"
            )
            session_path.write_text(
                session_path.read_text(encoding="utf-8").replace(
                    "date: 2026-12-22", "date: 2026-11-30"
                ),
                encoding="utf-8",
            )
            output = StringIO()
            with redirect_stdout(output):
                result = main(
                    ["--root", str(root), "apply-session", str(session_path), "--write"]
                )
            self.assertEqual(result, 0)
            updated = map_path.read_text(encoding="utf-8")
            self.assertIn("last_confirmed_session: 2026-11-30", updated)
            self.assertNotIn("last_confirmed_session: 2026-12-22", updated)

    def test_noop_requires_all_three_values_to_match(self) -> None:
        # Первые два поля совпадают, дата отличается: no-op невозможен.
        with tempfile.TemporaryDirectory() as directory:
            root, map_path = self._preview_root(directory)
            session_path = self._write_preview_session(
                directory, "unknown", "none_recorded"
            )
            preview = preview_session(root, session_path)
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertEqual(
                preview.changes, ["last_confirmed_session: unknown -> 2026-12-22"]
            )

    def test_missing_last_confirmed_session_fails_without_write(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            maps = root / "map_of_content"
            maps.mkdir()
            map_path = maps / "python_map_of_content.md"
            map_path.write_text(
                "## 5. Текущий уровень и фокус\n"
                "\n"
                "current_level: L2\n"
                "current_focus: test\n"
                "current_task: unknown\n"
                "next_task: unknown\n"
                "active_debt: none_recorded\n",
                encoding="utf-8",
            )
            session_path = self._write_preview_session(
                directory, "independent transfer", "practice debt"
            )
            original_bytes = map_path.read_bytes()
            preview = preview_session(root, session_path)
            self.assertFalse(preview.ok)
            self.assertIn(
                "missing state key in map: last_confirmed_session",
                preview.report.errors,
            )
            self.assertEqual(preview.changes, [])
            self.assertEqual(preview.diff, "")
            applied, written = apply_session(root, session_path)
            self.assertFalse(applied.ok)
            self.assertFalse(written)
            self.assertEqual(map_path.read_bytes(), original_bytes)

    def test_invalid_date_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, map_path = self._preview_root(directory)
            session_path = self._write_preview_session(
                directory, "independent transfer", "practice debt"
            )
            session_path.write_text(
                session_path.read_text(encoding="utf-8").replace(
                    "date: 2026-12-22", "date: 22.12.2026"
                ),
                encoding="utf-8",
            )
            original_bytes = map_path.read_bytes()
            output = StringIO()
            with redirect_stdout(output):
                result = main(
                    ["--root", str(root), "apply-session", str(session_path), "--write"]
                )
            self.assertEqual(result, 1)
            self.assertIn("session_apply: FAIL", output.getvalue())
            self.assertIn("write_performed: false", output.getvalue())
            self.assertEqual(map_path.read_bytes(), original_bytes)

    def test_apply_changes_only_three_state_lines(self) -> None:
        map_text = (
            "## 5. Текущий уровень и фокус\n"
            "\n"
            "current_level: L2\n"
            "current_focus: test\n"
            "current_task: keep this task\n"
            "next_task: unknown\n"
            "active_debt: none_recorded\n"
            "last_confirmed_session: unknown\n"
            "\n"
            "## 7. Таблица тем\n"
            "\n"
            "| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |\n"
            "|---|---|---|---|---|---|---|---|---|---|\n"
            "| print-function | print() | L1 | [[PY-NOTE-001-print-function]] | [[PY-DRL-001-print-function-prediction]] | unknown | mastered | 2026-10-29 | 2026-10-30 | PETITION 2026-10-29 |\n"
        )
        expected = (
            map_text.replace(
                "current_task: keep this task", "current_task: independent transfer"
            )
            .replace("active_debt: none_recorded", "active_debt: practice debt")
            .replace(
                "last_confirmed_session: unknown", "last_confirmed_session: 2026-12-22"
            )
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            maps = root / "map_of_content"
            maps.mkdir()
            map_path = maps / "python_map_of_content.md"
            map_path.write_text(map_text, encoding="utf-8")
            session_path = self._write_preview_session(
                directory, "independent transfer", "practice debt"
            )
            preview, written = apply_session(root, session_path)
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(written)
            self.assertEqual(map_path.read_text(encoding="utf-8"), expected)

    def test_all_subjects_preview_and_apply_their_own_map(self) -> None:
        minimal_map = (
            "## 5. Текущий уровень и фокус\n"
            "\n"
            "current_level: unknown\n"
            "current_focus: test\n"
            "current_task: unknown\n"
            "next_task: unknown\n"
            "active_debt: old_debt\n"
            "last_confirmed_session: unknown\n"
        )
        for code, subject_name in SUBJECT_CODES.items():
            with self.subTest(subject=code):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    maps = root / "map_of_content"
                    maps.mkdir()
                    map_path = maps / SUBJECT_MAPS[subject_name]
                    map_path.write_text(minimal_map, encoding="utf-8")
                    body = self.VALID_BODY.replace("subject: PY", f"subject: {code}")
                    body = body.replace(
                        "artifact_id: PY-DRL-004-nested-conditions",
                        f"artifact_id: {code}-DRL-004-nested-conditions",
                    )
                    session_path = Path(directory) / "session.md"
                    session_path.write_text(body, encoding="utf-8")
                    preview = preview_session(root, session_path)
                    self.assertTrue(preview.ok, preview.report.errors)
                    self.assertEqual(preview.map_path, map_path)
                    self.assertEqual(len(preview.changes), 3)
                    self.assertEqual(map_path.read_text(encoding="utf-8"), minimal_map)
                    applied, written = apply_session(root, session_path)
                    self.assertTrue(applied.ok, applied.report.errors)
                    self.assertTrue(written)
                    updated = map_path.read_text(encoding="utf-8")
                    self.assertIn("current_task: independent transfer", updated)
                    self.assertIn("next_task: unknown", updated)
                    self.assertIn("active_debt: none_recorded", updated)
                    self.assertIn("last_confirmed_session: 2026-12-22", updated)


class EdgeCaseTests(unittest.TestCase):
    STATE_SECTION = """## 5. Текущий уровень и фокус

current_task: first
current_task: second
current_task: third
next_task: unknown
"""

    TABLE_HEADER = "| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |"
    TABLE_SEPARATOR = "|---|---|---|---|---|---|---|---|---|---|"
    TOPIC_ROW = "| print-function | print() | L1 | [[PY-NOTE-001-print-function]] | [[PY-DRL-001-print-function-prediction]] | unknown | mastered | 2026-10-29 | 2026-10-30 | evidence |"
    TABLE_TEXT = (
        "## 7. Таблица тем\n\n"
        + TABLE_HEADER
        + "\n"
        + TABLE_SEPARATOR
        + "\n"
        + TOPIC_ROW
        + "\n"
    )

    SESSION_BODY = """subject: PY
date: 2026-12-22
duration_min: 30
artifact_id: PY-DRL-004-nested-conditions
topic_key: nested-conditions
result: completed
evidence: machine_verified
debt: none_recorded
next_task: independent transfer
recall_done: false
"""

    def test_replace_state_value_updates_existing_key(self) -> None:
        text = "current_task: unknown\nnext_task: unknown\n"
        updated = replace_state_value(text, "current_task", "run recall")
        self.assertEqual(updated, "current_task: run recall\nnext_task: unknown\n")

    def test_replace_state_value_raises_when_key_is_missing(self) -> None:
        with self.assertRaises(ValueError) as caught:
            replace_state_value("current_level: L2\n", "current_task", "run recall")
        self.assertEqual(str(caught.exception), "cannot update state key: current_task")

    def test_replace_state_value_ignores_key_inside_other_words(self) -> None:
        # Ключ ищется только в начале строки: my_next_task не считается ключом next_task.
        text = "my_next_task: keep\nnext_task: unknown\n"
        updated = replace_state_value(text, "next_task", "run recall")
        self.assertEqual(updated, "my_next_task: keep\nnext_task: run recall\n")
        with self.assertRaises(ValueError):
            replace_state_value("my_current_task: keep\n", "current_task", "run recall")

    def test_replace_state_value_updates_only_first_occurrence(self) -> None:
        # Дубликат ключа остается нетронутым: заменяется только первое совпадение.
        text = "current_task: first\ncurrent_task: second\n"
        updated = replace_state_value(text, "current_task", "new")
        self.assertEqual(updated, "current_task: new\ncurrent_task: second\n")

    def test_replace_state_value_ignores_indented_key(self) -> None:
        # Отступ перед ключом ломает совпадение: строка не начинается с ключа.
        with self.assertRaises(ValueError):
            replace_state_value("  current_task: unknown\n", "current_task", "new")

    def test_duplicate_state_keys_empty_and_plain_text(self) -> None:
        self.assertEqual(duplicate_state_keys(""), [])
        self.assertEqual(duplicate_state_keys("просто текст без ключей\n"), [])

    def test_duplicate_state_keys_reports_key_once(self) -> None:
        self.assertEqual(duplicate_state_keys(self.STATE_SECTION), ["current_task"])

    def test_duplicate_state_keys_requires_section_heading(self) -> None:
        # Без заголовка раздела ключи не просматриваются, дубликат не находится.
        text = self.STATE_SECTION.replace("## 5. Текущий уровень и фокус\n\n", "")
        self.assertEqual(duplicate_state_keys(text), [])

    def test_malformed_topic_table_lines_accepts_correct_table(self) -> None:
        self.assertEqual(malformed_topic_table_lines(self.TABLE_TEXT), [])

    def test_malformed_topic_table_lines_reports_truncated_row(self) -> None:
        # Нумерация строк сквозная по всему тексту, обрезок стоит на строке 5.
        text = self.TABLE_TEXT.replace(self.TOPIC_ROW, "| broken |")
        self.assertEqual(malformed_topic_table_lines(text), [5])

    def test_malformed_topic_table_lines_requires_section_heading(self) -> None:
        # Без заголовка "Таблица тем" обрезок строки не попадает в отчет.
        text = self.TABLE_TEXT.replace("## 7. Таблица тем\n\n", "").replace(
            self.TOPIC_ROW, "| broken |"
        )
        self.assertEqual(malformed_topic_table_lines(text), [])

    def test_parse_session_result_without_yaml_block_has_empty_values(self) -> None:
        # Без yaml-блока разбирается весь текст; проза не дает ни одного ключа.
        report = parse_session_result("# Заголовок\n\nОбычный текст без ключей.\n")
        self.assertEqual(report.values, {})
        self.assertFalse(report.ok)
        self.assertIn("invalid line: # Заголовок", report.errors)
        self.assertIn("missing key: subject", report.errors)
        self.assertEqual(parse_session_result("").values, {})

    def test_parse_session_result_accepts_body_without_yaml_fence(self) -> None:
        # Обрамление yaml не обязательно: тело без него дает тот же разбор.
        plain = parse_session_result(self.SESSION_BODY)
        fenced = parse_session_result("```yaml\n" + self.SESSION_BODY + "```\n")
        self.assertTrue(plain.ok, plain.errors)
        self.assertTrue(fenced.ok, fenced.errors)
        self.assertEqual(plain.values, fenced.values)

    def test_parse_session_result_rejects_incomplete_yaml_block(self) -> None:
        text = "```yaml\nsubject: PY\ndate: 2026-12-22\n```\n"
        report = parse_session_result(text)
        self.assertFalse(report.ok)
        self.assertEqual(report.values, {"subject": "PY", "date": "2026-12-22"})
        self.assertIn("missing key: duration_min", report.errors)
        self.assertIn("missing key: recall_done", report.errors)


class ExecutablePolicyTests(unittest.TestCase):
    NOTE_WITHOUT_EXAMPLES = """# PY-NOTE-004-policy-check

artifact_id: PY-NOTE-004-policy-check
artifact_type: NOTE
topic_key: policy-check
level: L2

## Модель

Только текст, исполняемых примеров нет.
"""

    NOTE_WITH_SKIP = """# PY-NOTE-004-policy-check

artifact_id: PY-NOTE-004-policy-check

```python zero:skip reason=student_input
name = input()
```
"""

    NOTE_WITH_RUN = """# PY-NOTE-004-policy-check

artifact_id: PY-NOTE-004-policy-check

```python zero:run
print('Ada', 'Lovelace')
```

```text zero:stdout
Ada Lovelace
```
"""

    def _root_with_policy(self, directory: str, policy: str) -> Path:
        root = Path(directory)
        maps = root / "map_of_content"
        maps.mkdir(exist_ok=True)
        (maps / "python_map_of_content.md").write_text(
            f"require_executable_examples: {policy}\n", encoding="utf-8"
        )
        return root

    def _write_note(self, directory: str, body: str) -> Path:
        path = Path(directory) / "note.md"
        path.write_text(body, encoding="utf-8")
        return path

    def test_note_without_examples_fails_when_policy_requires(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self._write_note(directory, self.NOTE_WITHOUT_EXAMPLES)
            report = verify_note(path, require_executable_examples=True)
        self.assertFalse(report.ok)
        self.assertEqual(report.executed_count, 0)
        text = format_verification(report)
        self.assertIn("verify-note: FAIL", text)
        self.assertIn("policy", text)
        self.assertIn("map requires at least one executed example", text)

    def test_note_without_examples_passes_when_policy_disabled(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self._write_note(directory, self.NOTE_WITHOUT_EXAMPLES)
            report = verify_note(path, require_executable_examples=False)
        self.assertTrue(report.ok, [result.message for result in report.results])
        self.assertEqual(report.executed_count, 0)

    def test_skip_only_note_fails_when_policy_requires(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self._write_note(directory, self.NOTE_WITH_SKIP)
            report = verify_note(path, require_executable_examples=True)
        self.assertEqual(len(report.skipped), 1)
        self.assertEqual(report.executed_count, 0)
        self.assertFalse(report.ok)
        self.assertIn("policy", format_verification(report))

    def test_run_example_passes_when_policy_requires(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self._write_note(directory, self.NOTE_WITH_RUN)
            report = verify_note(path, require_executable_examples=True)
        self.assertTrue(report.ok, [result.message for result in report.results])
        self.assertEqual(report.executed_count, 1)

    def test_require_examples_from_map_reads_true_and_false(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root_with_policy(directory, "true")
            self.assertTrue(require_examples_from_map(root, self.NOTE_WITHOUT_EXAMPLES))
            root = self._root_with_policy(directory, "false")
            self.assertFalse(
                require_examples_from_map(root, self.NOTE_WITHOUT_EXAMPLES)
            )

    def test_require_examples_from_map_rejects_missing_key(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "map_of_content").mkdir()
            (root / "map_of_content" / "python_map_of_content.md").write_text(
                "current_level: L2\n", encoding="utf-8"
            )
            with self.assertRaises(ValueError):
                require_examples_from_map(root, self.NOTE_WITHOUT_EXAMPLES)

    def test_require_examples_from_map_rejects_duplicate_key(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "map_of_content").mkdir()
            (root / "map_of_content" / "python_map_of_content.md").write_text(
                "require_executable_examples: true\n"
                "require_executable_examples: false\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                require_examples_from_map(root, self.NOTE_WITHOUT_EXAMPLES)

    def test_require_examples_from_map_rejects_unknown_subject_code(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root_with_policy(directory, "true")
            with self.assertRaises(ValueError):
                require_examples_from_map(root, "artifact_id: ZZ-NOTE-001-x\n")

    def test_require_examples_from_map_rejects_missing_map(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaises(ValueError):
                require_examples_from_map(root, self.NOTE_WITHOUT_EXAMPLES)

    def test_require_examples_from_map_rejects_note_without_artifact_id(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root_with_policy(directory, "true")
            with self.assertRaises(ValueError):
                require_examples_from_map(root, "# note\n\nтекст без artifact_id\n")

    def test_cli_verify_note_returns_one_when_policy_requires_examples(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root_with_policy(directory, "true")
            note_path = self._write_note(directory, self.NOTE_WITHOUT_EXAMPLES)
            output = StringIO()
            with redirect_stdout(output):
                result = main(["--root", str(root), "verify-note", str(note_path)])
            self.assertEqual(result, 1)
            self.assertIn("verify-note: FAIL", output.getvalue())
            self.assertIn("policy", output.getvalue())

    def test_cli_verify_note_returns_zero_when_policy_allows_no_examples(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root_with_policy(directory, "false")
            note_path = self._write_note(directory, self.NOTE_WITHOUT_EXAMPLES)
            output = StringIO()
            with redirect_stdout(output):
                result = main(["--root", str(root), "verify-note", str(note_path)])
            self.assertEqual(result, 0)
            self.assertIn("verify-note: PASS", output.getvalue())


class SubjectCodesAndIdTests(unittest.TestCase):
    def _root_with_text(self, directory: str, text: str) -> Path:
        root = Path(directory)
        (root / "map_of_content").mkdir()
        (root / "map_of_content" / "python_map_of_content.md").write_text(
            text, encoding="utf-8"
        )
        return root

    def test_subject_codes_cover_five_subjects(self) -> None:
        self.assertEqual(
            SUBJECT_CODES,
            {
                "PY": "python",
                "MATH": "math",
                "LIN": "linux",
                "ENG": "english",
                "CS": "cs",
            },
        )

    def test_next_id_sees_short_ids_without_slug(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root_with_text(directory, "CS-NOTE-001\nCS-NOTE-002\n")
            self.assertEqual(next_artifact_id(root, "CS", "NOTE"), "CS-NOTE-003")

    def test_next_id_mixes_short_and_full_ids(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root_with_text(
                directory, "CS-NOTE-001\nCS-NOTE-004-some-slug\n"
            )
            self.assertEqual(next_artifact_id(root, "CS", "NOTE"), "CS-NOTE-005")

    def test_next_id_keeps_behavior_for_full_ids(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._root_with_text(directory, "PY-NOTE-001-a\nPY-NOTE-002-b\n")
            self.assertEqual(next_artifact_id(root, "PY", "NOTE"), "PY-NOTE-003")

    def test_require_examples_resolves_every_subject_code(self) -> None:
        # В каждой карте стоит false: проверяется только разрешение кода в карту.
        for code, subject_name in SUBJECT_CODES.items():
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                maps = root / "map_of_content"
                maps.mkdir()
                (maps / SUBJECT_MAPS[subject_name]).write_text(
                    "require_executable_examples: false\n", encoding="utf-8"
                )
                note_text = f"artifact_id: {code}-NOTE-001-x\n"
                self.assertFalse(require_examples_from_map(root, note_text), code)


class RecallCoreTests(unittest.TestCase):
    def _due_item(
        self, subject: str, topic_key: str, next_recall: str, confirmed_date: str
    ) -> RecallItem:
        return RecallItem(
            subject=subject,
            topic_key=topic_key,
            next_recall=next_recall,
            confirmed_date=confirmed_date,
            state="scheduled",
        )

    def test_bootstrap_sets_next_recall_after_confirmed_date(self) -> None:
        item = RecallItem(
            subject="PY", topic_key="print-function", confirmed_date="2026-10-30"
        )
        updated = bootstrap_next_recall(item)
        self.assertEqual(updated.next_recall, "2026-10-31")
        self.assertEqual(updated.last_recall, "unknown")
        self.assertEqual(updated.stage, 0)
        self.assertEqual(updated.failures, 0)
        self.assertEqual(updated.state, "schedule_unknown")
        self.assertEqual(updated.confirmed_date, "2026-10-30")

    def test_bootstrap_keeps_existing_next_recall(self) -> None:
        item = RecallItem(
            subject="PY",
            topic_key="variables",
            confirmed_date="2026-11-05",
            next_recall="2026-12-01",
        )
        self.assertEqual(bootstrap_next_recall(item), item)

    def test_bootstrap_skips_needs_mentor(self) -> None:
        item = RecallItem(
            subject="PY",
            topic_key="variables",
            confirmed_date="2026-11-05",
            state="needs_mentor",
        )
        self.assertEqual(bootstrap_next_recall(item), item)

    def test_bootstrap_skips_unknown_confirmed_date(self) -> None:
        item = RecallItem(subject="PY", topic_key="variables")
        self.assertEqual(bootstrap_next_recall(item), item)

    def test_due_on_exact_date(self) -> None:
        item = self._due_item("PY", "print-function", "2026-12-20", "2026-10-30")
        self.assertTrue(is_recall_due(item, "2026-12-20"))

    def test_not_due_for_future_date(self) -> None:
        item = self._due_item("PY", "print-function", "2026-12-21", "2026-10-30")
        self.assertFalse(is_recall_due(item, "2026-12-20"))

    def test_not_due_for_unknown_next_recall(self) -> None:
        item = RecallItem(subject="PY", topic_key="print-function", state="scheduled")
        self.assertFalse(is_recall_due(item, "2026-12-20"))

    def test_not_due_for_needs_mentor_even_overdue(self) -> None:
        item = RecallItem(
            subject="PY",
            topic_key="print-function",
            next_recall="2026-11-01",
            state="needs_mentor",
        )
        self.assertFalse(is_recall_due(item, "2026-12-20"))

    def test_budget_ten_minutes_allows_two_items(self) -> None:
        items = [
            self._due_item("PY", f"topic-{number}", "2026-12-01", "2026-10-01")
            for number in range(5)
        ]
        queue = build_due_queue(items, "2026-12-20", budget_min=10, item_min=5)
        self.assertEqual(len(queue), 2)

    def test_budget_nine_minutes_allows_one_item(self) -> None:
        items = [
            self._due_item("PY", f"topic-{number}", "2026-12-01", "2026-10-01")
            for number in range(5)
        ]
        queue = build_due_queue(items, "2026-12-20", budget_min=9, item_min=5)
        self.assertEqual(len(queue), 1)

    def test_budget_four_minutes_allows_nothing(self) -> None:
        items = [
            self._due_item("PY", f"topic-{number}", "2026-12-01", "2026-10-01")
            for number in range(5)
        ]
        queue = build_due_queue(items, "2026-12-20", budget_min=4, item_min=5)
        self.assertEqual(queue, [])

    def test_queue_sorted_by_next_recall_then_confirmed_date(self) -> None:
        later = self._due_item("PY", "topic-c", "2026-12-10", "2026-11-01")
        newer_confirm = self._due_item("PY", "topic-a", "2026-12-05", "2026-11-15")
        unknown_confirm = self._due_item("PY", "topic-b", "2026-12-05", "unknown")
        queue = build_due_queue(
            [later, newer_confirm, unknown_confirm],
            "2026-12-20",
            budget_min=100,
            item_min=1,
        )
        self.assertEqual(
            [item.topic_key for item in queue], ["topic-b", "topic-a", "topic-c"]
        )

    def test_queue_alphabetical_tie_break(self) -> None:
        py_b = self._due_item("PY", "topic-b", "2026-12-05", "2026-11-15")
        math_a = self._due_item("MATH", "topic-a", "2026-12-05", "2026-11-15")
        py_a = self._due_item("PY", "topic-a", "2026-12-05", "2026-11-15")
        queue = build_due_queue(
            [py_b, math_a, py_a], "2026-12-20", budget_min=100, item_min=1
        )
        self.assertEqual(
            [(item.subject, item.topic_key) for item in queue],
            [("MATH", "topic-a"), ("PY", "topic-a"), ("PY", "topic-b")],
        )

    def test_queue_rejects_zero_item_min(self) -> None:
        with self.assertRaises(ValueError):
            build_due_queue([], "2026-12-20", budget_min=10, item_min=0)

    def test_queue_rejects_negative_budget(self) -> None:
        with self.assertRaises(ValueError):
            build_due_queue([], "2026-12-20", budget_min=-1, item_min=5)

    def test_pass_from_stage_zero_uses_new_stage_interval(self) -> None:
        item = RecallItem(subject="PY", topic_key="print-function", stage=0, failures=1)
        updated = apply_recall_outcome(item, "pass", "2026-12-20")
        self.assertEqual(updated.stage, 1)
        self.assertEqual(updated.failures, 0)
        self.assertEqual(updated.last_recall, "2026-12-20")
        self.assertEqual(updated.next_recall, "2026-12-23")
        self.assertEqual(updated.state, "scheduled")

    def test_pass_at_last_stage_stays_and_uses_thirty_days(self) -> None:
        last_stage = len(INTERVALS_DAYS) - 1
        item = RecallItem(subject="PY", topic_key="print-function", stage=last_stage)
        updated = apply_recall_outcome(item, "pass", "2026-12-20")
        self.assertEqual(updated.stage, last_stage)
        self.assertEqual(updated.next_recall, "2027-01-19")

    def test_fail_from_stage_two_goes_down_and_tomorrow(self) -> None:
        item = RecallItem(subject="PY", topic_key="print-function", stage=2)
        updated = apply_recall_outcome(item, "fail", "2026-12-20")
        self.assertEqual(updated.stage, 1)
        self.assertEqual(updated.failures, 1)
        self.assertEqual(updated.last_recall, "2026-12-20")
        self.assertEqual(updated.next_recall, "2026-12-21")
        self.assertEqual(updated.state, "scheduled")

    def test_fail_at_stage_zero_does_not_go_below_zero(self) -> None:
        item = RecallItem(subject="PY", topic_key="print-function", stage=0)
        updated = apply_recall_outcome(item, "fail", "2026-12-20")
        self.assertEqual(updated.stage, 0)
        self.assertEqual(updated.failures, 1)

    def test_third_fail_needs_mentor_and_not_due(self) -> None:
        item = RecallItem(subject="PY", topic_key="print-function", stage=2, failures=2)
        updated = apply_recall_outcome(item, "fail", "2026-12-20")
        self.assertEqual(updated.failures, 3)
        self.assertEqual(updated.state, "needs_mentor")
        self.assertEqual(updated.next_recall, "unknown")
        self.assertFalse(is_recall_due(updated, "2027-01-01"))

    def test_pass_resets_failures(self) -> None:
        item = RecallItem(subject="PY", topic_key="print-function", stage=2, failures=2)
        updated = apply_recall_outcome(item, "pass", "2026-12-20")
        self.assertEqual(updated.failures, 0)

    def test_skip_returns_equal_item(self) -> None:
        item = RecallItem(
            subject="PY",
            topic_key="print-function",
            stage=2,
            last_recall="2026-12-01",
            next_recall="2026-12-10",
            failures=1,
            state="scheduled",
        )
        updated = apply_recall_outcome(item, "skip", "2026-12-20")
        self.assertEqual(updated, item)
        self.assertEqual(updated.last_recall, "2026-12-01")
        self.assertEqual(updated.next_recall, "2026-12-10")

    def test_unknown_outcome_raises(self) -> None:
        item = RecallItem(subject="PY", topic_key="print-function")
        with self.assertRaises(ValueError):
            apply_recall_outcome(item, "maybe", "2026-12-20")

    def test_select_subject_unknown_session_is_oldest(self) -> None:
        known = SubjectWindow(subject="PY", last_confirmed_session="2026-12-19")
        never = SubjectWindow(subject="MATH")
        self.assertEqual(select_next_subject([known, never]).subject, "MATH")

    def test_select_subject_earlier_due_beats_unknown(self) -> None:
        with_due = SubjectWindow(
            subject="PY",
            last_confirmed_session="2026-12-19",
            earliest_due_recall="2026-12-20",
        )
        without_due = SubjectWindow(subject="MATH", last_confirmed_session="2026-12-19")
        self.assertEqual(select_next_subject([without_due, with_due]).subject, "PY")

    def test_select_subject_alphabetical_tie_break(self) -> None:
        math = SubjectWindow(subject="MATH")
        linux = SubjectWindow(subject="LIN")
        self.assertEqual(select_next_subject([math, linux]).subject, "LIN")

    def test_select_subject_empty_list_raises(self) -> None:
        with self.assertRaises(ValueError):
            select_next_subject([])

    def test_select_subject_does_not_change_input_list(self) -> None:
        candidates = [SubjectWindow(subject="PY"), SubjectWindow(subject="LIN")]
        before = list(candidates)
        select_next_subject(candidates)
        self.assertEqual(candidates, before)


if __name__ == "__main__":
    unittest.main()
