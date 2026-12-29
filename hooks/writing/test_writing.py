#!/usr/bin/env python3
"""When `check_written_text.py` sends an edit back and `deny_published_em_dash.py` denies a shell command. Run
with `python3 -I -m unittest discover -s hooks/writing`."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parent / "check_written_text.py"
SHELL_HOOK = Path(__file__).resolve().parent / "deny_published_em_dash.py"


def run(tool_input: dict, cwd: str = "/p") -> dict | None:
    event = {"hook_event_name": "PostToolUse", "tool_name": "Edit", "cwd": cwd, "tool_input": tool_input}
    completed = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True, text=True,
                               check=True)
    return json.loads(completed.stdout) if completed.stdout.strip() else None


class Writing(unittest.TestCase):
    def test_an_em_dash_in_prose_is_sent_back(self) -> None:
        decision = run({"file_path": "/p/docs/guide.md", "new_string": "Cache expiry — one hour."})
        self.assertEqual(decision["decision"], "block")
        self.assertIn("guide.md", decision["reason"])

    def test_an_em_dash_in_code_passes(self) -> None:
        self.assertIsNone(run({"file_path": "/p/page.HTML", "content": "<p>Use `—`.</p>"}))
        self.assertIsNone(run({"file_path": "/p/docs/guide.md",
                               "new_string": '1. Print the label:\n\n   ```bash\n   echo "Tea — black"\n   ```'}))

    def test_clean_prose_passes(self) -> None:
        self.assertIsNone(run({"file_path": "/p/docs/guide.md", "new_string": "Cache expiry: one hour."}))

    def test_a_free_relative_in_place_of_a_noun_is_sent_back(self) -> None:
        for prose in ("It builds on what the user knows.", "Read how it works first.", "Whoever runs it decides.",
                      "Learn how to install it.", "Ciò che conta è il risultato."):
            decision = run({"file_path": "/p/skills/a/SKILL.md", "new_string": prose})
            self.assertEqual(decision["decision"], "block", prose)
        commented_code = "count = 1  # {} the caller passed".format("what")
        decision = run({"file_path": "/p/app.py", "new_string": commented_code})
        self.assertIn("the caller passed", decision["reason"])

    def test_questions_quotes_code_and_kept_text_pass_the_free_relative_check(self) -> None:
        from check_written_text import problems
        for prose in ("What does the cache hold?", 'Write "the mechanism", not "how it works".', "Run `what now`.",
                      "<p>How many retries? Three.</p>", "See kulmine:wait-what."):
            self.assertEqual(problems("/p/guide.md", prose), [], prose)
        self.assertEqual(problems("/p/guide.md", "It shows what the user knows.", "It shows what the user knows"), [])
        self.assertEqual(problems("/p/guide.md", "Say what you want.", user_words="write: say what you want"), [])

    def test_forbidden_and_one_letter_names_are_sent_back(self) -> None:
        for code in ("data = load()", "const result = 1", "for t in trades:", "for (const x of xs) {}",
                     "rows: list[str] = []"):
            self.assertIsNotNone(run({"file_path": "/p/app.py", "new_string": code}), code)

    def test_words_the_user_dictated_pass(self) -> None:
        from check_written_text import problems
        self.assertEqual(problems("/p/notes.md", "Fast — and cheap.", user_words="Write: fast — and cheap"), [])
        self.assertEqual(problems("/p/app.py", "data = [1, 2, 3]", user_words="add `data = [1,2,3]`"), [])

    def test_one_letter_tuple_targets_and_aliases_are_sent_back(self) -> None:
        for code in ("x_axis, y = point", "with open(path) as f:", "except ValueError as e:",
                     "for index, t in enumerate(trades):"):
            self.assertEqual(run({"file_path": "/p/app.py", "new_string": code})["decision"], "block", code)

    def test_em_dash_entities_and_c_loop_counters_are_sent_back(self) -> None:
        self.assertEqual(run({"file_path": "/p/p.html", "content": "<p>Fast &mdash; cheap</p>"})["decision"], "block")
        self.assertEqual(run({"file_path": "/p/a.js", "content": "for (let i = 0; i < n; i++) {}"})["decision"], "block")

    def test_one_letter_parameters_are_sent_back(self) -> None:
        for code in ("def first(l):\n    return l\n", "def first[T](x: list[T]) -> T:\n    return x[0]\n",
                     "trades.sort(key=lambda t: t.price)\n", "with opened_pair() as (a, b):\n    pass\n",
                     "const total = (a, b) => a + b;\n", "const first = (x: number[]): number => 1;\n",
                     "function pick(x) {\n}\n", "export function first<T>(x: T[]): T {\n}\n",
                     "button.onclick = function(x) {\n};\n", "try {\n} catch (e) {\n}\n",
                     "class Cart {\n  async push (e) {\n  }\n}\n", "class Cart {\n  set total(x: number) {\n  }\n}\n"):
            self.assertEqual(run({"file_path": "/p/app.py", "content": code})["decision"], "block", code)
        self.assertIsNone(run({"file_path": "/p/app.py", "content": "def first(trades, *, n_of_days=1):\n    pass\n"}))

    def test_a_condition_names_no_parameter(self) -> None:
        for code in ("print(len(trades))\nif (is_open) {\n}\n", "while (n < limit) {\n}\n",
                     'if price or not (b"pear" in line or line):\n    pass\n', "for price in (a, b):\n    pass\n",
                     "if function(x):\n    pass\n", "switch (x) {\n  case (y): {\n  }\n}\n"):
            self.assertIsNone(run({"file_path": "/p/app.py", "content": code}), code)

    def test_a_command_inside_a_string_names_no_variable(self) -> None:
        for code in ('run("for f in *.py; do wc -l $f; done")', "price_key = 'lambda t: t.price'"):
            self.assertIsNone(run({"file_path": "/p/app.py", "content": code}), code)
        for code in ('for t in ["buy", "sell"]:', "trades.sort(key=lambda t: t['price'])"):
            self.assertEqual(run({"file_path": "/p/app.py", "content": code})["decision"], "block", code)

    def test_an_em_dash_in_a_code_comment_is_sent_back(self) -> None:
        self.assertEqual(run({"file_path": "/p/app.py", "new_string": "# fast \u2014 cheap"})["decision"], "block")
        self.assertIsNone(run({"file_path": "/p/app.py", "new_string": "words = line.split(' \u2014 ')"}))

    def test_descriptive_names_and_keyword_arguments_pass(self) -> None:
        for code in ("trades = load()", "post(data=payload)", "for trade in trades:", "if n_of_days == 1:",
                     "for _ in range(3):", "# The {} of the table.".format("form")):
            self.assertIsNone(run({"file_path": "/p/app.py", "new_string": code}), code)

    def test_a_name_the_replaced_text_already_had_passes(self) -> None:
        self.assertIsNone(run({"file_path": "/p/app.py", "old_string": "result = 1", "new_string": "result = 2"}))

    def test_a_page_a_command_wrote_is_sent_back(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder).resolve()
            subprocess.run(["git", "init", "-q", str(project)], check=True)
            page = project / ".kulmine" / "pages" / "report" / "week.html"
            page.parent.mkdir(parents=True)
            heading = "{} nobody has verified".format("What")
            page.write_text(f"<h2>{heading}</h2>")

            def decision_after(command: str) -> dict | None:
                event = {"hook_event_name": "PostToolUse", "tool_name": "Bash", "cwd": str(project), "session_id": "one",
                         "duration_ms": 100, "tool_input": {"command": command}}
                completed = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True,
                                           text=True, check=True)
                return json.loads(completed.stdout) if completed.stdout.strip() else None

            stamp = f"python3 pages.py stamp {page}"
            self.assertIn(heading, decision_after(stamp)["reason"])
            self.assertIsNone(decision_after("python3 build.py"), "a page the command doesn't name")
            hour_ago = page.stat().st_mtime - 3600
            os.utime(page, (hour_ago, hour_ago))
            self.assertIsNone(decision_after(f"cat {page}"), "a page the command only read")
            page.write_text("<h2>Unverified</h2>")
            self.assertIsNone(decision_after(stamp))
            for page_name in ("first.html", "last.html"):
                page.with_name(page_name).write_text(f"<h2>{heading}</h2>")
            reason = decision_after("for page in *; do python3 pages.py stamp $page; done")["reason"]
            self.assertIn("first.html", reason)
            self.assertIn("last.html", reason)

    def test_other_files_pass(self) -> None:
        self.assertIsNone(run({"file_path": "/p/config.json", "content": "{\"data\": 1}"}))
        self.assertIsNone(run({}))

    def test_throwaway_code_passes_until_the_session_or_a_repository_is_in_its_folder(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            script = {"file_path": f"{folder}/measure.py", "content": "data = load()"}
            self.assertIsNone(run(script))
            self.assertIsNotNone(run({"file_path": f"{folder}/notes.md", "content": "Fast \u2014 cheap."}))
            self.assertIsNotNone(run(script, cwd=folder))
            Path(folder, ".git").mkdir()
            self.assertIsNotNone(run(script))


def run_shell(command: str) -> dict | None:
    event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": "/p", "tool_input": {"command": command}}
    completed = subprocess.run([sys.executable, str(SHELL_HOOK)], input=json.dumps(event), capture_output=True, text=True,
                               check=True)
    return json.loads(completed.stdout) if completed.stdout.strip() else None


class Shell(unittest.TestCase):
    def test_an_em_dash_in_published_text_is_denied(self) -> None:
        for command in ("git commit -m 'Fix \u2014 cache'", "gh pr create --title 'Fix \u2014 x' --body b",
                        "gh issue comment 3 --body 'a \u2014 b'", "git tag -a v1 -m 'a \u2014 b'",
                        "timeout 10 git commit -m 'a \u2014 b'", "bash -c 'git commit -m \"a \u2014 b\"'"):
            decision = run_shell(command)
            self.assertIn("TEXT014", decision["hookSpecificOutput"]["permissionDecisionReason"], command)

    def test_other_commands_pass(self) -> None:
        for command in ("git commit -m 'Add notes'", "git commit -F message.txt", 'git commit -m "$(cat message.txt)"',
                        "gh pr create --body-file body.md --title t", "gh api repos/o/r/issues -f title=T", "grep '\u2014' notes.md",
                        "sed -i '' 's/a/b/' README.md", "cat > app.py <<'EOF'\nn_of_pears = 3\nEOF", "cp /tmp/draft.md docs/guide.md"):
            self.assertIsNone(run_shell(command), command)


if __name__ == "__main__":
    unittest.main()
