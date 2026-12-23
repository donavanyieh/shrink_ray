"""Local florist order desk. The only entry point that starts Posy."""

import argparse
import json
import mimetypes
import re
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from studio import Conflict, ROOT, Studio


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body, mime="application/json"):
        if isinstance(body, dict):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        )
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_route(self):
        url = urlsplit(self.path).path
        store = self.server.store
        port = self.server.server_port
        if self.headers.get("Host") not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
            return self.reply(403, dict(error="Use the local Posy address"))
        try:
            match = re.fullmatch(r"/api/orders/([0-9]{1,16})", url)
            if self.command == "GET":
                if re.fullmatch(r"/api/reports/[0-9]{4}-[0-9]{2}-[0-9]{2}", url):
                    return self.reply(200, store.reports(url.split("/")[-1]))
                if url == "/api/orders":
                    return self.reply(200, store.dashboard())
                if match:
                    return self.reply(200, store.read(int(match[1])))
                if url == "/":
                    url = "/static/index.html"
                if re.fullmatch(
                    r"/static/[A-Za-z0-9_-]+\.(js|html|css|svg|woff2|txt)", url
                ):
                    path = ROOT / url[1:]
                    if path.is_file():
                        mime = (
                            mimetypes.guess_type(str(path))[0]
                            or "application/octet-stream"
                        )
                        return self.reply(200, path.read_bytes(), mime)
            else:
                if (
                    self.headers.get_content_type() != "application/json"
                    or self.headers.get("X-Posy") != "studio"
                ):
                    return self.reply(403, dict(error="Use the studio form"))
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= 32768:
                    raise ValueError("Invalid request size")
                data = json.loads(self.rfile.read(length))
                if self.command == "POST":
                    if url == "/api/quote":
                        return self.reply(200, store.price(data))
                    if url == "/api/orders":
                        return self.reply(201, store.create(data))
                if match:
                    return self.reply(
                        200,
                        store.change(
                            int(match[1]), data, delete=self.command == "DELETE"
                        ),
                    )
            return self.reply(404, dict(error="Page not found"))
        except KeyError as e:
            self.reply(404, dict(error=e.args[0]))
        except Conflict as e:
            self.reply(409, dict(error=str(e)))
        except (RecursionError, ValueError) as e:
            self.reply(400, dict(error=str(e)))

    do_GET = do_POST = do_PUT = do_DELETE = handle_route


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db", type=Path, default=Path.home() / ".posy" / "orders.sqlite3"
    )
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.store = Studio(args.db.expanduser())
        url = f"http://127.0.0.1:{server.server_port}"
        print(f"Posy is running at {url}  ·  Ctrl+C to close", flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
