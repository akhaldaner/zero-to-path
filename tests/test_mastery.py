from __future__ import annotations

from contextlib import redirect_stdout
from datetime import date as real_date
from io import StringIO
from pathlib import Path
import shutil
import tempfile
import unittest

from zero.cli import main
from zero.maps import DEFAULT_ROOT, SUBJECT_CODES, SUBJECT_MAPS, parse_topic_rows
from zero.mastery import (
    EVIDENCE_SEPARATOR,
    apply_mastery,
    parse_mastery_result,
    preview_mastery,
)

TABLE_HEADER = "| topic_key | topic | level | note_id | practice_id | exam_id | status | proposed_date | confirmed_date | evidence |"
TABLE_SEPARATOR = "|---|---|---|---|---|---|---|---|---|---|"
RECALL_HEADER = "| topic_key | stage | last_recall | next_recall | failures | state |"
RECALL_ROW = "| example-topic | 0 | unknown | unknown | 0 | scheduled |"
TOPIC_MARKER = "## 7. Таблица тем"
NL = chr(10)


def topic_line(
    topic_key: str,
    level: str = "L1",
    status: str = "in_progress",
    confirmed_date: str = "unknown",
    evidence: str = "DRL-001 executed; written answers",
) -> str:
    cells = (
        topic_key,
        "тема",
        level,
        "unknown",
        "unknown",
        "unknown",
        status,
        "unknown",
        confirmed_date,
        evidence,
    )
    return "| " + " | ".join(cells) + " |"


def map_text(
    rows: str, early_rows: str = "", early_heading: str = "## Ранний пример"
) -> str:
    early = ""
    if early_rows:
        early = (
            early_heading
            + NL
            + NL
            + TABLE_HEADER
            + NL
            + TABLE_SEPARATOR
            + NL
            + early_rows
            + NL
        )
    return (
        "# карта"
        + NL
        + NL
        + early
        + "## 5. Текущий уровень и фокус"
        + NL
        + NL
        + "current_level: L1"
        + NL
        + "current_focus: тестовый фокус"
        + NL
        + "active_source: тестовый источник"
        + NL
        + "source_location: тестовый раздел"
        + NL
        + "current_task: keep this task"
        + NL
        + "next_task: unknown"
        + NL
        + "active_debt: none_recorded"
        + NL
        + "last_confirmed_session: unknown"
        + NL
        + NL
        + TOPIC_MARKER
        + NL
        + NL
        + TABLE_HEADER
        + NL
        + TABLE_SEPARATOR
        + NL
        + rows
        + NL
        + "## 8. Состояние повторений"
        + NL
        + NL
        + RECALL_HEADER
        + NL
        + "|---|---|---|---|---|---|"
        + NL
        + RECALL_ROW
        + NL
    )


RESULT_VALUES = {
    "subject": "PY",
    "topic_key": "example-topic",
    "level": "L1",
    "scope": "предсказание вывода print с sep и end",
    "date": "2026-12-21",
    "decision": "mastered",
    "direct_evidence": "DRL-001 задачи 1-4 выполнены самостоятельно",
    "independent_mode": "fresh_chat",
    "independent_result": "pass",
    "independent_evidence": "новый чат, 3 новых задания, 3 из 3",
    "written_explanation": "pass",
    "limitations": "none_recorded",
}


def result_text(**overrides: str) -> str:
    values = dict(RESULT_VALUES)
    values.update(overrides)
    return "".join(f"{key}: {value}" + NL for key, value in values.items())


def fenced(body: str) -> str:
    fence = chr(96) * 3
    return fence + "yaml" + NL + body + fence + NL


