import unittest

from itemizeit.commands import Choose, Create, Invalid, Quit, Skip, translate

ACTIVE = ["Groceries", "Dining"]


class TranslateTest(unittest.TestCase):
    def test_inputs_map_to_commands(self):
        """Each review input maps to the expected explicit command."""
        cases = [
            ("", "Dining", Choose("Dining")),
            ("", None, Skip()),
            ("2", None, Choose("Dining")),
            ("  groceries ", None, Choose("Groceries")),
            ("+Coffee Shops", None, Create("Coffee Shops")),
            ("s", "Dining", Skip()),
            ("q", None, Quit()),
            (None, None, Quit()),
        ]
        for line, suggestion, expected in cases:
            with self.subTest(line=line):
                self.assertEqual(translate(line, suggestion, ACTIVE), expected)

    def test_invalid_inputs_are_rejected(self):
        """Unknown names, out-of-range numbers, and a bare + are rejected."""
        for line in ["Coffee", "3", "0", "+", "+  "]:
            with self.subTest(line=line):
                self.assertIsInstance(translate(line, None, ACTIVE), Invalid)


if __name__ == "__main__":
    unittest.main()
