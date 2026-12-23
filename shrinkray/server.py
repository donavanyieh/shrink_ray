"""Single fixed repository per server. No arbitrary paths or commands from the browser."""

from __future__ import annotations

import json
import secrets
import threading
import re
import webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path


def serve(factory, source, args):
    web = Path(__file__).with_name("web")
    token = secrets.token_hex(24)
    lock = threading.Lock()
    runs = {}
    archived = {}
    if getattr(args, "example", None) == "posy" and args.daytona:
        for file in sorted((args.home.expanduser() / "runs").glob("*/report.json"))[-20:]:
            if not re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{6}", file.parent.name):
                continue
            try:
                report = json.loads(file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if (report.get("repo") == source.name and report.get("sha") == source.sha
                    and report.get("runtime") == "DaytonaRuntime"
                    and report.get("status") in ("Complete", "Failed")):
                archived[file.parent.name] = file.parent
    ceiling = min(args.limit, args.max_sandboxes)
    task_sizes = sorted(n for n in {1, 3, 5, ceiling} if n <= ceiling)
    starts = {f"/start/{n}": n for n in task_sizes}
    starts.update({"/start": ceiling, "/start/single": 1})
    meta = dict(
        repo=source.name,
        sha=source.sha,
        workers=3 if args.workers == "auto" else args.workers,
        max_sandboxes=args.max_sandboxes,
        task_sizes=task_sizes,
        auto=args.workers == "auto",
        files=len(source.files),
        model=args.model_label,
        runtime="Daytona" if args.daytona else "Local",
        limit=args.limit,
        runner=args.runner,
        scope=(
            "Changed files"
            if args.changed_only
            else (
                "Orders & reports"
                if getattr(args, "example", None) == "posy"
                else "All files"
            )
        ),
    )

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, body, mime="application/json", code=200, download=None):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
            )
            if download:
                self.send_header(
                    "Content-Disposition", 'attachment; filename="' + download + '"'
                )
            self.end_headers()
            self.wfile.write(body)

        def allowed(self):
            return self.headers.get("Host") in (
                "127.0.0.1:" + str(port),
                "localhost:" + str(port),
            )

        def do_GET(self):
            if not self.allowed():
                return self.send_error(403)
            if self.path == "/sans.woff2":
                font = web.parents[1] / "examples" / "posy" / "static" / "sans.woff2"
                return self.send(font.read_bytes(), "font/woff2")
            if self.path == "/favicon.ico":
                return self.send(b"", "image/x-icon", 204)
            if self.path in ("/", "/app.js", "/style.css"):
                name, mime = {
                    "/": ("index.html", "text/html; charset=utf-8"),
                    "/app.js": ("app.js", "text/javascript"),
                    "/style.css": ("style.css", "text/css"),
                }[self.path]
                return self.send((web / name).read_bytes(), mime)
            with lock:
                if self.path == "/meta":
                    return self.send(dict(**meta, token=token, history=[*archived, *runs]))
                parts = self.path.split("/")
                if len(parts) == 3 and parts[2] in archived:
                    path = archived[parts[2]]
                    if parts[1] == "state":
                        return self.send((path / "report.json").read_bytes())
                    if parts[1] in ("changes.patch", "production.patch", "report.json"):
                        file = path / parts[1]
                        if file.is_file():
                            return self.send(file.read_bytes(), "application/octet-stream", download=file.name)
                if len(parts) == 3 and parts[2] in runs:
                    engine = runs[parts[2]]
                    if parts[1] == "state":
                        return self.send(engine.view())
                    if parts[1] in (
                        "changes.patch",
                        "production.patch",
                        "report.json",
                    ) and engine.view()["status"] in ("Complete", "Failed"):
                        file = engine.output / parts[1]
                        if file.exists():
                            return self.send(
                                file.read_bytes(),
                                "application/octet-stream",
                                download=file.name,
                            )
            self.send_error(404)

        def do_POST(self):
            if (
                not self.allowed()
                or self.path not in starts
                or self.headers.get("X-ShrinkRay") != token
            ):
                return self.send_error(403)
            with lock:
                if runs and runs[next(reversed(runs))].view()["status"] not in (
                    "Complete",
                    "Failed",
                ):
                    return self.send({"error": "A run is already active"}, code=409)
                engine = factory(task_limit=starts[self.path])
                runs[engine.output.name] = engine
                threading.Thread(target=engine.run, daemon=True).start()
                return self.send({"id": engine.output.name})

    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        port = server.server_port
        url = f"http://127.0.0.1:{port}/"
        print(f"ShrinkRay  {url}  ·  {source.name}  ·  Ctrl+C to stop", flush=True)
        if args.open:
            threading.Timer(0.3, lambda: webbrowser.open(url)).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
