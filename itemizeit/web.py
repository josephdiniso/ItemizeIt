"""Local web app: serves the UI and a JSON API on 127.0.0.1 only."""
import csv
import io
import json
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import islice
from pathlib import Path
from socketserver import TCPServer
from urllib.parse import unquote, urlsplit

from .commands import Invalid, Skip, apply, from_request
from .config import from_dict, to_dict
from .csvio import ItemizeError, parse_statement, prepare_export, write_export
from .store import Store

MAX_BODY = 5 * 1024 * 1024
STATIC = Path(__file__).parent / "static"
FILES = {"/": "index.html", "/app.js": "app.js", "/app.css": "app.css", "/favicon.ico": "icon.svg"}
APP_PATH = re.compile(r"/(?:statements(?:/\d+(?:/review(?:/(?:\d+|done))?)?)?|cards|export)")
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml"}
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
ROUTES = []


class HttpError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def route(method, pattern):
    def register(handler):
        ROUTES.append((method, re.compile(pattern + "$"), handler))
        return handler
    return register


def text(body, key):
    value = body.get(key)
    if not isinstance(value, str):
        raise ItemizeError(f"'{key}' must be text")
    return value


@route("GET", r"/api/statements")
def list_statements(app, store, body):
    return [{"id": sid, "name": name, "card": card, "categorized": done, "total": total}
            for sid, name, card, done, total in store.statements()]


@route("POST", r"/api/statements")
def import_statement(app, store, body):
    config = store.get_config(text(body, "config")) if body.get("config") else None
    sid, new, duplicates = store.import_statement(text(body, "name"), config, text(body, "text"))
    return {"id": sid, "new": new, "duplicates": duplicates}


@route("GET", r"/api/statements/(\d+)/rows")
def statement_rows(app, store, body, sid):
    return [{"id": tid, "merchant": m, "sale_date": d, "amount": a, "category": c, "notes": n}
            for tid, m, d, a, c, n in store.rows(int(sid))]


@route("DELETE", r"/api/statements/(\d+)")
def remove_statement(app, store, body, sid):
    store.remove_statement(int(sid))
    return {}


@route("PUT", r"/api/statements/(\d+)")
def rename_statement(app, store, body, sid):
    store.rename_statement(int(sid), text(body, "name"))
    return {}



@route("POST", r"/api/statements/(\d+)/export")
def export_statement(app, store, body, sid):
    app.export_path.parent.mkdir(parents=True, exist_ok=True)
    added, present = store.export(int(sid), app.export_path)
    return {"added": added, "present": present, "path": str(app.export_path)}


@route("GET", r"/api/export")
def download_export(app, store, body):
    if not app.export_path.exists():
        raise ItemizeError("nothing has been exported yet")
    return app.export_path.read_bytes()


@route("GET", r"/api/export/settings")
def export_settings(app, store, body):
    return {"path": str(app.export_path.expanduser().resolve())}


def export_preview(app, store, body):
    ids = body.get("statements")
    if not isinstance(ids, list) or not ids or any(type(sid) is not int or sid < 1 for sid in ids):
        raise ItemizeError("select at least one valid statement")
    path = text(body, "path").strip()
    if not path or "\0" in path:
        raise ItemizeError("enter a destination CSV path")
    try:
        path = Path(path).expanduser().resolve()
    except (OSError, RuntimeError, ValueError) as e:
        raise ItemizeError(f"invalid destination: {e}") from e
    if path == app.db.resolve():
        raise ItemizeError("refusing to write to the database")
    rows = store.export_rows(ids, path)
    pending, present = prepare_export(path, [row["fields"] for row in rows], body.get("mode"))
    pending = {tuple(fields) for fields in pending}
    return {"path": str(path), "mode": body["mode"], "present": present,
            "rows": [row for row in rows if tuple(row["fields"]) in pending]}


@route("POST", r"/api/export/preview")
def preview_export(app, store, body):
    return export_preview(app, store, body)


@route("POST", r"/api/export")
def export_batch(app, store, body):
    preview = export_preview(app, store, body)
    edits = body.get("rows")
    if not isinstance(edits, list):
        raise ItemizeError("export rows are required")
    overrides = {}
    for row in edits:
        if not isinstance(row, dict) or set(row) != {"id", "category", "notes"} or type(row["id"]) is not int:
            raise ItemizeError("only Category and Notes may be edited")
        category, notes = text(row, "category").strip(), text(row, "notes")
        if not category or row["id"] in overrides:
            raise ItemizeError("each row must have a category and appear only once")
        overrides[row["id"]] = [category, notes]
    if set(overrides) != {row["id"] for row in preview["rows"]}:
        raise ItemizeError("reviewed rows or destination changed; refresh the export preview")
    rows = [row["fields"][:5] + overrides[row["id"]] for row in preview["rows"]]
    if not rows:
        raise ItemizeError("there are no new reviewed transactions to export")
    path = Path(preview["path"])
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise ItemizeError(f"cannot create export directory: {e}") from e
    added, present = write_export(path, rows, preview["mode"])
    app.export_path = path
    return {"added": added, "present": preview["present"] + present, "path": str(path)}


@route("GET", r"/api/transactions/(\d+)/suggestion")
def suggestion(app, store, body, tid):
    return {"suggestion": store.suggest(int(tid))}


@route("POST", r"/api/transactions/(\d+)")
def categorize(app, store, body, tid):
    command = from_request(body)
    if isinstance(command, Invalid):
        raise ItemizeError(command.reason)
    apply(store, int(tid), command)
    if "notes" in body and not isinstance(command, Skip):
        store.set_notes(int(tid), text(body, "notes").strip())
    return {}


