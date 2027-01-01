"""Card configs: how to map an issuer's CSV to the canonical fields."""
from dataclasses import dataclass

from .csvio import REQUIRED, ItemizeError

KEYS = {"Card Name", "Columns", "Date Format", "Negate Amount"}


@dataclass(frozen=True)
class Config:
    card_name: str
    columns: dict
    date_format: str = "%Y-%m-%d"
    negate_amount: bool = False


def check_name(name: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise ItemizeError("config name must be a non-empty string")
    return name


def validate(config: Config) -> Config:
    """Return config with a trimmed card name, or raise ItemizeError."""
    card, columns = config.card_name, config.columns
    if not isinstance(card, str) or not card.strip():
        raise ItemizeError("'Card Name' must be a non-empty string")
    if not isinstance(columns, dict) or set(columns) != set(REQUIRED):
        raise ItemizeError(f"'Columns' must map exactly: {', '.join(REQUIRED)}")
    if not all(isinstance(v, str) and v for v in columns.values()):
        raise ItemizeError("'Columns' values must be non-empty column names")
    if not isinstance(config.date_format, str) or not config.date_format:
        raise ItemizeError("'Date Format' must be a non-empty string")
    if not isinstance(config.negate_amount, bool):
        raise ItemizeError("'Negate Amount' must be true or false")
    return Config(card.strip(), dict(columns), config.date_format, config.negate_amount)


def from_dict(data) -> Config:
    """Parse the JSON form used by `configs load` and `configs show`."""
    if not isinstance(data, dict):
        raise ItemizeError("config must be a JSON object")
    unknown = set(data) - KEYS
    if unknown:
        raise ItemizeError(f"unknown config settings: {', '.join(sorted(unknown))}")
    return validate(Config(
        data.get("Card Name"),
        data.get("Columns"),
        data.get("Date Format", "%Y-%m-%d"),
        data.get("Negate Amount", False),
    ))


def to_dict(config: Config) -> dict:
    return {
        "Card Name": config.card_name,
        "Columns": {f: config.columns[f] for f in REQUIRED},
        "Date Format": config.date_format,
        "Negate Amount": config.negate_amount,
    }
