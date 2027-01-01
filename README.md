# ItemizeIt

## What it is

- Personal tool to categorize credit card statements, one transaction at a time.
- Use it either as a local web app (preferred) or a CLI tool.

## How it works

- Import a statement -> review transactions -> export an itemized CSV.
- Progress is saved locally with SQLite so review can stop and resume.

## Usage (packaged app)

**[Download for Linux](https://github.com/josephdiniso/ItemizeIt/releases/latest/download/ItemizeIt-linux-x86_64.tar.gz)**
| **[Download for Intel Mac](https://github.com/josephdiniso/ItemizeIt/releases/latest/download/ItemizeIt-macos-x86_64.zip)**

No Python installation or GitHub account is needed. Downloads are published in
[GitHub Releases](https://github.com/josephdiniso/ItemizeIt/releases).

**Linux (x86_64, glibc 2.35 or newer):**

Expected to work on modern glibc-based distributions, including Ubuntu 22.04+
and Debian 12+. Built and tested on Ubuntu 22.04; other distributions are not yet verified.

```sh
tar -xzf ItemizeIt-linux-x86_64.tar.gz
./ItemizeIt/ItemizeIt
```

Keep the entire extracted `ItemizeIt` folder together.

**Intel Mac (macOS 15 or newer):** unzip `ItemizeIt-macos-x86_64.zip` and open
`ItemizeIt.app`. If macOS blocks the unsigned app, allow it in
**System Settings > Privacy & Security**.

The app opens in your browser. Use **Quit** in the app to stop it. Data is saved
at `~/.local/share/itemizeit/itemizeit.db`, not inside the downloaded package.
To use a different existing database on Linux:

```sh
./ItemizeIt/ItemizeIt --db /path/to/itemizeit.db serve
```

The packaged executable also accepts the CLI commands below in place of
`python3 -m itemizeit`. See [build details](docs/builds.md) for local packaging.

## Usage (web app)

Run the app in your browser. It does everything below: import, review, export,
card setup, and categories. It only runs on this computer, and your data stays
in the local SQLite file.

```sh
python3 -m itemizeit serve
```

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

- [X] Add the ability to translate different credit card statements to a common format.
- [X] Package the web app as a Linux/Mac app.
- [ ] Add support for BYO decision model to help categorize suggestions.

## Development

- Python 3.10+, standard library only.
- [Download builds or package locally](docs/builds.md) for Intel macOS and x86_64 Linux.
- `python3 -m unittest discover -v`
- Architecture: [docs/architecture.md](docs/architecture.md)
- CLI reference: [docs/cli.md](docs/cli.md)
