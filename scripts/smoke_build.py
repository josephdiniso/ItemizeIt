"""Exercise a packaged app from its extracted download, outside the source tree."""
import csv
import io
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path


def main():
    archive = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory(prefix="itemizeit-smoke-") as directory:
        work = Path(directory)
        if sys.platform == "darwin":
            subprocess.run(["ditto", "-x", "-k", str(archive), str(work)], check=True)
            executable = work / "ItemizeIt.app" / "Contents" / "MacOS" / "ItemizeIt"
        else:
            subprocess.run(["tar", "-xzf", str(archive), "-C", str(work)], check=True)
            executable = work / "ItemizeIt" / "ItemizeIt"
        subprocess.run([str(executable), "--help"], cwd=work, check=True, stdout=subprocess.DEVNULL, timeout=20)
        log = work / "server.log"
        export = work / "output.csv"
        with log.open("w") as output:
            process = subprocess.Popen(
                [str(executable), "--db", str(work / "test.db"), "serve",
                 "--export", str(export), "--no-browser"],
                cwd=work, stdout=output, stderr=subprocess.STDOUT,
            )
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                match = re.search(r"(http://127\.0\.0\.1:\d+)/#token=([\w-]+)", log.read_text())
                if match:
                    break
                if process.poll() is not None:
                    raise RuntimeError(f"Packaged server exited: {log.read_text()}")
                time.sleep(0.1)
            else:
                raise RuntimeError(f"Packaged server did not start. Startup log: {log.read_text()}")
            base, token = match.groups()
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

            def request(method, path, body=None):
                data = None if body is None else json.dumps(body).encode()
                req = urllib.request.Request(base + path, data=data, method=method,
                                             headers={"X-Token": token, "Content-Type": "application/json"})
                with opener.open(req, timeout=10) as response:
                    payload = response.read().decode()
                    return json.loads(payload) if response.headers.get_content_type() == "application/json" else payload

            for path, expected in [("/", "ItemizeIt"), ("/app.js", "reviewPage"),
                                   ("/app.css", ".review-grid"), ("/favicon.ico", "<svg")]:
                assert expected in request("GET", path), f"Missing bundled asset: {path}"
            imported = request("POST", "/api/statements", {
                "name": "smoke.csv",
                "text": "MerchantName,Amount,SaleDate,PostDate\nSmoke Shop,12.50,2026-12-01,2026-12-02\n",
            })
            sid = imported["id"]
            row = request("GET", f"/api/statements/{sid}/rows")[0]
            request("PUT", f"/api/transactions/{row['id']}", {"category": "Shopping", "notes": "smoke test"})
            request("POST", f"/api/statements/{sid}/export")
            rows = list(csv.DictReader(io.StringIO(export.read_text())))
            assert len(rows) == 1 and rows[0]["Category"] == "Shopping" and rows[0]["Notes"] == "smoke test"
            request("POST", "/api/quit")
            assert process.wait(timeout=10) == 0
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
    print("Packaged app: assets, import, review, export, and clean shutdown passed")


if __name__ == "__main__":
    main()
