# CLI reference

```shell
python3 -m itemizeit [-h] [--db PATH] <command> [<args>]
```

## Global options

`--db` must go before the command. `-h` works before or after it.

| Option | Description |
| --- | --- |
| `-h`, `--help` | Show help and exit. After a command, shows that command's help. |
| `--db PATH` | SQLite database to use. Created if missing. Default: `~/.local/share/itemizeit/itemizeit.db`. |

## Commands

| Command | Description |
| --- | --- |
| [`import`](#import) | Import a statement CSV. |
| [`configs`](#configs) | List, show, add, load, or remove card configs. |
| [`statements`](#statements) | List imported statements. |
| [`review`](#review) | Categorize a statement's transactions. |
| [`categories`](#categories) | List, add, hide, or restore categories. |
| [`export`](#export) | Write or append an itemized CSV. |
| [`serve`](#serve) | Run the web app on this computer. |

---

### import

```shell
itemizeit import [--config NAME] FILE
```

| Argument | Description |
| --- | --- |
| `--config NAME` | [Card config](#card-configs) that maps `FILE`'s columns and sets its card name. |
| `FILE` | Statement CSV. Without `--config`, requires `MerchantName`, `Amount`, `SaleDate`, `PostDate` with `YYYY-MM-DD` dates. |

Skips rows whose source `Amount` is empty, whitespace-only, or negative, before
applying `Negate Amount`. Zero amounts are kept. This only affects new imports;
existing statements must be removed and reimported to apply the filter.
Validates the remaining rows before saving anything; other columns are ignored. Each
import gets the next statement ID. Rows with the same card name, merchant, sale
date, and amount as another row in the file or an earlier import are reported as
duplicates; repeats within the file are dropped, and earlier matches keep their
saved category and notes.

```text
Imported statement number is 2: 1 new row imported
Found duplicates: lines 2, 4
```

--- | --- |
| `FILE` | Statement CSV. Requires `MerchantName`, `Amount`, `SaleDate`, `PostDate`. |

Validates every row before saving anything. Each import gets the next statement ID.
Rows that repeat within the file or match an earlier import are reported as
duplicates; repeats within the file are dropped, and earlier matches keep their
saved category and notes.

```text
Imported statement number is 2: 1 new row imported
Found duplicates: lines 2, 4
```

---

### configs

```shell
itemizeit configs
itemizeit configs show NAME
itemizeit configs add NAME --card-name CARD --merchant COLUMN --amount COLUMN --sale-date COLUMN --post-date COLUMN [--date-format FORMAT] [--negate-amount]
itemizeit configs load NAME FILE
itemizeit configs remove NAME
```

| Form | Description |
| --- | --- |
| (none) | List each config's name and card name. |
| `show NAME` | Print the config as JSON, in the format `load` accepts. |
| `add NAME` | Create the config from options, replacing any config named `NAME`. |
| `load NAME FILE` | Create the config from a JSON file, replacing any config named `NAME`. |
| `remove NAME` | Delete the config. Statements already imported keep their card name. |

`NAME` may contain spaces, punctuation, and Unicode; quote it when needed in the
shell. ASCII letters match case-insensitively. In the web app, Short name is
optional and defaults to Card name when left blank. The web app also saves the
sample statement used to set up a card, so editing the card shows its columns
and mappings again without choosing the file. Replacing a config with `add` or
`load` keeps any saved sample.

| `add` option | Description |
| --- | --- |
| `--card-name CARD` | Value for the `Card Name` column. Required. |
| `--merchant COLUMN` | Source column for `MerchantName`. Required. |
| `--amount COLUMN` | Source column for `Amount`. Required. |
| `--sale-date COLUMN` | Source column for `SaleDate`. Required. |
| `--post-date COLUMN` | Source column for `PostDate`. Required. |
| `--date-format FORMAT` | Python `strptime` format of the source dates. Default: `%Y-%m-%d`. |
| `--negate-amount` | Flip each amount's sign, keeping its precision. |

```text
$ itemizeit configs
amex  Amex Gold
chase  Chase Sapphire
```

---

### statements

```shell
itemizeit statements
```

Lists each statement's ID, display name (initially its source file name), and progress.

```text
1  first.csv  3/3 categorized
2  second.csv  1/2 categorized
```

---

### review

```shell
itemizeit review ID
```

| Argument | Description |
| --- | --- |
| `ID` | Statement ID from `import` or `statements`. |

Shows each uncategorized transaction in file order with any suggested category
and the numbered active categories. Choices are saved immediately.

| Input | Action |
| --- | --- |
| Enter | Accept the suggestion, or skip if there is none. |
| A number, e.g. `2` | Choose that category from the numbered list. |
| A category name, e.g. `dining` | Choose an active category by name (case-insensitive). |
| `+` and a name, e.g. `+Coffee Shops` | Create the category (or restore it if hidden) and choose it. |
| `s` | Skip this transaction; exclude it from export until categorized. |
| `q`, end of input | Quit. |

After a category is chosen, a `Notes:` prompt follows. Enter leaves notes blank.
Invalid input shows the reason and asks again.

---

### categories

```shell
itemizeit categories
itemizeit categories add NAME
itemizeit categories hide NAME
itemizeit categories restore NAME
```

| Argument | Description |
| --- | --- |
| `add NAME` | Create a category, or restore it if hidden. |
| `hide NAME` | Stop offering and suggesting it. Existing labels are kept. |
| `restore NAME` | Make a hidden category active again. |

Names are case-insensitive. Every form prints the active categories afterwards.
New databases start with Groceries, Dining, Transportation, Shopping,
Bills & Utilities, and Other.

---

### export

```shell
itemizeit export ID OUT
```

| Argument | Description |
| --- | --- |
| `ID` | Statement ID. |
| `OUT` | Output CSV path. Created if missing, otherwise appended to. |

Writes only categorized transactions, with columns
`MerchantName,Amount,SaleDate,PostDate,Card Name,Category,Notes`. Skipped and
unreviewed transactions are excluded. Rows whose card name, merchant, sale date, and amount are already in
`OUT` are skipped, and existing rows are never changed. `Card Name` is blank for
statements imported without a config.

Fails without writing if `OUT` is the statement's source file, has different
columns, or contains an invalid row.

```text
Exported statement 2 to itemized.csv: 1 added, 1 already present
```

---

### serve

```shell
itemizeit serve [--port PORT] [--export PATH] [--no-browser]
```

| Argument | Description |
| --- | --- |
| `--port PORT` | Port to listen on. Default: any free port. |
| `--export PATH` | Initial destination suggested by the web export screen. Default: `~/Documents/ItemizeIt/itemized.csv`. |
| `--no-browser` | Print the link without opening a browser. |

Runs the web app on `127.0.0.1` only and opens it in the browser. The web app
does everything the other commands do: import, review, export, cards, and
categories. The link includes a secret token that changes on every start, so
only the browser opened with that link can use the app. Runs until Quit in the
app or Ctrl+C.

Select statement checkboxes and use **Preview & export** to combine reviewed
transactions into one CSV. Choose a path on the server's computer and either
**New CSV (do not overwrite)**, **New CSV (can overwrite)** (replaces the entire
file), or **Append to CSV** (keeps existing rows).
Shared transactions appear once; append previews exclude rows already in the file.
Category and Notes can be edited inline for this export only, without changing
the database or category suggestions. The preview shows category totals and a
grand total, updating as categories are edited. Skipping a previously categorized transaction
clears its category; later exports exclude it, but files already written are unchanged.
The web statement list has **Rename** to change the display name while preserving
the original source path and transactions. It also has **Remove**, which deletes a statement and its
unshared transactions after confirmation. Shared transactions and existing CSVs
are kept.

During web review, **Reorder** allows dragging categories or moving them with
arrow buttons. The order is saved in SQLite and also controls the CLI's numbered
choices. Existing version-3 databases are upgraded in place without losing data.

Web routes include `/statements`, `/statements/ID` for the all-transactions table,
and `/statements/ID/review/TRANSACTION_ID` for a specific review card. Browser
Back/Forward and refresh work on these pages; advancing cards replaces the review
URL instead of adding history entries. **Transactions** opens the table, where
Category and Notes edits are saved to SQLite with each row's **Save** button.
Clicking a transaction saves its pending row edits and opens it in review.
Unlike export-preview edits, these changes affect future reviews and exports.

```text
ItemizeIt is running at http://127.0.0.1:52431/#token=...
Use Quit in the app or press Ctrl+C to stop.
```

## Card configs

A card config maps an issuer's CSV columns to the required fields. Configs are
stored in the database. `configs load` and `configs show` use this JSON form:

```json
{
  "Card Name": "Chase Sapphire",
  "Columns": {
    "MerchantName": "Description",
    "Amount": "Amount",
    "SaleDate": "Transaction Date",
    "PostDate": "Post Date"
  },
  "Date Format": "%m/%d/%Y",
  "Negate Amount": true
}
```

| Setting | Required | Description |
| --- | --- | --- |
| `Card Name` | Yes | Written to the `Card Name` output column. |
| `Columns` | Yes | Source column for each of `MerchantName`, `Amount`, `SaleDate`, `PostDate`. One column may feed both dates. |
| `Date Format` | No | Python `strptime` format of the source dates. Default: `%Y-%m-%d`. |
| `Negate Amount` | No | `true` flips each amount's sign, keeping its precision. Default: `false`. |

Unknown settings are rejected.

## Exit status

| Code | Meaning |
| --- | --- |
| `0` | Success. |
| `1` | Command failed; the reason is printed to stderr as `error: ...`. |
| `2` | Invalid command-line usage. |
