import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from chat import (MAX_ANSWER_CHARS, MAX_PAGE_CHARS, MAX_REPORT_CHARS, is_question, page_problems, problems,
                  read_turn, words_beside_page_link)  # noqa: E402

SCRIPT = Path(__file__).parent / "chat.py"

LONG_REPORT = (
    "The adjustable width is in the editor: **Width** slider, in the new **Shape** section of the right-hand panel. "
    "In the local browser, at 8 it widens the shape cleanly.\n\n"
    "- **Range:** 0 to 20 units, where the whole shape is about 180 tall.\n"
    "- **What it changes:** every edge of every shape.\n"
    "- **Undo:** each slider gesture is a single undo step."
)


def user(content, **extra):
    return {"type": "user", "message": {"role": "user", "content": content}, **extra}


def assistant(*blocks):
    return {"type": "assistant", "message": {"role": "assistant", "content": list(blocks)}}


def tool(name, **tool_input):
    return {"type": "tool_use", "id": "t", "name": name, "input": tool_input}


def text(words):
    return {"type": "text", "text": words}


def tool_result():
    return user([{"type": "tool_result", "tool_use_id": "t", "content": "ok"}])


def write_transcript(entries):
    transcript = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
    with transcript:
        for entry in entries:
            transcript.write(json.dumps(entry) + "\n")
    return transcript.name


def run_hook(event):
    completed = subprocess.run(
        [sys.executable, str(SCRIPT)], input=json.dumps(event), capture_output=True, text=True, check=True
    )
    return json.loads(completed.stdout) if completed.stdout.strip() else None


