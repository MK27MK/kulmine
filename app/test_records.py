"""The user's records in their knowledge base (KB): two computers and a cloud session around one KB repository, and the move of the
records a project already has. Run with `python3 -m unittest`."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "skills/self-improvement/instructing-agents/scripts")]
import ai_copy  # noqa: E402
import approvals  # noqa: E402
import corrections  # noqa: E402
import disabled  # noqa: E402
import kb  # noqa: E402
import kb_comments  # noqa: E402
import kb_connection  # noqa: E402
import page_data  # noqa: E402
import records  # noqa: E402
import repository  # noqa: E402
import session_comments  # noqa: E402
from test_ai_copy import run_git  # noqa: E402

SHOP = "https://github.com/ada/shop.git"
SHOP_KEY = "github.com/ada/shop"
GUIDE = "# Guide\n\n## Fees\n\nShipping costs 5 dollars.\n\n## Returns\n\nWithin 30 days.\n"
PAGE = ".kulmine/pages/plan.html"
PROJECT_REVIEWS = Path(".kulmine")


class Computer:
    """One computer of the user: its own settings, its clone of the KB and its clone of the project."""

    def __init__(self, folder: Path, kb_repository: Path | None, project: Path) -> None:
        self.home, self.config, self.kb = folder / "state", folder / "config", folder / "notes"
        self.root = folder / "shop"
        folder.mkdir()
        run_git(folder, "clone", "-q", str(project), str(self.root))
        run_git(self.root, "remote", "set-url", "origin", SHOP)
        if kb_repository:
            run_git(folder, "clone", "-q", str(kb_repository), str(self.kb))

    @contextmanager
    def at_work(self, is_cloud: bool = False) -> Iterator[None]:
        remote_flag = {"CLAUDE_CODE_REMOTE": "true" if is_cloud else ""}
        with mock.patch.object(page_data, "HOME", self.home), mock.patch.object(kb, "CONFIG", self.config / "config.json"), \
                mock.patch.dict(os.environ, remote_flag), mock.patch.object(records, "start_sync"):
            repository.checkout.cache_clear()
            yield

    def connect(self) -> None:
        kb.connect(str(self.kb))

    def approve(self, key: str) -> None:
        store = approvals.Store(self.root)
        section = next(section for section in store.file_status("GUIDE.md") if section["key"] == key)
        store.approve({"path": "GUIDE.md", "sections": {key: {"text": section["text"]}}})

    def approved_keys(self) -> set[str]:
        return {section["key"] for section in approvals.Store(self.root).file_status("GUIDE.md")
                if section["status"] == "approved" and section["parent"]}

    def comment_on_page(self, text: str) -> str:
        return page_data.write(self.root / PAGE, "comments", None, "add", {"quote": "fee", "text": text, "at": f"2026-12-20 {text}"})


class Records(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name).resolve()
        self.project = self.new_repository("project", {"GUIDE.md": GUIDE, PAGE: "<title>Plan</title><p>fee</p>"})
        notes = self.new_repository("first-notes", {"Sharpe.md": "Return over volatility."})
        self.kb_repository = self.folder / "notes.git"
        run_git(self.folder, "clone", "-q", "--bare", str(notes), str(self.kb_repository))
        self.mac, self.laptop = (Computer(self.folder / name, self.kb_repository, self.project) for name in ("mac", "laptop"))

    def new_repository(self, name: str, text_by_path: dict[str, str]) -> Path:
        root = self.folder / name
        root.mkdir()
        run_git(root, "init", "-q", "-b", "main")
        for path, text in text_by_path.items():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_text(text)
        run_git(root, "add", "-A", "-f")
        run_git(root, "commit", "-q", "-m", "Start")
        return root

    def assert_synced(self, computer: Computer) -> None:
        self.assertEqual(records.sync_and_record(computer.kb), "")


class Computers(Records):
    def test_an_approval_goes_to_the_kb_and_leaves_no_trace_in_the_notes_or_the_project(self) -> None:
        with self.mac.at_work():
            self.mac.connect()
            self.mac.approve("Guide › Fees")
            self.assertEqual(self.mac.approved_keys(), {"Guide › Fees"})
            self.assertEqual(json.loads(run_git(self.mac.kb, "show", f"kulmine:projects/{SHOP_KEY}/approvals.json"))["files"].keys(),
                             {"GUIDE.md"})
        for folder in (self.mac.root, self.mac.kb):
            self.assertEqual(run_git(folder, "status", "--porcelain"), "")
        self.assertEqual(run_git(self.mac.kb, "branch", "--show-current").strip(), "main")
        self.assertNotEqual(subprocess.run(["git", "-C", str(self.mac.kb), "merge-base", "main", "kulmine"], capture_output=True).returncode, 0)

    def test_the_changes_of_two_computers_are_joined(self) -> None:
        with self.mac.at_work():
            self.mac.connect()
            self.mac.approve("Guide › Fees")
            self.mac.comment_on_page("from the mac")
            self.assert_synced(self.mac)
        with self.laptop.at_work():
            self.laptop.connect()
            self.laptop.approve("Guide › Returns")
            self.laptop.comment_on_page("from the laptop")
            self.assert_synced(self.laptop)
            self.assertEqual(self.laptop.approved_keys(), {"Guide › Fees", "Guide › Returns"})
        with self.mac.at_work():
            self.assert_synced(self.mac)
            self.assertEqual(self.mac.approved_keys(), {"Guide › Fees", "Guide › Returns"})
            self.assertEqual({thread["thread"][0]["text"] for thread in page_data.comment_threads()}, {"from the mac", "from the laptop"})
            self.assertEqual({thread["page"] for thread in page_data.comment_threads()}, {str(self.mac.root / PAGE)})

    def test_a_push_that_finds_a_newer_branch_takes_it_in_and_goes_on(self) -> None:
        for computer in (self.mac, self.laptop):
            with computer.at_work():
                computer.connect()
                self.assert_synced(computer)
        with self.laptop.at_work():
            self.laptop.approve("Guide › Returns")
        real_git = ai_copy.network_git

        def git_with_a_race(kb_folder: Path, *arguments: str) -> str:
            """The laptop pushes between the mac's look at GitHub and its push."""
            if arguments[0] == "push" and kb_folder == self.mac.kb:
                run_git(self.laptop.kb, "push", "-q", "origin", "kulmine")
            return real_git(kb_folder, *arguments)

        with self.mac.at_work():
            self.mac.approve("Guide › Fees")
            with mock.patch.object(ai_copy, "network_git", git_with_a_race):
                run_git(self.laptop.kb, "fetch", "-q", "origin", "+kulmine:refs/remotes/origin/kulmine")
                records.join(self.laptop.kb, ai_copy.commit_id(self.laptop.kb, records.REMOTE_BRANCH))
                self.assert_synced(self.mac)
            self.assertEqual(self.mac.approved_keys(), {"Guide › Fees", "Guide › Returns"})

    def test_offline_the_records_stay_here_and_leave_with_the_next_sync(self) -> None:
        moved_repository = self.kb_repository.with_name("unreachable.git")
        with self.mac.at_work():
            self.mac.connect()
            self.kb_repository.rename(moved_repository)
            self.mac.approve("Guide › Fees")
            self.assertTrue(records.sync_and_record(self.mac.kb))
            self.assertTrue(records.sync_state(self.mac.kb)["error"])
            self.assertEqual(self.mac.approved_keys(), {"Guide › Fees"})
            moved_repository.rename(self.kb_repository)
            records.keep_up(records.sync_state(self.mac.kb)["at"] + records.SECONDS_BETWEEN_SYNCS)
            self.assertEqual(records.sync_state(self.mac.kb)["error"], "")
        self.assertIn("approvals.json", run_git(self.kb_repository, "ls-tree", "-r", "--name-only", "kulmine"))

    def test_nothing_goes_to_a_public_repository(self) -> None:
        with self.mac.at_work():
            self.mac.connect()
            run_git(self.mac.kb, "config", "remote.origin.kulmine-public", "true")
            self.mac.approve("Guide › Fees")
            self.assertEqual(records.sync_and_record(self.mac.kb), records.NOT_PRIVATE)
        self.assertEqual(run_git(self.kb_repository, "branch", "--list", "kulmine"), "")

    def test_a_branch_of_the_same_name_with_other_files_stays_as_it_is(self) -> None:
        run_git(self.kb_repository, "branch", "kulmine", "main")
        with self.mac.at_work():
            self.mac.connect()
            self.mac.approve("Guide › Fees")
            self.assertEqual(records.sync_and_record(self.mac.kb), records.OTHER_BRANCH)
        self.assertEqual(run_git(self.kb_repository, "rev-parse", "kulmine"), run_git(self.kb_repository, "rev-parse", "main"))

    def test_a_cloud_session_reads_the_records_and_answers_a_comment_on_a_page_it_never_had(self) -> None:
        with self.mac.at_work():
            self.mac.connect()
            self.mac.approve("Guide › Fees")
            comment_id = self.mac.comment_on_page("Which fee?")
            self.assert_synced(self.mac)
        cloud = Computer(self.folder / "cloud", None, self.project)
        run_git(self.folder, "clone", "-q", "--filter=blob:none", "--no-checkout", f"file://{self.kb_repository}", str(cloud.kb))
        run_git(cloud.kb, "config", ai_copy.NOTES_ONLY, "true")
        (cloud.root / PAGE).unlink()
        # The proxy between a cloud session and GitHub.
        run_git(cloud.root, "remote", "set-url", "origin", "http://proxy@127.0.0.1:4100/git/ada/shop")
        with cloud.at_work(is_cloud=True):
            cloud.connect()
            self.assertEqual(cloud.approved_keys(), {"Guide › Fees"})
            [thread] = page_data.comment_threads()
            self.assertEqual((thread["comment"], thread["is_page_absent"]), (comment_id, True))
            scope = corrections.scope_of(cloud.root)
            self.assertEqual([correction["id"] for correction in corrections.corrections(scope)], [f"page:{comment_id}"])
            corrections.answer(cloud.root, f"page:{comment_id}", "The card's.")
            self.assert_synced(cloud)
        with self.mac.at_work():
            self.assert_synced(self.mac)
            self.assertEqual([turn["text"] for turn in page_data.comment_threads(every_thread=True)[0]["thread"]], ["Which fee?", "The card's."])

    def test_a_cloud_session_starts_no_branch_and_moves_no_file(self) -> None:
        with self.mac.at_work(is_cloud=True):
            self.mac.connect()
            file = self.mac.root / PROJECT_REVIEWS / "disabled.json"
            file.write_text('{"parts": []}')
            self.assertEqual(records.review_file(self.mac.root, "disabled.json"), file)
            self.assert_synced(self.mac)
        self.assertEqual(run_git(self.kb_repository, "branch", "--list", "kulmine"), "")

    def test_a_deleted_page_shows_no_comment_in_the_cloud(self) -> None:
        with self.mac.at_work():
            self.mac.connect()
            self.mac.comment_on_page("Which fee?")
            page_data.mark_deleted(self.mac.root / PAGE, True)
            (self.mac.root / PAGE).unlink()
        with self.mac.at_work(is_cloud=True):
            self.assertEqual(page_data.comment_threads(), [])
            page_data.mark_deleted(self.mac.root / PAGE, False)
            self.assertEqual(len(page_data.comment_threads()), 1)


