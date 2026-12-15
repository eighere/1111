import unittest
from calc import is_leap, days_in_month, parse_duration


class T(unittest.TestCase):
    def test_leap(self):
        self.assertTrue(is_leap(2000))
        self.assertFalse(is_leap(1900))
        self.assertTrue(is_leap(2024))
        self.assertFalse(is_leap(2023))

    def test_days(self):
        self.assertEqual(days_in_month(2024, 1), 31)
        self.assertEqual(days_in_month(2024, 2), 29)
        self.assertEqual(days_in_month(2023, 2), 28)
        self.assertEqual(days_in_month(2023, 12), 31)

    def test_duration(self):
        self.assertEqual(parse_duration("1h30m"), 90)
        self.assertEqual(parse_duration("2h"), 120)
        self.assertEqual(parse_duration("45m"), 45)
        self.assertEqual(parse_duration("1h 5m"), 65)
        self.assertEqual(parse_duration("90"), 90)


if __name__ == "__main__":
    unittest.main()
