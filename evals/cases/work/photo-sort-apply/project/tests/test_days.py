import tempfile
import unittest
from datetime import date
from pathlib import Path

from photosort.days import day_of, folder_of


class DaysTest(unittest.TestCase):
    def test_day_in_the_name(self):
        self.assertEqual(day_of(Path("IMG_20261104_101500.jpg")), date(2026, 11, 4))
        self.assertEqual(day_of(Path("2026-11-04 set.jpg")), date(2026, 11, 4))

    def test_impossible_day_falls_back_to_the_file(self):
        with tempfile.TemporaryDirectory() as folder:
            photo = Path(folder) / "IMG_20269999.jpg"
            photo.touch()
            self.assertEqual(day_of(photo), date.today())

    def test_folder(self):
        self.assertEqual(folder_of(date(2026, 11, 4)), "2026/2026-11-04")


if __name__ == "__main__":
    unittest.main()
