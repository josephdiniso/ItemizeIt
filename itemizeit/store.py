import json
import sqlite3
from pathlib import Path

from .config import Config, check_name, validate
from .csvio import REQUIRED, ItemizeError, key, parse_statement, read_statement, write_export

VERSION = 6
KEEP = object()  # save_config: leave any stored sample statement unchanged.
CONFIG_COLUMNS = ("name, card_name, merchant_column, amount_column, sale_date_column, post_date_column, "
                  "date_format, negate_amount")
SEED = ["Groceries", "Dining", "Transportation", "Shopping", "Bills & Utilities", "Other"]

SCHEMA = """
CREATE TABLE categories (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    hidden INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE card_configs (
    name TEXT PRIMARY KEY COLLATE NOCASE,
    card_name TEXT NOT NULL,
    merchant_column TEXT NOT NULL,
    amount_column TEXT NOT NULL,
    sale_date_column TEXT NOT NULL,
    post_date_column TEXT NOT NULL,
    date_format TEXT NOT NULL,
    negate_amount INTEGER NOT NULL,
    -- Sample statement CSV used to set up the mapping, shown again when editing.
    sample TEXT
);
CREATE TABLE statements (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    name TEXT NOT NULL,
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
                self.db.executemany("INSERT INTO categories (sort_order, name) VALUES (?, ?)", enumerate(SEED, 1))
                self.db.execute(f"PRAGMA user_version = {VERSION}")
        elif 3 <= version < VERSION:
            with self.db:
                self.db.execute("BEGIN")
                if version < 4:
                    self.db.execute("ALTER TABLE categories ADD COLUMN sort_order INTEGER NOT NULL DEFAULT 0")
                    self.db.execute("UPDATE categories SET sort_order = id")
                if version < 5:
                    self.db.execute("ALTER TABLE statements ADD COLUMN name TEXT NOT NULL DEFAULT ''")
                    self.db.executemany("UPDATE statements SET name = ? WHERE id = ?",
                                        [(Path(source).name, sid) for sid, source in
                                         self.db.execute("SELECT id, source FROM statements").fetchall()])
                if self.db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'card_configs'").fetchone():
                    self.db.execute("ALTER TABLE card_configs ADD COLUMN sample TEXT")
                self.db.execute(f"PRAGMA user_version = {VERSION}")
        elif version != VERSION:
            self.db.close()
            raise ItemizeError(f"{path} uses an older format; delete it to start over")

    def close(self):
        self.db.close()

    def import_statement(self, source, config=None, text=None):
        """Import a statement file, or uploaded text named source. Return (statement_id, new_count, duplicate_lines)."""
        if text is None:
            rows, source = read_statement(source, config), str(Path(source).resolve())
        else:
            rows = parse_statement(text, config)
        card = config.card_name if config else ""
        new, duplicates, seen = 0, [], set()
        with self.db:
            sid = self.db.execute(
                "INSERT INTO statements (source, name, card_name) VALUES (?, ?, ?)", (source, Path(source).name, card)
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
        """Return [(id, name, card_name, categorized, total)]."""
        return self.db.execute(
            """SELECT s.id, s.name, s.card_name, COUNT(t.category_id), COUNT(r.line)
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

    def remove_statement(self, sid):
        """Delete a statement and transactions not used by another statement."""
        with self.db:
            self._statement(sid)
            transactions = self.db.execute(
                "SELECT DISTINCT transaction_id FROM statement_rows WHERE statement_id = ?", (sid,)
            ).fetchall()
            self.db.execute("DELETE FROM statement_rows WHERE statement_id = ?", (sid,))
            self.db.execute("DELETE FROM statements WHERE id = ?", (sid,))
            self.db.executemany(
                """DELETE FROM transactions WHERE id = ? AND NOT EXISTS
                   (SELECT 1 FROM statement_rows WHERE transaction_id = transactions.id)""", transactions
            )

    def rename_statement(self, sid, name):
        if not isinstance(name, str) or not name.strip():
            raise ItemizeError("statement name must not be blank")
        with self.db:
            self._statement(sid)
            self.db.execute("UPDATE statements SET name = ? WHERE id = ?", (name.strip(), sid))

    def rows(self, sid):
        """Return [(transaction_id, merchant, sale_date, amount, category, notes)] in source order, as imported."""
        self._statement(sid)
        rows = self.db.execute(
            """SELECT t.id, r.fields, c.name, t.notes
               FROM statement_rows r JOIN transactions t ON t.id = r.transaction_id
               LEFT JOIN categories c ON c.id = t.category_id
               WHERE r.statement_id = ? ORDER BY r.line""",
            (sid,),
        ).fetchall()
        result = []
        for tid, fields, category, notes in rows:
            merchant, amount, sale_date, _ = json.loads(fields)
            result.append((tid, merchant, sale_date, amount, category, notes))
        return result

    def active_categories(self):
        return [name for name, hidden in self.categories() if not hidden]

    def categories(self):
        """Return [(name, hidden)] in saved review order."""
        return [(n, bool(h)) for n, h in self.db.execute("SELECT name, hidden FROM categories ORDER BY sort_order, id")]

    def reorder_categories(self, names):
        with self.db:
            categories = self.categories()
            active = [name for name, hidden in categories if not hidden]
            if (not isinstance(names, list) or any(not isinstance(name, str) for name in names)
                    or len(names) != len(active) or set(names) != set(active)):
                raise ItemizeError("order must contain each active category exactly once")
            order = names + [name for name, hidden in categories if hidden]
            self.db.executemany("UPDATE categories SET sort_order = ? WHERE name = ?", enumerate(order, 1))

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
        if not self.db.execute("SELECT 1 FROM transactions WHERE id = ?", (tid,)).fetchone():
            raise ItemizeError(f"no transaction {tid}")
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

    def update_transaction(self, tid, category, notes):
        """Save inline category and notes edits together, preserving unchanged hidden categories."""
        with self.db:
            current = self.db.execute(
                "SELECT category_id, categorized_seq FROM transactions WHERE id = ?", (tid,)
            ).fetchone()
            if current is None:
                raise ItemizeError(f"no transaction {tid}")
            category_id, stored_name = None, None
            if category is not None:
                found = self.db.execute(
                    "SELECT id, name FROM categories WHERE name = ? AND (hidden = 0 OR id = ?)",
                    (category, current[0]),
                ).fetchone()
                if found is None:
                    raise ItemizeError(f"no active category '{category}'")
                category_id, stored_name = found
            sequence = current[1]
            if category_id is None:
                sequence = None
            elif category_id != current[0]:
                sequence = self.db.execute(
                    "SELECT COALESCE(MAX(categorized_seq), 0) + 1 FROM transactions"
                ).fetchone()[0]
            self.db.execute(
                "UPDATE transactions SET category_id = ?, notes = ?, categorized_seq = ? WHERE id = ?",
                (category_id, notes, sequence, tid),
            )
        return {"category": stored_name, "notes": notes}

    def skip(self, tid):
        with self.db:
            changed = self.db.execute(
                "UPDATE transactions SET category_id = NULL, categorized_seq = NULL WHERE id = ?", (tid,)
            ).rowcount
        if not changed:
            raise ItemizeError(f"no transaction {tid}")

    def create_category(self, name):
        """Add a category, or restore it if hidden. Return its stored name."""
        name = name.strip()
        if not name:
            raise ItemizeError("category name is empty")
        with self.db:
            self.db.execute(
                """INSERT OR IGNORE INTO categories (name, sort_order)
                   SELECT ?, COALESCE(MAX(sort_order), 0) + 1 FROM categories""", (name,)
            )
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
        """Append reviewed rows to out; return (added, already_present)."""
        return write_export(out, [row["fields"] for row in self.export_rows([sid], out)])

    def export_rows(self, statement_ids, out: Path):
        """Collect reviewed transactions once across statements, in selection order."""
        result, seen = [], set()
        for sid in statement_ids:
            source, card = self._statement(sid)
            if out.resolve() == Path(source).resolve():
                raise ItemizeError("refusing to write to the source statement")
            rows = self.db.execute(
                """SELECT t.id, r.fields, c.name, t.notes
                   FROM statement_rows r JOIN transactions t ON t.id = r.transaction_id
                   JOIN categories c ON c.id = t.category_id
                   WHERE r.statement_id = ? ORDER BY r.line""", (sid,)
            ).fetchall()
            for tid, fields, category, notes in rows:
                if tid not in seen:
                    result.append({"id": tid, "fields": json.loads(fields) + [card, category, notes]})
                    seen.add(tid)
        return result

    def save_config(self, name, config: Config, sample=KEEP):
        """Validate and save a card config, replacing any config with the same name.

        sample is the sample statement CSV text, or None to clear it. By default a
        replaced config keeps its stored sample.
        """
        name, config = check_name(name), validate(config)
        if sample is not KEEP and sample is not None and not isinstance(sample, str):
            raise ItemizeError("sample statement must be text")
        columns = CONFIG_COLUMNS.split(", ")
        updates = columns + ([] if sample is KEEP else ["sample"])
        with self.db:
            self.db.execute(
                f"""INSERT INTO card_configs ({CONFIG_COLUMNS}, sample) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (name) DO UPDATE SET {", ".join(f"{c} = excluded.{c}" for c in updates)}""",
                (name, config.card_name, *(config.columns[f] for f in REQUIRED),
                 config.date_format, int(config.negate_amount), None if sample is KEEP else sample),
            )

    def get_config(self, name) -> Config:
        row = self.db.execute(f"SELECT {CONFIG_COLUMNS} FROM card_configs WHERE name = ?", (name,)).fetchone()
        if not row:
            raise ItemizeError(f"no config '{name}'")
        return _config(row)

    def config_sample(self, name):
        """Return the sample statement saved with a config, or None."""
        row = self.db.execute("SELECT sample FROM card_configs WHERE name = ?", (name,)).fetchone()
        if not row:
            raise ItemizeError(f"no config '{name}'")
        return row[0]

    def configs(self):
        """Return [(name, Config)] sorted by name."""
        rows = self.db.execute(f"SELECT {CONFIG_COLUMNS} FROM card_configs ORDER BY name").fetchall()
        return [(row[0], _config(row)) for row in rows]

    def remove_config(self, name):
        with self.db:
            if not self.db.execute("DELETE FROM card_configs WHERE name = ?", (name,)).rowcount:
                raise ItemizeError(f"no config '{name}'")


def _config(row) -> Config:
    _, card, *columns, date_format, negate = row
    return Config(card, dict(zip(REQUIRED, columns)), date_format, bool(negate))
