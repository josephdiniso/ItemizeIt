import argparse
import json
import sys
import webbrowser
from pathlib import Path

from .commands import Invalid, Quit, Skip, apply, translate
from .config import Config, from_dict, to_dict
from .csvio import ItemizeError
from .store import Store
from .web import make_server

DEFAULT_DB = Path.home() / ".local" / "share" / "itemizeit" / "itemizeit.db"
DEFAULT_EXPORT = Path.home() / "Documents" / "ItemizeIt" / "itemized.csv"


def read_line(prompt):
    try:
        return input(prompt)
    except EOFError:
        print()
        return None


def review(store, sid):
    pending = [row for row in store.rows(sid) if row[4] is None]
    for i, (tid, merchant, sale_date, amount, _, _) in enumerate(pending, 1):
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
            apply(store, tid, command)
            continue
        apply(store, tid, command)
        store.set_notes(tid, (read_line("Notes: ") or "").strip())


def manage_configs(store, args):
    if args.action is None:
        for name, config in store.configs():
            print(f"{name}  {config.card_name}")
    elif args.action == "show":
        print(json.dumps(to_dict(store.get_config(args.name)), indent=2))
    elif args.action == "remove":
        store.remove_config(args.name)
        print(f"Removed config {args.name}")
    else:
        if args.action == "add":
            columns = {"MerchantName": args.merchant, "Amount": args.amount,
                       "SaleDate": args.sale_date, "PostDate": args.post_date}
            config = Config(args.card_name, columns, args.date_format, args.negate_amount)
        else:
            try:
                config = from_dict(json.loads(args.file.read_text(encoding="utf-8")))
            except (OSError, UnicodeDecodeError, ValueError) as e:
                raise ItemizeError(f"cannot read {args.file}: {e}") from e
        store.save_config(args.name, config)
        print(f"Saved config {args.name}")


def serve(args):
    app, token = make_server(args.db, args.export, args.port)
    url = f"http://{app.host}/#token={token}"
    print(f"ItemizeIt is running at {url}", flush=True)
    print("Use Quit in the app or press Ctrl+C to stop.", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        app.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.server_close()
    return 0


def build_parser():
    parser = argparse.ArgumentParser(prog="itemizeit", description="Itemize credit card statements.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help=f"database path (default: {DEFAULT_DB})")
    sub = parser.add_subparsers(dest="command", required=True)
    imp = sub.add_parser("import", help="import a statement CSV")
    imp.add_argument("--config", help="card config that maps the file's columns")
    imp.add_argument("file", type=Path)
    configs = sub.add_parser("configs", help="list or manage card configs").add_subparsers(dest="action")
    configs.add_parser("show", help="print a config as JSON").add_argument("name")
    add = configs.add_parser("add", help="create or replace a config")
    add.add_argument("name")
    add.add_argument("--card-name", required=True, metavar="CARD", help="value for the Card Name column")
    add.add_argument("--merchant", required=True, metavar="COLUMN", help="source column for MerchantName")
    add.add_argument("--amount", required=True, metavar="COLUMN", help="source column for Amount")
    add.add_argument("--sale-date", required=True, metavar="COLUMN", help="source column for SaleDate")
    add.add_argument("--post-date", required=True, metavar="COLUMN", help="source column for PostDate")
    add.add_argument("--date-format", default="%Y-%m-%d", metavar="FORMAT", help="strptime format of the source dates")
    add.add_argument("--negate-amount", action="store_true", help="flip the sign of each amount")
    load = configs.add_parser("load", help="create or replace a config from a JSON file")
    load.add_argument("name")
    load.add_argument("file", type=Path)
    configs.add_parser("remove", help="delete a config").add_argument("name")
    sub.add_parser("statements", help="list imported statements")
    sub.add_parser("review", help="categorize a statement").add_argument("id", type=int)
    cats = sub.add_parser("categories", help="list or change categories")
    cats.add_argument("action", nargs="?", choices=["add", "hide", "restore"])
    cats.add_argument("name", nargs="?")
    serve = sub.add_parser("serve", help="run the web app on this computer")
    serve.add_argument("--port", type=int, default=0, help="port to listen on (default: any free port)")
    serve.add_argument("--export", type=Path, default=DEFAULT_EXPORT, metavar="PATH",
                       help=f"file the web app exports to (default: {DEFAULT_EXPORT})")
    serve.add_argument("--no-browser", action="store_true", help="do not open a browser")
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
        args.db.parent.mkdir(parents=True, exist_ok=True)
        if args.command == "serve":
            return serve(args)
        store = Store(args.db)
        if args.command == "configs":
            manage_configs(store, args)
        elif args.command == "import":
            config = store.get_config(args.config) if args.config is not None else None
            sid, new, duplicates = store.import_statement(args.file, config)
            print(f"Imported statement number is {sid}: {new} new row{'' if new == 1 else 's'} imported")
            if duplicates:
                print(f"Found duplicates: lines {', '.join(map(str, duplicates))}")
        elif args.command == "statements":
            for sid, name, _, done, total in store.statements():
                print(f"{sid}  {name}  {done}/{total} categorized")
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
