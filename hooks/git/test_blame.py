#!/usr/bin/env python3
"""`kulmine blame` on a throwaway repository, with transcripts as Claude Code writes them. Run with
`python3 -I -m unittest discover -s hooks/git`."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_git_hooks import HOOKS, Repository  # noqa: E402

UNKNOWN = "none found on this computer: written by hand, or its transcript is gone"
NOT_FOUND = "(made the commit; the edit was not found)"


class Blame(Repository):
    def setUp(self) -> None:
        super().setUp()
        self.name_session("Shop cart")
        self.ask("Add a discount to the cart, ten per cent")

    def name_session(self, title: str, transcript: Path | None = None) -> None:
        self.record({"type": "custom-title", "customTitle": title}, transcript)

    def ask(self, words: str, transcript: Path | None = None) -> None:
        """Record a message the user typed."""
        self.record({"type": "user", "message": {"role": "user", "content": words}}, transcript)

    def session(self, name: str, title: str, request: str, project: str | None = None) -> Path:
        """The transcript of another session, in the shop's project or in `project`."""
        transcript = (self.projects / project if project else self.transcript.parent) / f"{name}.jsonl"
        self.name_session(title, transcript)
        self.ask(request, transcript)
        return transcript

    def commit(self, title: str, session: str = "s1", is_noted: bool = True) -> str:
        """Commit every change as `session` does, and return the commit as the answer shows it."""
        transcript = self.transcript.with_name(f"{session}.jsonl")
        command = f"git add -A && git commit -qm '{title}'"
        self.call("Bash", transcript, command=command)
        event = self.run_command(command, session)
        self.record({"type": "user", "message": {"content": [{"type": "tool_result", "content": ""}]}}, transcript)
        if is_noted:
            self.run_hook("git/note_commits.py", event)
        return self.shown_commit()

    def shown_commit(self) -> str:
        return self.git("log", "-1", "--abbrev=7", "--date=format-local:%Y-%m-%d", "--format=%h %ad %s")

    def run_blame(self, target: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(HOOKS.parent / "bin" / "kulmine"), "blame", target],
                              capture_output=True, text=True, env=self.env, cwd=self.root)

    def blame(self, target: str) -> list[dict[str, str]]:
        """The entries of the answer, each with its lines and its fields."""
        completed = self.run_blame(target)
        self.assertEqual((completed.returncode, completed.stderr), (0, ""))
        entries = []
        for paragraph in completed.stdout.rstrip("\n").split("\n\n"):
            heading, *fields = paragraph.split("\n")
            entry = {"lines": heading}
            for field in fields:
                name = field[:11].strip() or name
                entry[name] = "\n".join(filter(None, [entry.get(name), field[11:]]))
            entries.append(entry)
        return entries

    def authors(self, file: str = "cart.py") -> dict[str, str]:
        """The session of each entry, by its lines."""
        return {entry["lines"]: entry["session"] for entry in self.blame(file)}

    def test_a_line_leads_to_its_commit_session_and_request(self) -> None:
        self.write("cart.py", "Start\ndiscount = 10\n")
        self.ask("Rename the shop to Corner Shop everywhere")
        commit = self.commit("Cart: add a discount")
        self.assertEqual(self.blame("cart.py:2"), [{
            "lines": "line 2: discount = 10", "commit": commit, "session": "Shop cart",
            "request": "Add a discount to the cart, ten per cent", "reopen": "claude --resume s1"}])

    def test_a_subagents_line_leads_to_the_subagent_and_the_request_before_it_started(self) -> None:
        transcript = self.transcript.with_suffix("") / "subagents" / "workflows" / "run" / "agent-a1.jsonl"
        self.ask("You write the discount", transcript)
        transcript.with_suffix(".meta.json").write_text(json.dumps(
            {"agentType": "general-purpose", "description": "Write the discount"}))
        self.ask("Rename the shop to Corner Shop everywhere")
        self.write("cart.py", "Start\ndiscount = 10\n", transcript=transcript)
        self.commit("Cart: add a discount")
        [entry] = self.blame("cart.py:2")
        self.assertEqual((entry["session"], entry["agent"], entry["request"], entry["reopen"]), (
            "Shop cart", "Write the discount (general-purpose)", "Add a discount to the cart, ten per cent",
            "claude --resume s1"))

    def test_the_session_that_wrote_wins_over_the_one_that_committed(self) -> None:
        self.write("cart.py", "Start\ndiscount = 10\n")
        self.session("s2", "Tidy up", "Commit everything that is left in the shop")
        self.commit("Cart: add a discount", "s2")
        self.assertEqual(self.authors("cart.py:2"), {"line 2: discount = 10": "Shop cart"})

    def test_a_repeated_line_belongs_to_the_edit_that_wrote_the_lines_beside_it(self) -> None:
        coupon = self.session("s2", "Coupons", "Let a customer add a coupon to the cart")
        first, second = "def discount():\n    return total\n", "def coupon():\n    return total\n"
        self.call("Edit", coupon, file_path=str(self.root / "cart.py"), old_string="", new_string=second)
        self.write("cart.py", first)
        (self.root / "cart.py").write_text(first + second)
        self.commit("Cart: discounts and coupons")
        self.assertEqual(self.authors(), {"lines 1-2": "Shop cart", "lines 3-4": "Coupons"})

    def test_of_two_sessions_that_wrote_the_same_line_the_note_tells_the_author(self) -> None:
        coupon = self.session("s2", "Coupons", "Let a customer add a coupon to the cart")
        worktree = self.transcript.with_suffix("") / "subagents" / "agent-a1.jsonl"
        self.write("cart.py", "import math\n")
        for transcript in (coupon, worktree):
            self.call("Write", transcript, file_path=str(self.base / "removed" / "cart.py"), content="import math\n")
        self.commit("Cart: round the total")
        [entry] = self.blame("cart.py")
        self.assertEqual((entry["session"], entry.get("agent")), ("Shop cart", None))

    def test_a_session_that_only_met_the_line_did_not_write_it(self) -> None:
        line, file = "discount = price * rate", str(self.root / "cart.py")
        self.write("cart.py", f"{line}\ntotal = 0\n")
        other = self.session("s2", "Totals", "Where does the cart compute its total?")
        self.call("Bash", other, command=f"grep -n '{line}' cart.py")
        self.call("Edit", other, file_path=file, old_string=f"{line}\ntotal = 0", new_string=f"{line}\ntotal = 1")
        (self.root / "cart.py").write_text(f"{line}\ntotal = 1\n")
        self.commit("Cart: add a discount", is_noted=False)
        self.call("Write", other, at=time.time() + 60, file_path=file, content=f"{line}\ntotal = 0\n")
        self.assertEqual(self.authors("cart.py:1"), {f"line 1: {line}": "Shop cart"})

    def test_an_edit_of_some_words_of_a_line_wrote_it(self) -> None:
        self.write("README.md", "The shop sells bread, and delivers it on Monday.\n")
        self.commit("Describe the shop")
        self.session("s2", "Delivery days", "We deliver on every weekday from now on")
        self.call("Edit", self.transcript.with_name("s2.jsonl"), file_path=str(self.root / "README.md"),
                  old_string="on Monday", new_string="on every day of the week")
        (self.root / "README.md").write_text("The shop sells bread, and delivers it on every day of the week.\n")
        self.commit("Deliver every day")
        self.assertEqual([*self.authors("README.md").values()], ["Delivery days"])
        self.call("Edit", file_path=str(self.root / "README.md"), old_string="bread", new_string="rolls")
        self.commit_by_hand("README.md", "We bake the rolls at night.")
        self.assertEqual([*self.authors("README.md:2").values()], [UNKNOWN])

    def test_a_shell_command_wrote_the_lines_it_holds(self) -> None:
        reader = self.session("s2", "Reading", "Where does the cart return its total?")
        script = "python3 - <<'EOF'\nold = 'x'\nnew = 'discount = price * rate'\nopen('cart.py', 'w').write(new)\nEOF"
        self.call("Bash", command=script)
        self.call("Bash", reader, command="grep -n 'return total' cart.py")
        (self.root / "cart.py").write_text("discount = price * rate\nreturn total\n")
        self.git("commit", "-qam", "Cart: add a discount")
        self.assertEqual(self.authors(), {"line 1": "Shop cart", "line 2": UNKNOWN})

    def test_a_file_under_its_older_name_or_in_a_worktree_since_removed(self) -> None:
        self.write("basket.py", "Start\ndiscount = 10\n")
        self.commit("Cart: add a discount")
        self.git("mv", "basket.py", "checkout.py")
        self.commit("Rename the basket")
        self.assertEqual(self.authors("checkout.py:2"), {"line 2: discount = 10": "Shop cart"})
        removed = self.root / ".claude" / "worktrees" / "gone"
        self.call("Write", file_path=str(removed / "cart.py"), content="coupon = 5\n")
        (self.root / "cart.py").write_text("coupon = 5\n")
        self.git("commit", "-qam", "Cart: add a coupon")
        self.assertEqual(self.authors("cart.py:1"), {"line 1: coupon = 5": "Shop cart"})

    def test_the_same_path_in_another_repository_is_another_file(self) -> None:
        other = self.base / "blog"
        self.git("init", "-q", str(other), folder=self.base)
        self.call("Write", file_path=str(other / "cart.py"), content="discount = 10\n")
        self.commit_by_hand("cart.py", "discount = 10")
        self.assertEqual(self.authors("cart.py:2"), {"line 2: discount = 10": UNKNOWN})

    def test_lines_not_committed_yet_and_files_git_does_not_track(self) -> None:
        self.write("cart.py", "Start\ndiscount = 10\n")
        self.write("caffè.py", "coupon = 5\n")
        for target in ("cart.py:2", "caffè.py:1"):
            [entry] = self.blame(target)
            self.assertEqual((entry["commit"], entry["session"]), ("none yet", "Shop cart"), target)
        self.commit("Cart: discounts and coupons")
        self.assertEqual(self.authors("caffè.py"), {"line 1": "Shop cart"})

    def test_a_whole_file_is_one_entry_per_origin(self) -> None:
        by_hand = self.shown_commit()
        self.write("cart.py", "Start\nimport math\n\n\ndiscount = 10\n")
        discount = self.commit("Cart: add a discount")
        self.write("cart.py", "Start\nimport math\ncoupon = 5\n\ndiscount = 10\n")
        coupon = self.commit("Cart: add a coupon")
        self.assertEqual([(entry["lines"], entry["commit"]) for entry in self.blame("cart.py")],
                         [("line 1", by_hand), ("lines 2, 4-5", discount), ("line 3", coupon)])

    def test_a_long_line_is_cut(self) -> None:
        self.write("README.md", "The shop sells bread. " * 20)
        self.assertEqual([*self.authors("README.md:1")], ["line 1: " + "The shop sells bread. " * 7 + "The…"])

    def test_without_an_edit_the_session_that_committed_is_named_as_such(self) -> None:
        (self.root / "cart.py").write_text("generated = 1\n")
        self.commit("Cart: generate the prices")
        self.assertEqual(self.authors(), {"line 1": f"Shop cart {NOT_FOUND}"})
        (self.root / "cart.py").write_text("generated = 2\n")
        self.commit("Cart: the user’s prices, \"rounded\"", is_noted=False)
        self.assertEqual(self.authors(), {"line 1": f"Shop cart {NOT_FOUND}"})

    def test_a_cloud_commit_leads_to_its_session_on_the_web(self) -> None:
        (self.root / "cart.py").write_text("discount = 10\n")
        self.git("commit", "-qam", "Cart: add a discount",
                 "-m", "Claude-Session: https://claude.ai/code/session_01AbCdEf")
        [entry] = self.blame("cart.py")
        self.assertEqual((entry["session"], entry["reopen"]), (
            "https://claude.ai/code/session_01AbCdEf", "claude --teleport session_01AbCdEf"))

    def test_a_line_by_hand_and_a_session_whose_transcript_is_gone(self) -> None:
        self.write("cart.py", "discount = 10\n")
        self.commit("Cart: add a discount")
        self.commit_by_hand("cart.py", "tax = 22")
        self.assertEqual(self.authors("cart.py:2"), {"line 2: tax = 22": UNKNOWN})
        self.transcript.unlink()
        self.assertEqual(self.authors("cart.py:1"), {"line 1: discount = 10": "s1 (its transcript is gone)"})

    def test_a_line_committed_by_hand_right_before_the_session_wrote_the_file(self) -> None:
        self.commit_by_hand("cart.py", "tax = 22")
        self.write("cart.py", "Start\ntax = 22\ndiscount = 10\n", at=time.time())
        self.commit("Cart: add a discount")
        self.assertEqual(self.authors(), {"line 1": UNKNOWN, "line 2": UNKNOWN, "line 3": "Shop cart"})

    def test_a_noted_session_of_another_project(self) -> None:
        elsewhere = self.session("s2", "Blog", "Fix the shop too, while you are at it", project="-Users-ada-blog")
        self.call("Write", elsewhere, file_path=str(self.root / "cart.py"), content="discount = 10\n")
        (self.root / "cart.py").write_text("discount = 10\n")
        self.bash("git commit -qam 'Cart: add a discount'", session="s2")
        self.assertEqual(self.authors(), {"line 1": "Blog"})

    def test_the_request_is_in_the_users_own_words(self) -> None:
        request = "Add a discount to the cart, ten per cent"
        for typed, shown in (
                ("sì, vai", f"{request}\nsì, vai"),
                ("<system-reminder>It is Monday.</system-reminder>", request),
                ("<command-name>/model</command-name>\n<command-message>model</command-message>\n"
                 "<command-args>opus</command-args>", request),
                ("<command-name>/goal</command-name>\n<command-message>goal</command-message>\n"
                 "<command-args>Every price is rounded up</command-args>", "/goal Every price is rounded up"),
                ("<!-- reply 3 --> Keep the discount under the total", "Keep the discount under the total"),
                ("<command-message>shop:price</command-message>\n<command-name>/shop:price</command-name>\n"
                 "<command-args>round every price up</command-args>", "/shop:price round every price up"),
                ("Round every price up. " * 20, "Round every price up. " * 7 + "Round…")):
            transcript = self.session("s2", "Prices", request)
            self.ask(typed, transcript)
            self.call("Write", transcript, file_path=str(self.root / "cart.py"), content=f"price = {len(typed)}\n")
            (self.root / "cart.py").write_text(f"price = {len(typed)}\n")
            self.assertEqual(self.blame("cart.py")[0]["request"], shown)
            transcript.unlink()

    def test_entries_it_cannot_read_are_skipped(self) -> None:
        self.write("cart.py", "discount = 10\n")
        call = json.loads(self.transcript.read_text(encoding="utf-8").split("\n")[2])["message"]
        broken = self.transcript.with_name("s0.jsonl")
        for entry in ({"type": "api-request-blob", "message": call}, {"type": "assistant", "message": "tool_use cart.py"},
                      {"type": "assistant", "message": {"content": ["cart.py", {"type": "tool_use"}]}},
                      {"type": "user", "message": None}):
            self.record(entry, broken)
        self.call("MultiEdit", broken, file_path=str(self.root / "cart.py"), edits="discount = 10")
        with broken.open("a", encoding="utf-8") as entries:
            entries.write('{"type": "assistant", "message": {"content": [{"type": "tool_use", "cart.py\n[]\n')
        self.assertEqual(self.authors(), {"line 1": "Shop cart"})

    @unittest.skipUnless(hasattr(os.stat_result, "st_birthtime"), "the system does not tell when a file was created")
    def test_a_fork_does_not_take_the_lines_of_the_original(self) -> None:
        self.write("cart.py", "discount = 10\n")
        fork = self.transcript.with_name("s0.jsonl")
        fork.write_bytes(self.transcript.read_bytes())
        self.name_session("Shop cart (fork)", fork)
        self.assertEqual(self.authors(), {"line 1": "Shop cart"})

    def test_a_failing_git_blame_is_no_uncommitted_file(self) -> None:
        self.git("config", "blame.ignoreRevsFile", ".git-blame-ignore-revs")
        completed = self.run_blame("cart.py")
        self.assertEqual((completed.returncode, completed.stdout), (1, ""))
        self.assertIn("`git blame` fails on cart.py", completed.stderr)

    def test_a_wrong_target_says_what_is_wrong(self) -> None:
        (self.base / "loose.py").write_text("")
        for target, message in (("gone.py:3", "no file gone.py"), ("cart.py:9", "cart.py has 1 lines"),
                                ("../loose.py", "../loose.py is outside a git repository")):
            completed = self.run_blame(target)
            self.assertEqual((completed.returncode, completed.stdout), (2, ""))
            self.assertIn(message, completed.stderr)


if __name__ == "__main__":
    unittest.main()
