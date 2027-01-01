import csv
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from urllib.parse import quote
from pathlib import Path
from unittest.mock import patch

from itemizeit.web import make_server

CHASE = {
    "Card Name": "Chase Sapphire",
    "Columns": {"MerchantName": "Description", "Amount": "Amount",
                "SaleDate": "Transaction Date", "PostDate": "Post Date"},
    "Date Format": "%m/%d/%Y",
    "Negate Amount": False,
}
ISSUER = (
    "Transaction Date,Post Date,Description,Amount\n"
    "12/01/2026,12/02/2026,Corner Grocer,42.10\n"
    "12/05/2026,12/06/2026,Metro Transit,2.75\n"
)
# Direct connections only, and no automatic redirects.
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class StartupTest(unittest.TestCase):
    def test_loopback_startup_does_not_resolve_hostnames(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            with patch("socket.getfqdn", side_effect=AssertionError("Unexpected reverse DNS lookup")):
                server, _ = make_server(path / "test.db", path / "export.csv")
            try:
                self.assertEqual(server.server_name, "127.0.0.1")
                self.assertEqual(server.server_port, server.server_address[1])
            finally:
                server.server_close()


class WebTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.export_path = self.dir / "exports" / "itemized.csv"
        self.server, self.token = make_server(self.dir / "itemizeit.db", self.export_path, port=0)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method: str, path: str, body: object = None, headers: dict | None = None,
                status: int = 200, raw: bytes | None = None) -> object:
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("X-Token", self.token)
        req.add_header("Content-Type", "application/json")
        for name, value in (headers or {}).items():
            req.add_header(name, value)
        try:
            with OPENER.open(req, timeout=5) as response:
                code, payload, kind = response.status, response.read(), response.headers.get_content_type()
        except urllib.error.HTTPError as e:
            code, payload, kind = e.code, e.read(), e.headers.get_content_type()
        self.assertEqual(code, status, payload)
        return json.loads(payload) if kind == "application/json" else payload.decode()

    def import_statement(self, name: str, text: str, config: str | None = None) -> dict:
        return self.request("POST", "/api/statements", {"name": name, "text": text, "config": config})

    def test_requests_must_come_from_the_app(self):
        """API calls need the token, a local Host, and no foreign Origin; large uploads are refused."""
        self.request("GET", "/api/statements", headers={"X-Token": "wrong"}, status=403)
        self.request("GET", "/api/statements", headers={"Host": "evil.example"}, status=403)
        self.request("POST", "/api/categories", {"name": "Fun"}, headers={"Origin": "http://evil.example"}, status=403)
        self.assertEqual(self.server.max_body, 5 * 1024 * 1024)
        self.server.max_body = 100
        self.request("POST", "/api/statements", raw=b"x" * 101, status=413)
        self.request("GET", "/api/nothing", status=404)

        req = urllib.request.Request(self.base + "/api/statements")
        with self.assertRaises(urllib.error.HTTPError) as caught:
            OPENER.open(req, timeout=5)
        self.assertEqual(caught.exception.code, 403)

        with OPENER.open(self.base + "/", timeout=5) as response:
            html = response.read().decode()
            self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])
            self.assertIn("<title>ItemizeIt</title>", html)
            self.assertRegex(
                html,
                r'<a class="brand" href="/statements">\s*<img src="/favicon\.ico"[^>]*>\s*<h1>ItemizeIt</h1>\s*</a>',
            )

    def test_import_review_export(self):
        """Import an upload with a card config, categorize, add notes, and append to the export file."""
        self.request("PUT", "/api/configs/chase", CHASE)
        result = self.import_statement("chase.csv", ISSUER, "chase")
        self.assertEqual(result, {"id": 1, "new": 2, "duplicates": []})
        self.assertEqual(self.request("GET", "/api/statements"),
                         [{"id": 1, "name": "chase.csv", "card": "Chase Sapphire", "categorized": 0, "total": 2}])

        rows = self.request("GET", "/api/statements/1/rows")
        self.assertEqual([r["merchant"] for r in rows], ["Corner Grocer", "Metro Transit"])
        grocer, transit = rows[0]["id"], rows[1]["id"]
        self.assertEqual(rows[0], {"id": grocer, "merchant": "Corner Grocer", "sale_date": "2026-12-01",
                                   "amount": "42.10", "category": None, "notes": ""})

        self.request("POST", f"/api/transactions/{grocer}", {"command": "choose", "category": "Groceries",
                                                               "notes": "weekly shop"})
        self.request("POST", f"/api/transactions/{transit}", {"command": "create", "category": "Commute"})
        # Back: re-categorize an earlier transaction.
        self.request("POST", f"/api/transactions/{transit}", {"command": "choose", "category": "Transportation"})
        self.request("POST", f"/api/transactions/{grocer}", {"command": "choose", "category": "Nope"}, status=400)

        again = self.import_statement("chase-2.csv", ISSUER.replace("12/05/2026,12/06/2026", "12/09/2026,12/10/2026"),
                                      "chase")
        self.assertEqual(again["duplicates"], [2])
        new_transit = self.request("GET", "/api/statements/2/rows")[1]
        self.assertEqual(self.request("GET", f"/api/transactions/{new_transit['id']}/suggestion"),
                         {"suggestion": "Transportation"})

        self.assertEqual(self.request("POST", "/api/statements/1/export"),
                         {"added": 2, "present": 0, "path": str(self.export_path)})
        self.assertEqual(self.request("POST", "/api/statements/2/export")["added"], 0)
        csv_text = self.request("GET", "/api/export")
        self.assertEqual(csv_text.splitlines()[:3], [
            "MerchantName,Amount,SaleDate,PostDate,Card Name,Category,Notes",
            "Corner Grocer,42.10,2026-12-01,2026-12-02,Chase Sapphire,Groceries,weekly shop",
            "Metro Transit,2.75,2026-12-05,2026-12-06,Chase Sapphire,Transportation,",
        ])

    def test_rename_statement(self):
        result = self.import_statement(
            "original.csv", "MerchantName,Amount,SaleDate,PostDate\nShop,12,2026-12-01,2026-12-01\n")
        sid = result["id"]
        before = self.request("GET", f"/api/statements/{sid}/rows")
        self.request("PUT", f"/api/statements/{sid}", {"name": "  December / Visa  "})
        self.assertEqual(self.request("GET", "/api/statements")[0]["name"], "December / Visa")
        self.assertEqual(self.request("GET", f"/api/statements/{sid}/rows"), before)
        for name in ["", "  ", None, 42]:
            self.request("PUT", f"/api/statements/{sid}", {"name": name}, status=400)
        self.request("PUT", "/api/statements/999", {"name": "Missing"}, status=400)
        self.assertEqual(self.request("GET", "/api/statements")[0]["name"], "December / Visa")

    def test_bad_imports_report_errors(self):
        """Invalid files and unknown configs fail with a readable message and import nothing."""
        bad = "MerchantName,Amount,SaleDate,PostDate\nCafe,$4,2026-12-01,2026-12-01\n"
        error = self.request("POST", "/api/statements", {"name": "bad.csv", "text": bad}, status=400)["error"]
        self.assertIn("line 2", error)
        self.request("POST", "/api/statements", {"name": "x.csv", "text": ISSUER, "config": "missing"}, status=400)
        self.assertEqual(self.request("GET", "/api/statements"), [])

    def test_card_setup(self):
        """Preview shows headers and normalized rows or errors; configs can be saved, listed, and deleted."""
        preview = self.request("POST", "/api/configs/preview", {"text": ISSUER})
        self.assertEqual(preview, {"headers": ["Transaction Date", "Post Date", "Description", "Amount"],
                                   "source_rows": [["12/01/2026", "12/02/2026", "Corner Grocer", "42.10"],
                                                   ["12/05/2026", "12/06/2026", "Metro Transit", "2.75"]],
                                   "rows": [], "error": None})
        preview = self.request("POST", "/api/configs/preview", {"text": ISSUER, "config": CHASE})
        self.assertEqual(preview["rows"][0], ["Corner Grocer", "42.10", "2026-12-01", "2026-12-02"])
        preview = self.request("POST", "/api/configs/preview",
                               {"text": ISSUER, "config": {**CHASE, "Date Format": "%Y-%m-%d"}})
        self.assertIn("line 2", preview["error"])
        self.assertEqual(preview["source_rows"][0][2], "Corner Grocer")

        self.request("PUT", "/api/configs/chase", {**CHASE, "Colour": "blue"}, status=400)
        self.request("PUT", "/api/configs/chase", CHASE)
        self.assertEqual(self.request("GET", "/api/configs"), [{"name": "chase", "config": CHASE}])
        self.request("DELETE", "/api/configs/chase")
        self.request("DELETE", "/api/configs/chase", status=400)
        self.assertEqual(self.request("GET", "/api/configs"), [])

    def test_card_sample_is_saved_for_editing(self):
        """The sample statement saved with a card is returned for editing and kept by plain config saves."""
        self.request("PUT", "/api/configs/chase", {"config": CHASE, "sample": ISSUER})
        self.assertEqual(self.request("GET", "/api/configs"), [{"name": "chase", "config": CHASE}])
        self.assertEqual(self.request("GET", "/api/configs/chase/sample"), {"text": ISSUER})
        self.request("PUT", "/api/configs/chase", {**CHASE, "Negate Amount": True})
        self.assertEqual(self.request("GET", "/api/configs/chase/sample"), {"text": ISSUER})
        self.request("PUT", "/api/configs/chase", {"config": CHASE, "sample": 42}, status=400)
        self.request("PUT", "/api/configs/chase", {"config": {**CHASE, "Colour": "blue"}, "sample": ISSUER}, status=400)
        self.assertEqual(self.request("GET", "/api/configs/chase/sample"), {"text": ISSUER})
        name = quote("Caf\u00e9 / Travel", safe="")
        self.request("PUT", f"/api/configs/{name}", {"config": CHASE, "sample": None})
        self.assertEqual(self.request("GET", f"/api/configs/{name}/sample"), {"text": None})
        self.request("GET", "/api/configs/missing/sample", status=400)

    def test_card_names_with_url_characters(self):
        for name in ["Chase Sapphire", "Caf\u00e9 / Travel #1? 5% + 'Visa'", "%2F"]:
            with self.subTest(name=name):
                path = "/api/configs/" + quote(name, safe="")
                config = {**CHASE, "Card Name": name}
                self.request("PUT", path, config)
                self.assertEqual(self.request("GET", "/api/configs"), [{"name": name, "config": config}])
                result = self.import_statement("sample.csv", ISSUER, name)
                self.assertEqual(len(self.request("GET", f"/api/statements/{result['id']}/rows")), 2)
                updated = {**config, "Negate Amount": True}
                self.request("PUT", path, updated)
                self.assertEqual(self.request("GET", "/api/configs"), [{"name": name, "config": updated}])
                self.request("DELETE", path)
                self.assertEqual(self.request("GET", "/api/configs"), [])

    def test_source_preview(self):
        """Show up to five original records before mapping, preserving quoted CSV values."""
        sample = '\ufeffMerchant,Amount,Extra\n\n"Shop, Inc.",-12.00,"line one\nline two"\n'
        sample += "".join(f"Shop {i},{i},\n" for i in range(6))
        preview = self.request("POST", "/api/configs/preview", {"text": sample})
        self.assertEqual(preview["headers"], ["Merchant", "Amount", "Extra"])
        self.assertEqual(preview["source_rows"], [
            ["Shop, Inc.", "-12.00", "line one\nline two"],
            *[[f"Shop {i}", str(i), ""] for i in range(4)],
        ])
        for sample in ["", "Merchant,Amount\n"]:
            with self.subTest(sample=sample):
                preview = self.request("POST", "/api/configs/preview", {"text": sample})
                self.assertEqual(preview["source_rows"], [])

    def test_ignored_amounts_are_not_imported(self):
        """Keep raw references intact, but omit empty and negative source amounts from import."""
        sample = ISSUER + ",,Summary,\n,,Refund,-3.50\n"
        preview = self.request("POST", "/api/configs/preview", {"text": sample, "config": CHASE})
        self.assertIsNone(preview["error"])
        self.assertEqual(len(preview["source_rows"]), 4)
        self.assertEqual(len(preview["rows"]), 2)
        self.request("PUT", "/api/configs/chase", CHASE)
        imported = self.import_statement("sample.csv", sample, "chase")
        self.assertEqual(imported["new"], 2)
        self.assertEqual(len(self.request("GET", f"/api/statements/{imported['id']}/rows")), 2)

    def test_skip_excludes_previously_reviewed_transactions(self):
        self.request("PUT", "/api/configs/chase", CHASE)
        self.import_statement("sample.csv", ISSUER, "chase")
        row = self.request("GET", "/api/statements/1/rows")[0]
        self.request("POST", f"/api/transactions/{row['id']}",
                     {"command": "choose", "category": "Groceries", "notes": "keep this"})
        self.request("POST", f"/api/transactions/{row['id']}", {"command": "skip"})
        saved = self.request("GET", "/api/statements/1/rows")[0]
        self.assertIsNone(saved["category"])
        self.assertEqual(saved["notes"], "keep this")
        self.assertEqual(self.request("POST", "/api/statements/1/export")["added"], 0)
        self.request("POST", "/api/transactions/999", {"command": "skip"}, status=400)
        self.request("POST", f"/api/transactions/{row['id']}", {"command": "choose", "category": "Dining"})
        self.assertEqual(self.request("POST", "/api/statements/1/export")["added"], 1)

    def test_batch_export_preview_and_csv_only_edits(self):
        """Combine reviewed rows once, edit only the CSV, and append only unseen rows."""
        self.request("PUT", "/api/configs/chase", CHASE)
        self.import_statement("first.csv", ISSUER, "chase")
        self.import_statement("second.csv", ISSUER + "12/10/2026,12/11/2026,Cafe,8.50\n", "chase")
        rows = self.request("GET", "/api/statements/2/rows")
        for row in [rows[0], rows[2]]:
            self.request("POST", f"/api/transactions/{row['id']}",
                         {"command": "choose", "category": "Groceries", "notes": "original"})
        rows = self.request("GET", "/api/statements/2/rows")
        path = self.dir / "chosen" / "combined.csv"
        selection = {"statements": [1, 2], "path": str(path), "mode": "new"}
        preview = self.request("POST", "/api/export/preview", selection)
        self.assertEqual([r["id"] for r in preview["rows"]], [rows[0]["id"], rows[2]["id"]])
        self.assertEqual(preview["present"], 0)
        self.assertFalse(path.exists())
        edits = [{"id": r["id"], "category": "CSV only", "notes": 'note, with "quotes"\nand newline'}
                 for r in preview["rows"]]
        result = self.request("POST", "/api/export", {**selection, "rows": edits})
        self.assertEqual(result, {"added": 2, "present": 0, "path": str(path.resolve())})
        with path.open(newline="") as f:
            exported = list(csv.reader(f))
        self.assertEqual(len(exported), 3)
        self.assertEqual(exported[1][-2:], ["CSV only", edits[0]["notes"]])
        self.assertEqual(self.request("GET", "/api/statements/2/rows"), rows)
        self.assertNotIn("CSV only", [c["name"] for c in self.request("GET", "/api/categories")])
        original = path.read_bytes()
        self.request("POST", "/api/export", {**selection, "rows": edits}, status=400)
        self.assertEqual(path.read_bytes(), original)
        self.request("POST", f"/api/transactions/{rows[1]['id']}", {"command": "choose", "category": "Transportation"})
        selection["mode"] = "append"
        preview = self.request("POST", "/api/export/preview", selection)
        self.assertEqual([r["id"] for r in preview["rows"]], [rows[1]["id"]])
        self.assertEqual(preview["present"], 2)
        result = self.request("POST", "/api/export", {**selection, "rows": [
            {"id": rows[1]["id"], "category": "Travel", "notes": ""}]})
        self.assertEqual(result["added"], 1)
        self.assertEqual(result["present"], 2)
        self.assertEqual(self.request("GET", "/api/export").encode(), path.read_bytes())
        selection.update(statements=[1], mode="overwrite")
        preview = self.request("POST", "/api/export/preview", selection)
        self.assertEqual(preview["present"], 0)
        edits = [{"id": r["id"], "category": "Replacement", "notes": ""} for r in preview["rows"]]
        saved = path.read_bytes()
        self.request("POST", "/api/export", {**selection, "rows": [{**edits[0], "category": ""}]}, status=400)
        self.assertEqual(path.read_bytes(), saved)
        self.assertEqual(self.request("POST", "/api/export", {**selection, "rows": edits})["added"], 2)
        with path.open(newline="") as f:
            replaced = list(csv.reader(f))
        self.assertEqual(len(replaced), 3)
        self.assertTrue(all(row[5] == "Replacement" for row in replaced[1:]))

    def test_batch_export_rejects_invalid_or_stale_preview(self):
        self.request("PUT", "/api/configs/chase", CHASE)
        self.import_statement("first.csv", ISSUER, "chase")
        row = self.request("GET", "/api/statements/1/rows")[0]
        self.request("POST", f"/api/transactions/{row['id']}", {"command": "choose", "category": "Groceries"})
        path = self.dir / "new.csv"
        selection = {"statements": [1], "path": str(path), "mode": "new"}
        edit = {"id": row["id"], "category": "Groceries", "notes": ""}
        for change in [{"statements": []}, {"statements": [999]}, {"statements": [True]},
                       {"mode": "replace"}, {"path": ""}, {"path": str(self.dir / "itemizeit.db")}]:
            with self.subTest(change=change):
                self.request("POST", "/api/export/preview", {**selection, **change}, status=400)
        for edits in [[], [edit, edit], [{**edit, "id": 999}], [{**edit, "category": "  "}],
                      [{**edit, "notes": None}], [{**edit, "amount": "900"}]]:
            with self.subTest(edits=edits):
                self.request("POST", "/api/export", {**selection, "rows": edits}, status=400)
                self.assertFalse(path.exists())
        self.request("POST", f"/api/transactions/{row['id']}", {"command": "skip"})
        self.request("POST", "/api/export", {**selection, "rows": [edit]}, status=400)
        self.assertFalse(path.exists())
        path.write_text("Wrong,Columns\n", encoding="utf-8")
        self.request("POST", "/api/export/preview", {**selection, "mode": "append"}, status=400)
        self.assertEqual(path.read_text(), "Wrong,Columns\n")

    def test_remove_statement_preserves_shared_transactions_and_exports(self):
        """Remove only unshared transactions, leaving other statements and CSV files intact."""
        self.request("PUT", "/api/configs/chase", CHASE)
        self.import_statement("first.csv", ISSUER, "chase")
        self.import_statement("second.csv", ISSUER.replace("12/05/2026,12/06/2026", "12/09/2026,12/10/2026"), "chase")
        grocer, transit = self.request("GET", "/api/statements/1/rows")
        self.request("POST", f"/api/transactions/{grocer['id']}", {"command": "choose", "category": "Groceries"})
        self.request("POST", f"/api/transactions/{transit['id']}", {"command": "choose", "category": "Transportation"})
        self.request("POST", "/api/statements/1/export")
        exported = self.export_path.read_bytes()
        remaining = self.request("GET", "/api/statements/2/rows")
        self.request("DELETE", "/api/statements/1")
        self.assertEqual([s["id"] for s in self.request("GET", "/api/statements")], [2])
        self.assertEqual(self.request("GET", "/api/statements/2/rows"), remaining)
        self.request("GET", "/api/statements/1/rows", status=400)
        self.request("POST", f"/api/transactions/{transit['id']}",
                     {"command": "choose", "category": "Transportation"}, status=400)
        self.request("DELETE", "/api/statements/1", status=400)
        self.assertEqual(self.export_path.read_bytes(), exported)
        self.request("DELETE", "/api/statements/2")
        self.assertEqual(self.request("GET", "/api/statements"), [])
        self.request("POST", f"/api/transactions/{grocer['id']}",
                     {"command": "choose", "category": "Groceries"}, status=400)
        self.assertEqual(self.export_path.read_bytes(), exported)
        self.assertEqual(len(self.request("GET", "/api/configs")), 1)

    def test_categories(self):
        """Categories can be added, hidden, and restored."""
        self.request("POST", "/api/categories", {"name": "Fun"})
        self.request("POST", "/api/categories", {"name": "dining", "hidden": True})
        categories = self.request("GET", "/api/categories")
        self.assertIn({"name": "Fun", "hidden": False}, categories)
        self.assertIn({"name": "Dining", "hidden": True}, categories)
        self.request("POST", "/api/categories", {"name": "Dining", "hidden": False})
        self.assertIn({"name": "Dining", "hidden": False}, self.request("GET", "/api/categories"))
        self.request("POST", "/api/categories", {"name": "Nope", "hidden": True}, status=400)

    def test_category_order_is_saved_and_validated(self):
        categories = self.request("GET", "/api/categories")
        names = [c["name"] for c in categories]
        names[0], names[1] = names[1], names[0]
        self.request("PUT", "/api/categories/order", {"names": names})
        self.assertEqual([c["name"] for c in self.request("GET", "/api/categories")], names)
        for invalid in [None, [], names[:-1], names + [names[0]], names + ["Unknown"], [1]]:
            with self.subTest(names=invalid):
                self.request("PUT", "/api/categories/order", {"names": invalid}, status=400)
                self.assertEqual([c["name"] for c in self.request("GET", "/api/categories")], names)
        self.request("POST", "/api/categories", {"name": "Dining", "hidden": True})
        active = list(reversed(names[1:]))
        self.request("PUT", "/api/categories/order", {"names": active})
        self.assertEqual([c["name"] for c in self.request("GET", "/api/categories") if not c["hidden"]], active)
        self.request("POST", "/api/categories", {"name": "New category"})
        self.assertEqual([c["name"] for c in self.request("GET", "/api/categories") if not c["hidden"]],
                         active + ["New category"])

    def test_app_deep_links(self):
        for path in ["/statements", "/statements/1", "/statements/1/review",
                     "/statements/1/review/2", "/statements/1/review/done",
                     "/cards?edit=chase", "/export?statements=1,2"]:
            with self.subTest(path=path):
                self.assertIn("<title>ItemizeIt</title>", self.request("GET", path))
        self.request("GET", "/statements/not-a-number", status=404)

    def test_inline_transaction_edits(self):
        """Inline edits persist together, including notes on an unreviewed or hidden-category row."""
        self.request("PUT", "/api/configs/chase", CHASE)
        self.import_statement("sample.csv", ISSUER, "chase")
        row = self.request("GET", "/api/statements/1/rows")[0]
        url = f"/api/transactions/{row['id']}"
        self.assertEqual(self.request("PUT", url, {"category": "dining", "notes": "table note"}),
                         {"category": "Dining", "notes": "table note"})
        self.request("POST", "/api/categories", {"name": "Dining", "hidden": True})
        self.request("PUT", url, {"category": "Dining", "notes": "updated"})
        before = self.request("GET", "/api/statements/1/rows")
        for body in [{"category": "Unknown", "notes": "bad"}, {"category": "", "notes": "bad"},
                     {"category": "Dining", "notes": None}, {"notes": "missing category"}]:
            with self.subTest(body=body):
                self.request("PUT", url, body, status=400)
                self.assertEqual(self.request("GET", "/api/statements/1/rows"), before)
        self.request("PUT", url, {"category": None, "notes": "keep without category"})
        saved = self.request("GET", "/api/statements/1/rows")[0]
        self.assertIsNone(saved["category"])
        self.assertEqual(saved["notes"], "keep without category")
        self.assertEqual(self.request("POST", "/api/statements/1/export")["added"], 0)
        self.request("PUT", url, {"category": "Dining", "notes": "now hidden"}, status=400)
        self.request("PUT", "/api/transactions/999", {"category": None, "notes": ""}, status=400)


if __name__ == "__main__":
    unittest.main()
