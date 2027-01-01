import sqlite3
import tempfile
import unittest
from pathlib import Path

from itemizeit.config import Config
from itemizeit.csvio import ItemizeError
from itemizeit.store import Store, VERSION


class CategoryOrderTest(unittest.TestCase):
    def test_version_three_migration_preserves_data_and_order(self):
        """Upgrade existing categories in place and retain their transaction references."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "old.db"
            with sqlite3.connect(path) as db:
                db.executescript("""
                    CREATE TABLE categories (
                        id INTEGER PRIMARY KEY,
                        name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                        hidden INTEGER NOT NULL DEFAULT 0
                    );
                    CREATE TABLE transactions (
                        id INTEGER PRIMARY KEY,
                        category_id INTEGER REFERENCES categories(id)
                    );
                    CREATE TABLE statements (
                        id INTEGER PRIMARY KEY,
                        source TEXT NOT NULL,
                        card_name TEXT NOT NULL
                    );
                    INSERT INTO statements VALUES (1, '/imports/old.csv', 'Visa');
                    INSERT INTO categories VALUES (2, 'Dining', 0), (4, 'Groceries', 0), (7, 'Hidden', 1);
                    INSERT INTO transactions VALUES (1, 2);
                    PRAGMA user_version = 3;
                """)
            store = Store(path)
            try:
                self.assertEqual(store.categories(), [("Dining", False), ("Groceries", False), ("Hidden", True)])
                self.assertEqual(store.db.execute("SELECT category_id FROM transactions").fetchone(), (2,))
                self.assertEqual(store.db.execute("SELECT name, source FROM statements").fetchone(),
                                 ("old.csv", "/imports/old.csv"))
                store.reorder_categories(["Groceries", "Dining"])
            finally:
                store.close()
            store = Store(path)
            try:
                self.assertEqual(store.active_categories(), ["Groceries", "Dining"])
                self.assertEqual(store.db.execute("SELECT category_id FROM transactions").fetchone(), (2,))
            finally:
                store.close()


class StatementNameTest(unittest.TestCase):
    def test_rename_survives_reopen_and_preserves_source_and_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.db"
            source = Path(directory) / "original.csv"
            source.write_text("MerchantName,Amount,SaleDate,PostDate\nShop,12,2026-12-01,2026-12-01\n")
            store = Store(path)
            try:
                sid, _, _ = store.import_statement(source)
                tid = store.rows(sid)[0][0]
                store.set_category(tid, "Shopping")
                before = store.rows(sid)
                store.rename_statement(sid, "  December / Visa  ")
                for name in ["", " \t ", None]:
                    with self.assertRaises(ItemizeError):
                        store.rename_statement(sid, name)
                with self.assertRaises(ItemizeError):
                    store.rename_statement(999, "Missing")
                self.assertEqual(store.rows(sid), before)
                with self.assertRaisesRegex(ItemizeError, "source statement"):
                    store.export(sid, source)
            finally:
                store.close()
            store = Store(path)
            try:
                self.assertEqual(store.statements(), [(sid, "December / Visa", "", 1, 1)])
                self.assertEqual(store.rows(sid), before)
                self.assertEqual(store.db.execute("SELECT source FROM statements").fetchone(), (str(source.resolve()),))
            finally:
                store.close()

    def test_version_four_migration_preserves_statements(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "old.db"
            store = Store(path)
            try:
                sid, _, _ = store.import_statement(
                    "/imports/old.csv", text="MerchantName,Amount,SaleDate,PostDate\nShop,12,2026-12-01,2026-12-01\n")
                rows = store.rows(sid)
                with store.db:
                    store.db.execute("ALTER TABLE statements DROP COLUMN name")
                    store.db.execute("PRAGMA user_version = 4")
            finally:
                store.close()
            store = Store(path)
            try:
                self.assertEqual(store.statements(), [(sid, "old.csv", "", 0, 1)])
                self.assertEqual(store.rows(sid), rows)
                self.assertEqual(store.db.execute("PRAGMA user_version").fetchone()[0], VERSION)
                store.rename_statement(sid, "Updated")
                self.assertEqual(store.statements()[0][1], "Updated")
            finally:
                store.close()


class ConfigSampleMigrationTest(unittest.TestCase):
    def test_version_five_migration_preserves_configs(self):
        columns = {"MerchantName": "Description", "Amount": "Amount", "SaleDate": "Date", "PostDate": "Date"}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "old.db"
            store = Store(path)
            try:
                store.save_config("visa", Config("Visa", columns, "%m/%d/%Y", True))
                with store.db:
                    store.db.execute("ALTER TABLE card_configs DROP COLUMN sample")
                    store.db.execute("PRAGMA user_version = 5")
            finally:
                store.close()
            store = Store(path)
            try:
                self.assertEqual(store.db.execute("PRAGMA user_version").fetchone()[0], VERSION)
                self.assertEqual(store.configs(), [("visa", Config("Visa", columns, "%m/%d/%Y", True))])
                self.assertIsNone(store.config_sample("visa"))
                store.save_config("visa", store.get_config("visa"), "Description,Amount,Date\n")
                self.assertEqual(store.config_sample("visa"), "Description,Amount,Date\n")
            finally:
                store.close()
