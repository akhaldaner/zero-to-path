from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import hashlib
import shutil
import tempfile
import unittest

from zero.bundles import create_route_bundle, render_route_bundle
from zero.cli import main
from zero.maps import DEFAULT_ROOT, SUBJECT_MAPS
from zero.route import (
    DEFAULT_ROUTE_MAP,
    SECTION_NAMES,
    create_default_route_map,
    format_route_audit,
    format_route_show,
    format_route_tracker,
    route_map_path,
    validate_route_map,
)

GUARDED = (
    "CORE.md",
    "DECISIONS.md",
    "ROADMAP.md",
    "map_of_content/cs_map_of_content.md",
    "map_of_content/english_map_of_content.md",
    "map_of_content/linux_map_of_content.md",
    "map_of_content/math_map_of_content.md",
    "map_of_content/python_map_of_content.md",
)


def guarded_hashes(root: Path) -> dict[str, str]:
    return {
        name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in GUARDED
    }


class RouteTests(unittest.TestCase):
    def _repo(self, directory: str) -> Path:
        root = Path(directory) / "repo"
        shutil.copytree(
            DEFAULT_ROOT,
            root,
            ignore=shutil.ignore_patterns(".git", "__pycache__", ".local", "*.tmp"),
        )
        return root

    def _init(self, directory: str) -> Path:
        root = self._repo(directory)
        create_default_route_map(root)
        return root

    def _write(self, root: Path, text: str) -> None:
        route_map_path(root).write_text(text, encoding="utf-8")

    def _text(self, root: Path) -> str:
        return route_map_path(root).read_text(encoding="utf-8")

    def _issues(self, root: Path) -> list[str]:
        return validate_route_map(root).issues

    def _patch(self, root: Path, old: str, new: str) -> None:
        text = self._text(root)
        self.assertIn(old, text)
        self._write(root, text.replace(old, new, 1))

    def test_init_creates_valid_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._repo(directory)
            path = create_default_route_map(root)
            self.assertEqual(path, route_map_path(root))
            self.assertTrue(path.is_file())
            self.assertEqual(path.read_text(encoding="utf-8"), DEFAULT_ROUTE_MAP)
            report = validate_route_map(root)
            self.assertTrue(report.ok, report.issues)

    def test_init_does_not_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            path = route_map_path(root)
            path.write_text("manual edit\n", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                create_default_route_map(root)
            self.assertEqual(path.read_text(encoding="utf-8"), "manual edit\n")

    def test_init_requires_all_five_maps(self) -> None:
        for name in SUBJECT_MAPS.values():
            with self.subTest(map=name):
                with tempfile.TemporaryDirectory() as directory:
                    root = self._repo(directory)
                    (root / "map_of_content" / name).unlink()
                    with self.assertRaises(ValueError):
                        create_default_route_map(root)
                    self.assertFalse(route_map_path(root).exists())

    def test_init_blocked_by_repository_audit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._repo(directory)
            target = root / "map_of_content" / "python_map_of_content.md"
            broken = target.read_text(encoding="utf-8").replace(
                "current_task: unknown\n", "", 1
            )
            target.write_text(broken, encoding="utf-8")
            with self.assertRaises(ValueError):
                create_default_route_map(root)
            self.assertFalse(route_map_path(root).exists())

    def test_default_template_is_valid(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            report = validate_route_map(root)
            self.assertTrue(report.ok, report.issues)
            self.assertEqual(report.phase_count, 6)
            self.assertEqual(report.block_count, 8)
            self.assertEqual(report.milestone_count, 3)
            self.assertEqual(report.market_count, 0)
            self.assertEqual(report.decision_count, 0)

    def test_missing_each_canonical_section(self) -> None:
        for name in SECTION_NAMES:
            with self.subTest(section=name):
                with tempfile.TemporaryDirectory() as directory:
                    root = self._init(directory)
                    self._write(
                        root,
                        self._text(root).replace(f"## {name}", f"## {name} пример", 1),
                    )
                    self.assertIn(
                        f"canonical section is missing: {name}", self._issues(root)
                    )

    def test_duplicate_each_canonical_section(self) -> None:
        for name in SECTION_NAMES:
            with self.subTest(section=name):
                with tempfile.TemporaryDirectory() as directory:
                    root = self._init(directory)
                    self._write(root, self._text(root) + f"\n## {name}\n\nпусто\n")
                    self.assertIn(
                        f"more than one canonical section: {name}", self._issues(root)
                    )

    def test_similar_heading_is_not_canonical(self) -> None:
        variants = (
            "## Фазы маршрута и примеры",
            "### Фазы маршрута",
            "## 7. Фазы маршрута",
        )
        for variant in variants:
            with self.subTest(variant=variant):
                with tempfile.TemporaryDirectory() as directory:
                    root = self._init(directory)
                    self._write(
                        root, self._text(root).replace("## Фазы маршрута", variant, 1)
                    )
                    self.assertIn(
                        "canonical section is missing: Фазы маршрута",
                        self._issues(root),
                    )

    def test_early_example_does_not_intercept(self) -> None:
        early = (
            "## Пример Текущий маршрут\n\n"
            "route_version: 1\n"
            "current_phase: cuda-gpu\n"
            "career_readiness: foundation\n"
            "next_phase_gate: none_recorded\n"
            "target_role: Python Backend Developer\n"
            "contact_cadence: monthly\n"
            "last_route_review: unknown\n"
            "next_route_review: unknown\n\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            text = self._text(root).replace(
                "## Текущий маршрут", early + "## Текущий маршрут", 1
            )
            self._write(root, text)
            report = validate_route_map(root)
            self.assertTrue(report.ok, report.issues)
            self.assertIn("current_phase: foundation", format_route_show(root))

    def test_current_bad_and_duplicate_keys(self) -> None:
        cases = (
            (
                "route_version: 1\n",
                "route_version: 1\nroute_version: 1\n",
                "duplicate key: route_version",
            ),
            (
                "contact_cadence: monthly\n",
                "contact_cadence: monthly\nsurprise: value\n",
                "unknown key: surprise",
            ),
            ("target_role: Python Backend Developer\n", "", "missing key: target_role"),
        )
        for old, new, expected in cases:
            with self.subTest(expected=expected):
                with tempfile.TemporaryDirectory() as directory:
                    root = self._init(directory)
                    self._patch(root, old, new)
                    self.assertTrue(
                        any(expected in issue for issue in self._issues(root)),
                        self._issues(root),
                    )

    def test_invalid_version_cadence_and_dates(self) -> None:
        cases = (
            ("route_version: 1", "route_version: 2", "route_version must be 1"),
            (
                "contact_cadence: monthly",
                "contact_cadence: daily",
                "contact_cadence must be",
            ),
            (
                "last_route_review: unknown",
                "last_route_review: 2026-13-01",
                "invalid last_route_review",
            ),
            (
                "next_route_review: unknown",
                "next_route_review: 20261221",
                "invalid next_route_review",
            ),
            (
                "target_role: Python Backend Developer",
                "target_role: unknown",
                "target_role must be concrete",
            ),
        )
        for old, new, expected in cases:
            with self.subTest(expected=expected):
                with tempfile.TemporaryDirectory() as directory:
                    root = self._init(directory)
                    self._patch(root, old, new)
                    self.assertTrue(
                        any(expected in issue for issue in self._issues(root)),
                        self._issues(root),
                    )

    def test_phase_order_gap_and_duplicate(self) -> None:
        cases = (
            (
                "| foundation | Создание базы | 1 |",
                "| foundation | Создание базы | 9 |",
            ),
            (
                "| python-backend-readiness | Готовность Python Backend | 2 |",
                "| python-backend-readiness | Готовность Python Backend | 1 |",
            ),
        )
        for old, new in cases:
            with self.subTest(old=old):
                with tempfile.TemporaryDirectory() as directory:
                    root = self._init(directory)
                    self._patch(root, old, new)
                    self.assertIn(
                        "Фазы маршрута: order must be unique and continuous from 1",
                        self._issues(root),
                    )

    def test_current_phase_missing_completed_and_wrong_gate(self) -> None:
        cases = (
            (
                "current_phase: foundation",
                "current_phase: no-such-phase",
                "current_phase is not in phase table",
            ),
            (
                "| foundation | Создание базы | 1 | in_progress |",
                "| foundation | Создание базы | 1 | completed |",
                "current_phase must have status in_progress",
            ),
            (
                "next_phase_gate: python-backend-readiness",
                "next_phase_gate: cuda-gpu",
                "next_phase_gate must be the next phase by order",
            ),
        )
        for old, new, expected in cases:
            with self.subTest(expected=expected):
                with tempfile.TemporaryDirectory() as directory:
                    root = self._init(directory)
                    self._patch(root, old, new)
                    self.assertTrue(
                        any(expected in issue for issue in self._issues(root)),
                        self._issues(root),
                    )

    def test_phase_status_sequence_violations(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            self._patch(
                root,
                "| python-backend-readiness | Готовность Python Backend | 2 | not_started |",
                "| python-backend-readiness | Готовность Python Backend | 2 | in_progress |",
            )
            self.assertTrue(
                any(
                    "phase after current must be not_started" in i
                    for i in self._issues(root)
                ),
                self._issues(root),
            )
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            self._patch(root, "current_phase: foundation", "current_phase: cpp-systems")
            self._patch(
                root,
                "next_phase_gate: python-backend-readiness",
                "next_phase_gate: cuda-gpu",
            )
            self._patch(
                root,
                "| cpp-systems | C++ и системное программирование | 4 | not_started |",
                "| cpp-systems | C++ и системное программирование | 4 | in_progress |",
            )
            self.assertTrue(
                any(
                    "phase before current must be completed" in i
                    for i in self._issues(root)
                ),
                self._issues(root),
            )

    def test_block_order_gap_and_duplicate(self) -> None:
        cases = (
            (
                "| math-core | Math | foundation | MATH | 2 |",
                "| math-core | Math | foundation | MATH | 9 |",
            ),
            (
                "| linux-core | Linux | foundation | LIN | 3 |",
                "| linux-core | Linux | foundation | LIN | 1 |",
            ),
        )
        for old, new in cases:
            with self.subTest(old=old):
                with tempfile.TemporaryDirectory() as directory:
                    root = self._init(directory)
                    self._patch(root, old, new)
                    self.assertIn(
                        "Учебные блоки: order must be unique and continuous from 1",
                        self._issues(root),
                    )

    def test_future_block_in_progress(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            self._patch(
                root,
                "| cpp-systems-core | C++ и системное программирование | cpp-systems | CPP | 6 | not_started |",
                "| cpp-systems-core | C++ и системное программирование | cpp-systems | CPP | 6 | in_progress |",
            )
            self.assertTrue(
                any(
                    "block in a future phase must be not_started" in i
                    for i in self._issues(root)
                ),
                self._issues(root),
            )

    def test_completed_block_without_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            self._patch(
                root,
                "| python-core | Python | foundation | PY | 1 | in_progress |",
                "| python-core | Python | foundation | PY | 1 | completed |",
            )
            self.assertIn(
                "Учебные блоки: completed row requires concrete evidence",
                self._issues(root),
            )

    def test_unknown_subject_code(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            self._patch(
                root,
                "| python-core | Python | foundation | PY |",
                "| python-core | Python | foundation | RUST |",
            )
            self.assertIn(
                "Учебные блоки: invalid subject_code: RUST", self._issues(root)
            )

    def test_duplicate_block_and_milestone_keys(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            self._patch(root, "| math-core | Math |", "| python-core | Math |")
            self.assertIn(
                "Учебные блоки: duplicate block_key: python-core", self._issues(root)
            )
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            self._patch(
                root,
                "| python-backend-interview-readiness | Готовность к собеседованиям Python Backend |",
                "| python-backend-portfolio | Готовность к собеседованиям Python Backend |",
            )
            self.assertIn(
                "Карьерные рубежи: duplicate milestone_key: python-backend-portfolio",
                self._issues(root),
            )

    def test_market_observation_invalid(self) -> None:
        header = (
            "| observed_at | source | region | target_role | observation | decision |\n"
            "|---|---|---|---|---|---|\n"
        )
        rows = (
            (
                "| unknown | hh | RU | Backend | вакансия | pending |\n",
                "observed_at must be a real",
            ),
            (
                "| 2026-12-20 |  | RU | Backend | вакансия | pending |\n",
                "source must be concrete",
            ),
            (
                "| 2026-12-20 | hh | RU | Backend | вакансия | maybe |\n",
                "decision must be pending",
            ),
        )
        for row, expected in rows:
            with self.subTest(expected=expected):
                with tempfile.TemporaryDirectory() as directory:
                    root = self._init(directory)
                    self._patch(root, header, header + row)
                    self.assertTrue(
                        any(expected in issue for issue in self._issues(root)),
                        self._issues(root),
                    )

    def test_decision_invalid(self) -> None:
        header = (
            "| decided_at | source | topic | proposal | decision | reason |\n"
            "|---|---|---|---|---|---|\n"
        )
        rows = (
            (
                "| 2026-12-20 | mentor | ритм | weekly | accepted | причина |\n",
                "source must be student",
            ),
            (
                "| 2026-12-20 | student | ритм | weekly | maybe | причина |\n",
                "decision must be accepted",
            ),
            (
                "| unknown | student | ритм | weekly | accepted | причина |\n",
                "decided_at must be a real",
            ),
        )
        for row, expected in rows:
            with self.subTest(expected=expected):
                with tempfile.TemporaryDirectory() as directory:
                    root = self._init(directory)
                    self._patch(root, header, header + row)
                    self.assertTrue(
                        any(expected in issue for issue in self._issues(root)),
                        self._issues(root),
                    )

    def test_malformed_row_bad_header_and_br(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            self._patch(
                root,
                "| math-core | Math | foundation | MATH | 2 | in_progress | устойчивая опора по текущему предметному scope | unknown |",
                "| broken | row |",
            )
            self.assertIn("Учебные блоки: malformed table row", self._issues(root))
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            self._patch(
                root,
                "| phase_key | title | order | status | exit_criteria | evidence |",
                "| phase_key | title | order | status | exit_criteria |",
            )
            self.assertIn("Фазы маршрута: table header is missing", self._issues(root))
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            self._patch(
                root,
                "| python-core | Python | foundation | PY | 1 | in_progress | устойчивая опора по текущему предметному scope | unknown |",
                "| python-core | Python | foundation | PY | 1 | in_progress | устойчивая<br>опора | unknown |",
            )
            self.assertIn("Учебные блоки: HTML break in table row", self._issues(root))

    def test_empty_market_and_decisions_are_valid(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            report = validate_route_map(root)
            self.assertTrue(report.ok, report.issues)
            self.assertEqual(report.market_count, 0)
            self.assertEqual(report.decision_count, 0)

    def test_route_show_content(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            text = format_route_show(root)
            self.assertIn("current_phase: foundation (Создание базы)", text)
            self.assertIn("contact_cadence: monthly", text)
            self.assertIn("target_role: Python Backend Developer", text)
            self.assertIn("next_phase_gate: python-backend-readiness", text)
            self.assertIn("phases: 6", text)
            self.assertIn("blocks: 8", text)
            self.assertIn("milestones: 3", text)
            self.assertNotIn("current_task", text)

    def test_tracker_shows_all_phases_blocks_and_milestones(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            text = format_route_tracker(root)
            for key in (
                "python-core",
                "math-core",
                "linux-core",
                "english-core",
                "cs-core",
            ):
                self.assertIn(key, text)
            for key in ("cpp-systems-core", "cuda-gpu-core", "ai-infrastructure-core"):
                self.assertIn(key, text)
            for code in ("CPP", "CUDA", "AI"):
                self.assertIn(code, text)
            for key in (
                "python-backend-portfolio",
                "python-backend-interview-readiness",
                "first-python-backend-job",
            ):
                self.assertIn(key, text)
            self.assertIn("not_started", text)
            self.assertIn("exit_criteria", text)
            self.assertIn("next_gate", text)
            self.assertIn("Текущая фаза foundation, еще не completed", text)

    def test_tracker_has_no_schedule_or_recall(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            text = format_route_tracker(root).lower()
            for forbidden in ("recall", "расписан", "очеред", "бюджет", "next_recall"):
                self.assertNotIn(forbidden, text)

    def test_show_and_tracker_reject_invalid_map(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            self._patch(root, "route_version: 1", "route_version: 2")
            with self.assertRaises(ValueError):
                format_route_show(root)
            with self.assertRaises(ValueError):
                format_route_tracker(root)

    def test_route_bundle_full_content(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            text = render_route_bundle(root)
            core = (root / "CORE.md").read_text(encoding="utf-8")
            route_text = self._text(root)
            self.assertIn("bundle_type: route_mentor", text)
            self.assertIn(core.rstrip(), text)
            self.assertIn(route_text.rstrip(), text)
            self.assertIn("ROUTE_BUNDLE", text)
            path = create_route_bundle(root)
            self.assertEqual(path, root / ".local" / "route-mentor.md")
            self.assertEqual(path.read_text(encoding="utf-8"), text)

    def test_route_bundle_rejected_on_invalid_route(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            self._patch(root, "contact_cadence: monthly", "contact_cadence: daily")
            with self.assertRaises(ValueError):
                render_route_bundle(root)
            with self.assertRaises(ValueError):
                create_route_bundle(root)
            self.assertFalse((root / ".local" / "route-mentor.md").exists())

    def test_route_bundle_rejected_on_repository_audit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            target = root / "map_of_content" / "python_map_of_content.md"
            target.write_text(
                target.read_text(encoding="utf-8").replace(
                    "current_task: unknown\n", "", 1
                ),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                render_route_bundle(root)
            self.assertFalse((root / ".local" / "route-mentor.md").exists())

    def test_route_bundle_does_not_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            create_route_bundle(root)
            path = root / ".local" / "route-mentor.md"
            path.write_text("manual\n", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                create_route_bundle(root)
            self.assertEqual(path.read_text(encoding="utf-8"), "manual\n")

    def test_cli_return_codes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._repo(directory)
            out = StringIO()
            with redirect_stdout(out):
                code = main(["--root", str(root), "route", "init"])
            self.assertEqual(code, 0)
            self.assertIn("created:", out.getvalue())
            out = StringIO()
            with redirect_stdout(out):
                code = main(["--root", str(root), "route", "init"])
            self.assertEqual(code, 2)
            for command in ("audit", "show", "tracker"):
                with self.subTest(command=command):
                    out = StringIO()
                    with redirect_stdout(out):
                        code = main(["--root", str(root), "route", command])
                    self.assertEqual(code, 0)
            out = StringIO()
            with redirect_stdout(out):
                code = main(["--root", str(root), "bundle", "route"])
            self.assertEqual(code, 0)
            self._patch(root, "route_version: 1", "route_version: 2")
            for command in ("audit", "show", "tracker"):
                with self.subTest(invalid=command):
                    out = StringIO()
                    with redirect_stdout(out):
                        code = main(["--root", str(root), "route", command])
                    self.assertEqual(code, 1)
                    self.assertIn("route_audit: FAIL", out.getvalue())
            out = StringIO()
            with redirect_stdout(out):
                code = main(["--root", str(root), "bundle", "route"])
            self.assertEqual(code, 1)

    def test_cli_bundle_route_conflict_returns_two(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            create_route_bundle(root)
            out = StringIO()
            with redirect_stdout(out):
                code = main(["--root", str(root), "bundle", "route"])
            self.assertEqual(code, 2)

    def test_hash_smoke_real_files_unchanged(self) -> None:
        before = guarded_hashes(DEFAULT_ROOT)
        local_route = DEFAULT_ROOT / ".local" / "route_map.md"
        local_route_existed = local_route.exists()
        local_route_bytes = local_route.read_bytes() if local_route_existed else None
        with tempfile.TemporaryDirectory() as directory:
            root = self._init(directory)
            format_route_show(root)
            format_route_tracker(root)
            create_route_bundle(root)
            self._patch(root, "route_version: 1", "route_version: 2")
            validate_route_map(root)
        self.assertEqual(guarded_hashes(DEFAULT_ROOT), before)
        self.assertEqual(local_route.exists(), local_route_existed)
        if local_route_existed:
            self.assertEqual(local_route.read_bytes(), local_route_bytes)


if __name__ == "__main__":
    unittest.main()
