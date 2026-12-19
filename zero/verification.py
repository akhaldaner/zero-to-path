"""Executable verification for Markdown Python examples."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
import subprocess
import sys

from .maps import SUBJECT_CODES, SUBJECT_MAPS

FENCE_RE = re.compile(
    r"^```(?P<info>[^\n]*)\n(?P<body>.*?)^```\s*$", re.MULTILINE | re.DOTALL
)


@dataclass(frozen=True)
class Fence:
    language: str
    markers: tuple[str, ...]
    body: str
    line: int


@dataclass(frozen=True)
class ExampleResult:
    line: int
    mode: str
    ok: bool
    message: str
    executed: bool = False


@dataclass
class VerificationReport:
    path: Path
    python_version: str
    results: list[ExampleResult] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(result.ok for result in self.results)

    @property
    def executed_count(self) -> int:
        return sum(result.executed for result in self.results)


def parse_fences(text: str) -> list[Fence]:
    fences: list[Fence] = []
    for match in FENCE_RE.finditer(text):
        info = match.group("info").split()
        language = info[0] if info else ""
        fences.append(
            Fence(
                language=language,
                markers=tuple(info[1:]),
                body=match.group("body"),
                line=text.count("\n", 0, match.start()) + 1,
            )
        )
    return fences


def _expected_map(fences: list[Fence], start: int, stop: int) -> dict[str, str]:
    expected: dict[str, str] = {}
    for fence in fences[start:stop]:
        for marker in ("zero:stdout", "zero:stderr_last"):
            if marker in fence.markers:
                expected[marker] = fence.body
    return expected


def _run_code(code: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )


def verify_note(
    path: Path, require_executable_examples: bool = False
) -> VerificationReport:
    text = path.read_text(encoding="utf-8")
    fences = parse_fences(text)
    report = VerificationReport(path=path, python_version=sys.version.split()[0])
    index = 0
    while index < len(fences):
        fence = fences[index]
        if fence.language not in {"python", "py"}:
            index += 1
            continue
        modes = {"zero:run", "zero:expect_error", "zero:skip"}.intersection(
            fence.markers
        )
        if len(modes) != 1:
            report.results.append(
                ExampleResult(
                    fence.line, "invalid", False, "expected exactly one zero mode"
                )
            )
            index += 1
            continue
        mode = modes.pop()
        if mode == "zero:skip":
            reasons = [
                marker.split("=", 1)[1]
                for marker in fence.markers
                if marker.startswith("reason=") and marker.split("=", 1)[1]
            ]
            if not reasons:
                report.results.append(
                    ExampleResult(
                        fence.line, "invalid", False, "skip requires reason=<reason>"
                    )
                )
            else:
                report.skipped.append(f"line {fence.line}: {reasons[0]}")
            index += 1
            continue

        next_python = next(
            (
                i
                for i in range(index + 1, len(fences))
                if fences[i].language in {"python", "py"}
            ),
            len(fences),
        )
        expected = _expected_map(fences, index + 1, next_python)
        if "zero:stdout" not in expected:
            report.results.append(
                ExampleResult(fence.line, mode, False, "missing zero:stdout")
            )
            index = next_python
            continue
        if mode == "zero:expect_error" and "zero:stderr_last" not in expected:
            report.results.append(
                ExampleResult(fence.line, mode, False, "missing zero:stderr_last")
            )
            index = next_python
            continue

        try:
            completed = _run_code(fence.body)
        except subprocess.TimeoutExpired:
            report.results.append(
                ExampleResult(fence.line, mode, False, "execution timed out")
            )
            index = next_python
            continue

        failures: list[str] = []
        if completed.stdout != expected["zero:stdout"]:
            failures.append(
                f"stdout expected={expected['zero:stdout']!r} actual={completed.stdout!r}"
            )
        if mode == "zero:run" and completed.returncode != 0:
            failures.append(f"expected returncode=0 actual={completed.returncode}")
        if mode == "zero:expect_error":
            if completed.returncode == 0:
                failures.append("expected nonzero returncode")
            actual_last = (
                completed.stderr.strip().splitlines()[-1]
                if completed.stderr.strip()
                else ""
            )
            expected_last = expected["zero:stderr_last"].rstrip("\n")
            if actual_last != expected_last:
                failures.append(
                    f"stderr_last expected={expected_last!r} actual={actual_last!r}"
                )
        report.results.append(
            ExampleResult(
                fence.line,
                mode,
                not failures,
                "; ".join(failures) or "ok",
                executed=True,
            )
        )
        index = next_python
    if require_executable_examples and report.executed_count == 0:
        report.results.append(
            ExampleResult(
                0, "policy", False, "map requires at least one executed example"
            )
        )
    return report


def format_verification(report: VerificationReport) -> str:
    lines = [
        f"verify-note: {'PASS' if report.ok else 'FAIL'}",
        f"file: {report.path}",
        f"python: {report.python_version}",
    ]
    for result in report.results:
        lines.append(
            f"{'PASS' if result.ok else 'FAIL'} line {result.line} {result.mode}: {result.message}"
        )
    for skipped in report.skipped:
        lines.append(f"SKIP {skipped}")
    lines.append(f"executed: {report.executed_count}; skipped: {len(report.skipped)}")
    return "\n".join(lines)


ARTIFACT_ID_LINE_RE = re.compile(r"^artifact_id:[ \t]*(\S+)[ \t]*$", re.MULTILINE)
MAP_POLICY_RE = re.compile(
    r"^require_executable_examples:[ \t]*(true|false)[ \t]*$", re.MULTILINE
)


def require_examples_from_map(root: Path, note_text: str) -> bool:
    match = ARTIFACT_ID_LINE_RE.search(note_text)
    if match is None:
        raise ValueError("note has no artifact_id line; subject map is unknown")
    subject_code = match.group(1).split("-", 1)[0]
    subject_name = SUBJECT_CODES.get(subject_code)
    if subject_name is None:
        raise ValueError(f"unsupported subject code in artifact_id: {subject_code}")
    map_path = root / "map_of_content" / SUBJECT_MAPS[subject_name]
    if not map_path.is_file():
        raise ValueError(f"subject map is missing: {map_path}")
    map_text = map_path.read_text(encoding="utf-8")
    values = MAP_POLICY_RE.findall(map_text)
    if len(values) != 1:
        raise ValueError(
            f"map must contain exactly one require_executable_examples key: {map_path}; found {len(values)}"
        )
    return values[0] == "true"
