"""End-to-end checks using only toy repositories and local Python."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from shrinkray.engine import Engine
from shrinkray.model import ChatModel
from shrinkray.repo import demo, load, git, Source
from shrinkray.runtime import LocalRuntime
from shrinkray.planner import plan, function, rewrite, rule_for


class PipelineTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)

    def test_demo_retry_skills_dynamic_schedule(self):
        e = Engine(demo(), self.home)
        s = e.run()
        self.assertEqual(s["status"], "Complete", s.get("error"))
        self.assertEqual(s["accepted"], 7)
        self.assertEqual(s["passed"], s["added"] + 5)
        self.assertGreater(s["removed"], 0)
        self.assertEqual({t["worker"] for t in s["tasks"].values()}, {1, 2, 3})
        order = [(v["task"], v["stage"]) for v in s["events"]]
        for task in s["tasks"].values():
            self.assertLess(
                order.index((task["id"], "Testing")),
                order.index((task["id"], "Refactoring")),
            )
            for parent in task["depends"]:
                self.assertLess(
                    order.index((parent, "Merged")),
                    order.index((task["id"], "Assigned")),
                )
        first = s["tasks"]["T01"]
        self.assertEqual(len(first["attempts"]), 2)
        self.assertIn("unhashable", first["attempts"][0]["log"])
        self.assertFalse(first["skill_used"])
        self.assertTrue((e.output / "T01" / "report.json").exists())
        second = Engine(demo(), self.home, limit=1).run()["tasks"]["T01"]
        self.assertTrue(second["skill_used"])
        self.assertEqual(len(second["attempts"]), 1)
        self.assertEqual(second["stage"], "Merged")

    def test_reject_changing_behavior_and_block_successor(self):
        source = demo()
        source.scope = {"billing.py"}
        with patch(
            "shrinkray.engine.rewrite",
            return_value="def delivery_fee(weight, zone):\n    return 0\n",
        ):
            e = Engine(source, self.home)
            s = e.run()
        self.assertEqual(
            [t["stage"] for t in s["tasks"].values()], ["Rejected", "Blocked"]
        )
        self.assertEqual(e.tree, source.files)
        self.assertFalse((self.home / "skills").exists())
        self.assertEqual((e.output / "changes.patch").read_bytes(), b"")

    def test_undiscovered_tests_stop_the_run(self):
        source = demo()
        source.files["tests/test_other.py"] = b"def test_extra(): assert False"
        result = Engine(source, self.home).run()
        self.assertEqual(result["status"], "Failed")
        self.assertIn("did not discover", result["error"])

    def test_baseline_fails_closed(self):
        source = demo()
        source.files["test_broken.py"] = b'raise RuntimeError("broken baseline")'
        state = Engine(source, self.home).run()
        self.assertEqual(state["status"], "Failed")
        self.assertIn("broken baseline", state["error"])
        self.assertEqual(state["accepted"], 0)

    def test_combination_rejected_on_fresh_checkout(self):
        # Each proposal passes its own tests. Both together violate this integration invariant.
        src = b"def flag(x: int):\n    if x == 1:\n        return True\n    return False\n"
        suite = b"""import unittest, inspect, a, b
class Combined(unittest.TestCase):
    def test_one_remains(self):
        self.assertTrue(any('if x' in inspect.getsource(f) for f in [a.flag,b.flag]))
