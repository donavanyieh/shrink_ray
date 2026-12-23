"""Exercise the OpenRouter API boundary entirely on loopback."""

import json
import unittest
import threading
from tempfile import TemporaryDirectory
from http.server import BaseHTTPRequestHandler, HTTPServer

from shrinkray.agent import AgentEngine
from shrinkray.model import ChatModel
from shrinkray.repo import Source


class ChatAdapterTest(unittest.TestCase):
    def test_end_to_end_model_feedback(self):
        events = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                data = json.loads(body["messages"][1]["content"])
                events.append((self.headers.get("Authorization"), data))
                if "candidates" in data:
                    payload = {"tasks": [{"id": "T01", "objective": "Inline subtotal"}]}
                elif "previous_failure" in data:
                    value = "n * 3" if data["previous_failure"] else "n * 2"
                    payload = {
                        "find": "subtotal = n * 3\n    return subtotal",
                        "replace": "return " + value,
                        "lesson": "Preserve multipliers.",
                    }
                else:
                    tag = data["marker"]
                    payload = {
                        "tests": f"""import unittest
from calc import total
class TestSubtotal(unittest.TestCase):
    def test_{tag}_normal(self):
        self.assertEqual(total(22),66)
    def test_{tag}_zero(self):
        self.assertEqual(total(0),0)
""",
                        "mutation": {"find": "n * 3", "replace": "n + 3"},
                    }
                self.send_response(200)
                self.end_headers()
                self.wfile.write(
                    json.dumps(
                        {"choices": [{"message": {"content": json.dumps(payload)}}]}
                    ).encode()
                )

        src = Source(
            "toy",
            "HEAD",
            {
                "calc.py": b"def total(n: int):\n    subtotal = n * 3\n    return subtotal\n"
            },
        )
        with HTTPServer(
            ("127.0.0.1", 0), Handler
        ) as http, TemporaryDirectory() as home:
            thread = threading.Thread(target=http.serve_forever, daemon=True)
            thread.start()
            try:
                model = ChatModel(
                    url=f"http://127.0.0.1:{http.server_port}/chat/completions",
                    model="toy",
                    key="fake",
                )
                result = AgentEngine(src, home, model=model).run()
                self.assertEqual(result["accepted"], 1, result.get("error"))
                self.assertEqual(len(events), 4)
                self.assertTrue(all(key == "Bearer fake" for key, _ in events))
                self.assertIn("AssertionError", events[-1][1]["previous_failure"])
                self.assertIn("22", result["tasks"]["T01"]["test_code"])
            finally:
                http.shutdown()
                thread.join()


class PlanningAndEdits(unittest.TestCase):
    def test_context_reaches_late_duplication_within_total_budget(self):
        from shrinkray.planner import Task

        model = ChatModel.__new__(ChatModel)
        calls = []

        def ask(instruction, **payload):
            calls.append(payload)
            return {
                "tasks": [{"id": "T2", "objective": "Factor duplicate code"}],
                "workers": 1,
            }

        model.ask = ask
        for n in (6, 60):
            tasks = [
                Task(f"T{i}", f"m{i}.py", "f", "", "semantic", 300) for i in range(n)
            ]
            src = Source(
                "example", "demo", {t.path: b"a" * 5100 + b"tail" for t in tasks}
            )
            chosen, workers = model.prioritize(
                tasks, src, cap=3, limit=3, sandbox_budget=3
            )
            self.assertEqual([t.id for t in chosen], ["T2"])
            self.assertEqual(workers, 1)
            excerpts = [item["excerpt"] for item in calls[-1]["candidates"]]
            self.assertLessEqual(sum(len(t) for t in excerpts), 33000)
            if n == 6:
                self.assertTrue(all(t.endswith("tail") for t in excerpts))

    def test_complete_source_preserves_single_edit_contract(self):
        from shrinkray.agent import refactor_edit

        original = "x = 1\ny = x\n"
        self.assertEqual(
            refactor_edit(original, dict(replacement_source="y = 1\n")), "y = 1\n"
        )
        for change in [
            dict(replacement_source=" "),
            dict(replacement_source=original),
            dict(replacement_source="y = 1", find="x", replace="y"),
        ]:
            with self.assertRaises(ValueError):
                refactor_edit(original, change)