class Keys(Records):
    def test_every_form_of_an_address_gives_one_key(self) -> None:
        for url in (SHOP, "git@github.com:Ada/Shop.git", "ssh://git@github.com/ada/shop", "http://token@127.0.0.1:41/git/ada/shop"):
            self.assertEqual(records.key_of_address(url), SHOP_KEY, url)
        self.assertEqual(records.key_of_address("/srv/git/shop.git"), "")

    def test_a_worktree_and_a_second_clone_share_the_reviews(self) -> None:
        with self.mac.at_work():
            self.mac.connect()
            self.mac.approve("Guide › Fees")
            worktree = self.mac.root.with_name("shop-fees")
            run_git(self.mac.root, "worktree", "add", "-q", "-b", "fees", str(worktree))
            self.assertEqual(records.review_file(worktree, "approvals.json"), records.review_file(self.mac.root, "approvals.json"))
            page_data.write(worktree / PAGE, "comments", None, "add", {"text": "In the worktree", "at": "1"})
            self.mac.comment_on_page("In the main checkout")
            self.assertEqual({thread["page"] for thread in page_data.comment_threads()}, {str(worktree / PAGE), str(self.mac.root / PAGE)})

    def test_a_branch_without_the_file_keeps_its_approvals(self) -> None:
        with self.mac.at_work():
            self.mac.connect()
            self.mac.approve("Guide › Fees")
            (self.mac.root / "GUIDE.md").unlink()
            (self.mac.root / "OTHER.md").write_text("# Other\n\nText.\n")
            store = approvals.Store(self.mac.root)
            section = store.file_status("OTHER.md")[0]
            store.approve({"path": "OTHER.md", "sections": {section["key"]: {"text": section["text"]}}})
            (self.mac.root / "GUIDE.md").write_text(GUIDE)
            self.assertEqual(self.mac.approved_keys(), {"Guide › Fees"})

    def test_a_part_disabled_on_one_branch_leaves_the_file_of_another_alone(self) -> None:
        part = {"id": "a", "path": "GUIDE.md", "before": "## Fees\n\n", "text": "Shipping costs 5 dollars.", "after": "\n\n## Returns"}
        self.assertTrue(disabled.is_in_text(GUIDE, part))
        self.assertFalse(disabled.is_in_text(GUIDE.replace(part["text"], ""), part))

    def test_a_repository_with_a_new_address_takes_its_records_along(self) -> None:
        with self.mac.at_work():
            self.mac.connect()
            self.mac.approve("Guide › Fees")
            run_git(self.mac.root, "remote", "set-url", "origin", "https://github.com/ada/store")
            os.utime(self.mac.root / ".git/config", ns=(1, 1))
            self.assertEqual(self.mac.approved_keys(), {"Guide › Fees"})
            self.assertEqual(records.project_key(self.mac.root), "github.com/ada/store")
            self.assert_synced(self.mac)
        with self.laptop.at_work():
            self.laptop.connect()
            self.assert_synced(self.laptop)
            self.assertEqual(self.laptop.approved_keys(), {"Guide › Fees"})

    def test_a_project_without_a_remote_goes_by_its_first_commit(self) -> None:
        run_git(self.mac.root, "remote", "remove", "origin")
        with self.mac.at_work():
            self.mac.connect()
            first_commit = run_git(self.mac.root, "rev-list", "--max-parents=0", "HEAD").strip()
            self.assertEqual(records.project_key(self.mac.root), f"local/{first_commit[:16]}")

    def test_a_correction_goes_by_the_project_on_every_computer(self) -> None:
        with self.mac.at_work():
            self.mac.connect()
            place = str(self.mac.root / "GUIDE.md")
            self.assertEqual(records.portable(place), f"@project:{SHOP_KEY}:GUIDE.md")
            self.assertEqual(records.on_this_computer(records.portable(place)), place)
            self.assertEqual(records.on_this_computer(records.portable(str(self.mac.root))), str(self.mac.root))
            self.assertEqual(records.portable(str(self.mac.kb / "Sharpe.md")), "@kb::Sharpe.md")
            with page_data.changed_record(corrections.STORE, corrections.with_every_part) as state:
                state["changes"]["c1"] = {"project": str(self.mac.root), "place": place}
            self.assert_synced(self.mac)
        with self.laptop.at_work():
            self.laptop.connect()
            self.assert_synced(self.laptop)
            records.project_key(self.laptop.root)
            self.assertEqual(page_data.stored_record(corrections.STORE)["changes"]["c1"],
                             {"project": str(self.laptop.root), "place": str(self.laptop.root / "GUIDE.md")})
        self.assertNotIn(str(self.folder), run_git(self.kb_repository, "show", "kulmine:corrections.json"))


