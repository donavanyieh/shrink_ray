"""Local integration exercises. No network calls or cloud credentials required."""

import hashlib
import io
import json
import os
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from contextlib import nullcontext, redirect_stdout
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from unittest.mock import patch
import sys
import inspect
import importlib.util

from shrinkray import cloud
from shrinkray.agent import AgentEngine
from shrinkray.repo import Source
from shrinkray.__main__ import main


class TestCloud(unittest.TestCase):
    def setUp(self):
        self.jobs = []
        self.parent = tempfile.TemporaryDirectory()
        self.addCleanup(self.parent.cleanup)
        self.enterContext(patch.object(cloud, "ENV_PATH", Path(self.parent.name) / ".env"))
        self.enterContext(patch.dict(os.environ, SHRINKRAY_OPENROUTER_MODEL=cloud.DEFAULT_MODEL))
        self.fail_upload = False

    def client(self, key):
        self.assertEqual(key, "daytona-demo")
        return nullcontext(self.create)

    def create(self, **options):
        self.assertTrue(options["network_block_all"])
        self.assertTrue(options["ephemeral"])
        self.assertFalse(options["public"])
        self.assertIn(options["ttl_minutes"], (5, 30))
        job = SimpleNamespace(
            id="sb-" + str(len(self.jobs)), state="started", deleted=False
        )
        self.jobs.append(job)
        host = Path(tempfile.mkdtemp(dir=self.parent.name)).resolve()
        child_env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TEMP", "TMP") if k in os.environ}

        def local(path):
            # Keep the remote POSIX namespace separate from the host filesystem.
            parts = PurePosixPath(path).relative_to("/tmp").parts
            dest = host.joinpath(*parts).resolve()
            self.assertIn(host, dest.parents)
            return dest

        def mkdir(path, mode, *, request_timeout):
            self.assertEqual(mode, "700")
            self.assertEqual(request_timeout, 30)
            self.assertTrue(path.startswith("/tmp/sr-"))
            if not hasattr(job, "root"):
                job.root = path
                job.stages = []
                job.bundles = 0
            else:
                self.assertEqual(str(PurePosixPath(path).parent), job.root)
                job.stages.append(path)
            local(path).mkdir(mode=0o700)

        def upload(data, path, *, timeout):
            self.assertEqual(timeout, 60)
            if self.fail_upload:
                raise OSError("upload interrupted")
            if path.endswith(".tar.gz"):
                job.bundles += 1
            dest = local(path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)

        def run(command, *, cwd, env, timeout):
            self.assertTrue(command.endswith(" 2>&1"))
            argv = shlex.split(command.removesuffix(" 2>&1"))
            self.assertTrue(cwd == job.root or cwd in job.stages)
            self.assertNotIn("OPENROUTER_API_KEY", env)
            self.assertNotIn("DAYTONA_API_KEY", env)
            # Emulate only the Linux helpers used for staging. Run Python for real.
            def done(output=""):
                return SimpleNamespace(result=output, exit_code=0)

            if argv[0] == "sha256sum":
                return done(hashlib.sha256(local(argv[1]).read_bytes()).hexdigest() + "  " + argv[1])
            if argv[0] == "tar":
                self.assertEqual(argv, ["tar", "-xzf", job.root + ".tar.gz", "-C", cwd])
                with tarfile.open(local(argv[2]), "r:gz") as bundle:
                    for entry in bundle:
                        self.assertTrue(entry.isfile())
                        upload(bundle.extractfile(entry).read(), cwd + "/" + cloud.safe(entry.name), timeout=60)
                return done()
            if argv[:3] == ["rm", "-rf", "--"]:
                self.assertIn(argv[3], job.stages)
                shutil.rmtree(local(argv[3]))
                return done()
            if argv[:3] == ["rm", "-f", "--"]:
                local(cwd + "/" + cloud.safe(argv[3])).unlink(missing_ok=True)
                return done()
            self.assertEqual(argv[0], "python3")
            env["PYTHONPATH"] = os.pathsep.join(str(local(p)) for p in env["PYTHONPATH"].split(":"))
            proc = subprocess.run(
                [sys.executable, *argv[1:]],
                cwd=local(cwd),
                env={**child_env, **env},
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return SimpleNamespace(result=proc.stdout + proc.stderr, exit_code=proc.returncode)

        def delete(*, timeout, wait):
            self.assertTrue(wait)
            self.assertEqual(timeout, 60)
            shutil.rmtree(local(job.root))
            local(job.root + ".tar.gz").unlink(missing_ok=True)
            job.deleted = True

        job.fs = SimpleNamespace(create_folder=mkdir, upload_file=upload)
        job.process = SimpleNamespace(exec=run)
        job.delete = delete
        return job

    def test_doctor_cloud(self):
        real = cloud.DaytonaRuntime

        def runtime(*args):
            return real(*args, factory=self.client)

        def reply(req, timeout):
            self.assertEqual(req.full_url, "https://openrouter.ai/api/v1/chat/completions")
            self.assertEqual(req.get_header("Authorization"), "Bearer mock-openrouter")
            self.assertEqual(json.loads(req.data)["model"], "openai/gpt-4.1-mini")
            return io.BytesIO(
                json.dumps(
                    {"choices": [{"message": {"content": '{"ready":true}'}}]}
                ).encode()
            )

        with patch.dict(
            os.environ,
            {"DAYTONA_API_KEY": "daytona-demo", "OPENROUTER_API_KEY": "mock-openrouter"},
            clear=False,
        ), patch.object(sys, "argv", ["shrinkray", "doctor", "--cloud"]), patch(
            "shrinkray.cloud.DaytonaRuntime", runtime
        ), patch(
            "urllib.request.urlopen", side_effect=reply
        ), redirect_stdout(
            io.StringIO()
        ) as output:
            self.assertEqual(main(), 0)
        self.assertEqual(output.getvalue().count("PASS"), 2)
        self.assertNotIn("mock-openrouter", output.getvalue())
        self.assertTrue(self.jobs[0].deleted)

    def test_cleanup_after_failed_upload(self):
        self.fail_upload = True
        with self.assertRaises(OSError), cloud.DaytonaRuntime(
            "daytona-demo", factory=self.client
        ).open({"main.py": b""}):
            self.fail("must not run")
        self.assertTrue(self.jobs[0].deleted)

    def test_secret_and_traversal_rejected_before_create(self):
        for bad in ["api/.env", "../path", "/path", "api/service.key"]:
            with self.assertRaises(ValueError), cloud.DaytonaRuntime(
                "daytona-demo", factory=self.client
            ).open({bad: b""}):
                self.fail("must not run")
        self.assertFalse(self.jobs)

    def test_remote_workflow(self):
        class Model:
            def prioritize(self, items, source):
                return items

            def ask(self, prompt, **data):
                if data["stage"] == "tests":
                    tag = data["marker"]
                    return {
                        "tests": f"""import unittest
from calc import increment
class TestCalc(unittest.TestCase):
    def test_{tag}_zero(self):
        self.assertEqual(increment(0),1)
    def test_{tag}_positive(self):
        self.assertEqual(increment(8),9)
""",
                        "mutation": {"find": "n + 1", "replace": "n + 2"},
                    }
                return {
                    "find": "value = n + 1\n    return value",
                    "replace": "return n + 1",
                }

        src = Source(
            "test",
            "HEAD",
            {"calc.py": b"def increment(n):\n    value = n + 1\n    return value\n"},
        )
        result = AgentEngine(
            src,
            self.parent.name,
            runtime=cloud.DaytonaRuntime("daytona-demo", factory=self.client),
            model=Model(),
        ).run()
        self.assertEqual(
            result["accepted"],
            1,
            result.get("error") or result["tasks"]["T01"]["message"],
        )
        self.assertEqual(len(result["sandboxes"]), 2)
        self.assertEqual(result["peak_sandboxes"], 2)
        self.assertEqual(result["integration_sandbox"], self.jobs[0].id)
        self.assertEqual(result["tasks"]["T01"]["sandbox_id"], self.jobs[1].id)
        self.assertEqual([j.bundles for j in self.jobs], [1, 1])
        self.assertEqual([len(j.stages) for j in self.jobs], [2, 3])
        self.assertTrue(all(j.deleted for j in self.jobs))
        self.assertEqual(
            {v["owner"] for v in result["sandboxes"].values()}, {"T01", "SYS"}
        )

    def test_parallel_task_sessions_and_retries(self):
        import threading
        from shrinkray.model import ChatModel

        model = ChatModel.__new__(ChatModel)
        gate = threading.Barrier(3, timeout=15)

        def respond(prompt, **data):
            if "candidates" in data:
                self.assertIn("workers", prompt)
                return {
                    "workers": 3,
                    "tasks": [
                        {"id": r["id"], "objective": "Inline result"}
                        for r in data["candidates"]
                    ],
                }
            module = data["path"].removesuffix(".py")
            if data["stage"] == "tests":
                if module in ("item0", "item1", "item2") and not data["feedback"]:
                    gate.wait()
                tag = data["marker"]
                return {
                    "tests": f"""import unittest
from pathlib import Path
from {module} import total
class TestValue(unittest.TestCase):
    def test_{tag}_zero(self):
        self.assertEqual(total(0),1)
    def test_{tag}_one(self):
        flag=Path('{module}.flag')
        self.assertFalse(flag.exists())
        flag.touch()
        self.assertEqual(total(1),2)
""",
                    "mutation": {"find": "n + 1", "replace": "n + 3"},
                }
            bad = module == "item0" and not data["previous_failure"]
            return {
                "find": "value = n + 1\n    return value",
                "replace": "return n + 4" if bad else "return n + 1",
            }

        model.ask = respond
        src = Source(
            "six",
            "HEAD",
            {
                f"item{i}.py": b"def total(n):\n    value = n + 1\n    return value\n"
                for i in range(6)
            },
        )
        state = AgentEngine(
            src,
            self.parent.name,
            model=model,
            workers="auto",
            max_sandboxes=6,
            runtime=cloud.DaytonaRuntime("daytona-demo", factory=self.client),
        ).run()
        self.assertEqual(
            state["accepted"], 6, [t["message"] for t in state["tasks"].values()]
        )
        self.assertEqual(state["workers"], 3)
        self.assertEqual(len(state["sandboxes"]), 7)
        self.assertEqual(state["peak_sandboxes"], 4)
        self.assertEqual(len(state["tasks"]["T01"]["attempts"]), 2)
        self.assertEqual(len({r["sandbox_id"] for r in state["tasks"].values()}), 6)
        self.assertTrue(all(job.deleted and job.bundles == 1 for job in self.jobs))
        self.assertEqual(len(self.jobs[0].stages), 7)
        self.assertEqual(sum(len(job.stages) for job in self.jobs[1:]), 19)

    def test_planner_sizing(self):
        from shrinkray.model import ChatModel

        src = Source(
            "capacity",
            "HEAD",
            {f"m{i}.py": b"def foo():\n    return 1\n" for i in range(4)},
        )
        for proposal, limit, expected in [
            (1, 4, 1),
            (99, 4, 3),
            (3, 2, 2),
            (-2, 4, 3),
            (None, 4, 3),
            ("2", 4, 3),
            (True, 4, 3),
        ]:
            with self.subTest(proposal=proposal, limit=limit):
                model = ChatModel.__new__(ChatModel)
                model.ask = lambda *args, **kw: {
                    "workers": proposal,
                    "tasks": [
                        {"id": r["id"], "objective": "simplify"}
                        for r in kw["candidates"]
                    ],
                }
                engine = AgentEngine(
                    src, self.parent.name, limit=limit, max_sandboxes=3, model=model
                )
                with patch.object(engine, "execute_tasks") as launch:
                    state = engine.run()
                launch.assert_called_once()
                self.assertEqual(state["workers"], expected)

    def test_one_worker_cannot_recycle_three_creations(self):
        from shrinkray.engine import Engine
        from shrinkray.repo import demo

        engine = Engine(
            demo(),
            self.parent.name,
            workers=1,
            max_sandboxes=3,
            limit=6,
            runtime=cloud.DaytonaRuntime("daytona-demo", factory=self.client),
        )
        state = engine.run()
        self.assertEqual(state["status"], "Complete", state.get("error"))
        self.assertEqual(state["accepted"], 3)
        self.assertEqual(state["deferred"], 3)
        self.assertEqual(state["sandbox_requests"], 3)
        self.assertEqual(state["task_sandboxes_created"], 3)
        self.assertEqual(state["peak_sandboxes"], 2)
        self.assertEqual(len(self.jobs), 4)
        self.assertTrue(all(j.deleted for j in self.jobs))
        self.assertEqual(
            {t["worker"] for t in state["tasks"].values() if "worker" in t}, {1}
        )
        self.assertEqual(
            sum(t["stage"] == "Deferred" for t in state["tasks"].values()), 3
        )
        self.assertEqual(
            len(
                {t["sandbox_id"] for t in state["tasks"].values() if "sandbox_id" in t}
            ),
            3,
        )

    def test_parallel_dispatch_never_overspends(self):
        from shrinkray.engine import Engine
        from shrinkray.repo import demo

        state = Engine(
            demo(),
            self.parent.name,
            workers=8,
            max_sandboxes=3,
            limit=7,
            runtime=cloud.DaytonaRuntime("daytona-demo", factory=self.client),
        ).run()
        self.assertEqual(state["accepted"], 3, state.get("error"))
        self.assertEqual(state["deferred"], 4)
        self.assertEqual(len(self.jobs), 4)
        self.assertEqual(state["sandbox_requests"], 3)

    def test_creation_guard_is_atomic(self):
        from concurrent.futures import ThreadPoolExecutor

        ledger = cloud.CreationBudget(3)

        def attempt(_):
            try:
                return ledger.reserve()
            except cloud.BudgetExhausted:
                return 0

        with ThreadPoolExecutor(12) as pool:
            claims = list(pool.map(attempt, range(50)))
        self.assertEqual(sorted(filter(None, claims)), [1, 2, 3])
        ledger.reserve(integration=True)
        with self.assertRaises(cloud.BudgetExhausted):
            ledger.reserve(integration=True)
        with self.assertRaises(cloud.BudgetExhausted):
            ledger.reserve()

    def test_create_timeout_never_refunds(self):
        calls = []

        def fail(*args, **kwargs):
            calls.append(True)
            raise TimeoutError("Unknown outcome")

        runtime = cloud.DaytonaRuntime(
            "mock",
            factory=lambda key: nullcontext(fail),
        )
        runtime.budget = cloud.CreationBudget(1)
        with self.assertRaises(TimeoutError), runtime.session({}):
            self.fail("request timed out")
        with self.assertRaises(cloud.BudgetExhausted), runtime.session({}):
            self.fail("exhausted")
        self.assertEqual(len(calls), 1)

    def test_runtime_creation_limit_after_deletion(self):
        runtime = cloud.DaytonaRuntime("daytona-demo", factory=self.client)
        runtime.budget = cloud.CreationBudget(1)
        with runtime.session({}):
            pass
        self.assertTrue(self.jobs[0].deleted)
        with self.assertRaises(cloud.BudgetExhausted), runtime.session({}):
            self.fail("should not create a second sandbox")
        with runtime.session({}, integration=True):
            pass
        self.assertEqual(len(self.jobs), 2)

    def test_empty_plan_has_no_sandboxes(self):
        from shrinkray.model import ChatModel

        model = ChatModel.__new__(ChatModel)
        model.ask = lambda *args, **kw: {"workers": 3, "tasks": []}
        src = Source("empty", "HEAD", {"x.py": b"def foo():\n    return 1\n"})
        result = AgentEngine(
            src,
            self.parent.name,
            model=model,
            runtime=cloud.DaytonaRuntime("daytona-demo", factory=self.client),
        ).run()
        self.assertEqual(
            (result["status"], result["workers"], len(self.jobs)), ("Complete", 0, 0)
        )

    @unittest.skipUnless(
        importlib.util.find_spec("daytona_api_client"),
        "Install requirements-daytona.txt for SDK checks",
    )
    def test_sdk_contract(self):
        from daytona.v0 import DaytonaAuthenticationError, Sandbox
        from daytona.v0._sync.filesystem import FileSystem
        from daytona.v0._sync.process import Process
        from daytona_api_client import ApiClient

        inspect.signature(FileSystem.create_folder).bind(None, "/tmp/x", "700", request_timeout=30)
        inspect.signature(FileSystem.upload_file).bind(None, b"test", "/tmp/x/y", timeout=60)
        inspect.signature(Process.exec).bind(None, "python3 -V", env={}, cwd="/tmp/x", timeout=30)
        inspect.signature(Sandbox.delete).bind(None, timeout=60, wait=True)

        failure = DaytonaAuthenticationError("private-data", status_code=401)
        with patch.dict(os.environ, {}, clear=True), patch.object(
            ApiClient, "call_api", side_effect=failure
        ) as send:
            with self.assertRaisesRegex(RuntimeError, "DAYTONA_API_KEY") as exc:
                with cloud.DaytonaRuntime("dummy", image="test-snapshot").open({}):
                    self.fail("expected a mock rejection")
        self.assertNotIn("private-data", str(exc.exception))
        send.assert_called_once()
        method, url, headers, body = send.call_args.args[:4]
        self.assertEqual((method, url), ("POST", "https://app.daytona.io/api/sandbox"))
        self.assertEqual(headers["Authorization"], "Bearer dummy")
        self.assertEqual(body["snapshot"], "test-snapshot")
        self.assertTrue(body["networkBlockAll"])
        self.assertFalse(body["public"])
        self.assertEqual(body["autoDeleteInterval"], 0)
        self.assertEqual(body["ttlMinutes"], 5)

    def test_shell_arguments_are_preserved(self):
        with cloud.DaytonaRuntime("daytona-demo", factory=self.client).open({}) as box:
            text = "it's literal: $HOME; echo *"
            result = box.python(["-c", "import sys; print(sys.argv[1])", text])
            self.assertEqual(result.code, 0)
            self.assertEqual(result.output.strip(), text)

    def test_openrouter_plans_and_refactors_with_daytona(self):
        calls = []

        def api(req, timeout):
            body = json.loads(req.data)
            data = json.loads(body["messages"][1]["content"])
            is_plan = "candidates" in data
            self.assertEqual(req.get_header("Authorization"), "Bearer secret-openrouter")
            self.assertEqual(req.full_url, "https://openrouter.ai/api/v1/chat/completions")
            calls.append((body["model"], data.get("stage", "plan")))
            if is_plan:
                payload = {
                    "workers": 2,
                    "tasks": [
                        dict(id=t["id"], objective="Fold temporary")
                        for t in data["candidates"]
                    ],
                }
            elif data["stage"] == "tests":
                tag = data["marker"]
                stem = Path(data["path"]).stem
                payload = {
                    "tests": f"""import unittest
from {stem} import increment
class TestCalc(unittest.TestCase):
    def test_{tag}_zero(self):
        self.assertEqual(increment(0),1)
    def test_{tag}_positive(self):
        self.assertEqual(increment(8),9)
""",
                    "mutation": {"find": "n + 1", "replace": "n + 2"},
                }
            else:
                payload = {
                    "replacement_source": "def increment(n):\n    return n + "
                    + ("1" if data["previous_failure"] else "3")
                    + "\n"
                }
            return io.BytesIO(
                json.dumps(
                    {"choices": [{"message": {"content": json.dumps(payload)}}]}
                ).encode()
            )

        src = Source(
            "calc",
            "HEAD",
            {
                f"calc{i}.py": b"def increment(n):\n    value = n + 1\n    return value\n"
                for i in range(4)
            },
        )
        with patch.dict(os.environ, OPENROUTER_API_KEY="secret-openrouter"), patch(
            "urllib.request.urlopen", side_effect=api
        ):
            result = AgentEngine(
                src,
                self.parent.name,
                model=cloud.openrouter(),
                runtime=cloud.DaytonaRuntime("daytona-demo", factory=self.client),
                max_sandboxes=3,
            ).run()
        self.assertEqual(
            result["accepted"], 3, [t["message"] for t in result["tasks"].values()]
        )
        self.assertEqual(result["workers"], 2)
        self.assertEqual(result["deferred"], 1)
        self.assertEqual(result["passed"], 6)
        self.assertEqual(len(self.jobs), 4)
        self.assertTrue(all(j.deleted for j in self.jobs))
        self.assertEqual(result["model_provider"], "OpenRouter")
        self.assertEqual(result["model_id"], cloud.DEFAULT_MODEL)
        self.assertEqual(calls.count((cloud.DEFAULT_MODEL, "plan")), 1)
        self.assertEqual(calls.count((cloud.DEFAULT_MODEL, "tests")), 3)
        self.assertEqual(calls.count((cloud.DEFAULT_MODEL, "refactor")), 6)
        self.assertNotIn("secret-", json.dumps(result))
        self.assertEqual(len(calls), 10)
        for task in list(result["tasks"].values())[:3]:
            self.assertTrue(task["caught_by"])
            self.assertEqual(len(task["attempts"]), 2)
