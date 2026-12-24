import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from require_user_sources import check, sources  # noqa: E402

SCRIPT = Path(__file__).parent / "require_user_sources.py"
LINK = "https://example.com/spec"
# Holds every transcript the tests write; Python deletes it when they end.
TRANSCRIPTS = tempfile.TemporaryDirectory()


def user(content):
    return {"type": "user", "message": {"role": "user", "content": content}}


def call(identifier, name, **tool_input):
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": identifier, "name": name, "input": tool_input}]}}


def answer(identifier, is_error=False):
    return user([{"type": "tool_result", "tool_use_id": identifier, "content": "…", "is_error": is_error}])


def reply(words):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": words}]}}


REPORT = user("<side-sessions-event>The branch is ready.</side-sessions-event>")
FINISHED_TASK = {**user("<task-notification>The build ended.</task-notification>"),
                 "origin": {"kind": "task-notification"}}


def transcript(*entries):
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", dir=TRANSCRIPTS.name, delete=False) as transcript_file:
        for entry in entries:
            transcript_file.write(json.dumps(entry) + "\n")
    return transcript_file.name


def stop(entries, message="Done.", cwd="/"):
    return check({"hook_event_name": "Stop", "transcript_path": transcript(*entries), "cwd": cwd,
                  "last_assistant_message": message})


def edit(entries, cwd="/"):
    return check({"hook_event_name": "PreToolUse", "transcript_path": transcript(*entries), "cwd": cwd})


class Sources(unittest.TestCase):
    def test_links_and_existing_files_are_sources(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "notes.md").write_text("x")
            links, files = sources(f"Read {LINK}, then notes.md and missing.md; see @attached.md.", Path(folder))
        self.assertEqual(links, [LINK])
        self.assertEqual(files, ["notes.md"])

    def test_pasted_text_is_not_the_users_words(self) -> None:
        links, _ = sources(f"Look\n<pasted_content id='1'>\n{LINK}\n</pasted_content id='1'>", Path("/"))
        self.assertEqual(links, [])

    def test_text_the_app_adds_is_not_the_users_words(self) -> None:
        for added in (f"<bash-input>npm start</bash-input><bash-stdout>Open {LINK}</bash-stdout><bash-stderr></bash-stderr>",
                      f"<launch-selected-element><html><a href={LINK}>Docs</a></html></launch-selected-element>"):
            links, _ = sources(f"{added}\n\nMake it blue", Path("/"))
            self.assertEqual(links, [], added)

    def test_a_quoted_line_holds_no_sources(self) -> None:
        links, files = sources(f"> See {LINK} and docs/plan.md\nWhat does it mean? Read {LINK}/faq", Path("/"))
        self.assertEqual((links, files), ([f"{LINK}/faq"], []))

    def test_the_arguments_of_a_slash_command_are_the_users_words(self) -> None:
        links, _ = sources(f"<command-name>/plan</command-name><command-args>Follow {LINK}</command-args>", Path("/"))
        self.assertEqual(links, [LINK])