"""
        source = Source(
            "pair", "test", {"a.py": src, "b.py": src, "test_pair.py": suite}
        )
        e = Engine(source, self.home, workers=2)
        s = e.run()
        self.assertEqual(s["accepted"], 1)
        rejected = next(t for t in s["tasks"].values() if t["stage"] == "Rejected")
        self.assertIn("Combined suite failed", rejected["message"])
        self.assertEqual(e.tree[rejected["path"]], src)

    def test_scoped_commit_and_branch_preserve_dirty_checkout(self):
        repo = self.home / "work tree"
        repo.mkdir()
        git(repo, "init", "-q", "-b", "main")
        # This test compares checkout bytes to Git blobs, including line endings.
        git(repo, "config", "core.autocrlf", "false")

        def commit(msg):
            git(repo, "add", ".")
            git(
                repo,
                "-c",
                "user.name=tests",
                "-c",
                "user.email=test@example.org",
                "commit",
                "-qm",
                msg,
            )

        for k, v in demo().files.items():
            (repo / k).write_bytes(v)
        commit("base")
        with (repo / "billing.py").open("a", newline="\n") as f:
            f.write("\n# Change billing only\n")
        commit("billing")
        sha = git(repo, "rev-parse", "HEAD")
        (repo / "labels.py").write_text("# user edits")
        git(repo, "add", "labels.py")
        (repo / "billing.py").write_text("# unrelated edits")
        status = git(repo, "status", "--porcelain")
        source = load(repo, changed_only=True)
        self.assertEqual(source.scope, {"billing.py"})
        e = Engine(source, self.home, branch="shrinkray/review")
        s = e.run()
        self.assertEqual(s["status"], "Complete", s.get("error"))
        self.assertEqual(s["accepted"], 2)
        self.assertEqual(git(repo, "rev-parse", "HEAD"), sha)
        self.assertEqual(git(repo, "rev-parse", "shrinkray/review^"), sha)
        self.assertEqual(git(repo, "status", "--porcelain"), status)
        self.assertEqual((repo / "billing.py").read_text(), "# unrelated edits")
        self.assertEqual(load(repo, "shrinkray/review").files, e.tree)
        git(repo, "worktree", "add", "--detach", str(self.home / "clean"), "HEAD")
        clean = self.home / "clean"
        git(clean, "apply", "--check", str(e.output / "production.patch"))
        self.assertNotIn(
            b"test_shrinkray_", (e.output / "production.patch").read_bytes()
        )
        git(clean, "apply", "--check", str(e.output / "changes.patch"))
        git(clean, "apply", str(e.output / "changes.patch"))
        for file, data in e.tree.items():
            self.assertEqual((clean / file).read_bytes(), data)

    def test_optional_model_contract(self):
        model = ChatModel.__new__(ChatModel)
        model.ask = lambda instruction, **kwargs: {
            "tasks": [
                {"id": "T01", "objective": "Simplify direct return"},
                {"id": "bogus"},
            ],
            "cases": [["Ada", "Lovelace"]],
            "function": "def name(first: str, last: str):\n    return first+last",
            "lesson": "Inline temporary strings.",
        }
        src = (
            "def name(first: str, last: str):\n    full = first+last\n    return full\n"
        )
        source = Source("demo", "local", {"names.py": src.encode()})
        e = Engine(source, self.home, model=model)
        s = e.run()
        self.assertEqual(s["accepted"], 1, s.get("error"))
        self.assertIn("Ada", s["tasks"]["T01"]["test_code"])
        model.ask = lambda *args, **kwargs: {
            "function": "def name():\n    pass\nprint(1)"
        }
        with self.assertRaises(ValueError):
            model.change(src, function(src, "name"), plan(source, 1)[0], "", "")

    def test_windows_runner_output_uses_portable_line_endings(self):
        with LocalRuntime().open({}) as box:
            result = box.python(
                ["-c", r"import sys; sys.stdout.buffer.write(b'passed\r\nfailed\r\n')"]
            )
        self.assertEqual(result.code, 0)
        self.assertEqual(result.output, "passed\nfailed\n")

    def test_timeout(self):
        with LocalRuntime(timeout=0.1).open({}) as box:
            self.assertEqual(box.python(["-c", "import time;time.sleep(5)"]).code, 124)
            with self.assertRaises(ValueError):
                box.put("../wrong", b"")

    def test_comments_rejected(self):
        src = "def f(x):\n    y=x # important\n    return y\n"
        fn = function(src, "f")
        with self.assertRaises(ValueError):
            rewrite(src, fn, rule_for(fn))


if __name__ == "__main__":
    unittest.main()
