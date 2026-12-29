import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parents[1])]
from check_final_message import (MAX_ANSWER_CHARS, MAX_PAGE_CHARS, MAX_REPORT_CHARS, always_problems, is_question,
                                 page_problems, problems, untitled_issues, words_beside_page_link)  # noqa: E402
from transcript import own_words, read_turn, turn_id  # noqa: E402

SCRIPT = Path(__file__).parent / "check_final_message.py"
QUESTIONS_SCRIPT = Path(__file__).parent / "limit_questions.py"
# Holds every transcript the tests write; Python deletes it when they end.
TRANSCRIPTS = tempfile.TemporaryDirectory()

LONG_REPORT = (
    "The adjustable width is in the editor: **Width** slider, in the new **Shape** section of the right-hand panel. "
    "In the local browser, at 8 it widens the shape cleanly.\n\n"
    "- **Range:** 0 to 20 units, where the whole shape is about 180 tall.\n"
    "- **Changed parts:** every edge of every shape.\n"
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


def queued(words, **extra):
    attachment = {"type": "queued_command", "prompt": words, "commandMode": "prompt", "origin": {"kind": "human"}}
    return {"type": "attachment", "attachment": {**attachment, **extra}}


def write_transcript(entries):
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", dir=TRANSCRIPTS.name, delete=False, encoding="utf-8") as transcript:
        for entry in entries:
            transcript.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return transcript.name


# A stand-in for `claude -p`: the user asks for an answer when the prompt holds "tell me" or "explain to me".
FAKE_JUDGE = Path(TRANSCRIPTS.name) / "judge.py"
FAKE_JUDGE.write_text("""#!/usr/bin/env python3
import json, sys
messages = sys.stdin.read().rpartition("as a JSON string: ")[2]
is_ok = "tell me" in messages or "explain to me" in messages
print(json.dumps({"type": "result", "is_error": False, "structured_output": {"ok": is_ok}}))
""")
FAKE_JUDGE.chmod(0o755)


def run_hook(event, script=SCRIPT, judge=FAKE_JUDGE):
    completed = subprocess.run(
        [sys.executable, str(script)], input=json.dumps(event), capture_output=True, text=True, check=True,
        env={**os.environ, "KULMINE_JUDGE_COMMAND": str(judge), "CLAUDE_PLUGIN_DATA": TRANSCRIPTS.name}
    )
    return json.loads(completed.stdout) if completed.stdout.strip() else None


class Problems(unittest.TestCase):
    def test_short_report_passes(self):
        self.assertEqual(problems("Done.", is_report=True), [])
        self.assertEqual(problems("The slider is in the Shape panel: https://example.com/v17", is_report=True), [])

    def test_report_over_the_length_is_sent_back(self):
        found = problems(LONG_REPORT, is_report=True)
        self.assertTrue(any("characters" in problem for problem in found), found)
        self.assertTrue(problems("word " * (MAX_REPORT_CHARS // 4), is_report=True))

    def test_report_may_list_the_steps_the_user_takes(self):
        steps = "Two steps are left:\n\n1. Reopen the editor.\n2. Review the branch:\n\n"
        command = "git diff main --stat -- " + "docs/guide.md " * (MAX_REPORT_CHARS // 10)
        for opening_fence, closing_fence in (("```bash", "```"), ("   ```bash", "   ```"), ("   ~~~bash", "   ~~~"),
                                             ("3. ```bash", "   ```"), ("- ```bash", "  ```")):
            with self.subTest(opening_fence):
                reply = f"{steps}{opening_fence}\n   {command}\n{closing_fence}"
                self.assertEqual(problems(reply, is_report=True), [])

    def test_prose_between_code_in_a_sentence_and_a_block_counts(self):
        for list_marker in ("", "- "):
            reply = f"{list_marker}```npm test``` passes.\n\n{'word ' * MAX_REPORT_CHARS}\n\n```bash\nnpm test\n```"
            self.assertTrue(problems(reply, is_report=True), list_marker)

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
        for opening_fence, closing_fence in (("```", "```"), ("1. ```", "   ```"), ("~~~", "~~~")):
            with self.subTest(opening_fence):
                self.assertTrue(problems(f"{opening_fence}\n{code}\n{closing_fence}", is_report=False))


PAGE = "http://127.0.0.1:43117/pages/report/export-csv.html"
RELAYED_REPORT = (
    "The export works: open **Reports**, pick the range and press **Export CSV**.\n\n"
    "- It is on its own branch until the review ends.\n"
    f"- The timezone of the dates is still to check.\n\nDetails: {PAGE}"
)


class PageLink(unittest.TestCase):
    def test_bare_link_passes(self):
        for message in (PAGE, f"{PAGE}\n", f"[Report]({PAGE})", f"<{PAGE}>", f"{PAGE}#findings",
                        "http://localhost:43117/pages/plan/migration.html"):
            self.assertEqual(words_beside_page_link(message), "", message)

    def test_text_beside_the_link_is_found(self):
        self.assertTrue(words_beside_page_link(f"It works now: {PAGE}"))
        self.assertTrue(words_beside_page_link(RELAYED_REPORT))

    def test_message_without_page_is_not_a_page_turn(self):
        self.assertIsNone(words_beside_page_link("Done: https://example.com/v17"))

    def test_page_message_form(self):
        self.assertEqual(page_problems(PAGE, ""), ["lacks the sentence with the result (CHAT001)"])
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
        self.assertFalse(is_question('fix this\n<pasted_content id="1">\nis it broken?\n</pasted_content id="1">'))
        self.assertFalse(is_question("<system-reminder>any questions?</system-reminder>\nrename it"))


class OwnWords(unittest.TestCase):
    def test_blocks_on_lines_of_their_own_are_left_out(self):
        for added in ("<system-reminder>\nLinked sessions: none\n</system-reminder>",
                      '<scheduled-task name="tidy" file="/tasks/tidy.md">\nRun it.\n</scheduled-task>',
                      "<bash-input>ls</bash-input><bash-stdout>a.py</bash-stdout><bash-stderr></bash-stderr>",
                      "<launch-selected-element>\n<element tag=\"p\">\n<text>Pears</text>\n</element>\n</launch-selected-element>",
                      "<ide_selection>The user selected line 3 of /cart.py:\nhttps://example.com/pears\n</ide_selection>",
                      '<pasted_content id="1" path="/notes/pears.md">\nPears\n</pasted_content id="1">',
                      '<pasted_content id="1">\n</pasted_content>\n<system-reminder>\n</pasted_content id="1">'):
            self.assertEqual(own_words(f"{added}\nMake it bold\n{added}").strip(), "Make it bold", added)

    def test_tags_the_user_typed_stay(self):
        for typed in ('Why does <price-tag value="3">Pears</price-tag> render twice?',
                      "<price-tag>Pears</price-tag> renders twice",
                      "<design_doc>\nhttps://example.com/pears/design\n</design_doc>",
                      "<h1>\nPears\n</h1>",
                      "<file-path>\n" * 50_000):
            self.assertEqual(own_words(typed), typed)


class Turn(unittest.TestCase):
    def test_reads_prompt_final_text_and_writes(self):
        path = write_transcript([
            user("an older prompt?"),
            assistant(text("old answer")),
            user("add a width slider"),
            assistant(tool("Bash", command="ls")),
            tool_result(),
            assistant(text("Checking."), tool("Write", file_path="page.html", content="<title>Plan</title>")),
            tool_result(),
            user("<system-reminder>meta</system-reminder>", isMeta=True),
            assistant(text("Done.")),
        ])
        self.assertEqual(read_turn(path), ("add a width slider", "Done.", True, "add a width slider"))

    def test_messages_sent_while_the_turn_runs_join_the_prompt(self):
        path = write_transcript([
            user("add a width slider"),
            assistant(tool("Bash", command="ls")),
            queued("why not a number field?"),
            queued("run the tests", origin={"kind": "task-notification"}),
            queued([text("like this one"), {"type": "image", "source": {"type": "base64", "data": "iVBOR"}}]),
            queued([{"type": "image", "source": {"type": "base64", "data": "iVBOR"}}]),
            tool_result(),
            assistant(text("Done.")),
        ])
        self.assertEqual(read_turn(path)[0], "add a width slider\n\nwhy not a number field?\n\nlike this one")
        quoted = "> why not a number field?\nA slider shows the range."
        self.assertEqual(always_problems(quoted, read_turn(path)[0]), [])

    def test_a_report_of_another_session_opens_a_turn_without_words_of_the_user(self):
        report = user("<system-reminder>\nLinked sessions: price (idle)\n</system-reminder>\n"
                      "<side-sessions-event>\nThe price branch is ready.\n</side-sessions-event>", uuid="report")
        entries = [user("Raise the price to 12.", uuid="typed"), assistant(tool("Write", file_path="app.py", content="12")),
                   tool_result(), assistant(text("Raised."))]
        self.assertEqual(turn_id(write_transcript(entries)), "typed")
        path = write_transcript([*entries, report, assistant(text("The branch is ready to merge."))])
        self.assertEqual(turn_id(path), "report")
        self.assertEqual(read_turn(path), ("", "The branch is ready to merge.", False, ""))

    def test_a_skill_typed_without_words_opens_a_turn(self):
        skill = user("<command-message>shop:price</command-message>\n<command-name>/shop:price</command-name>", uuid="skill")
        path = write_transcript([user("Raise the price to 12.", uuid="typed"), assistant(text("Raised.")), skill])
        self.assertEqual(turn_id(path), "skill")
        self.assertIn("/shop:price", read_turn(path)[0])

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
        self.assertIn("Keep each result the user already had that your change altered", decision["reason"])
        self.assertIn("Keep your reason for leaving the field's standard", decision["reason"])
        self.assertIn("the line on the features an MVP leaves out", decision["reason"])

    def test_an_opinion_asked_without_a_question_mark_gets_the_limit_of_an_answer(self):
        for request in ("tell me which width you would pick", "explain to me how the width works, then add it"):
            path = write_transcript([
                user(request),
                assistant(tool("Write", file_path="editor.html", content="x")),
                tool_result(),
                assistant(text(LONG_REPORT)),
            ])
            event = {"transcript_path": path, "last_assistant_message": LONG_REPORT}
            self.assertIsNone(run_hook(event), request)
            too_long = "word " * (MAX_ANSWER_CHARS // 4)
            self.assertIn(f"over the limit of {MAX_ANSWER_CHARS}",
                          run_hook({**event, "last_assistant_message": too_long})["reason"])

    def test_without_a_verdict_a_request_without_a_question_mark_asks_for_a_change(self):
        path = write_transcript([
            user("tell me which width you would pick"),
            assistant(tool("Write", file_path="editor.html", content="x")),
            tool_result(),
            assistant(text(LONG_REPORT)),
        ])
        event = {"transcript_path": path, "last_assistant_message": LONG_REPORT}
        self.assertIn("report of finished work", run_hook(event, judge="/no/such/judge")["reason"])

    def test_a_turn_that_only_reads_gets_the_limit_of_an_answer(self):
        for command in ("grep -rn 'git commit' docs", "sort prices.csv > /tmp/prices.csv && head /tmp/prices.csv"):
            path = write_transcript([
                user("look at how the width works"),
                # In a project inside a temporary folder the temporary files are the work.
                {**assistant(tool("Bash", command=command)), "cwd": "/home/user/shop"},
                tool_result(),
                assistant(text(LONG_REPORT)),
            ])
            self.assertIsNone(run_hook({"transcript_path": path, "last_assistant_message": LONG_REPORT}), command)

    def test_a_background_task_notification_is_not_the_users_message(self):
        message = "The toggle is on the settings page and the verifier passed it."
        path = write_transcript([
            user("Add a dark mode toggle to the settings page", origin={"kind": "human"}),
            assistant(tool("Write", file_path="settings.html", content="toggle")),
            tool_result(),
            user("<task-notification>\nShould the toggle persist? Should it follow the OS?\n</task-notification>",
                 origin={"kind": "task-notification"}),
            assistant(text(message)),
        ])
        self.assertIsNone(run_hook({"transcript_path": path, "last_assistant_message": message}))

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
            assistant(tool("Bash", command="kulmine open .kulmine/pages/plan/plan.html --no-open")),
            tool_result(),
            assistant(text(message)),
        ])
        self.assertIsNone(run_hook({"transcript_path": path, "last_assistant_message": message}))

    def test_bare_page_link_is_blocked(self):
        path = write_transcript([
            user("write the migration plan"),
            assistant(tool("Bash", command="kulmine open .kulmine/pages/plan/plan.html --no-open")),
            tool_result(),
            assistant(text(PAGE)),
        ])
        self.assertIsNotNone(run_hook({"transcript_path": path, "last_assistant_message": PAGE}))

    def test_a_quote_may_repeat_any_words_the_agent_read(self) -> None:
        def call_result(content, **details):
            return user([{"type": "tool_result", "tool_use_id": "t", "content": content}], **details)

        issue = json.dumps({"description": 'Add a "Gift card" field.\nShow it before the total. Say "Vouchers".'})
        entries = [
            {"type": "attachment", "attachment": {"type": "instructions", "files": [
                {"path": "/shop/AGENTS.md", "content": "- Write every price in euro."}]}},
            user("Add a gift card field\nto the checkout"),
            {"type": "attachment", "attachment": {"type": "file", "content": {
                "type": "text", "file": {"content": "Gift cards expire after a year."}}}},
            assistant(text("Every page now shows the gift card field.")),
            user("Which requests led to the field?"),
            call_result("request  Sell gift cards in the shop"),
            call_result("     1\tThe checkout keeps the cart\n     2\tfor one hour."),
            call_result([{"type": "text", "text": issue}]),
            call_result("File created", toolUseResult={"content": "Show the gift card field last"}),
            user("Stop hook feedback: words nobody wrote: 'Show the field first'", isMeta=True),
        ]
        for quote, is_read in (("Add a gift card field to the checkout", True), ("Gift cards expire", True),
                               ("request Sell gift cards in the shop", True),
                               ("The checkout keeps the cart for one hour.", True),
                               ('Add a "Gift card" field. Show it before the total.', True),
                               ('Say "Vouchers".', True), ("Write every price in euro", True),
                               ("Every page now shows the gift card field.", False),
                               ("Show the gift card field last", False), ("Show the field first", False),
                               ("Add a field for gift cards", False)):
            with self.subTest(quote):
                message = f"> {quote}\nIt led to the field."
                transcript_path = write_transcript([*entries, assistant(text(message))])
                decision = run_hook({"transcript_path": transcript_path, "last_assistant_message": message})
                self.assertEqual("neither the user nor a source" not in str(decision), is_read)

    def test_a_quote_may_change_the_punctuation_around_the_words(self) -> None:
        issue = json.dumps({"description": "Il caffè è già in offerta:\n-20%"})
        entries = [
            user("Togli l\u2019ombra dal pulsante d\u2019acquisto, poi controlla lo sconto dei soci.\n"
                 "Корзина справа, perche\u0301 si vede"),
            user([{"type": "tool_result", "tool_use_id": "t", "content": issue}]),
            assistant(text("Tolta.")),
            user("What did I ask?"),
        ]
        for quote, is_read in (("Togli l'ombra dal pulsante d'acquisto", True), ("**Togli l'ombra** dal", True),
                               ("\"Controlla lo sconto dei soci\"", True), ("корзина справа", True), ("Soci", True),
                               ("Il caffè è già in offerta: -20%", True), ("perché si vede", True), ("\u2026", True),
                               ("Togli l'ombra dal pulsante\u2026", True), ("Togli l'ombra [...] sconto dei soci", True),
                               ("Togli l'ombra [...] lo sconto degli ospiti", False), ("Togli il pulsante", False),
                               ("Il caffè è in offerta", False), ("корзина слева", False)):
            with self.subTest(quote):
                message = f"> {quote}\nDone."
                transcript_path = write_transcript([*entries, assistant(text(message))])
                decision = run_hook({"transcript_path": transcript_path, "last_assistant_message": message})
                self.assertEqual("neither the user nor a source" not in str(decision), is_read)

    def test_questions_the_agent_answered_before_a_task_ended_need_no_second_quote(self) -> None:
        answered = "> Does it build?\nYes.\n\n> Is it deployed?\nThe deploy is running."
        finished_task = user("<task-notification>The deploy ended.</task-notification>",
                             origin={"kind": "task-notification"})
        entries = [user("Does it build? Is it deployed?"), assistant(text(answered)), finished_task]
        later_questions = queued("Which page changed? Who asked for it?")
        for later_entries, needs_quotes in (([], False), ([later_questions], True), ([queued("Thanks!")], False)):
            with self.subTest(needs_quotes=needs_quotes):
                message = "It is deployed."
                transcript_path = write_transcript([*entries, *later_entries, assistant(text(message))])
                decision = run_hook({"transcript_path": transcript_path, "last_assistant_message": message})
                self.assertEqual("without quoting" in str(decision), needs_quotes)

    def test_a_second_wrong_attempt_is_blocked_too(self):
        event = {"stop_hook_active": True, "last_assistant_message": "word " * MAX_ANSWER_CHARS}
        self.assertEqual(run_hook(event)["decision"], "block")

    def test_missing_transcript_uses_answer_limit(self):
        self.assertIsNone(run_hook({"last_assistant_message": LONG_REPORT}))
        decision = run_hook({"last_assistant_message": "word " * MAX_ANSWER_CHARS})
        assert decision is not None
        self.assertEqual(decision["decision"], "block")


class AlwaysProblems(unittest.TestCase):
    def test_em_dash_in_prose_is_sent_back(self):
        self.assertTrue(always_problems("Done — it works.", ""))
        self.assertEqual(always_problems("Done, it works. `a — b`", ""), [])

    def test_a_free_relative_in_place_of_a_noun_is_sent_back(self) -> None:
        self.assertTrue(always_problems("The page shows what the user knows.", ""))
        self.assertTrue(always_problems("La pagina mostra ciò che sai.", ""))
        self.assertEqual(always_problems("The page shows the user's knowledge.", ""), [])
        self.assertEqual(always_problems("> Explain what the cache holds\nIt holds sessions.",
                                         "Explain what the cache holds"), [])

    def test_quotes_must_be_the_user_words_verbatim(self):
        prompt = 'How many letters are in "pear"? I went to the beach today.'
        good = '> How many letters are in "pear"?\n4.\n\n> I went to the beach today.\nNice.'
        self.assertEqual(always_problems(good, prompt), [])
        self.assertTrue(always_problems("> How many letters in pear?\n4.", prompt))

    def test_several_questions_need_quotes(self):
        prompt = "Does it build? Is it deployed?"
        self.assertTrue(always_problems("Yes, and yes.", prompt))
        self.assertEqual(always_problems("> Does it build?\nYes.\n\n> Is it deployed?\nYes.", prompt), [])
        self.assertEqual(always_problems("Yes.", "Does it build?"), [])

    def test_question_marks_in_links_and_code_are_no_questions(self):
        self.assertEqual(always_problems("It is a cart page.", "Read https://a.io/page?id=3, what is it?"), [])
        self.assertEqual(always_problems("A ternary.", "What does `a ? b : c` do?"), [])

    def test_an_answer_in_a_page_needs_no_quotes(self):
        answer = "I answered both in the report: http://127.0.0.1:50504/pages/report/x.html"
        self.assertEqual(always_problems(answer, "Does it build? Is it deployed?"), [])

    def test_an_em_dash_entity_counts(self):
        self.assertTrue(always_problems("Fast &mdash; cheap.", ""))

    def test_a_resent_message_passes_the_quote_check(self):
        self.assertEqual(always_problems("Yes, and yes.", "Does it build? Is it deployed?", is_retry=True), [])

    def test_two_questions_to_the_user_go_to_an_interview(self):
        self.assertTrue(always_problems("Should it cache? For how long?", ""))
        self.assertEqual(always_problems("Should it cache for an hour?", ""), [])
        self.assertEqual(always_problems("See https://a.io/x?y=1 and https://a.io/z?w=2.", ""), [])


class CitedIssues(unittest.TestCase):
    TITLED = "Merge SHOP-12 (Checkout: pay with a saved card) first."

    def test_an_id_without_a_title_is_sent_back(self) -> None:
        for message in ("Merge SHOP-12 first.", "Merge **SHOP-12** first.", "- SHOP-12: pay with a saved card",
                        "Merge [SHOP-12](https://linear.app/a/issue/SHOP-12) first.",
                        "Merge SHOP-12 (https://linear.app/a/issue/SHOP-12) first."):
            self.assertEqual(untitled_issues(message, "SHOP"), ["SHOP-12"], message)
        self.assertIn("cites SHOP-12 without the title", always_problems("Merge SHOP-12.", "", team="SHOP")[0])

    def test_an_id_with_its_title_passes(self) -> None:
        for message in (self.TITLED, "**SHOP-12** (Checkout: pay with a saved card)",
                        "[SHOP-12](https://linear.app/a/issue/SHOP-12) (Checkout: pay with a saved card)",
                        "[SHOP-12 (Checkout: pay with a saved card)](https://linear.app/a/issue/SHOP-12)",
                        "SHOP-12 (Checkout: pay with a card (saved))", "SHOP-12 (Skills: rename `cart`)"):
            self.assertEqual(untitled_issues(message, "SHOP"), [], message)

    def test_only_the_first_mention_needs_the_title(self) -> None:
        self.assertEqual(untitled_issues(f"{self.TITLED} Then close SHOP-12.", "SHOP"), [])
        self.assertEqual(untitled_issues(f"Close SHOP-12. {self.TITLED}", "SHOP"), ["SHOP-12"])
        self.assertEqual(untitled_issues(f"{self.TITLED} Then SHOP-13.", "SHOP"), ["SHOP-13"])

    def test_code_quotes_and_other_ids_are_no_citations(self) -> None:
        for message in ("Run `git switch SHOP-12`.", "> close SHOP-12\nDone.", "The file is UTF-8.", "WORKSHOP-12 is over."):
            self.assertEqual(untitled_issues(message, "SHOP"), [], message)

    def test_a_title_counts_neither_as_length_nor_as_a_question(self) -> None:
        titled = "SHOP-12 (Search: index reviews too?) and SHOP-13 (Cart: keep it for a month?) are open. "
        self.assertEqual(always_problems(titled, "", team="SHOP"), [])
        self.assertEqual(problems(titled + "a" * (MAX_REPORT_CHARS - 40), is_report=True), [])

    def test_the_hook_reads_the_team_from_the_project(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            event = {"last_assistant_message": "Merge SHOP-12 first.", "cwd": folder}
            self.assertIsNone(run_hook(event))
            config = Path(folder) / ".kulmine" / "config.json"
            config.parent.mkdir()
            config.write_text(json.dumps({"tracker": {"kind": "linear", "team": "SHOP"}}), encoding="utf-8")
            self.assertIn("SHOP-12", run_hook(event)["reason"])
            self.assertIsNone(run_hook({**event, "last_assistant_message": self.TITLED}))
            config.write_text("{broken", encoding="utf-8")
            self.assertIsNone(run_hook(event))


class FailedWrites(unittest.TestCase):
    def test_a_denied_commit_is_no_finished_work(self):
        path = write_transcript([user("Commit it"), assistant(tool("Bash", command="git commit -m x")),
                                 user([{"type": "tool_result", "tool_use_id": "t", "content": "denied",
                                        "is_error": True}])])
        self.assertFalse(read_turn(path)[2])

    def test_a_style_slip_in_a_short_answer_asks_for_a_rewrite_only(self):
        decision = run_hook({"hook_event_name": "Stop", "last_assistant_message": "Rome — of course.",
                             "transcript_path": write_transcript([user("Capital of Italy")])})
        self.assertIn("Rewrite it", decision["reason"])
        self.assertNotIn("kulmine:pages", decision["reason"])


class AskUserQuestion(unittest.TestCase):
    def ask(self, n_of_questions):
        questions = [{"question": f"Q{index}?", "header": "h", "options": []} for index in range(n_of_questions)]
        return run_hook({"hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion",
                         "tool_input": {"questions": questions}}, QUESTIONS_SCRIPT)

    def test_two_questions_are_denied(self):
        self.assertEqual(self.ask(2)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_one_question_passes(self):
        self.assertIsNone(self.ask(1))


if __name__ == "__main__":
    unittest.main()
