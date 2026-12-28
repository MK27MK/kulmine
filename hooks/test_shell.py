#!/usr/bin/env python3
"""Which shell commands write a file the session keeps. Run with `python3 -I -m unittest discover -s hooks`."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shell import writes_files  # noqa: E402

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


if __name__ == "__main__":
    unittest.main()
