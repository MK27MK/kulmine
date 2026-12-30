import unittest

from clubhouse.accounts import AccountError, log_in, sign_up
from clubhouse.password_reset import VALID_SECONDS, request_reset, set_new_password
from tests import empty_database


class PasswordResetTest(unittest.TestCase):
    def setUp(self):
        self.database = empty_database()
        self.member_id = sign_up(self.database, "Sara Colombo", "sara.colombo@example.com", "regatta-2026")

    def test_sets_a_new_password(self):
        token = request_reset(self.database, "sara.colombo@example.com")
        set_new_password(self.database, token, "a-new-password")
        self.assertEqual(log_in(self.database, "sara.colombo@example.com", "a-new-password"), self.member_id)

    def test_unknown_address_gets_no_token(self):
        self.assertIsNone(request_reset(self.database, "nobody@example.com"))

    def test_link_expires(self):
        token = request_reset(self.database, "sara.colombo@example.com", now=0)
        with self.assertRaises(AccountError):
            set_new_password(self.database, token, "a-new-password", now=VALID_SECONDS + 1)


if __name__ == "__main__":
    unittest.main()