class Stop(unittest.TestCase):
    def test_an_opened_link_passes(self) -> None:
        self.assertIsNone(stop([user(f"Follow {LINK}"), call("a", "WebFetch", url=LINK), answer("a")]))

    def test_an_unopened_link_is_sent_back(self) -> None:
        decision = stop([user(f"Follow {LINK}")])
        self.assertEqual(decision["decision"], "block")
        self.assertIn("never opened", decision["reason"])

    def test_a_failed_link_must_be_named(self) -> None:
        entries = [user(f"Follow {LINK}"), call("a", "WebFetch", url=LINK), answer("a", is_error=True)]
        self.assertIn("failed to open", stop(entries)["reason"])
        self.assertIsNone(stop(entries, message=f"{LINK} returns 404, so I stopped."))

    def test_a_later_success_wins(self) -> None:
        entries = [user(f"Follow {LINK}"), call("a", "WebFetch", url=LINK), answer("a", is_error=True),
                   call("b", "Bash", command=f"curl -s {LINK}"), answer("b")]
        self.assertIsNone(stop(entries))

    def test_an_earlier_turn_does_not_count(self) -> None:
        self.assertIsNone(stop([user(f"Follow {LINK}"), call("a", "WebFetch", url=LINK), answer("a"),
                                user("Thanks")]))

    def test_a_link_opened_in_an_earlier_turn_passes(self) -> None:
        def answered(is_error):
            return [user(f"Follow {LINK}"), call("a", "WebFetch", url=LINK), answer("a", is_error),
                    reply(f"See {LINK}.")]

        typed_again = [user(f"What does {LINK} cost?"), reply("5 euro.")]
        self.assertIsNone(stop([*answered(is_error=False), *typed_again]))
        self.assertIn("never opened", stop([*answered(is_error=True), *typed_again])["reason"])

    def test_a_blocked_commit_is_no_failed_source(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "app.py").write_text("x")
            entries = [user("Commit app.py"), call("a", "Bash", command="git add app.py && git commit -m x"),
                       answer("a", is_error=True)]
            self.assertIsNone(stop(entries, cwd=folder))


    def test_a_failing_shell_command_is_no_failed_source(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "test_app.py").write_text("x")
            entries = [user("Fix the failing test in test_app.py"),
                       call("a", "Bash", command="head -20 test_app.py && python3 -m pytest test_app.py"),
                       answer("a", is_error=True)]
            self.assertIsNone(edit(entries, cwd=folder))


    def test_a_missing_file_and_a_failed_curl_count_as_failed(self) -> None:
        missing = [user("Follow the plan in docs/missing-plan.md"), call("a", "Read", file_path="/p/docs/missing-plan.md"),
                   answer("a", is_error=True)]
        self.assertEqual(stop(missing, cwd="/p")["decision"], "block")
        fetched = [user(f"Read {LINK}"), call("a", "Bash", command=f"curl -sf {LINK}"), answer("a", is_error=True)]
        self.assertIn("failed to open", stop(fetched)["reason"])

    def test_a_compaction_summary_is_no_prompt(self) -> None:
        summary = {"type": "user", "isCompactSummary": True, "message": {"role": "user", "content": f"Summary of {LINK}"}}
        self.assertIsNone(stop([user("Carry on"), summary]))

    def test_a_report_before_any_answer_hides_no_source(self) -> None:
        self.assertIn("never opened", stop([user(f"Follow {LINK}"), REPORT, reply("Done.")])["reason"])

    def test_a_source_is_asked_for_only_at_the_answer_to_the_user(self) -> None:
        failed_fetch = [call("a", "WebFetch", url=LINK), answer("a", is_error=True)]
        typed_meanwhile = {"type": "attachment", "attachment": {"type": "queued_command", "prompt": f"Read {LINK}/b"}}
        for calls in ([], failed_fetch):
            for later_event in (REPORT, FINISHED_TASK):
                with self.subTest(calls=calls, later_event=later_event):
                    entries = [user(f"Follow {LINK}"), *calls, reply(f"{LINK} is in the footer."), later_event]
                    self.assertIsNone(stop([*entries, reply("The branch is ready.")]))
                    self.assertIn(f"{LINK}/b", stop([*entries, typed_meanwhile, reply("It is ready.")])["reason"])


class Edit(unittest.TestCase):
    def test_an_edit_after_a_failed_file_is_denied(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "spec.pdf").write_text("x")
            entries = [user("Build what spec.pdf says"), call("a", "Read", file_path=f"{folder}/spec.pdf"),
                       answer("a", is_error=True)]
            for later_entries in ([], [reply("spec.pdf fails to open."), REPORT]):
                decision = edit([*entries, *later_entries], cwd=folder)
                self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_an_edit_before_opening_a_link_passes(self) -> None:
        self.assertIsNone(edit([user(f"Follow {LINK}")]))

    def test_an_edit_that_writes_the_failed_link_passes(self) -> None:
        entries = [user(f"Add {LINK} to the footer"), call("a", "WebFetch", url=LINK), answer("a", is_error=True)]
        event = {"hook_event_name": "PreToolUse", "transcript_path": transcript(*entries),
                 "cwd": "/", "tool_input": {"file_path": "/p/footer.html", "new_string": f"<a href='{LINK}'>"}}
        self.assertIsNone(check(event))

    def test_an_unopened_link_is_sent_back_once(self) -> None:
        path = transcript(user(f"Add {LINK} to the footer"))
        self.assertEqual(check({"hook_event_name": "Stop", "transcript_path": path, "cwd": "/"})["decision"], "block")
        self.assertIsNone(check({"hook_event_name": "Stop", "transcript_path": path, "cwd": "/",
                                 "stop_hook_active": True}))

    def test_a_link_in_inline_code_is_no_source(self) -> None:
        self.assertIsNone(stop([user("Why does `fetch('https://api.example.com/v1')` fail with CORS?")]))

    def test_several_unopened_links_are_named_as_them(self) -> None:
        decision = stop([user(f"Read {LINK} and https://example.com/api")])
        self.assertIn("never opened them", decision["reason"])


class Script(unittest.TestCase):
    def test_a_second_stop_with_an_unnamed_failure_is_blocked_too(self) -> None:
        entries = [user(LINK), call("a", "WebFetch", url=LINK), answer("a", is_error=True)]
        event = {"hook_event_name": "Stop", "stop_hook_active": True, "transcript_path": transcript(*entries)}
        completed = subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps(event), capture_output=True,
                                   text=True, check=True)
        self.assertEqual(json.loads(completed.stdout)["decision"], "block")


if __name__ == "__main__":
    unittest.main()
