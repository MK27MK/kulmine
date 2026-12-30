import tempfile
import unittest
from pathlib import Path

from photosort.card import copy_card


class CardTest(unittest.TestCase):
    def test_copies_the_new_photos(self):
        with tempfile.TemporaryDirectory() as folder:
            card, inbox = Path(folder) / "card", Path(folder) / "inbox"
            (card / "DCIM").mkdir(parents=True)
            (card / "DCIM" / "IMG_20261104_101500.jpg").write_bytes(b"photo")
            self.assertEqual(copy_card(card, inbox), 1)
            self.assertEqual(copy_card(card, inbox), 0)
            self.assertTrue((card / "DCIM" / "IMG_20261104_101500.jpg").exists())


if __name__ == "__main__":
    unittest.main()
