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

UNKNOWN = "none found on this computer: written by hand or on another computer, or its transcript is gone"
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
        event = self.run_command(f"git add -A && git commit -qm '{title}'", session)
        if is_noted:
            self.run_hook("git/note_commits.py", event)
        return self.shown_commit()

    def shown_commit(self) -> str:
        return self.git("log", "-1", "--abbrev=7", "--date=format-local:%Y-%m-%d", "--format=%h %ad %s")

    def run_blame(self, target: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(HOOKS.parent / "bin" / "kulmine"), "blame", target],
                              capture_output=True, text=True, env={**self.env, "PWD": str(self.root)}, cwd=self.root)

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
        first, second = "def discount():\n    return round(total, 2)\n", "def coupon():\n    return round(total, 2)\n"
        for transcript, function in ((self.transcript, first), (coupon, second)):
            self.call("Edit", transcript, file_path=str(self.root / "cart.py"), old_string="", new_string=function)
        (self.root / "cart.py").write_text(first + second)
        self.commit("Cart: discounts and coupons")
        self.assertEqual(self.authors(), {"lines 1-2": "Shop cart", "lines 3-4": "Coupons"})

    def test_a_line_removed_and_added_again_belongs_to_the_last_edit(self) -> None:
        line = "discount = price * rate"
        for transcript in (self.transcript, self.session("s2", "Discounts", "Bring the discount back into the cart")):
            self.call("Edit", transcript, file_path=str(self.root / "cart.py"), old_string="Start",
                      new_string=f"Start\n{line}")
        self.commit_by_hand("cart.py", line)
        self.assertEqual(self.authors("cart.py:2"), {f"line 2: {line}": "Discounts"})

    def test_an_edit_since_the_files_previous_commit_comes_before_an_older_one(self) -> None:
        discount_line = "discount = price * rate"
        self.call("Edit", at=time.time() - 120, file_path=str(self.root / "cart.py"), old_string="Start",
                  new_string=f"Start\n{discount_line}")
        self.call("Bash", self.session("s2", "Discounts", "Bring the discount back into the cart"),
                  command=f"echo '{discount_line}' >> cart.py")
        (self.root / "cart.py").write_text(f"Start\n{discount_line}\n")
        self.assertEqual(self.authors("cart.py:2"), {f"line 2: {discount_line}": "Discounts"})
        self.git("commit", "-qam", "Cart: bring the discount back")
        self.assertEqual(self.authors("cart.py:2"), {f"line 2: {discount_line}": "Discounts"})

    def test_a_bracket_beside_a_short_line_proves_no_older_edit(self) -> None:
        self.call("Edit", at=time.time() - 120, file_path=str(self.root / "cart.py"), old_string="Start",
                  new_string="[\n    bread,\n    milk,\n]")
        self.session("s2", "Cakes", "Sell cakes too")
        (self.root / "cart.py").write_text("Start\n[\n    bread,\n    cakes,\n]\n")
        self.commit("Cart: sell cakes", "s2")
        self.assertEqual(self.authors("cart.py:3"), {"line 3: bread,": f"Cakes {NOT_FOUND}"})

    def test_of_the_agents_that_wrote_the_same_line_the_note_tells_the_author(self) -> None:
        coupon = self.session("s2", "Coupons", "Let a customer add a coupon to the cart")
        subagent = self.transcript.with_suffix("") / "subagents" / "agent-a1.jsonl"
        for transcript in (coupon, subagent):
            self.call("Write", transcript, file_path=str(self.base / "removed" / "cart.py"), content="import math\n")
        self.write("cart.py", "import math\n")
        self.commit("Cart: round the total")
        for note, agent in (("Session: s1", None), ("Session: s1\nAgent: a2", "agent-a1")):
            self.git("notes", "--ref=kulmine", "add", "-f", "-m", note)
            [entry] = self.blame("cart.py")
            self.assertEqual((entry["session"], entry.get("agent")), ("Shop cart", agent))

    def test_a_session_that_only_met_the_line_did_not_write_it(self) -> None:
        line, file = "discount = price * rate", str(self.root / "cart.py")
        self.write("cart.py", f"{line}\ntotal = 0\n")
        other = self.session("s2", "Totals", "Where does the cart compute its total?")
        self.call("Bash", other, command=f"grep -n '{line}' cart.py")
        self.call("Edit", other, file_path=file, old_string=f"{line}\ntotal = 0", new_string=f"{line}\ntotal = 1")
        (self.root / "cart.py").write_text(f"{line}\ntotal = 1\n")
        self.commit("Cart: add a discount", is_noted=False)
        self.call("Edit", other, at=time.time() + 60, file_path=file, old_string="total = 1",
                  new_string=f"{line}\ntotal = 1")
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

    def test_the_recorded_patch_tells_the_lines_an_edit_changed(self) -> None:
        discount, tax = "discount = price * 0.10", "tax = price * rate + 1"
        sales, file = self.session("s2", "Sales", "Raise the discount to fifteen per cent"), str(self.root / "cart.py")
        self.call("Write", at=time.time() - 30, file_path=file, content=f"{discount}\n{tax}\n")
        (self.root / "cart.py").write_text(f"{discount}\n{tax}\n")
        self.commit("Cart: add a discount and the tax")
        for old_text, new_text, patch in (
                ("0.10", "0.15", [f"-{discount}", "+discount = price * 0.15", f" {tax}"]),
                ("tax", "if rate:\n    tax", [f"-{tax}", "+if rate:", f"+    {tax}"])):
            tool_use_id = self.call("Edit", sales, file_path=file, old_string=old_text, new_string=new_text)
            self.finish(tool_use_id, sales, toolUseResult={"filePath": file, "structuredPatch": [{"lines": patch}]})
        (self.root / "cart.py").write_text(f"discount = price * 0.15\nif rate:\n    {tax}\n")
        self.commit("Leftovers")
        self.assertEqual(self.authors(), {"lines 1-2": "Sales", "line 3": "Shop cart"})

    def test_a_session_that_wrote_the_whole_file_again_wrote_the_lines_it_changed(self) -> None:
        self.write("cart.py", "discount = price * rate\n\ntax = 22\n")
        taxes, file = self.session("s2", "Taxes", "Lower the tax to twenty per cent"), str(self.root / "cart.py")
        cart_text = "discount = price * rate\n\ntax = 20\n"
        tool_use_id = self.call("Write", taxes, file_path=file, content=cart_text)
        (self.root / "cart.py").write_text(cart_text)
        self.git("commit", "-qam", "Cart: lower the tax")
        session_by_lines = {"lines 1-2": "Shop cart", "line 3": "Taxes"}
        self.assertEqual(self.authors(), session_by_lines)
        self.finish(tool_use_id, taxes, toolUseResult={"type": "update", "filePath": file, "structuredPatch": [
            {"lines": [" discount = price * rate", " ", "-tax = 22", "+tax = 20"]}]})
        self.assertEqual(self.authors(), session_by_lines)

    def test_a_shell_command_wrote_the_lines_it_holds(self) -> None:
        reader = self.session("s2", "Reading", "Where does the cart compute its total?")
        self.call("Bash", command="python3 -c \"open('cart.py', 'w').write('label = \\\"ten per cent\\\" * rate')\"")
        self.call("Bash", command="cat >> cart.py <<'EOF'\nprint(\"Ten per cent off\\n\")\nEOF")
        for command in ("grep -n 'total = price - discount' cart.py",
                        "python3 -c \"assert 'total = price - discount' in open('cart.py').read()\""):
            self.call("Bash", reader, command=command)
        (self.root / "cart.py").write_text(
            "label = \"ten per cent\" * rate\nprint(\"Ten per cent off\\n\")\ntotal = price - discount\n")
        self.git("commit", "-qam", "Cart: add a discount")
        self.assertEqual(self.authors(), {"lines 1-2": "Shop cart", "line 3": UNKNOWN})

    def test_a_short_line_by_hand_equal_to_one_of_a_session(self) -> None:
        self.write("cart.py", "def total():\n    return price\n")
        self.commit("Cart: add the total")
        self.commit_by_hand("cart.py", "\ndef rounded():\n    return price")
        self.assertEqual(self.authors(), {"lines 1-2": "Shop cart", "lines 3-5": UNKNOWN})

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
        self.assertEqual([*self.authors("README.md:1")], [
            "line 1: " + "The shop sells bread. " * 8 + "The shop sells bread.…"])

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

    def test_a_session_of_another_project(self) -> None:
        blog = self.session("s2", "Blog", "Fix the shop too, while you are at it", project="-Users-ada-blog")
        self.call("Write", blog, file_path=str(self.root / "cart.py"), content="discount = 10\n")
        (self.root / "cart.py").write_text("discount = 10\n")
        self.git("commit", "-qam", "Cart: add a discount")
        self.assertEqual(self.authors(), {"line 1": "Blog"})
        for file in ("cart.py", '"$PWD/cart.py"', "$OLDPWD/cart.py"):
            self.call("Bash", blog, cwd=self.base, command=f"cd / && echo 'total = price - discount' >> {file}")
        self.commit_by_hand("cart.py", "total = price - discount")
        self.assertEqual(self.authors(), {"line 1": "Blog", "line 2": UNKNOWN})
        # A path in a folder that is gone counts only for a session the note ties to this repository.
        self.call("Write", blog, file_path=str(self.base / "removed" / "tax.py"), content="tax = 22\n")
        self.commit_by_hand("tax.py", "tax = 22")
        self.assertEqual(self.authors("tax.py"), {"line 1": UNKNOWN})
        self.git("notes", "--ref=kulmine", "add", "-m", "Session: s2")
        self.assertEqual(self.authors("tax.py"), {"line 1": "Blog"})

    def test_a_commit_by_hand_with_a_title_like_the_one_of_a_session(self) -> None:
        blog = self.base / "blog"
        self.git("init", "-q", str(blog), folder=self.base)
        drafts = self.session("s2", "Blog", "Publish the drafts of the blog", project="-Users-ada-blog")
        self.call("Bash", drafts, cwd=blog, command="git add -A && git commit -m 'Round the prices'")
        self.call("Bash", command="git commit -am 'Cart: Round the prices of the lamps'")
        self.call("Bash", at=time.time() - 3600, command="git commit -am 'Round the prices'")
        self.commit_by_hand("cart.py", "Round the prices")
        self.assertEqual(self.authors("cart.py:2"), {"line 2: Round the prices": UNKNOWN})
        self.call("Bash", drafts, time.time() - 5, blog, command=f"cd {self.root} && git commit -am 'Round the prices'")
        self.assertEqual(self.authors("cart.py:2"), {"line 2: Round the prices": f"Blog {NOT_FOUND}"})

    def test_a_commit_made_where_the_repository_was_before(self) -> None:
        blog = self.session("s2", "Blog", "Round the prices of the shop too", project="-Users-ada-blog")
        for title in ("Initial commit", "Round the prices of the lamps"):
            self.call("Bash", blog, cwd=self.base, command=f"cd {self.base}/older-shop && git commit -am '{title}'")
            self.commit_by_hand("cart.py", title)
        # A session goes on after its commit, which can end in the second after the call.
        self.ask("Thanks", blog)
        self.assertEqual(self.authors(), {"line 1": UNKNOWN, "line 2": UNKNOWN, "line 3": f"Blog {NOT_FOUND}"})

    def test_every_way_of_giving_the_title_leads_to_the_session_that_committed(self) -> None:
        for title, arguments in (("wip", "-am wip --quiet"), ("Tidy", "-qa --message=Tidy"),
                                 ("Two lines", "-qam 'Two\nlines'"), ("First", "-qa -m First -m 'The body.'"),
                                 ("In a heredoc", "-qa -F - <<'EOF'\nIn a heredoc\n\nThe body.\nEOF")):
            (self.root / "cart.py").write_text(f"title = {title}\n")
            self.run_command(f"git commit {arguments}")
            self.assertEqual(self.git("log", "-1", "--format=%s"), title)
            self.assertEqual(self.authors(), {"line 1": f"Shop cart {NOT_FOUND}"}, title)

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
                ("Put the <price-tag>total</price-tag> under the discount",
                 "Put the <price-tag>total</price-tag> under the discount"),
                ("<command-message>shop:price</command-message>\n<command-name>/shop:price</command-name>\n"
                 "<command-args>round every price up</command-args>", "/shop:price round every price up"),
                ("Round every price up. " * 20, "Round every price up. " * 8 + "Round every price up.…")):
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
