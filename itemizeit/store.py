import json
import sqlite3
from pathlib import Path

from .csvio import ItemizeError, key, read_statement, write_export

VERSION = 2
SEED = ["Groceries", "Dining", "Transportation", "Shopping", "Bills & Utilities", "Other"]

SCHEMA = """
CREATE TABLE categories (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    hidden INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE statements (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    card_name TEXT NOT NULL
);
CREATE TABLE transactions (
    id INTEGER PRIMARY KEY,
    card_name TEXT NOT NULL,
    merchant TEXT NOT NULL,
    merchant_key TEXT NOT NULL,
    sale_date TEXT NOT NULL,
    amount TEXT NOT NULL,
    category_id INTEGER REFERENCES categories(id),
    notes TEXT NOT NULL DEFAULT '',
    categorized_seq INTEGER,
    UNIQUE (card_name, merchant, sale_date, amount)
);
CREATE TABLE statement_rows (
    statement_id INTEGER NOT NULL REFERENCES statements(id),
    line INTEGER NOT NULL,
    transaction_id INTEGER NOT NULL REFERENCES transactions(id),
    -- Canonical [MerchantName, Amount, SaleDate, PostDate] as imported.
    fields TEXT NOT NULL,
    PRIMARY KEY (statement_id, line)
);
"""


def merchant_key(merchant):
    return " ".join(merchant.split()).casefold()


class Store:
    def __init__(self, path: Path):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA foreign_keys = ON")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            with self.db:
                self.db.executescript(SCHEMA)
                self.db.executemany("INSERT INTO categories (name) VALUES (?)", [(n,) for n in SEED])
                self.db.execute(f"PRAGMA user_version = {VERSION}")
        elif version != VERSION:
            self.db.close()
            raise ItemizeError(f"{path} uses an older format; delete it to start over")

    def close(self):
        self.db.close()

    def import_statement(self, path: Path, config=None):
        """Return (statement_id, new_count, duplicate_lines)."""
        rows = read_statement(path, config)
        card = config.card_name if config else ""
        new, duplicates, seen = 0, [], set()
        with self.db:
            sid = self.db.execute(
                "INSERT INTO statements (source, card_name) VALUES (?, ?)", (str(path.resolve()), card)
            ).lastrowid
            for line, fields in rows:
                merchant, amount, sale_date, _ = fields
                k = key(card, merchant, sale_date, amount)
                if k in seen:
                    duplicates.append(line)
                    continue
                seen.add(k)
                found = self.db.execute(
                    "SELECT id FROM transactions WHERE card_name = ? AND merchant = ? AND sale_date = ? AND amount = ?",
                    k,
                ).fetchone()
                if found:
                    tid = found[0]
                    duplicates.append(line)
                else:
                    tid = self.db.execute(
                        """INSERT INTO transactions (card_name, merchant, merchant_key, sale_date, amount)
                           VALUES (?, ?, ?, ?, ?)""",
                        (*k[:2], merchant_key(k[1]), *k[2:]),
                    ).lastrowid
                    new += 1
                self.db.execute(
                    "INSERT INTO statement_rows VALUES (?, ?, ?, ?)", (sid, line, tid, json.dumps(fields))
                )
        return sid, new, duplicates

    def statements(self):
        """Return [(id, source, categorized, total)]."""
        return self.db.execute(
            """SELECT s.id, s.source, COUNT(t.category_id), COUNT(r.line)
               FROM statements s
               LEFT JOIN statement_rows r ON r.statement_id = s.id
               LEFT JOIN transactions t ON t.id = r.transaction_id
               GROUP BY s.id ORDER BY s.id"""
        ).fetchall()

    def _statement(self, sid):
        row = self.db.execute("SELECT source, card_name FROM statements WHERE id = ?", (sid,)).fetchone()
        if not row:
            raise ItemizeError(f"no statement {sid}")
        return row

    def uncategorized(self, sid):
        """Return [(transaction_id, merchant, sale_date, amount)] in source order, as imported."""
        self._statement(sid)
        rows = self.db.execute(
            """SELECT t.id, r.fields
               FROM statement_rows r JOIN transactions t ON t.id = r.transaction_id
               WHERE r.statement_id = ? AND t.category_id IS NULL ORDER BY r.line""",
            (sid,),
        ).fetchall()
        return [(tid, m, d, a) for tid, (m, a, d, _) in ((tid, json.loads(f)) for tid, f in rows)]

    def active_categories(self):
        return [r[0] for r in self.db.execute("SELECT name FROM categories WHERE hidden = 0 ORDER BY id")]

    def suggest(self, tid):
        row = self.db.execute(
            """SELECT c.name FROM transactions t
               JOIN categories c ON c.id = t.category_id AND c.hidden = 0
               WHERE t.merchant_key = (SELECT merchant_key FROM transactions WHERE id = ?) AND t.id != ?
               GROUP BY c.id ORDER BY COUNT(*) DESC, MAX(t.categorized_seq) DESC, c.id LIMIT 1""",
            (tid, tid),
        ).fetchone()
        return row[0] if row else None

    def set_category(self, tid, name):
        row = self.db.execute("SELECT id FROM categories WHERE name = ? AND hidden = 0", (name,)).fetchone()
        if not row:
            raise ItemizeError(f"no active category '{name}'")
        with self.db:
            self.db.execute(
                """UPDATE transactions SET category_id = ?,
                   categorized_seq = (SELECT COALESCE(MAX(categorized_seq), 0) + 1 FROM transactions)
                   WHERE id = ?""",
                (row[0], tid),
            )

    def set_notes(self, tid, notes):
        with self.db:
            self.db.execute("UPDATE transactions SET notes = ? WHERE id = ?", (notes, tid))

    def create_category(self, name):
        """Add a category, or restore it if hidden. Return its stored name."""
        name = name.strip()
        if not name:
            raise ItemizeError("category name is empty")
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO categories (name) VALUES (?)", (name,))
            self.db.execute("UPDATE categories SET hidden = 0 WHERE name = ?", (name,))
        return self.db.execute("SELECT name FROM categories WHERE name = ?", (name,)).fetchone()[0]

    def set_hidden(self, name, hidden):
        with self.db:
            changed = self.db.execute(
                "UPDATE categories SET hidden = ? WHERE name = ?", (int(hidden), name.strip())
            ).rowcount
        if not changed:
            raise ItemizeError(f"no category '{name}'")

    def export(self, sid, out: Path):
        """Append the statement's rows to out; return (added, already_present)."""
        source, card = self._statement(sid)
        if out.resolve() == Path(source):
            raise ItemizeError("refusing to write to the source statement")
        rows = self.db.execute(
            """SELECT r.fields, COALESCE(c.name, ''), t.notes
               FROM statement_rows r JOIN transactions t ON t.id = r.transaction_id
               LEFT JOIN categories c ON c.id = t.category_id
               WHERE r.statement_id = ? ORDER BY r.line""",
            (sid,),
        ).fetchall()
        return write_export(out, [json.loads(f) + [card, c, n] for f, c, n in rows])
