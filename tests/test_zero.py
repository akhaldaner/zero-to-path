from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest

from zero.bundles import create_mentor_bundle
from zero.cli import main
from zero.generation import create_note
from zero.maps import (
    DEFAULT_ROOT,
    audit_repository,
    format_subject_show,
    next_artifact_id,
    parse_topic_rows,
)
from zero.session import apply_session, parse_session_result, preview_session
from zero.verification import verify_note


class RepositoryTests(unittest.TestCase):
    def test_current_repository_audit_passes(self) -> None:
        report = audit_repository(DEFAULT_ROOT)
        self.assertTrue(report.ok, [issue.message for issue in report.errors])
        self.assertEqual(report.topic_count, 3)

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


class WorkflowTests(unittest.TestCase):
    MAP_TEXT = """## 5. Текущий уровень и фокус

current_level: L1
current_focus: integration
active_source: test
source_location: test
current_task: unknown
next_task: unknown
active_debt: none_recorded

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
            self.assertIn("+next_task: run integration recall", planned.diff)
            preview, preview_written = apply_session(root, session_path)
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(preview_written)
            self.assertIn(
                "next_task: run integration recall",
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
                "repository: https://github.com/akhaldaners/zero-to-path", text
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

    def _preview_root(self, directory: str) -> tuple[Path, Path]:
        root = Path(directory)
        maps = root / "map_of_content"
        maps.mkdir()
        map_path = maps / "python_map_of_content.md"
        map_path.write_text(
            "current_level: L2\n"
            "current_focus: test\n"
            "current_task: unknown\n"
            "next_task: unknown\n"
            "active_debt: none_recorded\n",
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
            self.assertEqual(len(preview.changes), 2)
            self.assertIn("-next_task: unknown", preview.diff)
            self.assertIn("+next_task: independent transfer", preview.diff)
            self.assertIn("-active_debt: none_recorded", preview.diff)
            self.assertIn("+active_debt: practice debt", preview.diff)
            self.assertEqual(map_path.read_text(encoding="utf-8"), original)

    def test_preview_session_allows_noop_without_diff(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, map_path = self._preview_root(directory)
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
            self.assertIn("changes: 2", output.getvalue())
            self.assertIn("write_performed: false", output.getvalue())
            self.assertIn("+next_task: independent transfer", output.getvalue())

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
            self.assertIn("next_task: independent transfer", updated)
            self.assertIn("active_debt: practice debt", updated)
            self.assertIn("current_task: unknown", updated)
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
            self.assertIn("next_task: independent transfer", updated)
            self.assertIn("active_debt: practice debt", updated)

    def test_cli_apply_session_with_write_allows_noop(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, map_path = self._preview_root(directory)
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


if __name__ == "__main__":
    unittest.main()
