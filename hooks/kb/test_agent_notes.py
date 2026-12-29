#!/usr/bin/env python3
"""The check on the notes the agent keeps for itself in its branch of the KB: each test runs the hook as Claude Code
does, on a KB in a temporary folder and with a fake judge. Run with `python3 -I -m unittest discover -s hooks/kb`."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent
sys.path.insert(0, str(HOOKS))
import agent_notes  # noqa: E402

NOTE = "skills/write-newsletters/SKILL.md"
FRONTMATTER = "---\nname: write-newsletters\ndescription: Use when writing a newsletter.\n---\n"
SHORT_NOTE = FRONTMATTER + "- Open with the offer.\n"
LONG_NOTE = SHORT_NOTE + "- Keep the offer in the first line.\n" * 60
PHASE = """## {number}. {name}

- **Questions:** who reads it?
- **Output:** one sentence.
- **Finished when:** a reader repeats it.
- **The user decides:** the offer.
- **Skill notes:** none.
- **Reopens:** none.
"""
# A note past the length of one without phases: each phase has its own limit.
NOTE_WITH_PHASES = (FRONTMATTER + 'Any phase reopens an earlier one.\n\n'
           + "\n".join(PHASE.format(number=number, name=name) + "- Keep the offer in the first line.\n" * 12
                       for number, name in enumerate(["Message", "Structure", "Copy", "Sending", "Results"], 1)))
RESOURCES = ("---\nsummary: Tools for newsletters.\n---\n## Tools\n\n| Tool | Use | Phase |\n| --- | --- | --- |\n"
             "| [Mailer](https://example.com/a) | {use} | Sending |\n")

# A stand-in for `claude -p` that flags the words "spring newsletter", and logs each call.
FAKE_JUDGE = """#!/usr/bin/env python3
import json, os, sys
prompt = sys.stdin.read()
with open(os.environ["FAKE_JUDGE_LOG"], "a") as log:
    log.write("call\\n")