@route("PUT", r"/api/transactions/(\d+)")
def update_transaction(app, store, body, tid):
    if "category" not in body:
        raise ItemizeError("category is required; use null for unreviewed")
    category = body["category"]
    if category is not None:
        category = text(body, "category").strip()
        if not category:
            raise ItemizeError("category cannot be blank; use null for unreviewed")
    return store.update_transaction(int(tid), category, text(body, "notes").strip())


@route("GET", r"/api/categories")
def list_categories(app, store, body):
    return [{"name": name, "hidden": hidden} for name, hidden in store.categories()]


@route("POST", r"/api/categories")
def change_category(app, store, body):
    if body.get("hidden"):
        store.set_hidden(text(body, "name"), True)
    else:
        store.create_category(text(body, "name"))
    return list_categories(app, store, body)


@route("PUT", r"/api/categories/order")
def reorder_categories(app, store, body):
    store.reorder_categories(body.get("names"))
    return list_categories(app, store, body)


@route("GET", r"/api/configs")
def list_configs(app, store, body):
    return [{"name": name, "config": to_dict(config)} for name, config in store.configs()]


@route("POST", r"/api/configs/preview")
def preview_config(app, store, body):
    sample = text(body, "text")
    reader = csv.reader(io.StringIO(sample.lstrip("\ufeff")))
    try:
        result = {"headers": next(reader, []), "source_rows": list(islice((row for row in reader if row), 5)),
                  "rows": [], "error": None}
    except csv.Error as e:
        raise ItemizeError(f"cannot preview CSV: {e}") from e
    if body.get("config") is not None:
        try:
            result["rows"] = [fields for _, fields in parse_statement(sample, from_dict(body["config"]))[:5]]
        except ItemizeError as e:
            result["error"] = str(e)
    return result


@route("PUT", r"/api/configs/([^/]+)")
def save_config(app, store, body, name):
    # Either the plain config JSON (keeps any saved sample) or {"config": ..., "sample": text or null}.
    if set(body) == {"config", "sample"}:
        store.save_config(unquote(name), from_dict(body["config"]), body["sample"])
    else:
        store.save_config(unquote(name), from_dict(body))
    return {}


@route("GET", r"/api/configs/([^/]+)/sample")
def config_sample(app, store, body, name):
    return {"text": store.config_sample(unquote(name))}


@route("DELETE", r"/api/configs/([^/]+)")
def remove_config(app, store, body, name):
    store.remove_config(unquote(name))
    return {}


@route("POST", r"/api/quit")
def quit_app(app, store, body):
    threading.Thread(target=app.shutdown).start()
    return {}


class App(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self):
        # This loopback-only server does not need a reverse DNS lookup at startup.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address

    def __init__(self, db: Path, export_path: Path, port: int):
        Store(db).close()  # Create the database or reject an old one before serving.
        super().__init__(("127.0.0.1", port), Handler)
        self.db, self.export_path = db, export_path
        self.token = secrets.token_urlsafe(32)
        self.max_body = MAX_BODY
        self.host = f"127.0.0.1:{self.server_address[1]}"


def make_server(db: Path, export_path: Path, port: int = 0):
    """Return (server, token). The browser URL is http://<server.host>/#token=<token>."""
    app = App(db, export_path, port)
    return app, app.token


class Handler(BaseHTTPRequestHandler):
    server: App

    def do_GET(self):
        self.respond("GET")

    def do_POST(self):
        self.respond("POST")

    def do_PUT(self):
        self.respond("PUT")

    def do_DELETE(self):
        self.respond("DELETE")

    def log_message(self, format, *args):
        pass

    def respond(self, method):
        try:
            status, payload = 200, self.dispatch(method, urlsplit(self.path).path)
        except HttpError as e:
            status, payload = e.status, {"error": str(e)}
        except ItemizeError as e:
            status, payload = 400, {"error": str(e)}
        if isinstance(payload, tuple):
            kind, data = payload
        elif isinstance(payload, bytes):
            kind, data = "text/csv", payload
        else:
            kind, data = "application/json", json.dumps(payload).encode()
        self.send_response(status)
        for name, value in HEADERS.items():
            self.send_header(name, value)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        if kind == "text/csv":
            self.send_header("Content-Disposition", 'attachment; filename="itemized.csv"')
        self.send_header("Content-Length", str(len(data)))
        if status == 413:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)

    def dispatch(self, method, path):
        app = self.server
        if self.headers.get("Host") != app.host:
            raise HttpError(403, "forbidden")
        if not path.startswith("/api/"):
            if APP_PATH.fullmatch(path):
                path = "/"
            if method != "GET" or path not in FILES:
                raise HttpError(404, "not found")
            file = STATIC / FILES[path]
            return TYPES[file.suffix], file.read_bytes()
        if not secrets.compare_digest(self.headers.get("X-Token", ""), app.token):
            raise HttpError(403, "forbidden")
        origin = self.headers.get("Origin")
        if method != "GET" and origin is not None and origin != f"http://{app.host}":
            raise HttpError(403, "forbidden")

        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError as e:
            raise HttpError(400, "invalid Content-Length") from e
        if length > app.max_body:
            raise HttpError(413, "file is too large")
        body = {}
        if length:
            try:
                body = json.loads(self.rfile.read(length))
            except ValueError as e:
                raise HttpError(400, "request is not valid JSON") from e
        if not isinstance(body, dict):
            raise HttpError(400, "request must be a JSON object")

        for route_method, pattern, handler in ROUTES:
            match = pattern.match(path)
            if match and route_method == method:
                store = Store(app.db)
                try:
                    return handler(app, store, body, *match.groups())
                finally:
                    store.close()
        raise HttpError(404, "not found")
