#!/usr/bin/env python3
"""Which files a session wrote, read from its transcript and its subagents'. Run with
`python3 -I -m unittest discover -s hooks`."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

HOOKS = Path(__file__).resolve().parent
sys.path.insert(0, str(HOOKS))
from transcript import writing_calls, written_by_session  # noqa: E402

PATHS = ["cart.py", "docs/cart.py", "reading list.md"]


class WrittenBySession(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.root = self.checkout("shop")
        self.transcript = self.base / "s1.jsonl"
        self.transcript.write_text(json.dumps({"type": "user", "message": {"content": "Fix the cart"}}) + "\n")

    def checkout(self, name: str) -> Path:
        root = self.base / name
        subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
        return root

    def call(self, tool: str, at: float = 1000.5, transcript: Path | None = None, folder: Path | None = None,
             changed: list[str] | None = None, **tool_input: str) -> None:
        """Record a tool call at `at` in the session's transcript, or in `transcript`. `changed` are the files Claude
        Code records as changed while a shell command ran."""
        moment = datetime.fromtimestamp(at, timezone.utc).isoformat()
        details = {"stdout": "", "bashEditDiff": {"files": [], "changedFiles": [str(self.root / path) for path in changed]}
                   } if changed else {"stdout": ""}
        entries = [
            {"type": "assistant", "cwd": str(folder or self.root), "timestamp": moment,
             "message": {"content": [{"type": "tool_use", "id": moment, "name": tool, "input": tool_input}]}},
            {"type": "user", "timestamp": moment, "toolUseResult": details,
             "message": {"content": [{"type": "tool_result", "tool_use_id": moment, "content": ""}]}}]
        with (transcript or self.transcript).open("a", encoding="utf-8") as file:
            file.writelines(json.dumps(entry) + "\n" for entry in entries)

    def written(self, counts_doubts: bool = False) -> dict[str, float]:
        return written_by_session(self.root, writing_calls(str(self.transcript)), PATHS, counts_doubts)

    def assertWritten(self, command: str, paths: set[str], **call: object) -> None:
        """The session wrote `paths` when all it did was run `command`."""
        self.transcript.write_text("")
        self.call("Bash", command=command, **call)
        self.assertEqual(set(self.written()), paths, command)

    def test_a_file_tool_names_its_file_and_the_last_write_gives_the_time(self) -> None:
        self.call("Write", at=1010.5, file_path=str(self.root / "cart.py"))
        self.call("Edit", at=1020.5, file_path=str(self.root / "cart.py"))
        self.assertEqual(self.written(), {"cart.py": 1020.5})

    def test_the_copy_of_a_call_in_a_later_request_leaves_its_time(self) -> None:
        self.call("Write", at=1010.5, file_path=str(self.root / "cart.py"))
        call = json.loads(self.transcript.read_text(encoding="utf-8").split("\n")[1])
        with self.transcript.open("a", encoding="utf-8") as file:
            file.write(json.dumps({"type": "api-request-blob", "message": call["message"]}) + "\n")
        self.assertEqual(self.written(), {"cart.py": 1010.5})

    def test_a_subagents_calls_count_at_any_depth(self) -> None:
        for name, path in (("agent-a1.jsonl", "cart.py"), ("workflows/run/agent-a2.jsonl", "docs/cart.py")):
            transcript = self.base / "s1" / "subagents" / name
            transcript.parent.mkdir(parents=True, exist_ok=True)
            self.call("Write", at=float(len(path)), transcript=transcript, file_path=str(self.root / path))
        self.assertEqual(set(self.written()), {"cart.py", "docs/cart.py"})

    def test_a_shell_command_names_a_file_by_path_or_by_name(self) -> None:
        self.assertWritten("sed -i '' 's/a/b/' ./docs/cart.py", {"docs/cart.py"})
        self.assertWritten("rm \"$ROOT\"/docs/cart.py", {"docs/cart.py"})
        self.assertWritten(f"rm {self.root}/docs/cart.py", {"docs/cart.py"})
        self.assertWritten("mv 'old list.md' 'reading list.md'", {"reading list.md"})
        self.assertWritten("python3 - <<'EOF'\nopen('docs/cart.py', 'w').write('')\nEOF", {"docs/cart.py"})
        self.assertWritten("touch old_cart.py cart.pyi", set())
        self.assertWritten("cat cart.py", set())

    def test_the_recorded_changes_of_a_command_win_over_its_words(self) -> None:
        self.assertWritten("python3 format.py cart.py", {"docs/cart.py"}, changed=["docs/cart.py"])
        self.assertWritten("git stash pop", set(), changed=["cart.py"])

    def test_a_file_unchanged_since_a_command_began_was_only_read(self) -> None:
        (self.root / "reading list.md").write_text("")
        self.assertWritten("sort 'reading list.md' > sorted.md", {"reading list.md"}, at=time.time() - 60)
        self.assertWritten("sort 'reading list.md' > sorted.md", set(), at=time.time() + 60)

    def test_a_command_run_in_another_checkout_writes_there(self) -> None:
        other = self.checkout("blog")
        self.assertWritten("touch cart.py", set(), folder=other)
        self.assertWritten(f"touch {self.root}/cart.py", {"cart.py"}, folder=other)

    def test_doubts_count_only_where_asked(self) -> None:
        for command in ("git checkout coupon", "git switch -c coupon origin/main", "git merge coupon"):
            self.assertWritten(command, set())
            self.assertEqual(set(self.written(counts_doubts=True)), set(PATHS), command)
        for command in ("git switch -c coupon", "git checkout -q -b coupon && git add ."):
            self.assertWritten(command, set())
            self.assertEqual(self.written(counts_doubts=True), {}, command)
        self.transcript.unlink()
        self.assertEqual(self.written(), {})
        self.assertEqual(set(self.written(counts_doubts=True)), set(PATHS))


if __name__ == "__main__":
    unittest.main()
