import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from itemizeit.config import from_dict
from itemizeit.csvio import ItemizeError, parse_statement, write_export


class ParseStatementTest(unittest.TestCase):
    def test_empty_amounts_are_dropped(self):
        """Drop empty amounts before validating other fields, but retain zero amounts."""
        config = from_dict({
            "Card Name": "Example",
            "Columns": {"MerchantName": "Merchant", "Amount": "Value",
                        "SaleDate": "Sale", "PostDate": "Posted"},
            "Negate Amount": True,
        })
        for mapping, sample, amount in [
            (None, "MerchantName,Amount,SaleDate,PostDate\n"
                   ",,invalid,\n"
                   "Summary,  ,,\n"
                   "Shop,0.00,2026-12-01,2026-12-02\n"
                   "Cafe,2.50,2026-12-03,2026-12-04\n", "2.50"),
            (config, "Merchant,Sale,Posted,Value\n"
                     ",invalid,,\n"
                     "Summary,,,  \n"
                     "Shop,2026-12-01,2026-12-02,0.00\n"
                     "Cafe,2026-12-03,2026-12-04,2.50\n", "-2.50"),
        ]:
            with self.subTest(mapped=mapping is not None):
                self.assertEqual(parse_statement(sample, mapping), [
                    (4, ["Shop", "0.00", "2026-12-01", "2026-12-02"]),
                    (5, ["Cafe", amount, "2026-12-03", "2026-12-04"]),
                ])

    def test_all_amounts_empty(self):
        self.assertEqual(parse_statement("MerchantName,Amount,SaleDate,PostDate\nTotal,,,\n"), [])

    def test_negative_source_amounts_are_dropped_before_sign_flip(self):
        """Filter original negatives before other field checks, keeping zero and positive values."""
        config = from_dict({
            "Card Name": "Example",
            "Columns": {"MerchantName": "Merchant", "Amount": "Value",
                        "SaleDate": "Date", "PostDate": "Date"},
            "Negate Amount": True,
        })
        self.assertEqual(parse_statement(
            "Merchant,Value,Date\n"
            ", -3.50 ,invalid\n"
            "Zero,-0.00,2026-12-01\n"
            "Shop,+4.25,2026-12-02\n", config), [
                (3, ["Zero", "-0.00", "2026-12-01", "2026-12-01"]),
                (4, ["Shop", "-4.25", "2026-12-02", "2026-12-02"]),
            ])
        self.assertEqual(parse_statement(
            "MerchantName,Amount,SaleDate,PostDate\nRefund,-2.50,,\n"), [])

    def test_nonempty_invalid_amount_is_rejected(self):
        with self.assertRaisesRegex(ItemizeError, "line 3: Amount must be a plain decimal"):
            parse_statement("MerchantName,Amount,SaleDate,PostDate\nTotal,,,\n"
                            "Shop,nope,2026-12-01,2026-12-02\n")


class WriteExportTest(unittest.TestCase):
    def test_overwrite_failure_preserves_existing_file(self):
        """Do not truncate the destination when replacing an export fails."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "export.csv"
            path.write_text("existing contents\n", encoding="utf-8")
            row = ["Shop", "1.25", "2026-12-01", "2026-12-02", "", "Shopping", ""]
            with patch("itemizeit.csvio.os.replace", side_effect=OSError("cannot replace")):
                with self.assertRaisesRegex(ItemizeError, "cannot replace"):
                    write_export(path, [row], "overwrite")
            self.assertEqual(path.read_text(), "existing contents\n")
            self.assertEqual(list(Path(directory).iterdir()), [path])
