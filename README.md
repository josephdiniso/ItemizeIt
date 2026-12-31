# ItemizeIt

## What it is

- Personal tool to categorize credit card statements, one transaction at a time.

## How it works

- Import a statement -> review transactions -> export an itemized CSV.
- Progress is saved locally (SQLite), so review can stop and resume.

## Usage

### 1. Import a statement

```sh
python3 -m itemizeit import statement.csv
```

```text
Imported statement number is 1: 3 new rows imported
```

For a card's own CSV format, add a [card config](docs/cli.md#card-configs) and
pass `--config NAME`. Its card name is added to every row.

```sh
python3 -m itemizeit import --config example_card card_statement.csv
```

### 2. Review it

Categorize statement 1 one transaction at a time.

```sh
python3 -m itemizeit review 1
```

```text
[1/3] 2026-12-01  Corner Grocer  42.10
1) Groceries  2) Dining  3) Transportation  4) Shopping  5) Bills & Utilities  6) Other
Category [Enter=suggestion, #, name, +new, s, q]: 1
Notes: weekly shop

[2/3] 2026-12-03  Cafe, Bistro  8.50
1) Groceries  2) Dining  3) Transportation  4) Shopping  5) Bills & Utilities  6) Other
Category [Enter=suggestion, #, name, +new, s, q]: +Coffee Shops
Notes:

[3/3] 2026-12-05  Metro Transit  2.75
1) Groceries  2) Dining  3) Transportation  4) Shopping  5) Bills & Utilities  6) Other  7) Coffee Shops
Category [Enter=suggestion, #, name, +new, s, q]: s
```

### 3. Export it

Write statement 1 with `Card Name`, `Category`, and `Notes` added. If the file exists, only new
rows are appended, so statements from different cards can share one file.

```sh
python3 -m itemizeit export 1 itemized.csv
```

```text
Exported statement 1 to itemized.csv: 3 added, 0 already present
```

`itemized.csv`:

```csv
MerchantName,Amount,SaleDate,PostDate,Card Name,Category,Notes
Corner Grocer,42.10,2026-12-01,2026-12-02,,Groceries,weekly shop
"Cafe, Bistro",8.50,2026-12-03,2026-12-04,,Coffee Shops,
Metro Transit,2.75,2026-12-05,2026-12-05,,,
```

## Input

- CSV with `MerchantName`, `Amount`, `SaleDate`, `PostDate` (dates `YYYY-MM-DD`),
  or any CSV described by a card config.
- Extra columns are ignored; output always has these four plus `Card Name`,
  `Category`, and `Notes`.

## Roadmap

- Add the ability to translate different credit card statements to a common format.
- Add a swipe-style web UI.
- Add support for BYO decision model to help categorize suggestions.

## Development

- Python 3.10+, standard library only.
- `python3 -m unittest discover -v`
- Architecture: [docs/architecture.md](docs/architecture.md)
- CLI reference: [docs/cli.md](docs/cli.md)
