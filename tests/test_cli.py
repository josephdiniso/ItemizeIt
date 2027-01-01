import csv
import json
import re
import subprocess
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEADER = "MerchantName,Amount,SaleDate,PostDate,Card\n"
ISSUER_HEADER = "Transaction Date,Post Date,Description,Category,Type,Amount\n"
CHASE = {
    "Card Name": "Chase Sapphire",
    "Columns": {
        "MerchantName": "Description",
        "Amount": "Amount",
        "SaleDate": "Transaction Date",
        "PostDate": "Post Date",
    },
    "Date Format": "%m/%d/%Y",
    "Negate Amount": True,
}


class CliTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = self.dir / "itemizeit.db"

    def run_cli(self, *args: str, input: str = "", ok: bool = True) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            [sys.executable, "-m", "itemizeit", "--db", str(self.db), *args],
            cwd=ROOT, input=input, capture_output=True, text=True, timeout=10,
        )
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
        return result

    def write_csv(self, name: str, body: str, header: str = HEADER) -> Path:
        path = self.dir / name
        path.write_text(header + body, encoding="utf-8")
        return path

    def load_config(self, name: str, config: dict, ok: bool = True) -> subprocess.CompletedProcess[str]:
        path = self.dir / f"{name}.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        return self.run_cli("configs", "load", name, str(path), ok=ok)

    def export(self, statement_id: str, name: str) -> list[list[str]]:
        out = self.dir / name
        self.run_cli("export", statement_id, str(out))
        with out.open(newline="", encoding="utf-8") as f:
            return list(csv.reader(f))

    def test_import_review_export(self):
        """Import, review, and export a statement end to end with normalized columns."""
        source = self.write_csv(
            "statement.csv",
            "Corner Grocer,42.10,2026-12-01,2026-12-02,1234\n"
            '"Cafe, Bistro",8.50,2026-12-03,2026-12-04,1234\n'
            "Metro Transit,2.75,2026-12-05,2026-12-05,1234\n",
        )
        self.assertIn("Imported statement number is 1: 3 new rows imported", self.run_cli("import", str(source)).stdout)

        # Pick by number with a note, reject an unknown name, create one with +, then skip.
        self.run_cli("review", "1", input="1\nweekly shop\nCoffee Shops\n+Coffee Shops\n\ns\n")
        self.assertIn("2/3", self.run_cli("statements").stdout)

        self.assertEqual(self.export("1", "out.csv"), [
            ["MerchantName", "Amount", "SaleDate", "PostDate", "Card Name", "Category", "Notes"],
            ["Corner Grocer", "42.10", "2026-12-01", "2026-12-02", "", "Groceries", "weekly shop"],
            ["Cafe, Bistro", "8.50", "2026-12-03", "2026-12-04", "", "Coffee Shops", ""],
        ])
        self.run_cli("export", "1", str(source), ok=False)

    def test_reimport_reuses_labels_and_suggests(self):
        """Duplicates are reported and reuse saved labels; past labels drive suggestions."""
        first = self.write_csv("first.csv", "Corner Grocer,42.10,2026-12-01,2026-12-02,1234\n")
        self.run_cli("import", str(first))
        self.run_cli("review", "1", input="Groceries\nweekly shop\n")

        second = self.write_csv(
            "second.csv",
            "Corner Grocer,42.10,2026-12-01,2026-12-02,1234\n"
            "Corner Grocer,15.00,2026-12-08,2026-12-09,1234\n"
            "Corner Grocer,15.00,2026-12-08,2026-12-09,1234\n",
        )
        out = self.run_cli("import", str(second)).stdout
        self.assertIn("Imported statement number is 2: 1 new row imported", out)
        self.assertIn("duplicates: lines 2, 4", out)

        # Enter accepts the suggestion, then an empty note.
        self.assertIn("Suggested: Groceries", self.run_cli("review", "2", input="\n\n").stdout)

        self.assertEqual(self.export("2", "out.csv")[1:], [
            ["Corner Grocer", "42.10", "2026-12-01", "2026-12-02", "", "Groceries", "weekly shop"],
            ["Corner Grocer", "15.00", "2026-12-08", "2026-12-09", "", "Groceries", ""],
        ])

    def test_export_appends_new_rows(self):
        """Exporting to an existing file appends only rows it does not already contain."""
        first = self.write_csv("first.csv", "Corner Grocer,42.10,2026-12-01,2026-12-02,1234\n")
        second = self.write_csv(
            "second.csv",
            "Corner Grocer,42.1,2026-12-01,2026-12-02,REF1\n"
            "Metro Transit,2.75,2026-12-05,2026-12-05,REF2\n",
            header="MerchantName,Amount,SaleDate,PostDate,Reference\n",
        )
        self.run_cli("import", str(first))
        self.run_cli("import", str(second))
        self.run_cli("review", "1", input="Groceries\nweekly shop\n")
        self.export("1", "out.csv")
        self.run_cli("review", "2", input="Transportation\n\n")

        self.assertIn("1 added, 1 already present", self.run_cli("export", "2", str(self.dir / "out.csv")).stdout)
        self.assertEqual(self.export("2", "out.csv"), [
            ["MerchantName", "Amount", "SaleDate", "PostDate", "Card Name", "Category", "Notes"],
            ["Corner Grocer", "42.10", "2026-12-01", "2026-12-02", "", "Groceries", "weekly shop"],
            ["Metro Transit", "2.75", "2026-12-05", "2026-12-05", "", "Transportation", ""],
        ])

        (self.dir / "other.csv").write_text("Date,Total\n", encoding="utf-8")
        self.run_cli("export", "2", str(self.dir / "other.csv"), ok=False)

    def test_invalid_import_writes_nothing(self):
        """Invalid rows are reported by line number and nothing is imported."""
        source = self.write_csv(
            "bad.csv",
            "Corner Grocer,42.10,2026-12-01,2026-12-02,1234\n"
            "Corner Grocer,42.10,12/01/2026,2026-12-02,1234\n"
            "Corner Grocer,$42.10,2026-12-01,2026-12-02,1234\n",
        )
        err = self.run_cli("import", str(source), ok=False).stderr
        self.assertIn("line 3", err)
        self.assertIn("line 4", err)
        self.assertNotIn("bad.csv", self.run_cli("statements").stdout)

    def test_hidden_category_keeps_existing_labels(self):
        """Hiding a category removes it from the active list but keeps existing labels."""
        source = self.write_csv("statement.csv", "Cafe,8.50,2026-12-03,2026-12-04,1234\n")
        self.run_cli("import", str(source))
        self.run_cli("review", "1", input="Dining\n\n")

        self.run_cli("categories", "hide", "dining")
        self.assertNotIn("Dining", self.run_cli("categories").stdout)
        self.assertEqual(self.export("1", "out.csv")[1][5], "Dining")

        self.run_cli("categories", "restore", "Dining")
        self.assertIn("Dining", self.run_cli("categories").stdout)

    def test_import_with_config(self):
        """A card config added with flags shows as JSON, maps columns, converts dates, flips signs, and sets Card Name."""
        self.run_cli(
            "configs", "add", "chase", "--card-name", "Chase Sapphire",
            "--merchant", "Description", "--amount", "Amount",
            "--sale-date", "Transaction Date", "--post-date", "Post Date",
            "--date-format", "%m/%d/%Y", "--negate-amount",
        )
        self.assertIn("chase  Chase Sapphire", self.run_cli("configs").stdout)
        self.assertEqual(json.loads(self.run_cli("configs", "show", "chase").stdout), CHASE)
        source = self.write_csv(
            "chase.csv",
            "12/01/2026,12/02/2026,Corner Grocer,Groceries,Sale,42.10\n"
            '12/03/2026,12/04/2026,"Cafe, Bistro",Food & Drink,Sale,8.5\n'
            "12/05/2026,12/06/2026,Corner Grocer,Groceries,Return,-5.00\n",
            header=ISSUER_HEADER,
        )
        self.assertIn("2 new rows imported", self.run_cli("import", "--config", "chase", str(source)).stdout)
        self.run_cli("review", "1", input="1\n\n2\n\n")
        self.assertEqual(self.export("1", "out.csv"), [
            ["MerchantName", "Amount", "SaleDate", "PostDate", "Card Name", "Category", "Notes"],
            ["Corner Grocer", "-42.10", "2026-12-01", "2026-12-02", "Chase Sapphire", "Groceries", ""],
            ["Cafe, Bistro", "-8.5", "2026-12-03", "2026-12-04", "Chase Sapphire", "Dining", ""],
        ])

    def test_card_name_is_part_of_duplicate_check(self):
        """The same purchase on another card is new; on the same card it is a duplicate."""
        self.load_config("chase", CHASE)
        self.load_config("amex", {**CHASE, "Card Name": "Amex Gold"})
        source = self.write_csv("s.csv", "12/01/2026,12/02/2026,Corner Grocer,Groceries,Sale,42.10\n", ISSUER_HEADER)

        self.run_cli("import", "--config", "chase", str(source))
        again = self.run_cli("import", "--config", "chase", str(source)).stdout
        self.assertIn("0 new rows imported", again)
        self.assertIn("duplicates: lines 2", again)
        self.assertIn("1 new row imported", self.run_cli("import", "--config", "amex", str(source)).stdout)

    def test_config_errors_import_nothing(self):
        """Invalid configs are not saved; unknown configs, missing columns, and bad dates fail the import."""
        self.assertIn("Colour", self.load_config("bad", {**CHASE, "Colour": "blue"}, ok=False).stderr)
        self.load_config("chase", CHASE)
        good = self.write_csv("good.csv", "12/01/2026,12/02/2026,Corner Grocer,Groceries,Sale,42.10\n", ISSUER_HEADER)
        no_post = self.write_csv("no_post.csv", "12/01/2026,Corner Grocer,42.10\n", "Transaction Date,Description,Amount\n")
        iso = self.write_csv("iso.csv", "2026-12-01,12/02/2026,Corner Grocer,Groceries,Sale,42.10\n", ISSUER_HEADER)

        for config, source, expected in [
            ("missing", good, "missing"),
            ("bad", good, "bad"),
            ("chase", no_post, "line 1: missing columns: Post Date"),
            ("chase", iso, "line 2"),
        ]:
            with self.subTest(config=config, source=source.name):
                self.assertIn(expected, self.run_cli("import", "--config", config, str(source), ok=False).stderr)
        self.assertEqual(self.run_cli("statements").stdout, "")


    def test_replace_and_remove_config(self):
        """Saving a config under an existing name replaces it; removing it keeps imported card names."""
        self.load_config("chase", CHASE)
        self.load_config("chase", {**CHASE, "Card Name": "Chase Freedom"})
        self.assertEqual(self.run_cli("configs").stdout, "chase  Chase Freedom\n")

        source = self.write_csv("s.csv", "12/01/2026,12/02/2026,Corner Grocer,Groceries,Sale,42.10\n", ISSUER_HEADER)
        self.run_cli("import", "--config", "chase", str(source))
        self.run_cli("configs", "remove", "chase")
        self.assertEqual(self.run_cli("configs").stdout, "")
        self.run_cli("configs", "remove", "chase", ok=False)
        self.run_cli("configs", "show", "chase", ok=False)
        self.run_cli("import", "--config", "chase", str(source), ok=False)
        self.run_cli("review", "1", input="1\n\n")
        self.assertEqual(self.export("1", "out.csv")[1][4], "Chase Freedom")


    def test_serve_runs_until_quit(self):
        """serve prints a tokenized local URL, answers API calls, and exits when asked to quit."""
        process = subprocess.Popen(
            [sys.executable, "-m", "itemizeit", "--db", str(self.db), "serve", "--port", "0", "--no-browser",
             "--export", str(self.dir / "itemized.csv")],
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.addCleanup(process.kill)
        match = re.search(r"(http://127\.0\.0\.1:\d+)/#token=([\w-]+)", process.stdout.readline())
        self.assertIsNotNone(match)
        base, token = match.groups()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def call(method: str, path: str) -> bytes:
            req = urllib.request.Request(base + path, method=method, headers={"X-Token": token})
            with opener.open(req, timeout=5) as response:
                return response.read()

        self.assertEqual(json.loads(call("GET", "/api/statements")), [])
        call("POST", "/api/quit")
        self.assertEqual(process.wait(timeout=5), 0)
        process.stdout.close()
        process.stderr.close()


if __name__ == "__main__":
    unittest.main()
