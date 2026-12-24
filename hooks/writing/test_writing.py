#!/usr/bin/env python3
"""When `check_written_text.py` sends an edit back and `deny_unchecked_shell_writes.py` denies a shell command. Run
with `python3 -I -m unittest discover -s hooks/writing`."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parent / "check_written_text.py"
SHELL_HOOK = Path(__file__).resolve().parent / "deny_unchecked_shell_writes.py"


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
        self.assertEqual(problems("/p/app.py", 'label = "what it is"'), [])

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
        for code in ("def first(l):\n    return l\n", "trades.sort(key=lambda t: t.price)\n",
                     "const total = (a, b) => a + b;\n", "function pick(x) {\n}\n", "button.onclick = function(x) {\n};\n",
                     "try {\n} catch (e) {\n}\n"):
            self.assertEqual(run({"file_path": "/p/app.py", "content": code})["decision"], "block", code)
        self.assertIsNone(run({"file_path": "/p/app.py", "content": "def first(trades, *, n_of_days=1):\n    pass\n"}))

    def test_a_condition_names_no_parameter(self) -> None:
        for code in ("print(len(trades))\nif (is_open) {\n}\n", "while (n < limit) {\n}\n",
                     'if price or not (b"pear" in line or line):\n    pass\n', "for price in (a, b):\n    pass\n"):
            self.assertIsNone(run({"file_path": "/p/app.py", "content": code}), code)

    def test_an_em_dash_in_a_code_comment_is_sent_back(self) -> None:
        self.assertEqual(run({"file_path": "/p/app.py", "new_string": "# fast \u2014 cheap"})["decision"], "block")
        self.assertIsNone(run({"file_path": "/p/app.py", "new_string": "label = 'fast \u2014 cheap'"}))

    def test_descriptive_names_and_keyword_arguments_pass(self) -> None:
        for code in ("trades = load()", "post(data=payload)", "for trade in trades:", "if n_of_days == 1:",
                     "for _ in range(3):", "# The {} of the table.".format("form")):
            self.assertIsNone(run({"file_path": "/p/app.py", "new_string": code}), code)

    def test_a_name_the_replaced_text_already_had_passes(self) -> None:
        self.assertIsNone(run({"file_path": "/p/app.py", "old_string": "result = 1", "new_string": "result = 2"}))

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
    def test_a_shell_write_to_prose_or_code_is_denied(self) -> None:
        for command in ("cat > docs/guide.md <<'EOF'\n# Guide\nEOF", "sed -i '' 's/a/b/' app.py",
                        "echo hi >> /p/README.md"):
            decision = run_shell(command)
            self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "deny", command)

    def test_a_write_inside_an_inline_script_is_denied(self) -> None:
        for command in ('bash -c "echo hi > notes.md"', "python3 -c \"open('notes.md', 'w').write('hi')\"",
                        "node -e \"require('fs').writeFileSync('app.js', 'x')\""):
            self.assertEqual(run_shell(command)["hookSpecificOutput"]["permissionDecision"], "deny", command)
        self.assertIsNone(run_shell("python3 -c \"print(open('notes.md').read())\""))

    def test_a_python_heredoc_writing_a_literal_path_is_denied(self) -> None:
        command = "python3 - <<'EOF'\nopen('notes.md', 'w').write('hi')\nEOF"
        self.assertEqual(run_shell(command)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_the_verifier_writes_its_test_pages_freely(self) -> None:
        event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": "/p", "agent_type": "kulmine:verifier",
                 "tool_input": {"command": "cat > .kulmine/pages/report/check.html <<'EOF'\n<p>x</p>\nEOF"}}
        completed = subprocess.run([sys.executable, str(SHELL_HOOK)], input=json.dumps(event), capture_output=True,
                                   text=True, check=True)
        self.assertEqual(completed.stdout, "")

    def test_texts_built_by_a_command_or_sent_through_the_api_are_denied(self) -> None:
        for command in ('git commit -m "$(cat message.txt)"', "gh pr create --title t --body \"$(cat body.md)\"",
                        "gh api repos/o/r/issues -f title=T -f body=B", "gh api repos/o/r/issues/1/comments -f body=hi"):
            self.assertEqual(run_shell(command)["hookSpecificOutput"]["permissionDecision"], "deny", command)
        self.assertIsNone(run_shell("gh api repos/o/r/pulls/1"))

    def test_a_heredoc_commit_message_passes(self) -> None:
        self.assertIsNone(run_shell('git commit -m "$(cat <<\'EOF\'\nFix the cache\nEOF\n)"'))

    def test_an_em_dash_in_published_text_is_denied(self) -> None:
        for command in ("git commit -m 'Fix \u2014 cache'", "gh pr create --title 'Fix \u2014 x' --body b",
                        "gh issue comment 3 --body 'a \u2014 b'"):
            decision = run_shell(command)
            self.assertIn("em dash", decision["hookSpecificOutput"]["permissionDecisionReason"], command)

    def test_a_text_heredoc_naming_other_files_passes(self) -> None:
        self.assertIsNone(run_shell("cat > /tmp/notes.txt <<'EOF'\nsee app.py > notes.md\nEOF"))

    def test_downloads_in_place_awk_and_patches_into_the_project_are_denied(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            diff = Path(folder) / "x.diff"
            diff.write_text("--- a/README.md\n+++ b/README.md\n@@ -1 +1 @@\n-a\n+b\n")
            for command in ("curl -o /p/docs/x.md https://example.com", "awk -i inplace '{print}' /p/README.md",
                            f"git apply {diff}", f"patch -p1 < {diff}", f"patch /p/app.py < {diff}"):
                self.assertEqual(run_shell(command)["hookSpecificOutput"]["permissionDecision"], "deny", command)
            self.assertIsNone(run_shell(f"git apply --check {diff}"))

    def test_nested_shells_and_wrappers_are_looked_inside(self) -> None:
        for command in ("bash -c 'git commit -m x'", "timeout 5 bash -c 'echo x > /p/README.md'",
                        "timeout 10 git commit -m 'a \u2014 b'", "nice -n 5 tee /p/app.py"):
            self.assertEqual(run_shell(command)["hookSpecificOutput"]["permissionDecision"], "deny", command)
        self.assertIsNone(run_shell("timeout 5 git log -1"))

    def test_other_publishing_routes_are_looked_inside(self) -> None:
        for command in ("git merge --no-ff -m \"$(cat m)\" b", "xargs -a m git commit -m",
                        "git tag -a v1 -m 'a \u2014 b'", "gh release create v1 --notes \"$(cat n.md)\"",
                        "curl -X POST https://api.github.com/repos/o/r/issues -d @body.json"):
            self.assertEqual(run_shell(command)["hookSpecificOutput"]["permissionDecision"], "deny", command)
        self.assertIsNone(run_shell("gh pr create -t 'Fix the cache' -b 'It expired early.'"))

    def test_eval_env_paths_sponge_ruby_and_remote_names_are_looked_inside(self) -> None:
        for command in ('eval "echo hi > /p/notes.md"', "cat /tmp/x | sponge /p/a.py", "ruby -e 'File.write(\"/p/a.py\", 1)'",
                        "ditto /tmp/x.md /p/notes.md", "cd /p && curl -O https://example.com/page.md",
                        "/usr/bin/git commit -m Fix", "env GIT_AUTHOR_NAME=x git commit -m Fix", "eval 'git commit -m Fix'",
                        "gh api graphql -f query='mutation { addComment }'"):
            self.assertEqual(run_shell(command)["hookSpecificOutput"]["permissionDecision"], "deny", command)

    def test_every_code_and_prose_suffix_is_checked(self) -> None:
        for name in ("main.go", "src/main.rs", "build.sh", "styles.css", "App.vue", "doc.mdx", "doc.rst"):
            self.assertEqual(run_shell(f"echo x > /p/{name}")["hookSpecificOutput"]["permissionDecision"], "deny", name)

    def test_rsync_and_dd_into_the_project_are_denied(self) -> None:
        for command in ("rsync /tmp/x.md /p/README.md", 'printf "x" | dd of=/p/README.md'):
            self.assertEqual(run_shell(command)["hookSpecificOutput"]["permissionDecision"], "deny", command)

    def test_a_copy_from_outside_the_project_is_denied(self) -> None:
        self.assertEqual(run_shell("cp /tmp/draft.md /p/docs/guide.md")["hookSpecificOutput"]["permissionDecision"],
                         "deny")
        self.assertIsNone(run_shell("mv /p/old.py /p/new.py"))

    def test_a_commit_the_judges_cannot_read_is_denied(self) -> None:
        for command in ("git -c user.name=a commit -m 'Add notes'", "git commit -F message.txt",
                        "gh -R owner/repo pr create --title x", "gh pr create --body-file b.md --title t",
                        "gh issue comment 3 -F b.md"):
            self.assertEqual(run_shell(command)["hookSpecificOutput"]["permissionDecision"], "deny", command)
        for command in ("git commit -m 'Add notes'", "git -C repo log", "gh pr create --title x"):
            self.assertIsNone(run_shell(command), command)

    def test_reads_and_writes_outside_the_project_pass(self) -> None:
        for command in ("cat docs/guide.md", "echo hi > /tmp/notes.md", "echo hi > \"$TMPDIR/notes.md\"",
                        "git log > history.txt", "python3 -m unittest 2>&1 | tail"):
            self.assertIsNone(run_shell(command), command)


if __name__ == "__main__":
    unittest.main()
