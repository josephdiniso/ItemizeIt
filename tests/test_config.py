import json
import tempfile
import unittest
from pathlib import Path

from itemizeit.config import Config, load_config
from itemizeit.csvio import ItemizeError

COLUMNS = {"MerchantName": "Description", "Amount": "Amount", "SaleDate": "Date", "PostDate": "Date"}


class LoadConfigTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "configs"
        self.dir.mkdir()

    def load(self, config: object, name: str = "card") -> Config:
        (self.dir / f"{name}.json").write_text(json.dumps(config), encoding="utf-8")
        return load_config(self.dir, name)

    def test_defaults(self):
        """Only Card Name and Columns are required; one source column may feed two fields."""
        self.assertEqual(
            self.load({"Card Name": "Visa", "Columns": COLUMNS}),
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
                    self.load(config)

    def test_missing_or_unsafe_names_are_rejected(self):
        """Config names must be plain file names that exist."""
        (self.dir.parent / "outside.json").write_text(json.dumps({"Card Name": "Visa", "Columns": COLUMNS}))
        for name in ["other", "../outside", ""]:
            with self.subTest(name=name):
                with self.assertRaises(ItemizeError):
                    load_config(self.dir, name)


if __name__ == "__main__":
    unittest.main()
