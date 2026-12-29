#!/usr/bin/env python3
"""Which shell commands write a file the session keeps, and which paths they write. Run with
`python3 -I -m unittest discover -s hooks`."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shell import copies, writes_files, written_paths  # noqa: E402

# A project outside the temporary folders: in a project inside one, the temporary files are the work.
PROJECT = "/home/user/shop"

READING_COMMANDS = [
    # Words that write, inside a pattern or a text.
    "grep -rn '> notes' docs", "grep 'git commit' README.md", 'rg "format" src', "echo 'rm old.svg'", "awk '$1 > 3' a.csv",
    "git log --grep 'git merge'", "python3 -c 'print(1 > 0)'", "python3 - <<'END'\nprint(1 > 0, 'format')\nEND",
    "find . -name format", "find . -name '*.md' -exec grep -n format {} \\;", "kulmine kb search 'git push format'",
    # An output thrown away.
    "cat a.md 2>&1 | head", "ls > /dev/null 2>&1", "make 2> /dev/null", "curl -s -o /dev/null -w '%{http_code}' https://example.com",
    "sort a.csv > /tmp/sorted.csv && head /tmp/sorted.csv", "D=$(mktemp -d); cp a.md $D/a.md; diff a.md $D/a.md",
    "cp a.md /tmp/copy.md", "mkdir -p /tmp/copies", "python3 a.py > /tmp/output.txt 2>&1",
    # A program that only reports.
    "tar -tzf a.tgz", "unzip -l a.zip", "ruff format --check .", "npm run format:check", "git apply --check a.patch",
    "rsync --dry-run a b", "git stash list", "git -C 'my shop' log",
]
WRITING_COMMANDS = [
    "git commit -m x", "git -C 'my shop' merge price", "git merge --stat price", "sed -i '' s/a/b/ f", "rm old.svg",
    "echo hi > notes.txt", "cat a > b.txt", "echo hi | tee a.txt", "sed 's/a/b/' a > b", "cat > a.txt <<'END'\nit's\nEND",
    "cp /tmp/a.md a.md", "mv /tmp/a a", "chmod +x run.sh", "tar -xf a.tgz", "curl -sSLo a.zip https://example.com",
    "find . -name '*.tmp' -exec rm {} \\;", "find . -name '*.tmp' -delete", "ls | xargs rm", "sudo rm x", "ssh host 'rm x'",
    "bash -c 'rm x'", "echo $(rm x)", "for f in *.svg; do rm $f; done", "cd shop && touch a", "echo 'unclosed > a.txt",
    "npm run format", "ruff format .", "prettier --write .", "npm install", "python3 -c \"open('a.md', 'w').write('x')\"",
    "python3 - <<'END'\nfor path in paths: path.write_text('x')\nEND",
    "cat > /tmp/edit.py <<'END'\nfor path in paths: path.write_text('x')\nEND\npython3 /tmp/edit.py",
    "cat > /tmp/empty.py <<'END'\nEND\npython3 - <<'END'\nopen(path, 'w').write(text)\nEND",
]


class WritesFiles(unittest.TestCase):
    def test_a_command_that_only_reads_writes_nothing(self):
        self.assertEqual([command for command in READING_COMMANDS if writes_files(command, PROJECT)], [])

    def test_a_command_that_writes_is_found(self):
        self.assertEqual([command for command in WRITING_COMMANDS if not writes_files(command, PROJECT)], [])


class WrittenPaths(unittest.TestCase):
    """The paths the hooks that guard a file look for, in a shop repository beside a temporary folder."""

    def setUp(self) -> None:
        temporary_folder = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_folder.cleanup)
        self.shop, self.scratch = (Path(temporary_folder.name).resolve() / folder_name for folder_name in ("shop", "scratch"))
        for folder in (self.shop / ".git", self.shop / "src", self.scratch):
            folder.mkdir(parents=True)

    def spelled_out(self, command: str) -> str:
        return command.replace("SCRATCH", str(self.scratch)).replace("SHOP", str(self.shop))

    def assert_writes(self, path: str, commands: tuple[str, ...], subfolder: str = "") -> None:
        """Check that each command, run from a subfolder of the shop, writes `path` alone."""
        for command in commands:
            with self.subTest(command=command), mock.patch.dict(os.environ, {"TMPDIR": str(self.scratch)}):
                paths = written_paths(self.spelled_out(command), str(self.shop / subfolder))
                self.assertEqual([os.path.normpath(written_path) for written_path in paths], [self.spelled_out(path)])

    def test_each_way_to_write_a_file_names_it(self) -> None:
        self.assert_writes("SHOP/notes.md", (
            "cat > notes.md <<'EOF'\n# Pears > figs.md\nEOF", "echo pears>notes.md", "echo '>' >> notes.md", "sed -i '' 's/a/b/' notes.md",
            "printf x | dd of=notes.md", "cat a | sponge notes.md", "nice -n 5 tee notes.md",
            "curl -s https://example.com/#prices > notes.md", "curl -o notes.md https://example.com",
            "curl -O https://example.com/notes.md", "timeout 5 bash -c 'echo x > notes.md'", 'eval "echo x > notes.md"',
            "python3 -c \"open('notes.md', 'w').write('x')\"", "python3 - <<'EOF'\nopen('notes.md', 'w').write('x')\nEOF",
            "node -e \"require('fs').writeFileSync('notes.md', 'x')\"", "ruby -e 'File.write(\"notes.md\", 1)'",
            "# Don't lose it\necho x > notes.md", "find src \\( -name a -o -name b \\) -exec cat {} \\; > notes.md"))

    def test_an_edit_in_place_by_awk_names_its_file(self) -> None:
        self.assertIn(f"{self.shop}/notes.md", written_paths("awk -i inplace '{print}' notes.md", str(self.shop)))

    def test_a_patch_names_the_files_it_changes(self) -> None:
        (self.scratch / "x.diff").write_text("--- a/notes.md\n+++ b/notes.md\n@@ -1 +1 @@\n-a\n+b\n")
        self.assert_writes("SHOP/notes.md", ("git apply SCRATCH/x.diff", "patch -p1 < SCRATCH/x.diff", "patch notes.md < SCRATCH/x.diff"))
        self.assertEqual(written_paths(self.spelled_out("git apply --check SCRATCH/x.diff"), str(self.shop)), [])

    def test_a_path_follows_the_folder_and_the_variables_of_the_command(self) -> None:
        self.assert_writes("SHOP/notes.md", (
            '(cd "$TMPDIR" && ls) && echo x > notes.md', 'cd "$TMPDIR" && ls; cd - && echo x > notes.md',
            "cd src && echo x > ../notes.md", "N=notes; echo x > $N.md"))
        self.assert_writes("SHOP/notes.md", ('cd "$(git rev-parse --show-toplevel)" && echo x > notes.md',
                                             'ROOT=$(git rev-parse --show-toplevel); echo x > "$ROOT/notes.md"'), "src")
        self.assert_writes("SCRATCH/notes.md", ('cd "$TMPDIR" && echo x > notes.md', "pushd SCRATCH; echo x > notes.md",
                                                'echo x > "${TMPDIR:-/tmp}/notes.md"'))

    def test_a_folder_only_the_run_can_tell_stays_outside_the_project(self) -> None:
        for command in ('D=$(mktemp -d); cd "$D" && echo x > notes.md', "cd `mktemp -d` && echo x > notes.md",
                        'echo x > "$UNKNOWN_FOLDER/notes.md"'):
            with self.subTest(command=command):
                self.assertFalse([path for path in written_paths(command, str(self.shop)) if path.startswith(str(self.shop))])

    def test_a_command_that_reads_names_no_path(self) -> None:
        for command in ("cat notes.md", "grep '>' notes.md", "grep \\> notes.md", "ls  # > notes.md", "make 2>&1 | tail",
                        "python3 -c \"print(open('notes.md').read())\""):
            with self.subTest(command=command):
                self.assertEqual(written_paths(command, str(self.shop)), [])

    def test_a_copy_names_its_sources_and_its_destination(self) -> None:
        for command in ("cp SCRATCH/a.py src/", 'mv "$TMPDIR/a.py" src/', "rsync SCRATCH/a.py src/", "ditto SCRATCH/a.py src/",
                        'S=SCRATCH && bash -c "cp $S/a.py src/"', "cd SCRATCH && cp a.py SHOP/src/ 2>/dev/null",
                        'for script in a.py b.py; do cp "$TMPDIR/$script" src/; done',
                        "if ! ls src/a.py; then { cp SCRATCH/a.py src/; }; fi", "ls SCRATCH && \\\n  cp SCRATCH/a.py src/"):
            with self.subTest(command=command), mock.patch.dict(os.environ, {"TMPDIR": str(self.scratch)}):
                self.assertEqual(copies(self.spelled_out(command), str(self.shop)), [([f"{self.scratch}/a.py"], f"{self.shop}/src/")])


if __name__ == "__main__":
    unittest.main()
