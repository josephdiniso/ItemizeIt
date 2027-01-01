import tempfile
import unittest
from pathlib import Path

from itemizeit.config import Config, from_dict
from itemizeit.csvio import ItemizeError
from itemizeit.store import Store

COLUMNS = {"MerchantName": "Description", "Amount": "Amount", "SaleDate": "Date", "PostDate": "Date"}


class FromDictTest(unittest.TestCase):
    def test_defaults(self):
        """Only Card Name and Columns are required; one source column may feed two fields."""
        self.assertEqual(
            from_dict({"Card Name": "Visa", "Columns": COLUMNS}),
            Config("Visa", COLUMNS, date_format="%Y-%m-%d", negate_amount=False),
        )

    def test_invalid_configs_are_rejected(self):
        """Missing, unknown, empty, or wrongly typed settings are rejected."""
        valid = {"Card Name": "Visa", "Columns": COLUMNS}
        cases = [
            [],
            {"Columns": COLUMNS},
            {**valid, "Card Name": "  "},
            {**valid, "Columns": {**COLUMNS, "Memo": "Memo"}},
            {**valid, "Columns": {k: v for k, v in COLUMNS.items() if k != "PostDate"}},
            {**valid, "Columns": {**COLUMNS, "Amount": 3}},
            {**valid, "Negate Amount": "yes"},
            {**valid, "Date Format": ""},
            {**valid, "Colour": "blue"},
        ]
        for config in cases:
            with self.subTest(config=config):
                with self.assertRaises(ItemizeError):
                    from_dict(config)


class StoreConfigTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / "itemizeit.db")
        self.addCleanup(self.store.close)

    def test_save_get_list_remove(self):
        """Saved configs round-trip, replace by name, and can be removed."""
        visa = Config("Visa", COLUMNS, "%m/%d/%Y", True)
        self.store.save_config("visa", visa)
        self.assertEqual(self.store.get_config("visa"), visa)
        self.store.save_config("visa", Config("Visa Signature", COLUMNS))
        self.assertEqual(self.store.configs(), [("visa", Config("Visa Signature", COLUMNS))])
        self.store.remove_config("visa")
        self.assertEqual(self.store.configs(), [])
        with self.assertRaises(ItemizeError):
            self.store.get_config("visa")

    def test_ascii_names_are_case_insensitive(self):
        """Differently cased ASCII names still refer to one config."""
        self.store.save_config("Visa", Config("Visa", COLUMNS))
        self.store.save_config("VISA", Config("Visa Signature", COLUMNS))
        self.assertEqual(self.store.get_config("visa"), Config("Visa Signature", COLUMNS))
        self.assertEqual(len(self.store.configs()), 1)
    def test_names_preserve_spaces_unicode_and_punctuation(self):
        for name in ["Chase Sapphire", "Caf\u00e9 / Travel #1? 5% + 'Visa'", "%2F"]:
            with self.subTest(name=name):
                config = Config(name, COLUMNS)
                self.store.save_config(name, config)
                self.assertEqual(self.store.get_config(name), config)
                self.assertEqual(self.store.configs(), [(name, config)])
                self.store.remove_config(name)
                self.assertEqual(self.store.configs(), [])

    def test_invalid_configs_are_not_saved(self):
        """The store validates configs from any caller, such as a future web UI."""
        cases = [
            ("visa", Config(" ", COLUMNS)),
            ("visa", Config("Visa", {**COLUMNS, "PostDate": ""})),
            ("visa", Config("Visa", {"MerchantName": "Description"})),
            ("visa", Config("Visa", COLUMNS, date_format="")),
            ("", Config("Visa", COLUMNS)),
            ("  ", Config("Visa", COLUMNS)),
            (None, Config("Visa", COLUMNS)),
        ]
        for name, config in cases:
            with self.subTest(name=name, config=config):
                with self.assertRaises(ItemizeError):
                    self.store.save_config(name, config)
        self.assertEqual(self.store.configs(), [])

    def test_sample_statement_is_saved_and_kept(self):
        """A sample saved with a config survives plain replacements, can be replaced or cleared, and goes with it."""
        sample = "Description,Amount,Date\nShop,1.00,2026-12-01\n"
        self.store.save_config("visa", Config("Visa", COLUMNS))
        self.assertIsNone(self.store.config_sample("visa"))
        self.store.save_config("visa", Config("Visa", COLUMNS), sample)
        self.assertEqual(self.store.config_sample("visa"), sample)
        self.store.save_config("VISA", Config("Visa Signature", COLUMNS))
        self.assertEqual(self.store.config_sample("visa"), sample)
        self.assertEqual(self.store.configs(), [("VISA", Config("Visa Signature", COLUMNS))])
        self.store.save_config("visa", Config("Visa", COLUMNS), "Description,Amount,Date\n")
        self.assertEqual(self.store.config_sample("visa"), "Description,Amount,Date\n")
        with self.assertRaises(ItemizeError):
            self.store.save_config("visa", Config("Visa", COLUMNS), 42)
        self.store.save_config("visa", Config("Visa", COLUMNS), None)
        self.assertIsNone(self.store.config_sample("visa"))
        self.store.remove_config("visa")
        with self.assertRaises(ItemizeError):
            self.store.config_sample("visa")


if __name__ == "__main__":
    unittest.main()
