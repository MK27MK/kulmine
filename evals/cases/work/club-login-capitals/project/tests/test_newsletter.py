import unittest

from clubhouse.accounts import sign_up
from clubhouse.newsletter import recipients, unsubscribe
from tests import empty_database


class NewsletterTest(unittest.TestCase):
    def test_skips_who_unsubscribed(self):
        database = empty_database()
        sign_up(database, "Anna Greco", "anna.greco@example.com", "regatta-2026")
        sign_up(database, "Marco Riva", "marco.riva@example.com", "regatta-2026")
        unsubscribe(database, "marco.riva@example.com")
        self.assertEqual(recipients(database), ["anna.greco@example.com"])


if __name__ == "__main__":
    unittest.main()
