"""A round of training with a stand-in for Claude Code. Run with `python3 -m unittest`."""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import training  # noqa: E402

# Writes the transcript Claude Code would, then a page that tells whether the agent had the skill. LEAK adds a text of the
# session that started it, SERVER a connector.
STAND_IN = r'''#!/usr/bin/env python3
import json, os, re, sys
from pathlib import Path
message, project = sys.stdin.read(), Path.cwd()
plugin = sys.argv[sys.argv.index("--plugin-dir") + 1] if "--plugin-dir" in sys.argv else None
sessions = Path(os.environ["HOME"]) / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(project))
sessions.mkdir(parents=True)
entries = [{"type": "user", "message": {"content": message}}, {"type": "attachment", "attachment": {"type": "date", "date": "today"}}]
if plugin:
    skill = next(Path(plugin).glob("skills/*/SKILL.md")).read_text().split("---\n")[-1]
    entries.append({"type": "user", "message": {"content": [{"type": "text", "text": skill}]}})
if os.environ.get("LEAK"):
    entries.append({"type": "attachment", "attachment": {"type": "queued_command", "prompt": "I liked the other shop"}})
(sessions / "a.jsonl").write_text("\n".join(map(json.dumps, entries)))
say = lambda **event: print(json.dumps(event), flush=True)
servers = [{"name": "mail"}] if os.environ.get("SERVER") else []
say(type="system", subtype="init", mcp_servers=servers, plugins=[{"path": plugin, "source": "kb@inline"}] if plugin else [])
say(type="assistant", message={"content": [{"type": "text", "text": "ok"}]})
if "Build" in message:
    (project / "index.html").write_text("<title>Shop</title>" + ("with" if plugin else "without"))
best = "X" if (project / "X").is_dir() else None
opinion = {"structured_output": {"best": best, "why": "X is clear."}} if best else {}
say(type="result", result="done", total_cost_usd=1, duration_ms=60000, **opinion)
'''


class Rounds(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        base = Path(folder.name).resolve()
        stand_in = base / "claude"
        stand_in.write_text(STAND_IN)
        stand_in.chmod(stand_in.stat().st_mode | stat.S_IXUSR)
        self.kb = base / "Notes"
        self.folder = self.kb / "skills" / "selling-bread" / "training"
        self.write("skills/selling-bread/training/candidate.md",
                   "---\nname: selling-bread\n---\nSee [ovens](../../../baking/ovens.html) and [[baking/Flour|flour]].")
        self.write("skills/selling-bread/training/training.json", json.dumps({"result": "index.html", "judges": 2, "wins_needed": 1}))
        self.write("skills/selling-bread/training/prompt.md", "---\nid: a\n---\nBuild a shop.\n\n{brief}")
        self.write("skills/selling-bread/training/judge.md", "Compare.\n\n{brief}")
        self.write("skills/selling-bread/training/cases/bakery/brief.md", "---\nid: b\n---\nForno, a bakery.")
        self.write("skills/selling-bread/training/cases/bakery/img/bread.jpg", "bread")
        self.write("baking/ovens.html", '<title>Ovens</title><img src="oven.svg"><a href="../diary.md">diary</a>')
        self.write("baking/oven.svg", "<svg/>")
        self.write("baking/Flour.md", "# Flour\n[[diary]]")
        self.write("diary.md", "The user prefers white shops.")
        for patch in (mock.patch.object(training, "CLAUDE", str(stand_in)), mock.patch.object(training, "WORKPLACES", base / "work"),
                      mock.patch.object(training, "CLAUDE_FOLDER", base / "home" / ".claude"),
                      mock.patch.object(training, "page_of", lambda _: base / "pages" / "selling-bread.html"),
                      mock.patch.dict(os.environ, {"HOME": str(base / "home")})):
            patch.start()
            self.addCleanup(patch.stop)
        (base / "pages").mkdir()
        self.page = base / "pages" / "selling-bread.html"

    def write(self, path: str, text: str) -> None:
        file = self.kb / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def run_command(self, name: str, *options: str) -> str:
        printed = io.StringIO()
        with mock.patch.object(sys, "argv", ["training.py", name, str(self.folder), *options]), contextlib.redirect_stdout(printed):
            training.main()
        return printed.getvalue()

    def record(self) -> dict:
        return json.loads((self.folder / ".rounds" / "1" / "round.json").read_text(encoding="utf-8"))

    def test_the_black_box_holds_the_skill_and_the_notes_it_links_and_no_other(self) -> None:
        box = self.folder / "box"
        training.pack_black_box(self.kb, self.folder / "candidate.md", "selling-bread", box)
        files = {str(file.relative_to(box)) for file in box.rglob("*") if file.is_file()}
        self.assertEqual(files, {".claude-plugin/plugin.json", "skills/selling-bread/SKILL.md",
                                 "baking/ovens.html", "baking/oven.svg", "baking/Flour.md"})
        self.assertIn("(../../baking/ovens.html)", (box / "skills/selling-bread/SKILL.md").read_text())

    def test_a_round_goes_from_the_cases_to_the_choice_of_the_user(self) -> None:
        self.run_command("build", "--origin", "A study of ovens.")
        sites = self.record()["cases"]["bakery"]["sites"]
        self.assertEqual({site["arm"] for site in sites.values()}, {"with", "without"})
        for name, site in sites.items():
            built = self.folder / ".rounds" / "1" / "sites" / "bakery" / name
            self.assertTrue((built / "index.html").read_text().endswith(f">{site['arm']}"))
            self.assertTrue((built / "img" / "bread.jpg").is_file())
        self.assertIn("0 results to build", self.run_command("build"))
        self.run_command("judge")
        reasons_by_site = {opinion["best"]: opinion["why"] for opinion in self.record()["opinions"]["bakery"]}
        self.assertEqual(reasons_by_site, {"a": "A is clear.", "b": "B is clear."})
        shutil.rmtree(self.folder / "cases" / "bakery")
        self.write("skills/selling-bread/training/cases/florist/brief.md", "Fiori, a florist.")
        self.assertIn("0 results to build", self.run_command("build"))
        self.run_command("page")
        self.assertTrue((self.page.with_suffix(".files") / "rounds/1/cases/bakery/img/bread.jpg").is_file())
        self.assertIn("A study of ovens.", self.page.read_text())
        self.assertTrue((self.page.with_suffix(".files") / "rounds/1/sites/bakery/a/index.html").is_file())
        with self.assertRaises(SystemExit):
            self.run_command("verdict")
        with_skill = next(name for name, site in sites.items() if site["arm"] == "with")
        with mock.patch.object(training, "choices_on_page", return_value={"bakery": with_skill}):
            self.assertIn("it won", self.run_command("verdict"))
        self.assertEqual(self.record()["outcome"], "won")

    def test_a_text_or_a_connector_of_another_session_stops_the_round_before_a_result(self) -> None:
        for variable, sign in (("LEAK", "I liked the other shop"), ("SERVER", "mail")):
            with self.subTest(variable), mock.patch.dict(os.environ, {variable: "1"}), self.assertRaises(SystemExit) as stopped:
                self.run_command("build", "--origin", "A study.")
            self.assertIn(sign, str(stopped.exception))
        self.assertEqual(list(self.folder.glob(".rounds/1/sites/*")), [])


if __name__ == "__main__":
    unittest.main()