class MasteryTests(unittest.TestCase):
    def _root(self, directory: str, maps: dict[str, str]) -> Path:
        root = Path(directory)
        maps_dir = root / "map_of_content"
        maps_dir.mkdir()
        for code, text in maps.items():
            name = SUBJECT_MAPS[SUBJECT_CODES[code]]
            (maps_dir / name).write_text(text, encoding="utf-8")
        return root

    def _py_root(self, directory: str, rows: str | None = None, **kw: str) -> Path:
        if rows is None:
            rows = topic_line("example-topic") + NL
        return self._root(directory, {"PY": map_text(rows, **kw)})

    def _result(self, directory: str, **overrides: str) -> Path:
        path = Path(directory) / "mastery.md"
        path.write_text(result_text(**overrides), encoding="utf-8")
        return path

    def _map_path(self, root: Path, code: str) -> Path:
        return root / "map_of_content" / SUBJECT_MAPS[SUBJECT_CODES[code]]

    def _bytes(self, root: Path) -> dict[str, bytes]:
        return {
            p.name: p.read_bytes()
            for p in sorted((root / "map_of_content").glob("*.md"))
        }

    def _row(self, root: Path, code: str, topic_key: str):
        rows = parse_topic_rows(self._map_path(root, code).read_text(encoding="utf-8"))
        return next(row for row in rows if row.topic_key == topic_key)

    def _real_copy(self, directory: str) -> Path:
        root = Path(directory)
        maps_dir = root / "map_of_content"
        maps_dir.mkdir()
        for path in sorted((DEFAULT_ROOT / "map_of_content").glob("*.md")):
            shutil.copy2(path, maps_dir / path.name)
        return root

    def test_mastered_for_in_progress(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory)
            preview, written = apply_mastery(root, self._result(directory))
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(written)
            row = self._row(root, "PY", "example-topic")
            self.assertEqual(row.status, "mastered")
            self.assertEqual(row.confirmed_date, "2026-12-21")
            self.assertIn("MASTERY_RESULT", row.evidence)
            self.assertEqual(len(preview.changes), 3)

    def test_mastered_for_unverified(self) -> None:
        rows = topic_line("example-topic", status="unverified") + NL
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory, rows)
            preview, written = apply_mastery(root, self._result(directory))
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(written)
            self.assertEqual(self._row(root, "PY", "example-topic").status, "mastered")

    def test_all_five_subjects_are_isolated(self) -> None:
        codes = tuple(SUBJECT_CODES)
        rows = topic_line("example-topic") + NL
        for code in codes:
            with self.subTest(subject=code):
                with tempfile.TemporaryDirectory() as directory:
                    root = self._root(directory, {c: map_text(rows) for c in codes})
                    before = self._bytes(root)
                    preview, written = apply_mastery(
                        root, self._result(directory, subject=code)
                    )
                    self.assertTrue(preview.ok, preview.report.errors)
                    self.assertTrue(written)
                    self.assertEqual(
                        self._row(root, code, "example-topic").status, "mastered"
                    )
                    after = self._bytes(root)
                    changed = [n for n in before if before[n] != after[n]]
                    self.assertEqual(changed, [SUBJECT_MAPS[SUBJECT_CODES[code]]])

    def test_not_yet_changes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory)
            before = self._bytes(root)
            result = self._result(directory, decision="not_yet")
            preview = preview_mastery(root, result)
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertEqual(preview.changes, [])
            self.assertEqual(preview.diff, "")
            self.assertEqual(
                preview.updated_text,
                self._map_path(root, "PY").read_text(encoding="utf-8"),
            )
            applied, written = apply_mastery(root, result)
            self.assertTrue(applied.ok)
            self.assertFalse(written)
            self.assertEqual(self._bytes(root), before)

    def test_not_yet_with_passing_checks_is_valid(self) -> None:
        report = parse_mastery_result(result_text(decision="not_yet"))
        self.assertTrue(report.ok, report.errors)

    def test_mastered_with_failed_components(self) -> None:
        for key in ("independent_result", "written_explanation"):
            with self.subTest(key=key):
                report = parse_mastery_result(result_text(**{key: "fail"}))
                self.assertFalse(report.ok)
                self.assertIn(f"mastered requires {key}: pass", report.errors)

    def test_mastered_rejects_unknown_values(self) -> None:
        for key in ("direct_evidence", "independent_evidence", "scope", "level"):
            with self.subTest(key=key):
                report = parse_mastery_result(result_text(**{key: "unknown"}))
                self.assertFalse(report.ok)
                self.assertIn(f"mastered requires concrete {key}", report.errors)

    def test_missing_duplicate_and_unknown_keys(self) -> None:
        body = result_text().replace("limitations: none_recorded" + NL, "")
        missing = parse_mastery_result(body)
        self.assertIn("missing key: limitations", missing.errors)
        duplicate = parse_mastery_result(result_text() + "decision: not_yet" + NL)
        self.assertIn("duplicate key: decision", duplicate.errors)
        unknown = parse_mastery_result(result_text() + "surprise: value" + NL)
        self.assertIn("unknown key: surprise", unknown.errors)

    def test_empty_value_bad_line_and_nested_yaml(self) -> None:
        empty = parse_mastery_result(result_text(limitations=""))
        self.assertIn("empty value: limitations", empty.errors)
        bad = parse_mastery_result(result_text() + "это не строка результата" + NL)
        self.assertTrue(any(e.startswith("invalid line:") for e in bad.errors))
        nested = parse_mastery_result(result_text() + "  nested: value" + NL)
        self.assertTrue(
            any(e.startswith("nested yaml is not supported") for e in nested.errors)
        )

    def test_yaml_block_forms(self) -> None:
        body = result_text()
        plain = parse_mastery_result(body)
        single = parse_mastery_result(fenced(body))
        self.assertTrue(plain.ok, plain.errors)
        self.assertTrue(single.ok, single.errors)
        self.assertEqual(plain.values, single.values)
        twice = parse_mastery_result(fenced(body) + NL + fenced(body))
        self.assertFalse(twice.ok)
        self.assertIn("expected exactly one yaml block", twice.errors)

    def test_invalid_field_values(self) -> None:
        cases = {
            "subject": "ZZ",
            "topic_key": "Bad Key",
            "date": "21.12.2026",
            "decision": "Mastered",
            "independent_mode": "same_chat",
            "independent_result": "unknown",
            "written_explanation": "yes",
        }
        for key, value in cases.items():
            with self.subTest(key=key):
                report = parse_mastery_result(result_text(**{key: value}))
                self.assertFalse(report.ok)

    def test_non_canonical_dates(self) -> None:
        for value in ("20261221", "2026-13-01", "unknown"):
            with self.subTest(value=value):
                report = parse_mastery_result(result_text(date=value))
                self.assertIn("invalid date: expected YYYY-MM-DD", report.errors)

    def test_missing_map_and_missing_topic(self) -> None:
        rows = topic_line("example-topic") + NL
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"MATH": map_text(rows)})
            preview = preview_mastery(root, self._result(directory))
            self.assertFalse(preview.ok)
            self.assertTrue(
                any(
                    e.startswith("subject map is missing")
                    for e in preview.report.errors
                )
            )
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory)
            preview = preview_mastery(
                root, self._result(directory, topic_key="absent-topic")
            )
            self.assertFalse(preview.ok)
            self.assertIn(
                "topic_key is not in topic table: absent-topic", preview.report.errors
            )
            self.assertEqual(preview.changes, [])
            self.assertEqual(preview.diff, "")

    def test_duplicate_topic_is_rejected(self) -> None:
        rows = topic_line("example-topic") + NL + topic_line("example-topic") + NL
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory, rows)
            before = self._bytes(root)
            preview, written = apply_mastery(root, self._result(directory))
            self.assertFalse(preview.ok)
            self.assertFalse(written)
            self.assertIn(
                "duplicate topic_key in topic table: example-topic",
                preview.report.errors,
            )
            self.assertEqual(self._bytes(root), before)

    def test_level_mismatch_is_rejected(self) -> None:
        rows = topic_line("example-topic", level="L2") + NL
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory, rows)
            preview = preview_mastery(root, self._result(directory))
            self.assertFalse(preview.ok)
            self.assertTrue(
                any(e.startswith("level mismatch") for e in preview.report.errors)
            )
            self.assertEqual(preview.diff, "")

    def test_already_mastered_is_rejected(self) -> None:
        rows = (
            topic_line(
                "example-topic",
                status="mastered",
                confirmed_date="2026-11-01",
                evidence="PETITION 2026-11-01",
            )
            + NL
        )
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory, rows)
            before = self._bytes(root)
            preview, written = apply_mastery(root, self._result(directory))
            self.assertFalse(preview.ok)
            self.assertFalse(written)
            self.assertIn(
                "topic is already mastered: example-topic", preview.report.errors
            )
            self.assertEqual(preview.diff, "")
            self.assertEqual(self._bytes(root), before)

    def test_filled_confirmed_date_is_rejected(self) -> None:
        rows = (
            topic_line(
                "example-topic", status="unverified", confirmed_date="2026-11-20"
            )
            + NL
        )
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory, rows)
            before = self._bytes(root)
            preview, written = apply_mastery(root, self._result(directory))
            self.assertFalse(preview.ok)
            self.assertFalse(written)
            self.assertTrue(
                any(
                    e.startswith("confirmed_date is already filled")
                    for e in preview.report.errors
                )
            )
            self.assertEqual(self._bytes(root), before)

    def test_forbidden_pipe_and_br(self) -> None:
        for key in ("direct_evidence", "independent_evidence", "limitations"):
            for value in ("a | b", "a<br>b"):
                with self.subTest(key=key, value=value):
                    with tempfile.TemporaryDirectory() as directory:
                        root = self._py_root(directory)
                        before = self._bytes(root)
                        preview, written = apply_mastery(
                            root, self._result(directory, **{key: value})
                        )
                        self.assertFalse(preview.ok)
                        self.assertFalse(written)
                        self.assertEqual(preview.diff, "")
                        self.assertEqual(preview.updated_text, "")
                        self.assertEqual(self._bytes(root), before)

    def test_early_similar_table_is_untouched(self) -> None:
        early = topic_line("example-topic", status="in_progress") + NL
        rows = topic_line("example-topic", status="unverified") + NL
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory, rows, early_rows=early)
            path = self._map_path(root, "PY")
            original = path.read_text(encoding="utf-8")
            head = original.split(TOPIC_MARKER, 1)[0]
            preview, written = apply_mastery(root, self._result(directory))
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(written)
            after = path.read_text(encoding="utf-8")
            self.assertEqual(after.split(TOPIC_MARKER, 1)[0], head)
            self.assertNotIn("MASTERY_RESULT", head)
            self.assertIn("MASTERY_RESULT", after.split(TOPIC_MARKER, 1)[1])

    def test_previous_evidence_is_preserved(self) -> None:
        old = "PETITION 2026-10-29; test=9/9; written=mentor_approved"
        rows = topic_line("example-topic", evidence=old) + NL
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory, rows)
            preview, written = apply_mastery(root, self._result(directory))
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(written)
            evidence = self._row(root, "PY", "example-topic").evidence
            self.assertTrue(evidence.startswith(old + EVIDENCE_SEPARATOR))
            self.assertIn("independent_mode=fresh_chat", evidence)
            self.assertIn("limitations=none_recorded", evidence)

    def test_unknown_evidence_is_replaced(self) -> None:
        for old in ("unknown", ""):
            with self.subTest(old=old):
                rows = topic_line("example-topic", evidence=old) + NL
                with tempfile.TemporaryDirectory() as directory:
                    root = self._py_root(directory, rows)
                    preview, written = apply_mastery(root, self._result(directory))
                    self.assertTrue(preview.ok, preview.report.errors)
                    self.assertTrue(written)
                    evidence = self._row(root, "PY", "example-topic").evidence
                    self.assertTrue(evidence.startswith("MASTERY_RESULT"))
                    self.assertNotIn(EVIDENCE_SEPARATOR, evidence)

    def test_confirmed_date_is_taken_from_result(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory)
            preview, written = apply_mastery(
                root, self._result(directory, date="2020-01-02")
            )
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(written)
            row = self._row(root, "PY", "example-topic")
            self.assertEqual(row.confirmed_date, "2020-01-02")
            self.assertNotEqual(row.confirmed_date, real_date.today().isoformat())
            self.assertIn("date=2020-01-02", row.evidence)

    def test_preview_does_not_write(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory)
            before = self._bytes(root)
            preview = preview_mastery(root, self._result(directory))
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertEqual(len(preview.changes), 3)
            self.assertIn("+| example-topic |", preview.diff)
            self.assertEqual(self._bytes(root), before)

    def test_apply_changes_only_target_row(self) -> None:
        rows = (
            topic_line("aaa-other", status="mastered", confirmed_date="2026-11-01")
            + NL
            + topic_line("example-topic")
            + NL
            + topic_line("zzz-other", status="unverified")
            + NL
        )
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory, rows)
            path = self._map_path(root, "PY")
            old_lines = path.read_text(encoding="utf-8").splitlines()
            preview, written = apply_mastery(root, self._result(directory))
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(written)
            new_lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(old_lines), len(new_lines))
            differing = [
                i for i, (a, b) in enumerate(zip(old_lines, new_lines)) if a != b
            ]
            self.assertEqual(len(differing), 1)
            self.assertIn("| example-topic |", new_lines[differing[0]])

    def test_state_and_recall_are_untouched(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory)
            _, written = apply_mastery(root, self._result(directory))
            self.assertTrue(written)
            after = self._map_path(root, "PY").read_text(encoding="utf-8")
            for fragment in (
                "current_task: keep this task",
                "next_task: unknown",
                "active_debt: none_recorded",
                "last_confirmed_session: unknown",
                RECALL_ROW,
            ):
                self.assertIn(fragment, after)

    def test_second_application_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory)
            result = self._result(directory)
            _, written = apply_mastery(root, result)
            self.assertTrue(written)
            after_first = self._bytes(root)
            again, written_again = apply_mastery(root, result)
            self.assertFalse(again.ok)
            self.assertFalse(written_again)
            self.assertIn(
                "topic is already mastered: example-topic", again.report.errors
            )
            self.assertEqual(self._bytes(root), after_first)

    def test_cli_validate_and_preview(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory)
            good = self._result(directory)
            out = StringIO()
            with redirect_stdout(out):
                code = main(["validate-mastery", str(good)])
            self.assertEqual(code, 0)
            self.assertIn("mastery_result: PASS", out.getvalue())
            out = StringIO()
            with redirect_stdout(out):
                code = main(["--root", str(root), "preview-mastery", str(good)])
            self.assertEqual(code, 0)
            self.assertIn("mastery_preview: PASS", out.getvalue())
            bad = self._result(directory, decision="maybe")
            for command in ("validate-mastery", "preview-mastery"):
                with self.subTest(command=command):
                    out = StringIO()
                    with redirect_stdout(out):
                        code = main(["--root", str(root), command, str(bad)])
                    self.assertEqual(code, 1)

    def test_cli_apply_without_write(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory)
            before = self._bytes(root)
            out = StringIO()
            with redirect_stdout(out):
                code = main(
                    ["--root", str(root), "apply-mastery", str(self._result(directory))]
                )
            self.assertEqual(code, 2)
            self.assertIn("confirmation_required: true", out.getvalue())
            self.assertIn("write_performed: false", out.getvalue())
            self.assertEqual(self._bytes(root), before)

    def test_cli_apply_not_yet_without_write(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory)
            before = self._bytes(root)
            out = StringIO()
            with redirect_stdout(out):
                code = main(
                    [
                        "--root",
                        str(root),
                        "apply-mastery",
                        str(self._result(directory, decision="not_yet")),
                    ]
                )
            self.assertEqual(code, 0)
            self.assertIn("changes: 0", out.getvalue())
            self.assertNotIn("confirmation_required", out.getvalue())
            self.assertEqual(self._bytes(root), before)

    def test_cli_apply_with_write(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory)
            out = StringIO()
            with redirect_stdout(out):
                code = main(
                    [
                        "--root",
                        str(root),
                        "apply-mastery",
                        str(self._result(directory)),
                        "--write",
                    ]
                )
            self.assertEqual(code, 0)
            self.assertIn("write_performed: true", out.getvalue())
            self.assertEqual(self._row(root, "PY", "example-topic").status, "mastered")

    def test_cli_apply_not_yet_with_write(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory)
            before = self._bytes(root)
            out = StringIO()
            with redirect_stdout(out):
                code = main(
                    [
                        "--root",
                        str(root),
                        "apply-mastery",
                        str(self._result(directory, decision="not_yet")),
                        "--write",
                    ]
                )
            self.assertEqual(code, 0)
            self.assertIn("write_performed: false", out.getvalue())
            self.assertEqual(self._bytes(root), before)

    def test_cli_error_keeps_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(directory)
            before = self._bytes(root)
            out = StringIO()
            with redirect_stdout(out):
                code = main(
                    [
                        "--root",
                        str(root),
                        "apply-mastery",
                        str(self._result(directory, independent_result="fail")),
                        "--write",
                    ]
                )
            self.assertEqual(code, 1)
            self.assertIn("mastery_apply: FAIL", out.getvalue())
            self.assertEqual(self._bytes(root), before)

    def test_smoke_not_yet_on_copies_of_real_maps(self) -> None:
        real_before = self._bytes(DEFAULT_ROOT)
        self.assertTrue(real_before)
        for code in SUBJECT_CODES:
            with self.subTest(subject=code):
                with tempfile.TemporaryDirectory() as directory:
                    root = self._real_copy(directory)
                    copy_before = self._bytes(root)
                    rows = parse_topic_rows(
                        self._map_path(root, code).read_text(encoding="utf-8")
                    )
                    self.assertTrue(rows)
                    row = rows[0]
                    result = self._result(
                        directory,
                        subject=code,
                        topic_key=row.topic_key,
                        level=row.level,
                        decision="not_yet",
                    )
                    preview, written = apply_mastery(root, result)
                    self.assertTrue(preview.ok, preview.report.errors)
                    self.assertFalse(written)
                    self.assertEqual(preview.changes, [])
                    self.assertEqual(self._bytes(root), copy_before)
        self.assertEqual(self._bytes(DEFAULT_ROOT), real_before)

    def test_smoke_mastered_on_copy_of_linux_map(self) -> None:
        real_before = self._bytes(DEFAULT_ROOT)
        with tempfile.TemporaryDirectory() as directory:
            root = self._real_copy(directory)
            rows = parse_topic_rows(
                self._map_path(root, "LIN").read_text(encoding="utf-8")
            )
            row = next(r for r in rows if r.status == "in_progress")
            result = self._result(
                directory, subject="LIN", topic_key=row.topic_key, level=row.level
            )
            preview, written = apply_mastery(root, result)
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(written)
            updated = self._row(root, "LIN", row.topic_key)
            self.assertEqual(updated.status, "mastered")
            self.assertEqual(updated.confirmed_date, "2026-12-21")
            self.assertTrue(updated.evidence.startswith(row.evidence))
        self.assertEqual(self._bytes(DEFAULT_ROOT), real_before)

    def test_early_example_topic_table_with_identical_row_is_untouched(self) -> None:
        canonical = topic_line("example-topic")
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(
                directory,
                canonical + NL,
                early_rows=canonical + NL,
                early_heading="## 99. Пример Таблица тем",
            )
            path = self._map_path(root, "PY")
            original = path.read_text(encoding="utf-8")
            preview, written = apply_mastery(root, self._result(directory))
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(written)
            after = path.read_text(encoding="utf-8")
            marker = TOPIC_MARKER + NL
            head, _, canon = after.partition(marker)
            orig_head = original.partition(marker)[0]
            self.assertEqual(head, orig_head)
            self.assertNotIn("MASTERY_RESULT", head)
            self.assertIn("MASTERY_RESULT", canon)
            # Идентичная ранняя строка осталась, каноническая стала единственной такой.
            self.assertEqual(after.count(topic_line("example-topic")), 1)
            self.assertIn("mastered", canon)

    def test_early_plain_example_with_identical_row_is_untouched(self) -> None:
        canonical = topic_line("example-topic")
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(
                directory,
                canonical + NL,
                early_rows=canonical + NL,
                early_heading="## Ранний пример",
            )
            path = self._map_path(root, "PY")
            original = path.read_text(encoding="utf-8")
            preview, written = apply_mastery(root, self._result(directory))
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(written)
            after = path.read_text(encoding="utf-8")
            marker = TOPIC_MARKER + NL
            head, _, canon = after.partition(marker)
            orig_head = original.partition(marker)[0]
            self.assertEqual(head, orig_head)
            self.assertNotIn("MASTERY_RESULT", head)
            self.assertIn("MASTERY_RESULT", canon)
            # Глобальная замена обеих одинаковых строк оставила бы ноль вхождений.
            self.assertEqual(after.count(topic_line("example-topic")), 1)

    def test_two_canonical_sections_are_rejected(self) -> None:
        rows = topic_line("example-topic") + NL
        base = map_text(rows)
        duplicate = (
            NL
            + TOPIC_MARKER
            + NL
            + NL
            + TABLE_HEADER
            + NL
            + TABLE_SEPARATOR
            + NL
            + topic_line("other-topic")
            + NL
        )
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": base + duplicate})
            path = self._map_path(root, "PY")
            before = path.read_bytes()
            preview, written = apply_mastery(root, self._result(directory))
            self.assertFalse(preview.ok)
            self.assertIn(
                "more than one canonical topic table section", preview.report.errors
            )
            self.assertEqual(preview.changes, [])
            self.assertEqual(preview.diff, "")
            self.assertFalse(written)
            self.assertEqual(path.read_bytes(), before)

    def test_missing_canonical_heading_with_similar_example(self) -> None:
        rows = topic_line("example-topic") + NL
        text = map_text(rows).replace(TOPIC_MARKER, "## 99. Пример Таблица тем")
        with tempfile.TemporaryDirectory() as directory:
            root = self._root(directory, {"PY": text})
            path = self._map_path(root, "PY")
            before = path.read_bytes()
            preview, written = apply_mastery(root, self._result(directory))
            self.assertFalse(preview.ok)
            self.assertIn(
                "canonical topic table section is missing", preview.report.errors
            )
            self.assertEqual(preview.changes, [])
            self.assertEqual(preview.diff, "")
            self.assertFalse(written)
            self.assertEqual(path.read_bytes(), before)

    def test_similar_heading_before_canonical_does_not_intercept(self) -> None:
        canonical = topic_line("example-topic")
        decoy = topic_line("decoy-topic")
        with tempfile.TemporaryDirectory() as directory:
            root = self._py_root(
                directory,
                canonical + NL,
                early_rows=decoy + NL,
                early_heading="## 7. Таблица тем и примеры",
            )
            path = self._map_path(root, "PY")
            original = path.read_text(encoding="utf-8")
            preview, written = apply_mastery(root, self._result(directory))
            self.assertTrue(preview.ok, preview.report.errors)
            self.assertTrue(written)
            after = path.read_text(encoding="utf-8")
            marker = TOPIC_MARKER + NL
            head, _, canon = after.partition(marker)
            orig_head = original.partition(marker)[0]
            self.assertEqual(head, orig_head)
            self.assertNotIn("MASTERY_RESULT", head)
            self.assertIn("MASTERY_RESULT", canon)
            self.assertIn(topic_line("decoy-topic"), head)
            self.assertIn("mastered", canon)


if __name__ == "__main__":
    unittest.main()
