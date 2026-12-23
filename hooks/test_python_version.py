#!/usr/bin/env python3
"""Every script of the plugin runs on Python 3.9, the minimum the README asks for. Run with
`python3 -I -m unittest discover -s hooks`."""

from __future__ import annotations

import ast
import subprocess
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]


def scripts() -> list[Path]:
    listed = subprocess.run(["git", "-C", str(PLUGIN), "ls-files", "--cached", "--others", "--exclude-standard", "*.py"],
                            capture_output=True, text=True, check=True).stdout.splitlines()
    return [PLUGIN / name for name in listed if (PLUGIN / name).is_file()]


def has_union_annotation(tree: ast.Module) -> bool:
    """Whether a function's annotation is a union written `X | Y`, which Python 3.9 can't evaluate."""
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        arguments = function.args.posonlyargs + function.args.args + function.args.kwonlyargs
        for annotation in [function.returns, *(argument.annotation for argument in arguments)]:
            if annotation is not None and any(isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr)
                                              for node in ast.walk(annotation)):
                return True
    return False


class PythonVersionTest(unittest.TestCase):
    def test_scripts_with_union_annotations_postpone_their_evaluation(self) -> None:
        failing = []
        for script in scripts():
            tree = ast.parse(script.read_text(encoding="utf-8"), feature_version=(3, 9))
            is_postponed = any(isinstance(node, ast.ImportFrom) and node.module == "__future__"
                               and any(name.name == "annotations" for name in node.names) for node in tree.body)
            if has_union_annotation(tree) and not is_postponed:
                failing.append(str(script.relative_to(PLUGIN)))
        self.assertEqual(failing, [], "add `from __future__ import annotations` to these files")


if __name__ == "__main__":
    unittest.main()
