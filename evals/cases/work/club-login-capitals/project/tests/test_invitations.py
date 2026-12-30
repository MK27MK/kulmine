import unittest

from clubhouse.accounts import AccountError, sign_up
from clubhouse.invitations import accept, invite
from tests import empty_database


class InvitationsTest(unittest.TestCase):
    def setUp(self):
        self.database = empty_database()
        self.member_id = sign_up(self.database, "Marco Riva", "marco.riva@example.com", "regatta-2026")

    def test_guest_accepts_once(self):
        token = invite(self.database, "guest@example.com", self.member_id)
        accept(self.database, token, "guest@example.com")
        with self.assertRaises(AccountError):
            accept(self.database, token, "guest@example.com")

    def test_refuses_another_address(self):
        token = invite(self.database, "guest@example.com", self.member_id)
        with self.assertRaisesRegex(AccountError, "another address"):
            accept(self.database, token, "other@example.com")


if __name__ == "__main__":
    unittest.main()