violations = [{"quote": "The spring newsletter", "rule": "State it in general terms", "rewrite": "A newsletter"}]
is_clean = "The spring newsletter" not in prompt
print(json.dumps({"is_error": False, "structured_output": {"ok": is_clean, "violations": [] if is_clean else violations}}))
"""


class AgentNotes(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.kb, self.copy = self.base / "Notes", self.base / "Notes-ai"
        self.git(self.base, "init", "-q", "-b", "main", str(self.kb))
        self.git(self.kb, "commit", "-q", "--allow-empty", "-m", "Start")
        self.git(self.kb, "worktree", "add", "-q", "-b", "ai", str(self.copy))
        (self.base / "config.json").write_text(json.dumps({"kb": str(self.kb)}))
        judge = self.base / "judge.py"
        judge.write_text(FAKE_JUDGE)
        judge.chmod(judge.stat().st_mode | stat.S_IEXEC)
        self.judge_log = self.base / "judge.log"
        self.transcript = self.base / "transcript.jsonl"
        self.transcript.write_text(json.dumps({"type": "user", "uuid": "u1",
                                               "message": {"role": "user", "content": "Learn newsletters"}}) + "\n")
        self.env = {**os.environ, "KULMINE_CONFIG_HOME": str(self.base), "CLAUDE_PLUGIN_DATA": str(self.base / "plugin"),
                    "KULMINE_JUDGE_COMMAND": str(judge), "FAKE_JUDGE_LOG": str(self.judge_log), "HOME": str(self.base)}
        self.env.pop("CLAUDE_CODE_REMOTE", None)

    def git(self, repository: Path, *arguments: str) -> str:
        identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]
        return subprocess.run(["git", *identity, "-C", str(repository), *arguments], check=True, capture_output=True,
                              text=True).stdout

    def reason(self, tool_name: str, tool_input: dict, tool_response: dict) -> str:
        """The reason the hook blocks the call with, or an empty string. Keeps the reminder in `self.reminder`."""
        event = {"session_id": "s1", "transcript_path": str(self.transcript), "hook_event_name": "PostToolUse",
                 "cwd": str(self.base), "tool_name": tool_name, "tool_input": tool_input, "tool_response": tool_response}
        hook_process = subprocess.run([sys.executable, "-I", str(HOOKS / "check_agent_notes.py")], env=self.env,
                                      input=json.dumps(event), capture_output=True, text=True, check=True)
        answer = json.loads(hook_process.stdout or "{}")
        self.reminder = answer.get("hookSpecificOutput", {}).get("additionalContext", "")
        return answer.get("reason", "")

    def write(self, note: str, markdown: str, folder: Path | None = None) -> str:
        note_file = (folder or self.copy) / note
        note_file.parent.mkdir(parents=True, exist_ok=True)
        note_file.write_text(markdown)
        return self.reason("Write", {"file_path": str(note_file), "content": markdown}, {"type": "create"})

    def commit(self, note: str, markdown: str) -> str:
        """The hook's answer after a script wrote the note and a command committed it."""
        (self.copy / note).parent.mkdir(parents=True, exist_ok=True)
        (self.copy / note).write_text(markdown)
        self.git(self.copy, "add", "-A")
        commit_output = self.git(self.copy, "commit", "-m", f"Update {note}")
        return self.reason("Bash", {"command": f"git -C {self.copy} commit -m 'Update {note}'"}, {"stdout": commit_output})

    def n_of_judge_calls(self) -> int:
        return len(self.judge_log.read_text().splitlines()) if self.judge_log.exists() else 0

    def test_a_long_skill_note_is_sent_back_before_the_model_reads_it(self) -> None:
        self.assertIn(f"at most {agent_notes.MAX_SKILL_NOTE_WORDS}", self.write(NOTE, LONG_NOTE))
        self.assertEqual(self.n_of_judge_calls(), 0)

    def test_a_line_on_one_task_is_sent_back_until_its_words_are_gone(self) -> None:
        one_task_note = SHORT_NOTE + "- The spring newsletter sold 40 tickets.\n"
        self.assertIn("The spring newsletter", self.write(NOTE, one_task_note))
        self.assertIn("The spring newsletter", self.write(NOTE, one_task_note + "- Close with one link.\n"))
        self.assertEqual(self.write(NOTE, SHORT_NOTE), "")
        self.assertEqual(self.n_of_judge_calls(), 1)

    def test_a_note_a_script_wrote_is_checked_when_it_is_committed(self) -> None:
        self.assertIn("write-newsletters", self.commit(NOTE, LONG_NOTE))
        self.assertEqual(self.commit(NOTE, SHORT_NOTE), "")

    def test_the_commit_of_a_checked_note_checks_nothing_again(self) -> None:
        self.write(NOTE, SHORT_NOTE)
        self.assertEqual(self.commit(NOTE, SHORT_NOTE), "")
        self.assertEqual(self.n_of_judge_calls(), 1)

    def test_a_skill_note_without_faults_is_to_be_tried_once_a_turn(self) -> None:
        self.write(NOTE, LONG_NOTE)
        self.assertEqual(self.reminder, "")
        self.write(NOTE, SHORT_NOTE)
        self.assertIn("try it on another task", self.reminder)
        self.write(NOTE, SHORT_NOTE + "- Close with one link.\n")
        self.assertEqual(self.reminder, "")
        self.write("0-resources.md", RESOURCES.format(use="Send to a list."))
        self.assertEqual(self.reminder, "")

    def test_a_long_use_is_sent_back_with_its_resource(self) -> None:
        self.assertIn("Mailer (30)", self.write("0-resources.md", RESOURCES.format(use="word " * 30)))
        self.assertEqual(self.write("0-resources.md", RESOURCES.format(use="Send to a list, free up to 500 people.")), "")
        self.assertEqual(self.n_of_judge_calls(), 0)

    def test_the_users_notes_are_left_alone(self) -> None:
        self.assertEqual(self.write("Diary.md", "The spring newsletter. " * 200), "")
        self.assertEqual(self.write(NOTE, LONG_NOTE, self.kb), "")
        self.assertEqual(self.n_of_judge_calls(), 0)

    def test_the_blocks_on_a_note_end(self) -> None:
        reasons = [self.write(NOTE, LONG_NOTE + "- One more.\n" * n_of_lines) for n_of_lines in range(6)]
        self.assertEqual([bool(reason) for reason in reasons], [True] * 3 + [False] * 3)

    def test_the_judge_of_the_writing_rules_skips_the_agents_notes(self) -> None:
        note = self.copy / NOTE
        note.parent.mkdir(parents=True)
        note.write_text(SHORT_NOTE)
        event = {"session_id": "s1", "transcript_path": str(self.transcript), "hook_event_name": "PostToolUse",
                 "tool_name": "Write", "tool_input": {"file_path": str(note), "content": SHORT_NOTE}}
        subprocess.run([sys.executable, "-I", str(HOOKS.parent / "judge" / "judge_text.py")], input=json.dumps(event),
                       capture_output=True, text=True, check=True, env=self.env)
        self.assertEqual(self.n_of_judge_calls(), 0)

    def test_a_note_with_phases_has_a_limit_for_each_phase(self) -> None:
        self.assertGreater(agent_notes.n_of_words(NOTE_WITH_PHASES), agent_notes.MAX_SKILL_NOTE_WORDS)
        self.assertEqual(self.write(NOTE, NOTE_WITH_PHASES), "")
        self.assertEqual(self.n_of_judge_calls(), 1)

    def faults(self, markdown: str) -> list[str]:
        return agent_notes.measured_faults(markdown, agent_notes.SKILL_NOTE, NOTE, self.copy)

    def test_an_incomplete_phase_is_named(self) -> None:
        faults = self.faults(NOTE_WITH_PHASES.replace("- **Finished when:** a reader repeats it.\n", "", 1))
        self.assertEqual(len(faults), 1)
        self.assertIn('"1. Message" needs six bullets', faults[0])

    def test_a_further_bullet_leaves_a_lost_one_visible(self) -> None:
        decision = "- **The user decides:** the offer.\n"
        without_decisions = NOTE_WITH_PHASES.replace(decision, "")
        self.assertEqual(len(self.faults(without_decisions)), 5)
        phase_break = "## 2. Structure"
        first_phase, later_phases = NOTE_WITH_PHASES.split(phase_break)
        reopens = "- **Reopens:** none.\n"
        later_phases = later_phases.replace(decision, "", 1).replace(reopens, reopens + "- **Note:** one.\n", 1)
        faults = self.faults(first_phase + phase_break + later_phases)
        self.assertEqual(len(faults), 1)
        self.assertIn('"2. Structure" opens with the labels', faults[0])

    def test_a_phase_opens_with_its_questions(self) -> None:
        faults = self.faults(NOTE_WITH_PHASES.replace("who reads it?", "the readers.", 1))
        self.assertEqual(faults, [agent_notes.NO_QUESTION.format(phase="1. Message")])

    def test_a_bullet_can_run_on_the_lines_below_it(self) -> None:
        self.assertEqual(self.faults(NOTE_WITH_PHASES.replace("who reads it?", "the readers:\n  - who are they?")), [])

    def test_a_long_phase_and_a_long_text_outside_the_phases_are_named(self) -> None:
        long_text = "word " * (agent_notes.MAX_WORDS_OUTSIDE_PHASES + 1)
        [phase_fault] = self.faults(f"{NOTE_WITH_PHASES}\n{long_text}\n")
        self.assertIn('"5. Results" has', phase_fault)
        [outside_fault] = self.faults(f"{NOTE_WITH_PHASES}\n## Sources\n\n{long_text}\n")
        self.assertIn("outside its phases", outside_fault)

    def test_a_link_to_a_missing_note_is_named_until_the_note_exists(self) -> None:
        linked = SHORT_NOTE + "- Write the subject line by [[skills/write-copy/SKILL|copywriting]].\n"
        self.assertIn("`skills/write-copy/SKILL`", self.write(NOTE, linked))
        (self.copy / "skills" / "write-copy").mkdir()
        (self.copy / "skills" / "write-copy" / "SKILL.md").write_text(SHORT_NOTE)
        self.assertEqual(self.write(NOTE, linked), "")

    def test_a_skill_note_in_the_old_form_or_outside_its_folder_is_sent_back(self) -> None:
        old_note = "---\nsummary: Know-how on newsletters.\n---\n- Open with the offer.\n"
        self.assertIn("kulmine kb ai skills", self.write("meta-task/newsletters.md", old_note))
        self.assertIn("at the top of the KB", self.write("Marketing/write-newsletters/SKILL.md", SHORT_NOTE))

    def test_a_frontmatter_outside_the_format_is_sent_back(self) -> None:
        for change, words in ((("name: write", "name: Write"), "The `name`"), (("name: write-newsletters\n", ""), "The `name`"),
                              (("Use when writing", "Writes"), "opens with"), (("a newsletter", "a newsletter " * 20), "at most 30 words"),
                              (("---\n- Open", "aliases: [mailing]\n---\n- Open"), "no field `aliases`")):
            with self.subTest(change):
                self.assertIn(words, " ".join(self.faults(SHORT_NOTE.replace(*change))))
        self.assertEqual(self.faults(SHORT_NOTE.replace("---\n- Open", "metadata:\n  aliases: \"mailing\"\n---\n- Open")), [])

    def test_the_users_words_in_a_skill_note_are_left_alone(self) -> None:
        users_note = LONG_NOTE.replace("---\n- Open", "metadata:\n  author: user\n---\n- The spring newsletter.\n- Open")
        self.assertEqual(self.write(NOTE, users_note), "")
        self.assertEqual(self.n_of_judge_calls(), 0)
        self.assertIn("The `name`", self.write(NOTE, users_note.replace("name: write", "name: Write")))

    def test_the_words_counted_are_the_ones_a_reader_sees(self) -> None:
        markdown = ("---\nsummary: x y z\n---\n- See [the guide](https://example.com/a_(b)) and [[Field/Sub/Two words|alias]], "
                    "[[Field/Two words]].\n```bash\nnpm run build\n```\nhttps://example.com\n")
        self.assertEqual(agent_notes.n_of_words(markdown), 7)


if __name__ == "__main__":
    unittest.main()
