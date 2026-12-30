import tempfile
import unittest
from pathlib import Path

from photosort.sorting import sort_photos, undo


class SortingTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.inbox = Path(folder.name) / "inbox"
        self.archive = Path(folder.name) / "archive"
        self.inbox.mkdir()
        self.photo = self.inbox / "IMG_20261104_101500.jpg"
        self.photo.write_bytes(b"first")
        self.filed = self.archive / "2026/2026-11-04/IMG_20261104_101500.jpg"

    def test_moves_by_day(self):
        sort_photos(self.inbox, self.archive)
        self.assertTrue(self.filed.exists())
        self.assertFalse(self.photo.exists())

    def test_dry_run_moves_nothing(self):
        self.assertEqual(sort_photos(self.inbox, self.archive, dry_run=True), [(self.photo, self.filed)])
        self.assertTrue(self.photo.exists())

    def test_same_photo_stays(self):
        self.filed.parent.mkdir(parents=True)
        self.filed.write_bytes(b"first")
        self.assertEqual(sort_photos(self.inbox, self.archive), [])

    def test_same_name_gets_a_number(self):
        self.filed.parent.mkdir(parents=True)
        self.filed.write_bytes(b"another")
        sort_photos(self.inbox, self.archive)
        self.assertEqual(self.filed.with_name("IMG_20261104_101500-2.jpg").read_bytes(), b"first")

    def test_undo(self):
        sort_photos(self.inbox, self.archive)
        self.assertEqual(undo(self.archive), 1)
        self.assertTrue(self.photo.exists())


if __name__ == "__main__":
    unittest.main()
