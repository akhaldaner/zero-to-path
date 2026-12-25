from __future__ import annotations

import ast
from collections import Counter
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def _compare_value(test: ast.expr, attr: str) -> str | None:
    if (
        isinstance(test, ast.Compare)
        and len(test.ops) == 1
        and isinstance(test.ops[0], ast.Eq)
        and isinstance(test.left, ast.Attribute)
        and isinstance(test.left.value, ast.Name)
        and test.left.value.id == "args"
        and test.left.attr == attr
        and len(test.comparators) == 1
        and isinstance(test.comparators[0], ast.Constant)
        and isinstance(test.comparators[0].value, str)
    ):
        return test.comparators[0].value
    return None


def _handler_key(test: ast.expr) -> tuple[str, str | None] | None:
    command = _compare_value(test, "command")
    if command is not None:
        return (command, None)
    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
        command_value: str | None = None
        sub_value: str | None = None
        for part in test.values:
            part_command = _compare_value(part, "command")
            if part_command is not None:
                command_value = part_command
            part_sub = _compare_value(part, "bundle_command")
            if part_sub is not None:
                sub_value = part_sub
        if command_value is not None:
            return (command_value, sub_value)
    return None


class CliStructureTests(unittest.TestCase):
    def test_main_has_no_duplicate_command_handlers(self) -> None:
        source = (ROOT / "zero" / "cli.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        main_func = next(
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "main"
        )
        try_node = next(
            node for node in main_func.body if isinstance(node, ast.Try)
        )
        keys = []
        for stmt in try_node.body:
            if isinstance(stmt, ast.If):
                key = _handler_key(stmt.test)
                if key is not None:
                    keys.append(key)
        counts = Counter(keys)
        duplicates = sorted(
            (list(key) for key, count in counts.items() if count > 1)
        )
        self.assertEqual(
            duplicates,
            [],
            f"duplicate command handlers in cli.main: {duplicates}",
        )

    def test_no_duplicate_top_level_functions(self) -> None:
        problems: list[str] = []
        for path in sorted((ROOT / "zero").glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            names = [
                node.name
                for node in tree.body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            for name, count in Counter(names).items():
                if count > 1:
                    problems.append(f"{path.name}: {name} ({count}x)")
        self.assertEqual(
            problems,
            [],
            f"duplicate top-level functions in zero/: {problems}",
        )


if __name__ == "__main__":
    unittest.main()
