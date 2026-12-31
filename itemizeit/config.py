"""Card configurations: how to map an issuer's CSV to the canonical fields."""
import json
import re
from dataclasses import dataclass
from pathlib import Path

from .csvio import REQUIRED, ItemizeError


@dataclass(frozen=True)
class Config:
    card_name: str
    columns: dict
    date_format: str = "%Y-%m-%d"
    negate_amount: bool = False


def load_config(directory: Path, name: str) -> Config:
    if not re.fullmatch(r"[\w-]+", name):
        raise ItemizeError(f"invalid config name '{name}'")
    path = directory / f"{name}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise ItemizeError(f"no config '{name}' in {directory}") from e
    except (OSError, UnicodeDecodeError, ValueError) as e:
        raise ItemizeError(f"cannot read config {path}: {e}") from e
    return _parse(data, path)


def list_configs(directory: Path):
    """Return [(name, Config)] sorted by name."""
    if not directory.is_dir():
        return []
    return [(p.stem, load_config(directory, p.stem)) for p in sorted(directory.glob("*.json"))]


def _parse(data, path) -> Config:
    def fail(message):
        raise ItemizeError(f"config {path}: {message}")

    if not isinstance(data, dict):
        fail("must be a JSON object")
    unknown = set(data) - {"Card Name", "Columns", "Date Format", "Negate Amount"}
    if unknown:
        fail(f"unknown settings: {', '.join(sorted(unknown))}")
    card = data.get("Card Name")
    if not isinstance(card, str) or not card.strip():
        fail("'Card Name' must be a non-empty string")
    columns = data.get("Columns")
    if not isinstance(columns, dict) or set(columns) != set(REQUIRED):
        fail(f"'Columns' must map exactly: {', '.join(REQUIRED)}")
    if not all(isinstance(v, str) and v for v in columns.values()):
        fail("'Columns' values must be non-empty column names")
    date_format = data.get("Date Format", "%Y-%m-%d")
    if not isinstance(date_format, str) or not date_format:
        fail("'Date Format' must be a non-empty string")
    negate = data.get("Negate Amount", False)
    if not isinstance(negate, bool):
        fail("'Negate Amount' must be true or false")
    return Config(card.strip(), columns, date_format, negate)