class Problems(unittest.TestCase):
    def test_short_report_passes(self):
        self.assertEqual(problems("Done.", is_report=True), [])
        self.assertEqual(problems("The slider is in the Shape panel: https://example.com/v17", is_report=True), [])

    def test_report_with_list_or_length_is_sent_back(self):
        found = problems(LONG_REPORT, is_report=True)
        self.assertTrue(any("list" in problem for problem in found), found)
        self.assertTrue(any("characters" in problem for problem in found), found)
        self.assertTrue(problems("word " * (MAX_REPORT_CHARS // 4), is_report=True))

    def test_answer_may_use_markdown(self):
        self.assertEqual(problems("Two causes:\n\n- the path was deleted\n- the library is one major behind", False), [])
        self.assertEqual(problems("| a | b |\n|---|---|\n| 1 | 2 |", is_report=False), [])

    def test_long_answer_is_sent_back(self):
        found = problems("word " * (MAX_ANSWER_CHARS // 4), is_report=False)
        self.assertTrue(any("characters" in problem for problem in found), found)

    def test_code_urls_and_quotes_do_not_count(self):
        long_url = "https://example.com/" + "a" * 2 * MAX_REPORT_CHARS
        self.assertEqual(problems(f"Published: {long_url}", is_report=True), [])
        self.assertEqual(problems(f"> {'quoted question ' * 40}\nDone.", is_report=True), [])
        self.assertEqual(problems("Run it:\n\n```bash\nnpm test\n```", is_report=True), [])

    def test_long_code_block_is_sent_back(self):
        code = "\n".join(f"line {n}" for n in range(30))
        self.assertTrue(problems(f"```\n{code}\n```", is_report=False))


PAGE = "https://claude.ai/code/artifact/0b1c2d3e-4f50-6172-8394-a5b6c7d8e9f0"
RELAYED_REPORT = (
    "The export works: open **Reports**, pick the range and press **Export CSV**.\n\n"
    "- It is on its own branch until the review ends.\n"
    f"- The timezone of the dates is still to check.\n\nDetails: {PAGE}"
)


class PageLink(unittest.TestCase):
    def test_bare_link_passes(self):
        for message in (PAGE, f"{PAGE}\n", f"[Report]({PAGE})", f"<{PAGE}>", f"{PAGE}/v3",
                        "https://claude.ai/artifact/QKN4x"):
            self.assertEqual(words_beside_page_link(message), "", message)

    def test_text_beside_the_link_is_found(self):
        self.assertTrue(words_beside_page_link(f"It works now: {PAGE}"))
        self.assertTrue(words_beside_page_link(RELAYED_REPORT))

    def test_message_without_page_is_not_a_page_turn(self):
        self.assertIsNone(words_beside_page_link("Done: https://example.com/v17"))

    def test_page_message_form(self):
        self.assertEqual(page_problems(PAGE, ""), ["has no sentence with the result"])
        sentence = f"The export works and waits for review: {PAGE}"
        self.assertEqual(page_problems(sentence, words_beside_page_link(sentence)), [])
        self.assertTrue(page_problems(RELAYED_REPORT, words_beside_page_link(RELAYED_REPORT)))
        long_sentence = "word " * MAX_PAGE_CHARS + PAGE
        self.assertTrue(page_problems(long_sentence, words_beside_page_link(long_sentence)))


class Question(unittest.TestCase):
    def test_question_mark_in_typed_words(self):
        self.assertTrue(is_question("why does it fail?"))
        self.assertFalse(is_question("add a width slider"))

    def test_pasted_text_and_reminders_are_ignored(self):
        self.assertFalse(is_question('fix this <pasted_content id="1">is it broken?</pasted_content id="1">'))
        self.assertFalse(is_question("rename it <system-reminder>any questions?</system-reminder>"))


class Turn(unittest.TestCase):
    def test_reads_prompt_final_text_and_writes(self):
        path = write_transcript([
            user("an older prompt?"),
            assistant(text("old answer")),
            user("add a width slider"),
            assistant(tool("Bash", command="ls")),
            tool_result(),
            assistant(text("Checking."), tool("Artifact", action="publish", file_path="page.html")),
            tool_result(),
            user("<system-reminder>meta</system-reminder>", isMeta=True),
            assistant(text("Done.")),
        ])
        self.assertEqual(read_turn(path), ("add a width slider", "Done.", True))

    def test_read_only_turn_does_not_write(self):
        path = write_transcript([
            user([text("list the files")]),
            assistant(tool("Bash", command="ls -la")),
            tool_result(),
            assistant(tool("Read", file_path="a.py")),
            tool_result(),
            assistant(text("Three files.")),
        ])
        self.assertEqual(read_turn(path)[2], False)

    def test_writing_shell_commands(self):
        for command in ("git commit -m x", "sed -i '' s/a/b/ f", "rm old.svg", "echo hi > notes.txt"):
            path = write_transcript([user("go"), assistant(tool("Bash", command=command)), tool_result()])
            self.assertTrue(read_turn(path)[2], command)
        path = write_transcript([user("go"), assistant(tool("Bash", command="make 2> /dev/null")), tool_result()])
        self.assertFalse(read_turn(path)[2])


class Hook(unittest.TestCase):
    def test_long_report_after_a_change_is_blocked(self):
        path = write_transcript([
            user("add one adjustable width to the parameters"),
            assistant(tool("Write", file_path="editor.html", content="x")),
            tool_result(),
            assistant(text(LONG_REPORT)),
        ])
        decision = run_hook({"transcript_path": path, "last_assistant_message": LONG_REPORT})
        assert decision is not None
        self.assertEqual(decision["decision"], "block")
        self.assertIn("report of finished work", decision["reason"])
        self.assertIn("Keep a contradiction you found between the code and a doc", decision["reason"])

    def test_same_text_answering_a_question_passes(self):
        path = write_transcript([
            user("how does the width slider work?"),
            assistant(tool("Read", file_path="editor.html")),
            tool_result(),
            assistant(text(LONG_REPORT)),
        ])
        self.assertIsNone(run_hook({"transcript_path": path, "last_assistant_message": LONG_REPORT}))

    def test_relayed_page_with_summary_is_blocked(self):
        path = write_transcript([
            user("is the export ready"),
            assistant(tool("Read", file_path="notes.md")),
            tool_result(),
            assistant(text(RELAYED_REPORT)),
        ])
        decision = run_hook({"transcript_path": path, "last_assistant_message": RELAYED_REPORT})
        assert decision is not None
        self.assertEqual(decision["decision"], "block")
        self.assertIn("one sentence with the result", decision["reason"])

    def test_published_page_with_short_sentence_passes(self):
        message = f"The migration plan moves the database in three steps: {PAGE}"
        path = write_transcript([
            user("write the migration plan"),
            assistant(tool("Artifact", action="publish", file_path="plan.html")),
            tool_result(),
            assistant(text(message)),
        ])
        self.assertIsNone(run_hook({"transcript_path": path, "last_assistant_message": message}))

    def test_bare_page_link_is_blocked(self):
        path = write_transcript([
            user("write the migration plan"),
            assistant(tool("Artifact", action="publish", file_path="plan.html")),
            tool_result(),
            assistant(text(PAGE)),
        ])
        self.assertIsNotNone(run_hook({"transcript_path": path, "last_assistant_message": PAGE}))

    def test_no_second_block(self):
        event = {"stop_hook_active": True, "last_assistant_message": "word " * MAX_ANSWER_CHARS}
        self.assertIsNone(run_hook(event))

    def test_missing_transcript_uses_answer_limit(self):
        self.assertIsNone(run_hook({"last_assistant_message": LONG_REPORT}))
        decision = run_hook({"last_assistant_message": "word " * MAX_ANSWER_CHARS})
        assert decision is not None
        self.assertEqual(decision["decision"], "block")


if __name__ == "__main__":
    unittest.main()
