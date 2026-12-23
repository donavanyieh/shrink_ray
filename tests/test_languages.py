"""Execute native test runners on actual Git checkouts. No external API required."""

import shutil
import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

from shrinkray.agent import AgentEngine
from shrinkray.repo import load, git
from shrinkray.suites import choose
from shrinkray.model import ChatModel

NODE = shutil.which("node")


def go_ready():
    return (
        shutil.which("go")
        and subprocess.run(["go", "version"], capture_output=True).returncode == 0
    )


class MultiLanguage(unittest.TestCase):
    def checkout(self, files, runner="auto", model=None, project_test=None):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        home = Path(root.name)
        repo = home / "source"
        repo.mkdir()
        git(repo, "init", "-q")
        for path, src in files.items():
            (repo / path).parent.mkdir(exist_ok=True, parents=True)
            (repo / path).write_text(src, encoding="utf-8", newline="\n")
        git(repo, "add", ".")
        git(
            repo,
            "-c",
            "user.name=QA",
            "-c",
            "user.email=test@example.org",
            "commit",
            "-qm",
            "baseline",
        )
        source = load(repo)
        runner = choose(source, runner)
        e = AgentEngine(
            source,
            home,
            runner=runner,
            model=model,
            branch="review",
            project_test=project_test,
        )
        self.e = e
        s = e.run()
        self.assertEqual(s["status"], "Complete", s.get("error"))
        self.assertEqual(git(repo, "status", "--porcelain"), b"")
        if s["accepted"]:
            self.assertEqual(load(repo, "review").files, e.tree)
            git(repo, "apply", "--check", str(e.output / "changes.patch"))
        return s

    def provider(self, code, mutation, find, replace):
        model = ChatModel.__new__(ChatModel)
        self.stages = []

        def respond(instruction, **data):
            self.stages.append(data.get("stage", "plan"))
            if "candidates" in data:
                return {"tasks": [{"id": "T01", "objective": "Shorten calculation"}]}
            if data["stage"] == "tests":
                return {
                    "tests": code.replace("TAG", data["marker"]),
                    "mutation": dict(zip(["find", "replace"], mutation)),
                }
            return {"find": find, "replace": replace, "lesson": "Keep rounding stable."}

        model.ask = respond
        return model

    def validate(self, s):
        row = s["tasks"]["T01"]
        self.assertEqual(row["stage"], "Merged", row.get("message"))
        self.assertEqual(s["added"], 2)
        self.assertTrue(row["caught_by"])
        self.assertEqual(self.stages, ["plan", "tests", "refactor"])
        self.assertEqual(row["test_code"].encode(), self.e.tree[row["test_path"]])

    @unittest.skipUnless(NODE, "Node required")
    def test_typescript(self):
        src = """export function fee(n: number): number {
  const computed = n + 9;
  return computed;
}
"""
        tests = """import test from 'node:test';
import assert from 'node:assert/strict';
import {fee} from './fee.ts';
test('TAG normal',()=>assert.equal(fee(1),10));
test('TAG zero',()=>assert.equal(fee(0),9));
"""
        model = self.provider(
            tests,
            ("n + 9", "n - 9"),
            "const computed = n + 9;\n  return computed;",
            "return n + 9;",
        )
        self.validate(
            self.checkout(
                {"src/fee.ts": src, "package.json": '{"type":"module"}'}, model=model
            )
        )

    @unittest.skipUnless(NODE, "Node required")
    def test_custom_project_command(self):
        src = (
            "exports.fee = function(n) {\n const amount = n * 3;\n return amount;\n};\n"
        )
        tests = """const test=require('node:test'), assert=require('node:assert/strict');
const {fee}=require('./invoice.js');
test('TAG zero',()=>assert.equal(fee(0),0));
test('TAG positive',()=>assert.equal(fee(2),6));
"""
        files = {
            "invoice.js": src,
            "package.json": '{"scripts":{"test":"node check.js"}}',
            "check.js": "require('node:assert').equal(require('./invoice.js').fee(3),9);",
        }

        def model():
            return self.provider(
                tests,
                ("n * 3", "n * 4"),
                "const amount = n * 3;\n return amount;",
                "return n * 3;",
            )

        # The bundled Windows Node runtime has no npm launcher. Run the same script directly.
        command = ["npm", "test"] if shutil.which("npm") else ["node", "check.js"]
        self.validate(self.checkout(files, model=model(), project_test=command))
        files["check.js"] = (
            "const fs=require('node:fs'); if(!fs.readFileSync('invoice.js','utf8').includes('const amount')) process.exit(1);"
        )
        bad = self.checkout(files, model=model(), project_test=command)
        self.assertEqual(bad["accepted"], 0)
        self.assertIn("Project tests exited 1", bad["tasks"]["T01"]["message"])

    @unittest.skipUnless(NODE, "Node required")
    def test_js_offline(self):
        s = self.checkout(
            {
                "invoice.js": "exports.fee = function(n) {\n const amount = n * 3;\n return amount;\n};\n",
                "invoice.test.js": "require('node:test')('fee',()=>require('node:assert').equal(require('./invoice.js').fee(3),9));",
            }
        )
        self.assertEqual(s["accepted"], 1, s["tasks"])

    @unittest.skipUnless(NODE, "Node required")
    def test_js_offline_uncovered(self):
        s = self.checkout(
            {
                "invoice.js": "exports.fee = function(n) {\n const amount = n * 3;\n return amount;\n};\n",
                "invoice.test.js": "require('node:test')('unrelated',()=>require('node:assert').equal(1,1));",
            }
        )
        self.assertEqual(s["accepted"], 0)
        self.assertIn("did not detect", s["tasks"]["T01"]["message"])

    @unittest.skipUnless(go_ready(), "Go toolchain required")
    def test_go(self):
        src = """package fees

func Fee(n int) int {
    amount := n + 2
    return amount
}
"""
        tests = """package fees
import "testing"
func TestTAGZero(t *testing.T) {
 if Fee(0)!=2 {t.Fatal("mismatch")}
}
func TestTAGNegative(t *testing.T) {
 if Fee(-1)!=1 {t.Fatal("mismatch")}
}
"""
        files = {
            "go.mod": "module example.org/billing\n\ngo 1.20\n",
            "fees/charge.go": src,
        }
        model = self.provider(
            tests,
            ("n + 2", "n - 2"),
            "amount := n + 2\n    return amount",
            "return n + 2",
        )
        self.validate(self.checkout(files, model=model))
        s = self.checkout({**files, "fees/charge_test.go": tests})
        self.assertEqual(s["accepted"], 1, s["tasks"])

    def test_py(self):
        tests = """import unittest
from calc import fee
class TestFee(unittest.TestCase):
    def test_TAG_zero(self):
        self.assertEqual(fee(0),5)
    def test_TAG_negative(self):
        self.assertEqual(fee(-1),4)
"""
        model = self.provider(
            tests, ("n + 5", "n + 6"), "x = n + 5\n    return x", "return n + 5"
        )
        self.validate(
            self.checkout(
                {"calc.py": "def fee(n):\n    x = n + 5\n    return x\n"}, model=model
            )
        )

    @unittest.skipUnless(importlib.util.find_spec("pytest"), "pytest required")
    def test_pytest(self):
        tests = """from calc import fee
def test_TAG_zero():
    assert fee(0)==5
def test_TAG_negative():
    assert fee(-1)==4
"""
        model = self.provider(
            tests, ("n + 5", "n + 6"), "x = n + 5\n    return x", "return n + 5"
        )
        self.validate(
            self.checkout(
                {"calc.py": "def fee(n):\n    x = n + 5\n    return x\n"},
                runner="pytest",
                model=model,
            )
        )

    def test_unrelated_assertions_rejected(self):
        tests = """import unittest
class TestNothing(unittest.TestCase):
    def test_TAG_first(self):
        self.assertTrue(True)
    def test_TAG_second(self):
        self.assertEqual(42,42)
"""
        model = self.provider(
            tests, ("n + 5", "n + 6"), "x = n + 5\n    return x", "return n + 5"
        )
        s = self.checkout(
            {"calc.py": "def fee(n):\n    x = n + 5\n    return x\n"}, model=model
        )
        self.assertEqual(s["accepted"], 0)
        self.assertEqual(self.stages, ["plan", "tests", "tests"])
        self.assertFalse((self.e.skills.root).exists())
