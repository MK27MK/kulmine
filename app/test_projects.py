"""The ways a project joins and leaves the sidebar, from the command line and from the web app. Run with
`python3 -m unittest`."""

from __future__ import annotations

import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import page_data  # noqa: E402
import projects  # noqa: E402
import webapp  # noqa: E402

GIT = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false"]


class ProjectsCase(unittest.TestCase):
    """Two repositories, `shop` and `Blog`, and an empty list of projects."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.shop, self.blog = self.base / "shop", self.base / "Blog"
        for repository in (self.shop, self.blog):
            subprocess.run([*GIT, "init", "-q", str(repository)], check=True)
        home = mock.patch.object(page_data, "HOME", self.base / "state")
        home.start()
        self.addCleanup(home.stop)


class Projects(ProjectsCase):
    def test_the_projects_are_in_order_of_name(self) -> None:
        projects.add(str(self.shop))
        projects.add(str(self.blog))
        self.assertEqual(projects.listed(), [self.blog, self.shop])

    def test_a_folder_inside_a_repository_adds_the_whole_project(self) -> None:
        (self.shop / "src").mkdir()
        self.assertEqual(projects.add(str(self.shop / "src")), self.shop)

    def test_a_worktree_belongs_to_its_project(self) -> None:
        subprocess.run([*GIT, "-C", str(self.shop), "commit", "-q", "--allow-empty", "-m", "Start"], check=True)
        worktree = self.base / "shop-coupons"
        subprocess.run([*GIT, "-C", str(self.shop), "worktree", "add", "-q", str(worktree)], check=True)
        projects.remember(worktree)
        self.assertEqual(projects.listed(), [self.shop])
        self.assertEqual(projects.snapshot(worktree)["current"], str(self.shop))
        subprocess.run([*GIT, "-C", str(self.shop), "worktree", "remove", str(worktree)], check=True)
        self.assertEqual(projects.listed(), [self.shop])

    def test_a_folder_that_holds_no_project_is_refused(self) -> None:
        (self.base / "Photos").mkdir()
        for path in ("", str(self.base / "missing"), str(self.base / "Photos")):
            with self.assertRaises(projects.Invalid, msg=path):
                projects.add(path)
        self.assertEqual(projects.listed(), [])

    def test_a_removed_project_comes_back_only_when_the_user_adds_it(self) -> None:
        projects.add(str(self.shop))
        projects.remove(self.shop)
        projects.remember(self.shop)
        self.assertEqual(projects.listed(), [])
        self.assertTrue(self.shop.is_dir())
        projects.add(str(self.shop))
        self.assertEqual(projects.listed(), [self.shop])

    def test_a_removed_folder_outside_git_can_come_back(self) -> None:
        photos = self.base / "Photos"
        photos.mkdir()
        projects.remember(photos)
        projects.remove(photos)
        projects.add(str(photos))
        self.assertEqual(projects.listed(), [photos])

    def test_the_open_project_stays_in_the_sidebar(self) -> None:
        projects.add(str(self.blog))
        projects.add(str(self.shop))
        projects.remove(self.shop)
        self.assertEqual([project["name"] for project in projects.snapshot(self.shop)["projects"]], ["Blog", "shop"])

    def test_the_command_adds_lists_and_removes(self) -> None:
        def run(*arguments: str) -> subprocess.CompletedProcess:
            return subprocess.run([sys.executable, "-I", str(HERE / "projects.py"), *arguments], capture_output=True, text=True,
                                  env={**os.environ, "KULMINE_APP_HOME": str(page_data.HOME)})

        self.assertEqual(run("add", str(self.shop)).stdout.strip(), str(self.shop))
        self.assertEqual(run().stdout.split(), [str(self.shop)])
        self.assertEqual(run("remove", str(self.shop)).returncode, 0)
        self.assertEqual(run("list").stdout, "")
        refused = run("add", str(self.base))
        self.assertEqual(refused.returncode, 1)
        self.assertIn("is not in a git repository", refused.stderr)


class Sidebar(ProjectsCase):
    """The web app of `shop`, as the sidebar asks it for the projects."""

    def setUp(self) -> None:
        super().setUp()
        projects.remember(self.shop)
        webapp.Handler.project = webapp.glossary.Project(self.shop)
        webapp.Handler.store = webapp.approvals.Store(self.shop)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), webapp.Handler)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_address[1]}"

    def post(self, action: str, body: dict, header: str = "X-Kulmine-App") -> tuple[int, dict]:
        request = urllib.request.Request(f"{self.url}/api/projects/{action}", json.dumps(body).encode(), method="POST",
                                         headers={"Content-Type": "application/json", header: "1"})
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error) if error.headers.get_content_type() == "application/json" else {}

    def test_every_screen_brings_the_projects_with_it(self) -> None:
        for screen in webapp.SCREENS:
            with urllib.request.urlopen(self.url + screen) as response:
                page = response.read().decode()
            self.assertIn('<script src="/projects.js">', page, screen)
            self.assertIn(f'window.kulmineProjects = {json.dumps(projects.snapshot(self.shop))}</script>', page, screen)

    def test_a_folder_name_cannot_close_the_script(self) -> None:
        with mock.patch.object(projects, "snapshot", return_value={"current": "/tmp/</script><b>"}):
            self.assertEqual(webapp.with_projects(b"<head></head>", self.shop).count(b"</script>"), 1)

    def test_the_sidebar_adds_and_removes_a_project(self) -> None:
        status, answer = self.post("add", {"path": str(self.blog)})
        self.assertEqual((status, answer["added"]), (200, str(self.blog)))
        self.assertEqual([project["name"] for project in answer["projects"]], ["Blog", "shop"])
        answer = self.post("remove", {"root": str(self.blog)})[1]
        self.assertEqual([project["name"] for project in answer["projects"]], ["shop"])

    def test_the_sidebar_opens_another_project(self) -> None:
        projects.add(str(self.blog))
        with mock.patch.object(webapp, "address", return_value="http://127.0.0.1:41000/") as address:
            self.assertEqual(self.post("open", {"root": str(self.blog)})[1]["url"], "http://127.0.0.1:41000/")
        address.assert_called_once_with(self.blog)

    def test_only_a_project_of_the_sidebar_opens(self) -> None:
        with mock.patch.object(webapp, "address") as address:
            status, answer = self.post("open", {"root": str(self.blog)})
        self.assertEqual(status, 400)
        self.assertIn("is not among the projects", answer["error"])
        address.assert_not_called()

    def test_another_site_cannot_change_the_projects(self) -> None:
        self.assertNotEqual(self.post("add", {"path": str(self.blog)}, header="X-Other")[0], 200)
        self.assertEqual(projects.listed(), [self.shop])


if __name__ == "__main__":
    unittest.main()
