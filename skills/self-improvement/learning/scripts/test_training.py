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
steps = []
if "Study" in message:
    for id, group in (("oven", "best"), ("stall", "ordinary")):
        steps.append({"type": "tool_use", "name": "WebFetch", "input": {"url": f"https://{id}.test"}})
        (project / "works" / id).mkdir(parents=True)
        (project / "works" / id / "d00.jpg").write_text(id)
    works = [{"id": id, "url": f"https://{id}.test", "name": id, "group": group, "found_in": "a prize"}
             for id, group in (("oven", "best"), ("stall", "ordinary"))]
    (project / "works.json").write_text(json.dumps(works))
    (project / "note.md").write_text("Ovens in sight.")
    say(type="assistant", message={"content": steps[: 1 if os.environ.get("UNSEEN") else 2]})
if "Improve" in message:
    skill = project / "kb/skills/selling-bread/SKILL.md"
    given = sorted(str(file.relative_to(project)) for file in project.rglob("*") if file.is_file())
    version = os.environ.get("VERSION", "one")
    skill.write_text("---\nname: changed\n---\nSee [ovens](../../baking/ovens.html) "
                     f"and [{version}](../../baking/{version}.md).")
    (project / f"kb/baking/{version}.md").write_text("# " + version)
    given += sys.argv[sys.argv.index("--disallowedTools") + 1].split(",")
    say(type="result", result=" ".join(given), total_cost_usd=1, duration_ms=60000)
    sys.exit()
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
        self.write("skills/selling-bread/training/training.json", json.dumps({"result": "index.html", "judges": 2, "wins_needed": 1,
            "research": {"best": 1, "ordinary": 1, "evidence": ["d00.jpg"]}}))
        self.write("skills/selling-bread/training/research.md", "Study {field}: {best} and {ordinary}.")
        self.write("skills/selling-bread/training/write.md", "Improve the skill.")
        self.write("skills/selling-bread/training/prompt.md", "---\nid: a\n---\nBuild a shop.\n\n{brief}")
        self.write("skills/selling-bread/training/judge.md", "Compare.\n\n{brief}")
        self.write("skills/selling-bread/training/cases/bakery/brief.md", "---\nid: b\nfield: bakeries\n---\nForno, a bakery.")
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

    def prepare(self) -> None:
        self.run_command("research")
        self.run_command("write")

    def test_the_writer_gets_the_studies_and_starts_every_version_from_the_same_skill(self) -> None:
        with self.assertRaises(SystemExit):
            self.run_command("write")
        self.run_command("research")
        self.assertIn("0 fields to study", self.run_command("research"))
        given = self.run_command("write")
        self.assertIn("research/bakery/note.md", given)
        self.assertNotIn("brief.md", given)
        self.assertIn("WebSearch", given)
        self.assertNotIn("diary", given)
        self.assertNotIn("last-round.md", given)
        versions = self.folder / ".rounds/1/versions"
        skill = (versions / "1/skills/selling-bread/SKILL.md").read_text()
        self.assertTrue(skill.startswith("---\nname: selling-bread\n---\n"))
        self.assertIn("](../../baking/one.md)", skill)
        with mock.patch.dict(os.environ, {"VERSION": "two"}):
            self.assertNotIn("one.md", self.run_command("write"))
        self.assertTrue((versions / "1/baking/one.md").is_file())
        self.assertFalse((versions / "2/baking/one.md").exists())
        self.assertFalse((self.kb / "baking/one.md").exists())

    def test_a_study_of_a_work_the_agent_never_opened_fails(self) -> None:
        with mock.patch.dict(os.environ, {"UNSEEN": "1"}), self.assertRaises(SystemExit):
            self.run_command("research")
        self.assertFalse((self.folder / ".rounds/1/preparation.json").exists())

    def test_a_round_goes_from_the_cases_to_the_choice_of_the_user(self) -> None:
        with self.assertRaises(SystemExit):
            self.run_command("build")
        self.prepare()
        (self.folder / ".rounds/1/versions/1/baking/one.md").write_text("Corrected by the user.")
        self.run_command("build")
        self.assertTrue(self.record()["arms"]["with"]["is_edited_by_hand"])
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
        self.write("skills/selling-bread/training/cases/florist/brief.md", "---\nfield: florists\n---\nFiori, a florist.")
        self.assertIn("0 results to build", self.run_command("build"))
        self.run_command("page")
        self.assertTrue((self.page.with_suffix(".files") / "rounds/1/cases/bakery/img/bread.jpg").is_file())
        self.assertIn("Ovens in sight.", self.page.read_text())
        self.assertTrue((self.page.with_suffix(".files") / "rounds/1/sites/bakery/a/index.html").is_file())
        with self.assertRaises(SystemExit):
            self.run_command("verdict")
        with_skill = next(name for name, site in sites.items() if site["arm"] == "with")
        with mock.patch.object(training, "choices_on_page", return_value={"bakery": with_skill}):
            self.assertIn("it won", self.run_command("verdict"))
        self.assertEqual(self.record()["outcome"], "won")
        self.assertFalse(self.record()["is_accepted_by_user"])
        self.assertEqual((self.kb / "baking/one.md").read_text(), "Corrected by the user.")
        self.assertIn("(../../baking/one.md)", (self.kb / "skills/selling-bread/SKILL.md").read_text())
        self.write("skills/selling-bread/SKILL.md", "---\nid: note-in-the-kb\n---\nThe skill in use.")
        with mock.patch.object(training, "choices_on_page", return_value={"bakery": "equal"}):
            self.assertIn("it lost", self.run_command("verdict"))
            self.assertIn("The skill in use.", (self.kb / "skills/selling-bread/SKILL.md").read_text())
            self.assertIn("accepted it as a win", self.run_command("verdict", "--accept"))
        self.assertEqual((self.record()["outcome"], self.record()["wins_needed"]), ("won", 1))
        self.assertTrue(self.record()["is_accepted_by_user"])
        self.assertIn("id: note-in-the-kb", (self.kb / "skills/selling-bread/SKILL.md").read_text())
        self.assertIn("(../../baking/one.md)", (self.kb / "skills/selling-bread/SKILL.md").read_text())
        self.run_command("research")
        self.assertIn("last-round.md", self.run_command("write"))

    def test_a_text_or_a_connector_of_another_session_stops_the_round_before_a_result(self) -> None:
        self.prepare()
        for variable, sign in (("LEAK", "I liked the other shop"), ("SERVER", "mail")):
            with self.subTest(variable), mock.patch.dict(os.environ, {variable: "1"}), self.assertRaises(SystemExit) as stopped:
                self.run_command("build")
            self.assertIn(sign, str(stopped.exception))
        self.assertEqual(list(self.folder.glob(".rounds/1/sites/*")), [])


if __name__ == "__main__":
    unittest.main()
