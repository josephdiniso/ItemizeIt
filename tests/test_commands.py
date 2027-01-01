import unittest

from itemizeit.commands import Choose, Create, Invalid, Quit, Skip, from_request, translate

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


class FromRequestTest(unittest.TestCase):
    def test_requests_map_to_commands(self):
        """Web review requests map to the same explicit commands as CLI input."""
        cases = [
            ({"command": "choose", "category": "Dining"}, Choose("Dining")),
            ({"command": "create", "category": " Coffee Shops "}, Create("Coffee Shops")),
            ({"command": "skip"}, Skip()),
        ]
        for request, expected in cases:
            with self.subTest(request=request):
                self.assertEqual(from_request(request), expected)

    def test_invalid_requests_are_rejected(self):
        """Unknown commands and missing or blank categories are rejected."""
        for request in [{"command": "unknown"}, {"command": "choose"}, {"command": "create", "category": "  "},
                        {"command": "choose", "category": 3}, [], None]:
            with self.subTest(request=request):
                self.assertIsInstance(from_request(request), Invalid)


if __name__ == "__main__":
    unittest.main()
