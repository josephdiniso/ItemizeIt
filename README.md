# ItemizeIt

## What it is

- Personal tool to categorize credit card statements, one transaction at a time.

## How it works

- Import a statement -> review transactions -> export an itemized CSV.
- Progress is saved locally (SQLite), so review can stop and resume.

## Usage (web app)

Run the app in your browser. It does everything below: import, review, export,
card setup, and categories. It only runs on this computer, and your data stays
in the local SQLite file.

```sh
python3 -m itemizeit serve
```

Select one or more statements and click **Preview & export**. Choose a destination
path and either create a new CSV or append to an existing one. The initial path is
`~/Documents/ItemizeIt/itemized.csv` (change with `--export PATH`).

Only categorized transactions are exported; skipping excludes a transaction until
you categorize it again. Edit Category and Notes directly in the preview without
changing the database. Category totals update as you edit. Append leaves existing
rows untouched and omits duplicates from the preview. **New CSV (do not overwrite)**
refuses an existing file; **New CSV (can overwrite)** replaces it with the previewed rows.

During review, use **Reorder** to drag categories or move them with the arrow
buttons. The order and number shortcuts are saved across statements and restarts.

Open a statement's **Transactions** view to see every row and save Category and
Notes edits directly to SQLite. Click a row to save its edits and open that exact
transaction in card-by-card review. Statement and review pages have their own URLs;
browser Back/Forward and refresh preserve navigation without adding a history
entry for every card.

Use **Rename** beside a statement to change its display name without changing
the source file or transactions. Use **Remove** to delete it and its unshared transactions.
Transactions used by other statements and CSV files already exported are kept.

Click Quit in the app when you're done.

## Usage (command line)

### 1. Import a statement

```sh
python3 -m itemizeit import statement.csv
```

```text
Imported statement number is 1: 3 new rows imported
```

For a card's own CSV format, save a [card config](docs/cli.md#card-configs) once,
then pass `--config NAME`. Its card name is added to every row.

```sh
python3 -m itemizeit configs load example_card tests/data/configs/example_card.json
python3 -m itemizeit import --config example_card tests/data/example_card_issuer.csv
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

Write the categorized transactions from statement 1 with `Card Name`, `Category`,
and `Notes` added. If the file exists, only new rows are appended, so statements
from different cards can share one file.

```sh
python3 -m itemizeit export 1 itemized.csv
```

```text
Exported statement 1 to itemized.csv: 2 added, 0 already present
```

`itemized.csv`:

```csv
MerchantName,Amount,SaleDate,PostDate,Card Name,Category,Notes
Corner Grocer,42.10,2026-12-01,2026-12-02,,Groceries,weekly shop
"Cafe, Bistro",8.50,2026-12-03,2026-12-04,,Coffee Shops,
```

## Input

- CSV with `MerchantName`, `Amount`, `SaleDate`, `PostDate` (dates `YYYY-MM-DD`),
  or any CSV described by a card config.
- Extra columns are ignored; output always has these four plus `Card Name`,
  `Category`, and `Notes`.
- Empty and negative source amounts are skipped before any sign flip; zero is
  kept. Existing statements are unchanged until removed and reimported.

## Roadmap

- Add the ability to translate different credit card statements to a common format.
- Package the web app as a Mac app.
- Add support for BYO decision model to help categorize suggestions.

## Development

- Python 3.10+, standard library only.
- `python3 -m unittest discover -v`
- Architecture: [docs/architecture.md](docs/architecture.md)
- CLI reference: [docs/cli.md](docs/cli.md)
