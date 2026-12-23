"""Exercise dashboard requests on loopback without provisioning cloud resources."""

import json
import os
import sys
import tempfile
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from queue import Queue
from unittest.mock import patch

from shrinkray.__main__ import main
from shrinkray.engine import Engine


class DashboardTests(unittest.TestCase):
    def check_sizes(self, flags, expected):
        started = Queue()

        def capture(engine):
            engine.update(status="Complete")
            started.put(engine)

        def exercise(server):
            def request(method, path, token=""):
                conn = HTTPConnection(*server.server_address, timeout=5)
                try:
                    conn.request(method, path, headers={"X-ShrinkRay": token})
                    server.handle_request()
                    response = conn.getresponse()
                    return response.status, response.read()
                finally:
                    conn.close()

            status, body = request("GET", "/meta")
            self.assertEqual(status, 200)
            meta = json.loads(body)
            self.assertEqual(meta["task_sizes"], expected)
            token = meta["token"]
            self.assertEqual(request("POST", "/start/1")[0], 403)
            for n in {0, 1, 3, 5, 6} - set(expected):
                self.assertEqual(request("POST", f"/start/{n}", token)[0], 403)
            for n in reversed(expected):
                status, body = request("POST", f"/start/{n}", token)
                self.assertEqual(status, 200)
                engine = started.get(timeout=5)
                self.assertEqual(json.loads(body)["id"], engine.state["id"])
                self.assertEqual(engine.limit, n)
                self.assertEqual(engine.state["max_sandboxes"], n)
                self.assertEqual(engine.cap, 3)
                if engine.remote:
                    self.assertEqual(engine.runtime.budget.limit, n)

        with (
            tempfile.TemporaryDirectory() as home,
            patch.object(sys, "argv", [
                "shrinkray", "serve", "--example", "posy", "--port", "0", "--home", home, *flags
            ]),
            patch.dict(os.environ, OPENROUTER_API_KEY="mock", DAYTONA_API_KEY="mock"),
            patch.object(Engine, "run", capture),
            patch.object(ThreadingHTTPServer, "serve_forever", exercise),
        ):
            self.assertEqual(main(), 0)

    def test_default_local_and_cloud_choices(self):
        self.check_sizes([], [1, 3, 5])
        self.check_sizes(["--cloud"], [1, 3, 5])

    def test_explicit_task_and_sandbox_limits(self):
        self.check_sizes(["--cloud", "--max-sandboxes", "3"], [1, 3])
        self.check_sizes(["--limit", "1"], [1])
        self.check_sizes(["--limit", "4", "--max-sandboxes", "7"], [1, 3, 4])
