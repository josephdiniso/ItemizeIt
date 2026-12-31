import argparse
import sys
from pathlib import Path

from .commands import Choose, Create, Invalid, Quit, Skip, translate
from .config import list_configs, load_config
from .csvio import ItemizeError
from .store import Store

DEFAULT_DB = Path.home() / ".local" / "share" / "itemizeit" / "itemizeit.db"
DEFAULT_CONFIGS = Path.home() / ".config" / "itemizeit" / "cards"


def read_line(prompt):
    try:
        return input(prompt)
    except EOFError:
        print()
        return None


def review(store, sid):
    pending = store.uncategorized(sid)
    for i, (tid, merchant, sale_date, amount) in enumerate(pending, 1):
        print(f"\n[{i}/{len(pending)}] {sale_date}  {merchant}  {amount}")
        suggestion = store.suggest(tid)
        if suggestion:
            print(f"Suggested: {suggestion}")
        active = store.active_categories()
        print("  ".join(f"{n}) {name}" for n, name in enumerate(active, 1)))
        while True:
            command = translate(read_line("Category [Enter=suggestion, #, name, +new, s, q]: "), suggestion, active)
            if isinstance(command, Invalid):
                print(command.reason)
                continue
            break
        if isinstance(command, Quit):
            return
        if isinstance(command, Skip):
            continue
        name = store.create_category(command.category) if isinstance(command, Create) else command.category
        store.set_category(tid, name)
        store.set_notes(tid, (read_line("Notes: ") or "").strip())


def build_parser():
    parser = argparse.ArgumentParser(prog="itemizeit", description="Itemize credit card statements.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help=f"database path (default: {DEFAULT_DB})")
    parser.add_argument(
        "--configs", type=Path, default=DEFAULT_CONFIGS, help=f"card config folder (default: {DEFAULT_CONFIGS})"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    imp = sub.add_parser("import", help="import a statement CSV")
    imp.add_argument("--config", help="card config that maps the file's columns")
    imp.add_argument("file", type=Path)
    sub.add_parser("configs", help="list card configs")
    sub.add_parser("statements", help="list imported statements")
    sub.add_parser("review", help="categorize a statement").add_argument("id", type=int)
    cats = sub.add_parser("categories", help="list or change categories")
    cats.add_argument("action", nargs="?", choices=["add", "hide", "restore"])
    cats.add_argument("name", nargs="?")
    export = sub.add_parser("export", help="export an itemized CSV")
    export.add_argument("id", type=int)
    export.add_argument("out", type=Path)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "categories" and bool(args.action) != bool(args.name):
        parser.error("categories needs both an action and a name, or neither")

    store = None
    try:
        if args.command == "configs":
            for name, config in list_configs(args.configs):
                print(f"{name}  {config.card_name}")
            return 0
        config = load_config(args.configs, args.config) if getattr(args, "config", None) is not None else None
        args.db.parent.mkdir(parents=True, exist_ok=True)
        store = Store(args.db)
        if args.command == "import":
            sid, new, duplicates = store.import_statement(args.file, config)
            print(f"Imported statement number is {sid}: {new} new row{'' if new == 1 else 's'} imported")
            if duplicates:
                print(f"Found duplicates: lines {', '.join(map(str, duplicates))}")
        elif args.command == "statements":
            for sid, source, done, total in store.statements():
                print(f"{sid}  {Path(source).name}  {done}/{total} categorized")
        elif args.command == "review":
            review(store, args.id)
        elif args.command == "categories":
            if args.action == "add":
                store.create_category(args.name)
            elif args.action:
                store.set_hidden(args.name, args.action == "hide")
            print("\n".join(store.active_categories()))
        elif args.command == "export":
            added, present = store.export(args.id, args.out)
            print(f"Exported statement {args.id} to {args.out}: {added} added, {present} already present")
    except ItemizeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    finally:
        if store:
            store.close()
    return 0
