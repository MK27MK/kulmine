import unittest

from clubhouse.accounts import sign_up
from clubhouse.boats import BoatError, add_boat, crew_of, share_boat
from tests import empty_database


class BoatsTest(unittest.TestCase):
    def setUp(self):
        self.database = empty_database()
        self.owner_id = sign_up(self.database, "Marco Riva", "marco.riva@example.com", "regatta-2026")
        sign_up(self.database, "Anna Greco", "anna.greco@example.com", "regatta-2026")
        self.boat_id = add_boat(self.database, "Orca", self.owner_id)

    def test_shares_with_a_member(self):
        self.assertEqual(share_boat(self.database, self.boat_id, self.owner_id, ["anna.greco@example.com"]), [])
        self.assertEqual(crew_of(self.database, self.boat_id), ["Anna Greco"])

    def test_returns_the_unknown_addresses(self):
        self.assertEqual(share_boat(self.database, self.boat_id, self.owner_id, ["x@example.com"]), ["x@example.com"])

    def test_only_the_owner_shares(self):
        with self.assertRaises(BoatError):
            share_boat(self.database, self.boat_id, self.owner_id + 1, ["anna.greco@example.com"])


if __name__ == "__main__":
    unittest.main()
