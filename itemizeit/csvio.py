import csv
import io
import os
import re
import tempfile
from datetime import datetime
from decimal import Decimal
from pathlib import Path

REQUIRED = ["MerchantName", "Amount", "SaleDate", "PostDate"]
CARD = "Card Name"
ADDED = ["Category", "Notes"]
OUTPUT = REQUIRED + [CARD] + ADDED
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
AMOUNT = re.compile(r"[+-]?\d+(\.\d+)?")


class ItemizeError(Exception):
    pass


def _date(text, fmt):
    """Return the ISO date for text in fmt, or None. Without a format, require strict YYYY-MM-DD."""
    if fmt is None and not ISO_DATE.fullmatch(text):
        return None
    try:
        return datetime.strptime(text, fmt or "%Y-%m-%d").date().isoformat()
    except ValueError:
        return None


def _negate(amount):
    if Decimal(amount) == 0:
        return amount
    return amount[1:] if amount[0] == "-" else "-" + amount.lstrip("+")


def read_statement(path: Path, config=None):
    """Read a statement file; see parse_statement."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as e:
        raise ItemizeError(f"cannot read {path}: {e}") from e
    return parse_statement(text, config)


def header_row(text: str):
    """Return the CSV header row of text, or []."""
    try:
        return next(csv.reader(io.StringIO(text.lstrip("\ufeff"))), [])
    except csv.Error:
        return []


def parse_statement(text: str, config=None):
    """Return [(line, [MerchantName, Amount, SaleDate, PostDate])] in canonical form.

    A config maps issuer columns, parses its date format, and can negate amounts.
    Drops empty and negative source amounts; raises ItemizeError listing remaining problems.
    """
    columns = config.columns if config else {f: f for f in REQUIRED}
    fmt = config.date_format if config else None
    try:
        with io.StringIO(text.lstrip("\ufeff"), newline="") as f:
            reader = csv.reader(f)
            headers = next(reader, None)
            if headers is None:
                raise ItemizeError("line 1: file is empty")
            sources = list(dict.fromkeys(columns[f] for f in REQUIRED))
            missing = [c for c in sources if c not in headers]
            if missing:
                raise ItemizeError(f"line 1: missing columns: {', '.join(missing)}")
            repeated = [c for c in sources if headers.count(c) > 1]
            if repeated:
                raise ItemizeError(f"line 1: repeated columns: {', '.join(repeated)}")

            col = {f: headers.index(columns[f]) for f in REQUIRED}
            errors, rows = [], []
            for fields in reader:
                line = reader.line_num
                if len(fields) != len(headers):
                    errors.append(f"line {line}: expected {len(headers)} fields, got {len(fields)}")
                    continue
                get = lambda f: fields[col[f]].strip()
                amount = get("Amount")
                if not amount:
                    continue
                valid_amount = AMOUNT.fullmatch(amount)
                if valid_amount and Decimal(amount) < 0:
                    continue
                if not get("MerchantName"):
                    errors.append(f"line {line}: {columns['MerchantName']} is empty")
                if not valid_amount:
                    errors.append(f"line {line}: {columns['Amount']} must be a plain decimal")
                elif config and config.negate_amount:
                    amount = _negate(amount)
                dates = [_date(get(f), fmt) for f in ("SaleDate", "PostDate")]
                for f, value in zip(("SaleDate", "PostDate"), dates):
                    if value is None:
                        errors.append(f"line {line}: {columns[f]} must match {fmt or 'YYYY-MM-DD'}")
                rows.append((line, [fields[col["MerchantName"]], amount, *dates]))
    except csv.Error as e:
        raise ItemizeError(f"cannot parse CSV: {e}") from e
    if errors:
        raise ItemizeError("\n".join(errors))
    return rows


def key(card, merchant, sale_date, amount):
    """Deduplication key: card, trimmed merchant, sale date, and exact decimal amount."""
    return card.strip(), merchant.strip(), sale_date.strip(), format(Decimal(amount.strip()).normalize(), "f")


def prepare_export(path: Path, rows, mode="append"):
    """Return rows not already present, validating the destination without writing."""
    if mode not in ("new", "append", "overwrite"):
        raise ItemizeError("export mode must be 'new', 'append', or 'overwrite'")
    try:
        if mode == "new" and path.exists():
            raise ItemizeError(f"{path} already exists; choose another path or append")
        if path.exists() and not path.is_file():
            raise ItemizeError("destination must be a file")
        text = path.read_text(encoding="utf-8-sig") if mode == "append" and path.exists() else ""
        existing = set()
        if text:
            reader = csv.reader(io.StringIO(text))
            if next(reader, None) != OUTPUT:
                raise ItemizeError(f"{path} does not have the columns: {','.join(OUTPUT)}")
            for fields in reader:
                if len(fields) != len(OUTPUT):
                    raise ItemizeError(f"{path} line {reader.line_num}: expected {len(OUTPUT)} fields")
                try:
                    existing.add(_output_key(fields))
                except ArithmeticError as e:
                    raise ItemizeError(f"{path} line {reader.line_num}: invalid Amount") from e
        new = []
        for row in rows:
            row_key = _output_key(row)
            if row_key not in existing:
                new.append(row)
                existing.add(row_key)
    except (OSError, UnicodeDecodeError, csv.Error, ValueError) as e:
        raise ItemizeError(f"cannot preview {path}: {e}") from e
    return new, len(rows) - len(new)


def write_export(path: Path, rows, mode="append"):
    """Create, replace, or append a CSV; return (added, present)."""
    new, present = prepare_export(path, rows, mode)
    temporary = None
    try:
        if mode == "overwrite":
            with tempfile.NamedTemporaryFile(mode="w", newline="", encoding="utf-8", dir=path.parent,
                                             prefix=f".{path.name}.", delete=False) as f:
                temporary = Path(f.name)
                writer = csv.writer(f)
                writer.writerow(OUTPUT)
                writer.writerows(new)
            os.replace(temporary, path)
            return len(new), present
        with path.open("x" if mode == "new" else "a+", newline="", encoding="utf-8") as f:
            f.seek(0, io.SEEK_END)
            size = f.tell()
            writer = csv.writer(f)
            if not size:
                writer.writerow(OUTPUT)
            elif new:
                f.seek(0)
                if not f.read().endswith("\n"):
                    f.write("\r\n")
            writer.writerows(new)
    except (OSError, UnicodeError, csv.Error, ValueError) as e:
        raise ItemizeError(f"cannot write {path}: {e}") from e
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return len(new), present


def _output_key(row):
    merchant, amount, sale_date, _, card = row[:5]
    return key(card, merchant, sale_date, amount)
