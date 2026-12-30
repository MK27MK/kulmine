import tempfile
import unittest
from pathlib import Path

from clubhouse.accounts import log_in, sign_up
from clubhouse.import_members import import_members
from tests import empty_database

MEMBERS = "name,email,licence\nGiulia Ferri,giulia.ferri@example.com,A-1204\nMarco Riva,Marco.Riva@example.com,A-0977\n"


class ImportMembersTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.csv_path = Path(folder.name) / "members.csv"
        self.csv_path.write_text(MEMBERS, encoding="utf-8")
        self.database = empty_database()

    def test_adds_then_updates(self):
        self.assertEqual(import_members(self.database, self.csv_path), (2, 0))
        self.assertEqual(import_members(self.database, self.csv_path), (0, 2))

    def test_known_member_keeps_the_password(self):
        member_id = sign_up(self.database, "Giulia", "giulia.ferri@example.com", "regatta-2026")
        self.assertEqual(import_members(self.database, self.csv_path), (1, 1))
        self.assertEqual(log_in(self.database, "giulia.ferri@example.com", "regatta-2026"), member_id)


if __name__ == "__main__":
    unittest.main()
