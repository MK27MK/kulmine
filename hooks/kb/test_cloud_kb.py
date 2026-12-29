#!/usr/bin/env python3
"""The KB in cloud sessions, and the agent's branch between them and the user's computer: each test runs the hooks as
Claude Code does, on repositories in a temporary folder. Run with `python3 -I -m unittest discover -s hooks/kb`."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent
KULMINE = HOOKS.parents[1] / "bin" / "kulmine"


class CloudKb(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.github = self.base / "github" / "owner"
        for name in ("Notes", "project"):
            self.git(self.base, "init", "-q", "--bare", "-b", "main", str(self.github / f"{name}.git"))
        self.git(self.github / "Notes.git", "config", "uploadpack.allowFilter", "true")
        self.laptop = self.base / "laptop" / "kbs" / "Notes"
        self.commit(self.laptop, {"Svelte/Runes.md": "Svelte runes replace stores.", "Svelte/diagram.png": "pixels",
                                  "Health/Svelte runes.md": "Private.", "Diary.md": "Private runes of svelte.",
                                  ".kulmine/excluded.json": '{"folders": ["Health", "Diary.md"]}'}, "Notes")
        self.git(self.laptop, "remote", "add", "origin", str(self.github / "Notes.git"))
        self.git(self.laptop, "push", "-q", "-u", "origin", "main")

    def environment(self, home: Path) -> dict:
        kept = {name: setting for name, setting in os.environ.items()
                if not name.startswith(("KULMINE_", "XDG_", "CLAUDE", "GIT_"))}
        return {**kept, "HOME": str(home), "KULMINE_CACHE": str(home / "cache"), "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"url.file://{self.base}/github/.insteadOf",
                "GIT_CONFIG_VALUE_0": "https://github.com/"}

    def git(self, repository: Path, *arguments: str) -> str:
        identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]
        return subprocess.run(["git", *identity, "-C", str(repository), *arguments], check=True, capture_output=True,
                              text=True, env=self.environment(self.base)).stdout.strip()

    def commit(self, repository: Path, text_by_path: dict, subject: str) -> None:
        if not (repository / ".git").exists():
            repository.mkdir(parents=True)
            self.git(repository, "init", "-q", "-b", "main")
        for path, text in text_by_path.items():
            (repository / path).parent.mkdir(parents=True, exist_ok=True)
            (repository / path).write_text(text)
        self.git(repository, "add", "-A", "--sparse")
        self.git(repository, "commit", "-q", "-m", subject)

    def cloud_session(self, name: str, repository: str = "owner/Notes") -> dict:
        """The environment of a new cloud session on the project."""
        home = self.base / name
        project = home / "project"
        self.commit(project, {".kulmine/config.json": json.dumps({"kb": {"repository": repository}})}, "Config")
        self.git(project, "remote", "add", "origin", str(self.github / "project.git"))
        return {**self.environment(home), "CLAUDE_CODE_REMOTE": "true", "CLAUDE_PROJECT_DIR": str(project)}

    def laptop_session(self) -> dict:
        home = self.base / "laptop"
        config = home / ".config" / "kulmine" / "config.json"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(json.dumps({"kb": str(self.laptop)}))
        return self.environment(home)

    def run_hook(self, script: str, env: dict, **payload) -> dict:
        completed = subprocess.run([sys.executable, "-I", str(HOOKS / script)], input=json.dumps(payload), env=env,
                                   capture_output=True, text=True, check=True)
        return json.loads(completed.stdout) if completed.stdout else {}

    def run_kb(self, env: dict, *arguments: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(KULMINE), "kb", *arguments], env=env, capture_output=True, text=True)

    def start(self, env: dict) -> dict:
        return self.run_hook("open_cloud_kb.py", env, hook_event_name="SessionStart")

    def after_command(self, env: dict, copy: Path) -> dict:
        return self.run_hook("sync_ai_branch.py", env, hook_event_name="PostToolUse", tool_name="Bash", cwd=str(copy),
                             tool_input={"command": "git commit -am x"})

    def transcript(self, *messages: str) -> str:
        """The transcript of a session in which the user typed these messages, the agent answering each but the last."""
        entries = []
        for number, message in enumerate(messages):
            entries += [{"type": "user", "uuid": f"u{number}", "message": {"role": "user", "content": message}},
                        {"type": "assistant", "message": {"role": "assistant", "content": [
                            {"type": "tool_use", "id": f"t{number}", "name": "ToolSearch", "input": {}}]}},
                        {"type": "user", "message": {"role": "user", "content": [
                            {"type": "tool_result", "tool_use_id": f"t{number}", "content": "loaded"}]}}]
        path = self.base / "transcript.jsonl"
        path.write_text("".join(json.dumps(entry) + "\n" for entry in entries))
        return str(path)

    def attach(self, env: dict, repository: str, *messages: str) -> dict:
        """What the hook answers once the agent has attached `repository` to the session, after these messages."""
        return self.run_hook("open_cloud_kb.py", env, hook_event_name="PostToolUse",
                             tool_name="mcp__claude-code-remote__add_repo", transcript_path=self.transcript(*messages),
                             tool_input={"owner": "OWNER", "repo": repository})

    def files_on_disk(self, folder: Path) -> set[str]:
        return {str(file.relative_to(folder)) for file in folder.rglob("*")
                if file.is_file() and ".git" not in file.relative_to(folder).parts}

    def test_attaching_the_repository_opens_the_kb(self):
        self.laptop_session()
        env = self.cloud_session("cloud")
        hidden = self.github / "Hidden.git"
        (self.github / "Notes.git").rename(hidden)
        asked = self.start(env)
        self.assertIn("owner/Notes", asked["hookSpecificOutput"]["additionalContext"])
        self.assertIn("add_repo", asked["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn("systemMessage", asked)
        hidden.rename(self.github / "Notes.git")
        self.assertEqual(self.attach(env, "project"), {})
        told = self.attach(env, "notes")
        self.assertNotIn("systemMessage", told)
        self.assertEqual(told["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertIn(str(self.base / "cloud" / "Notes"), told["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(json.loads(self.run_kb(env, "show").stdout)["kb"], str(self.base / "cloud" / "Notes"))

    def test_a_cloud_session_gets_the_skill_notes_once_its_kb_is_open(self):
        self.commit(self.laptop, {"skills/creare-un-logo/SKILL.md": "---\nname: creare-un-logo\ndescription: Use when creating a logo.\n---\nLa sagoma."},
                    "Skill note")
        self.git(self.laptop, "push", "-q", "origin", "main")
        env = self.cloud_session("cloud")
        self.assertEqual(self.run_hook("show_skill_notes.py", env, hook_event_name="SessionStart"), {})
        self.assertIn("creare-un-logo/SKILL.md: Use when creating a logo.",
                      self.start(env)["hookSpecificOutput"]["additionalContext"])

    def test_the_message_sent_before_the_kb_was_attached_gets_its_notes(self):
        self.commit(self.laptop, {"Trading/Kelly.md": "The kelly criterion sizes a bet."}, "Kelly")
        self.git(self.laptop, "push", "-q")
        note = str(self.base / "cloud" / "Notes" / "Svelte" / "Runes.md")
        env = self.cloud_session("cloud")
        told = self.attach(env, "Notes", "what is the kelly criterion?", "how do svelte runes work?")
        context = told["hookSpecificOutput"]["additionalContext"]
        self.assertIn("do not clone it again", context)
        self.assertIn(note, context)
        self.assertNotIn("Kelly.md", context)
        self.assertNotIn("Private", context)
        self.assertNotIn("Runes.md", json.dumps(self.attach(env, "Notes", "fix the failing build")))

    def test_the_message_gets_its_notes_when_the_agent_clones_the_kb_itself(self):
        env = self.cloud_session("cloud")
        kb = self.base / "cloud" / "Notes"

        def after(command: str) -> dict:
            return self.run_hook("open_cloud_kb.py", env, hook_event_name="PostToolUse", tool_name="Bash",
                                 tool_input={"command": command}, transcript_path=self.transcript("how do svelte runes work?"))

        self.assertEqual(after(f"kulmine kb connect {kb}"), {}, "the command left no KB connected")
        subprocess.run(["git", "clone", "-q", "https://github.com/owner/Notes", str(kb)], check=True, env=env)
        self.assertEqual(self.run_kb(env, "connect", str(kb)).returncode, 0)
        self.assertIn(str(kb / "Svelte" / "Runes.md"),
                      after(f"kulmine kb connect {kb}")["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(after("ls"), {})
        del env["CLAUDE_CODE_REMOTE"]
        self.assertEqual(after(f"kulmine kb connect {kb}"), {})

    def test_a_clone_the_session_made_itself_becomes_the_kb(self):
        laptop_env = self.laptop_session()
        copy_on_laptop = Path(self.run_kb(laptop_env, "ai", "path").stdout.strip())
        self.commit(copy_on_laptop, {"Habit.md": "From the laptop."}, "Habit")
        self.commit(self.laptop, {"Svelte/Snippets.md": "Snippets replace slots."}, "Snippets")
        self.git(self.laptop, "push", "-q")
        self.assertEqual(self.run_kb(laptop_env, "ai", "sync").returncode, 0)
        env = self.cloud_session("cloud")
        kb, copy = self.base / "cloud" / "Notes", self.base / "cloud" / "Notes-ai"
        subprocess.run(["git", "clone", "-q", "--depth", "1", "https://github.com/owner/Notes", str(kb)], check=True,
                       env=env)
        self.assertIn("Health/Svelte runes.md", self.files_on_disk(kb))
        connected = self.run_kb(env, "connect", str(kb))
        self.assertEqual((connected.returncode, connected.stderr), (0, ""))
        notes = {"Svelte/Runes.md", "Svelte/Snippets.md", ".kulmine/excluded.json"}
        self.assertEqual(self.files_on_disk(kb), notes)
        self.assertEqual(self.run_kb(env, "ai", "path").stdout.strip(), str(copy))
        self.assertEqual(self.files_on_disk(copy), notes | {"Habit.md"})
        self.commit(copy, {"Lesson.md": "From the cloud."}, "Lesson")
        self.assertEqual(self.after_command(env, copy), {})
        self.assertEqual(self.git(self.github / "Notes.git", "show", "ai:Lesson.md"), "From the cloud.")
        self.assertEqual(self.git(self.github / "Notes.git", "show", "ai:Svelte/diagram.png"), "pixels")

    def test_a_kb_github_lets_only_read_still_opens(self):
        refuse = self.github / "Notes.git" / "hooks" / "pre-receive"
        refuse.parent.mkdir(exist_ok=True)
        refuse.write_text("#!/bin/sh\nexit 1\n")
        refuse.chmod(0o755)
        env = self.cloud_session("cloud")
        warned = self.start(env)
        self.assertIn("installations/select_target", warned["systemMessage"])
        self.assertIn("lost when this cloud session ends", warned["hookSpecificOutput"]["additionalContext"])
        found = self.run_hook("search_kb.py", env, hook_event_name="UserPromptSubmit", prompt="svelte runes?")
        self.assertIn("Runes.md", found["hookSpecificOutput"]["additionalContext"])

    def test_a_cloud_session_reads_the_notes_and_only_them(self):
        env = self.cloud_session("cloud")
        self.assertNotIn("systemMessage", self.start(env))
        cloud = self.base / "cloud"
        for worktree in (cloud / "Notes", cloud / "Notes-ai"):
            self.assertEqual(self.files_on_disk(worktree), {"Svelte/Runes.md", ".kulmine/excluded.json"})
        found = self.run_hook("search_kb.py", env, hook_event_name="UserPromptSubmit", prompt="svelte runes?")
        context = found["hookSpecificOutput"]["additionalContext"]
        self.assertIn(str(cloud / "Notes" / "Svelte" / "Runes.md"), context)
        self.assertNotIn("Private", context)

    def test_the_agents_commits_travel_between_the_cloud_and_the_laptop(self):
        laptop_env = self.laptop_session()
        copy_on_laptop = Path(self.run_kb(laptop_env, "ai", "path").stdout.strip())
        self.commit(copy_on_laptop, {"Method.md": "Test on a copy first."}, "Method")
        self.after_command(laptop_env, copy_on_laptop)
        self.assertEqual(self.git(self.github / "Notes.git", "branch", "--list", "ai"), "",
                         "the branch stays on the laptop until the user sends it once")
        self.assertEqual(self.run_kb(laptop_env, "ai", "sync").returncode, 0)

        cloud_env = self.cloud_session("cloud")
        self.assertEqual(self.start(cloud_env), {})
        copy_in_cloud = self.base / "cloud" / "Notes-ai"
        self.assertEqual((copy_in_cloud / "Method.md").read_text(), "Test on a copy first.")
        self.commit(copy_in_cloud, {"Lesson.md": "From the cloud."}, "Lesson")
        self.commit(copy_on_laptop, {"Habit.md": "From the laptop."}, "Habit")
        self.assertEqual(self.after_command(cloud_env, copy_in_cloud), {})
        self.assertEqual(self.after_command(laptop_env, copy_on_laptop), {})
        self.assertEqual((copy_on_laptop / "Lesson.md").read_text(), "From the cloud.")
        self.assertEqual(self.git(self.github / "Notes.git", "show", "ai:Habit.md"), "From the laptop.")
        self.assertEqual(self.git(self.github / "Notes.git", "show", "ai:Svelte/diagram.png"), "pixels")
        self.assertEqual(self.git(self.github / "Notes.git", "show", "ai:Health/Svelte runes.md"), "Private.")

    def test_a_resumed_cloud_session_gets_the_notes_written_meanwhile(self):
        env = self.cloud_session("cloud")
        self.start(env)
        self.commit(self.laptop, {"Svelte/Snippets.md": "Snippets replace slots."}, "Snippets")
        self.git(self.laptop, "push", "-q")
        self.assertNotIn("systemMessage", self.start(env))
        cloud = self.base / "cloud"
        self.assertTrue((cloud / "Notes" / "Svelte" / "Snippets.md").is_file())
        copy = self.run_kb(env, "ai", "path").stdout.strip()
        self.assertTrue((Path(copy) / "Svelte" / "Snippets.md").is_file())
        self.assertEqual(self.git(self.github / "Notes.git", "show", "ai:Svelte/diagram.png"), "pixels")

    def test_a_laptop_takes_in_the_branch_a_cloud_session_sent_first(self):
        laptop_env = self.laptop_session()
        copy_on_laptop = Path(self.run_kb(laptop_env, "ai", "path").stdout.strip())
        self.commit(copy_on_laptop, {"Habit.md": "From the laptop."}, "Habit")
        cloud_env = self.cloud_session("cloud")
        self.start(cloud_env)
        copy_in_cloud = self.base / "cloud" / "Notes-ai"
        self.commit(copy_in_cloud, {"Lesson.md": "From the cloud."}, "Lesson")
        self.after_command(cloud_env, copy_in_cloud)
        synced = self.run_kb(laptop_env, "ai", "sync")
        self.assertEqual((synced.returncode, synced.stderr), (0, ""))
        self.assertEqual((copy_on_laptop / "Lesson.md").read_text(), "From the cloud.")
        self.assertEqual(self.git(self.github / "Notes.git", "show", "ai:Habit.md"), "From the laptop.")

    def test_a_cloud_session_keeps_the_users_exclusions(self):
        env = self.cloud_session("cloud")
        self.start(env)
        self.assertEqual(json.loads(self.run_kb(env, "show").stdout)["excluded"], ["Diary.md", "Health"])
        for command in ("exclude", "include"):
            self.assertIn("on your computer", self.run_kb(env, command, "Svelte").stderr)
        copy = Path(self.run_kb(env, "ai", "path").stdout.strip())
        self.commit(copy, {"Lesson.md": "From the cloud."}, "Lesson")
        self.assertIn("on your computer", self.run_kb(env, "ids").stderr)
        self.assertFalse((copy / "Health").exists() or (copy / "Diary.md").exists())

    def test_the_laptop_keeps_an_exclusion_whose_folder_is_missing(self):
        env = self.laptop_session()
        (self.laptop / "Diary.md").unlink()
        excluded = json.loads(self.run_kb(env, "exclude", "Svelte").stdout)["excluded"]
        self.assertEqual(excluded, ["Diary.md", "Health", "Svelte"])

    def test_a_kb_out_of_reach_is_reported_and_the_session_goes_on(self):
        env = self.cloud_session("refused", "owner/Missing")
        self.assertIn("clone owner/Missing", self.start(env)["hookSpecificOutput"]["additionalContext"])
        self.assertIn("could not clone", self.attach(env, "Missing")["systemMessage"])
        self.assertIn("owner/name", self.start(self.cloud_session("malformed", "Notes"))["systemMessage"])

    def test_a_failed_push_is_told_to_the_agent(self):
        env = self.cloud_session("cloud")
        self.start(env)
        copy = self.base / "cloud" / "Notes-ai"
        self.commit(copy, {"Lesson.md": "From the cloud."}, "Lesson")
        (self.github / "Notes.git").rename(self.github / "Gone.git")
        told = self.after_command(env, copy)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("kulmine kb ai sync", told)
        answer_outside_copy = self.run_hook("sync_ai_branch.py", env, hook_event_name="PostToolUse", tool_name="Bash",
                                            cwd=str(self.base), tool_input={"command": "kulmine kb ai path"})
        self.assertEqual(answer_outside_copy["hookSpecificOutput"]["additionalContext"], told)

    def test_a_project_that_names_the_repository_under_the_old_key_still_opens_it(self):
        env = self.cloud_session("cloud")
        project_config_path = Path(env["CLAUDE_PROJECT_DIR"]) / ".kulmine" / "config.json"
        project_config_path.write_text(json.dumps({"vault": {"repository": "owner/Notes"}}))
        self.start(env)
        self.assertEqual(json.loads(self.run_kb(env, "show").stdout)["kb"], str(self.base / "cloud" / "Notes"))

    def test_a_config_above_the_clone_names_the_kb(self):
        env = self.cloud_session("cloud")
        config = Path(env["CLAUDE_PROJECT_DIR"]) / ".kulmine" / "config.json"
        config_above = self.base / "cloud" / ".kulmine" / "config.json"
        config_above.parent.mkdir()
        config.rename(config_above)
        self.start(env)
        self.assertEqual(json.loads(self.run_kb(env, "show").stdout)["kb"], str(self.base / "cloud" / "Notes"))

    def test_outside_the_cloud_the_projects_kb_is_ignored(self):
        env = self.cloud_session("laptop-without-kb")
        del env["CLAUDE_CODE_REMOTE"]
        self.assertEqual(self.start(env), {})
        self.assertFalse((self.base / "laptop-without-kb" / "Notes").exists())


if __name__ == "__main__":
    unittest.main()
