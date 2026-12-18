from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest

from zero.cli import main
from zero.maps import DEFAULT_ROOT, audit_repository, format_subject_show, next_artifact_id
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
        self.assertEqual(next_artifact_id(DEFAULT_ROOT, "PY", "NOTE"), "PY-NOTE-004")
        self.assertEqual(
            next_artifact_id(DEFAULT_ROOT, "py", "note", "input-returns-str"),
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

    def test_cli_next_id(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            result = main(["--root", str(DEFAULT_ROOT), "next-id", "PY", "DRL"])
        self.assertEqual(result, 0)
        self.assertEqual(output.getvalue().strip(), "PY-DRL-004")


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


if __name__ == "__main__":
    unittest.main()