class Move(Records):
    """The move of the records of before the KB."""

    def approve_in_project(self, computer: Computer, *keys: str) -> Path:
        for key in keys:
            computer.approve(key)
        return computer.root / PROJECT_REVIEWS / "approvals.json"

    def test_without_a_kb_everything_stays_in_the_project(self) -> None:
        with self.mac.at_work():
            file = self.approve_in_project(self.mac, "Guide › Fees")
            self.assertTrue(file.is_file())
            self.assertIsNone(records.folder())

    def test_a_kb_without_git_takes_nothing_until_it_has_a_repository(self) -> None:
        with self.mac.at_work():
            shutil.rmtree(self.mac.kb / ".git")
            self.mac.connect()
            file = self.approve_in_project(self.mac, "Guide › Fees")
            self.assertTrue(file.is_file())
            run_git(self.mac.kb, "init", "-q", "-b", "main")
            repository.checkout.cache_clear()
            self.assertEqual(self.mac.approved_keys(), {"Guide › Fees"})
            self.assertFalse(file.exists())
            self.assert_synced(self.mac)

    def test_committed_and_uncommitted_approvals_move_once_and_a_copy_stays(self) -> None:
        with self.mac.at_work():
            file = self.approve_in_project(self.mac, "Guide › Fees")
            run_git(self.mac.root, "add", "-f", str(file))
            run_git(self.mac.root, "commit", "-q", "-m", "Approve")
            committed_text = file.read_text()
            self.approve_in_project(self.mac, "Guide › Returns")
            uncommitted_text = file.read_text()
            self.mac.connect()
            self.assertEqual(self.mac.approved_keys(), {"Guide › Fees", "Guide › Returns"})
            self.assertFalse(file.exists())
            [original] = (self.mac.home / records.KEPT_ORIGINALS).rglob("*-approvals.json")
            self.assertEqual(original.read_text(), uncommitted_text)
            # git brings the committed version back, as a switch of branch does: the KB has it already.
            run_git(self.mac.root, "checkout", "--", ".")
            branch_commit = run_git(self.mac.kb, "rev-parse", "kulmine")
            self.assertEqual(self.mac.approved_keys(), {"Guide › Fees", "Guide › Returns"})
            self.assertEqual((file.read_text(), run_git(self.mac.kb, "rev-parse", "kulmine")), (committed_text, branch_commit))

    def test_an_approval_taken_back_stays_back_when_another_computer_moves_the_old_file(self) -> None:
        with self.mac.at_work():
            file = self.approve_in_project(self.mac, "Guide › Fees", "Guide › Returns")
        shutil.copytree(self.mac.root / ".kulmine", self.laptop.root / ".kulmine", dirs_exist_ok=True)
        with self.mac.at_work():
            self.mac.connect()
            self.assertEqual(self.mac.approved_keys(), {"Guide › Fees", "Guide › Returns"})
            state = records.read(records.review_file(self.mac.root, "approvals.json"))
            del state["files"]["GUIDE.md"]["Guide › Fees"]
            records.write(records.review_file(self.mac.root, "approvals.json"), records.text_of(state))
            self.assert_synced(self.mac)
        self.assertFalse(file.exists())
        with self.laptop.at_work():
            self.laptop.connect()
            self.assert_synced(self.laptop)
            self.assertEqual(self.laptop.approved_keys(), {"Guide › Returns"})
            self.assertFalse((self.laptop.root / PROJECT_REVIEWS / "approvals.json").exists())

    def test_the_merge_that_removes_the_files_passes_after_the_move_and_loses_nothing(self) -> None:
        with self.mac.at_work():
            file = self.approve_in_project(self.mac, "Guide › Fees")
            run_git(self.mac.root, "add", "-f", str(file))
            run_git(self.mac.root, "commit", "-q", "-m", "Approve")
            run_git(self.mac.root, "checkout", "-q", "-b", "without-reviews")
            run_git(self.mac.root, "rm", "-q", str(file))
            run_git(self.mac.root, "commit", "-q", "-m", "Remove the reviews")
            run_git(self.mac.root, "checkout", "-q", "main")
            self.approve_in_project(self.mac, "Guide › Returns")
            with self.assertRaises(subprocess.CalledProcessError):
                run_git(self.mac.root, "merge", "-q", "--no-ff", "--no-edit", "without-reviews")
            self.mac.connect()
            records.review_file(self.mac.root, "approvals.json")
            run_git(self.mac.root, "merge", "-q", "--no-ff", "--no-edit", "without-reviews")
            self.assertEqual(run_git(self.mac.root, "status", "--porcelain"), "")
            self.assertEqual(self.mac.approved_keys(), {"Guide › Fees", "Guide › Returns"})

    def test_the_records_of_the_apps_folder_move_with_their_paths(self) -> None:
        with self.mac.at_work():
            comment_id = self.mac.comment_on_page("Which fee?")
            note_comment = {"path": "Sharpe.md", "text": "Why?", "at": "1"}
            page_data.store_json(kb_comments.STORE, {str(self.mac.kb): {"comments": {"n1": note_comment}}})
            page_data.store_json(session_comments.STORE, {"comments": {"s1": {"project": str(self.mac.root), "text": "Hm", "at": "1"}}})
            self.mac.connect()
            self.assertEqual([thread["comment"] for thread in page_data.comment_threads()], [comment_id])
            self.assertEqual(kb_comments.stored_collections(self.mac.kb)["comments"], {"n1": note_comment})
            self.assertEqual(page_data.stored_record(session_comments.STORE)["comments"]["s1"]["project"], str(self.mac.root))
            self.assertEqual(list((self.mac.home / "page-data").glob("*.json")), [])
            self.assertFalse((self.mac.home / session_comments.STORE).exists())
        self.assertNotIn(str(self.folder), run_git(self.mac.kb, "show", "kulmine:session-comments.json"))

    def test_a_project_can_keep_its_reviews(self) -> None:
        config = self.mac.root / PROJECT_REVIEWS / "config.json"
        with self.mac.at_work():
            self.mac.connect()
            self.mac.approve("Guide › Fees")
            config.write_text('{"reviews": "project"}')
            self.assertEqual(self.mac.approved_keys(), {"Guide › Fees"})
            file = self.mac.root / PROJECT_REVIEWS / "approvals.json"
            self.assertTrue(file.is_file())
            self.assertFalse((records.project_folder(self.mac.root) / "approvals.json").exists())
            config.write_text("{}")
            self.assertEqual(self.mac.approved_keys(), {"Guide › Fees"})
            self.assertFalse(file.exists())

    def test_another_kb_takes_the_records_apart_from_those_on_the_notes(self) -> None:
        other_kb = self.new_repository("other-notes", {"Kelly.md": "Bet sizing."})
        with self.mac.at_work():
            self.mac.connect()
            self.mac.approve("Guide › Fees")
            with records.LOCK:
                records.write(kb_comments.record_file(self.mac.kb), '{"comments": {"n1": {"path": "Sharpe.md"}}}')
            kb.connect(str(other_kb))
            self.assertEqual(self.mac.approved_keys(), {"Guide › Fees"})
            self.assertEqual(kb_comments.stored_collections(other_kb)["comments"], {})

    def test_the_records_leave_with_the_first_remote_of_the_kb(self) -> None:
        empty_repository = self.folder / "empty.git"
        run_git(self.folder, "init", "-q", "--bare", "-b", "main", str(empty_repository))
        with self.mac.at_work():
            run_git(self.mac.kb, "remote", "remove", "origin")
            self.mac.connect()
            self.mac.approve("Guide › Fees")
            self.assert_synced(self.mac)
            run_git(self.mac.kb, "remote", "add", "origin", str(empty_repository))
            # GitHub shows first the branch it gets first, so the notes go before the records.
            self.assert_synced(self.mac)
            self.assertEqual(run_git(empty_repository, "branch", "--list"), "")
            run_git(self.mac.kb, "remote", "remove", "origin")
            with mock.patch.object(kb_connection, "GIT_ADDRESS", re.compile(".+")):
                kb_connection.connect_remote(self.mac.kb, str(empty_repository))
            self.assert_synced(self.mac)
        self.assertIn("kulmine", run_git(empty_repository, "branch", "--list"))

    def test_records_never_cross_between_a_throwaway_folder_and_the_users_own(self) -> None:
        with self.mac.at_work():
            self.mac.connect()
            with mock.patch.object(records, "is_temporary", side_effect=lambda folder: folder == str(self.mac.home)):
                self.assertIsNone(records.folder())
            with mock.patch.object(records, "is_temporary", side_effect=lambda folder: folder != str(self.mac.root)):
                self.assertIsNone(records.project_folder(self.mac.root))


class Joins(unittest.TestCase):
    def test_each_part_takes_the_side_that_changed_it(self) -> None:
        base = {"kept": 1, "removed": 1, "edited": 1, "both": 1, "removed and edited": 1}
        ours = {"kept": 1, "edited": 1, "both": 2, "added here": 1}
        theirs = {"kept": 1, "removed": 1, "edited": 2, "both": 3, "removed and edited": 2, "added there": 1}
        self.assertEqual(records.merged(base, ours, theirs), {"kept": 1, "edited": 2, "both": 2, "added here": 1, "removed and edited": 2,
                                                              "added there": 1})

    def test_the_entries_of_a_list_go_by_their_id(self) -> None:
        first, second, third = ({"id": name, "at": at} for name, at in (("a", "1"), ("b", "2"), ("c", "3")))
        self.assertEqual(records.merged([first], [first, third], [second]), [second, third])
        self.assertEqual(records.merged([], ["x"], ["y", "x"]), ["x", "y"])


if __name__ == "__main__":
    unittest.main()
