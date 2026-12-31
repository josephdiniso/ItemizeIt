# CLI reference

```shell
python3 -m itemizeit [-h] [--db PATH] [--configs DIR] <command> [<args>]
```

## Global options

`--db` and `--configs` must go before the command. `-h` works before or after it.

| Option | Description |
| --- | --- |
| `-h`, `--help` | Show help and exit. After a command, shows that command's help. |
| `--db PATH` | SQLite database to use. Created if missing. Default: `~/.local/share/itemizeit/itemizeit.db`. |
| `--configs DIR` | Folder of [card configs](#card-configs). Default: `~/.config/itemizeit/cards`. |

## Commands

| Command | Description |
| --- | --- |
| [`import`](#import) | Import a statement CSV. |
| [`configs`](#configs) | List card configs. |
| [`statements`](#statements) | List imported statements. |
| [`review`](#review) | Categorize a statement's transactions. |
| [`categories`](#categories) | List, add, hide, or restore categories. |
| [`export`](#export) | Write or append an itemized CSV. |

---

### import

```shell
itemizeit import [--config NAME] FILE
```

| Argument | Description |
| --- | --- |
| `--config NAME` | [Card config](#card-configs) that maps `FILE`'s columns and sets its card name. |
| `FILE` | Statement CSV. Without `--config`, requires `MerchantName`, `Amount`, `SaleDate`, `PostDate` with `YYYY-MM-DD` dates. |

Validates every row before saving anything; other columns are ignored. Each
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
```

Lists each card config's name and card name. Fails if any config is invalid.

```text
amex  Amex Gold
chase  Chase Sapphire
```

---

### statements

```shell
itemizeit statements
```

Lists each statement's ID, source file name, and progress.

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
| `s` | Skip this transaction. |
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

Writes `MerchantName,Amount,SaleDate,PostDate,Card Name,Category,Notes` as
imported. Rows whose card name, merchant, sale date, and amount are already in
`OUT` are skipped, and existing rows are never changed. `Card Name` is blank for
statements imported without a config; uncategorized rows have blank `Category`
and `Notes`.

Fails without writing if `OUT` is the statement's source file, has different
columns, or contains an invalid row.

```text
Exported statement 2 to itemized.csv: 1 added, 1 already present
```

## Card configs

A card config is a JSON file `NAME.json` in the configs folder. It maps an
issuer's CSV columns to the required fields.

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
