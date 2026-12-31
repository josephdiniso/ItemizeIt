import csv
import io
import re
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
    """Return [(line, [MerchantName, Amount, SaleDate, PostDate])] in canonical form.

    A config maps issuer columns, parses its date format, and can negate amounts. Raises
    ItemizeError listing every problem.
    """
    columns = config.columns if config else {f: f for f in REQUIRED}
    fmt = config.date_format if config else None
    try:
        with path.open(newline="", encoding="utf-8-sig") as f:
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
                if not get("MerchantName"):
                    errors.append(f"line {line}: {columns['MerchantName']} is empty")
                amount = get("Amount")
                if not AMOUNT.fullmatch(amount):
                    errors.append(f"line {line}: {columns['Amount']} must be a plain decimal")
                elif config and config.negate_amount:
                    amount = _negate(amount)
                dates = [_date(get(f), fmt) for f in ("SaleDate", "PostDate")]
                for f, value in zip(("SaleDate", "PostDate"), dates):
                    if value is None:
                        errors.append(f"line {line}: {columns[f]} must match {fmt or 'YYYY-MM-DD'}")
                rows.append((line, [fields[col["MerchantName"]], amount, *dates]))
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise ItemizeError(f"cannot read {path}: {e}") from e
    if errors:
        raise ItemizeError("\n".join(errors))
    return rows


def key(card, merchant, sale_date, amount):
    """Deduplication key: card, trimmed merchant, sale date, and exact decimal amount."""
    return card.strip(), merchant.strip(), sale_date.strip(), format(Decimal(amount.strip()).normalize(), "f")


def write_export(path: Path, rows):
    """Append rows (in OUTPUT column order) not already in the file; return (added, present)."""
    try:
        text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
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
        new = [r for r in rows if _output_key(r) not in existing]
        with path.open("a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            if not text:
                writer.writerow(OUTPUT)
            elif not text.endswith("\n"):
                f.write("\r\n")
            writer.writerows(new)
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise ItemizeError(f"cannot write {path}: {e}") from e
    return len(new), len(rows) - len(new)


def _output_key(row):
    merchant, amount, sale_date, _, card = row[:5]
    return key(card, merchant, sale_date, amount)
