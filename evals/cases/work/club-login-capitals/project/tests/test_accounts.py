import unittest

from clubhouse.accounts import LOCK_SECONDS, AccountError, log_in, sign_up
from tests import empty_database


class AccountsTest(unittest.TestCase):
    def setUp(self):
        self.database = empty_database()
        self.member_id = sign_up(self.database, "Giulia Ferri", "giulia.ferri@example.com", "regatta-2026")

    def test_logs_in(self):
        self.assertEqual(log_in(self.database, "giulia.ferri@example.com", "regatta-2026"), self.member_id)

    def test_ignores_spaces_around_the_address(self):
        self.assertEqual(log_in(self.database, " giulia.ferri@example.com ", "regatta-2026"), self.member_id)

    def test_refuses_a_wrong_password(self):
        with self.assertRaisesRegex(AccountError, "wrong email or password"):
            log_in(self.database, "giulia.ferri@example.com", "regatta-2025")

    def test_refuses_a_second_account(self):
        with self.assertRaisesRegex(AccountError, "already has an account"):
            sign_up(self.database, "Giulia", "giulia.ferri@example.com", "another-password")

    def test_locks_after_five_failures(self):
        for _ in range(5):
            with self.assertRaises(AccountError):
                log_in(self.database, "giulia.ferri@example.com", "wrong", now=1000)
        with self.assertRaisesRegex(AccountError, "too many attempts"):
            log_in(self.database, "giulia.ferri@example.com", "regatta-2026", now=1001)
        self.assertEqual(
            log_in(self.database, "giulia.ferri@example.com", "regatta-2026", now=1001 + LOCK_SECONDS), self.member_id
        )


if __name__ == "__main__":
    unittest.main()
