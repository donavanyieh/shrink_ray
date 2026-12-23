"""Headless Posy launch and model requests with synthetic data only."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import sys
import tempfile
import unittest
from urllib.error import HTTPError
from unittest.mock import patch

from shrinkray import cloud
from shrinkray.__main__ import main
from shrinkray.model import ChatModel


class Headless(unittest.TestCase):
    def test_openrouter_doctor_only_needs_one_key(self):
        response = io.BytesIO(json.dumps({
            "choices": [{"message": {"content": '{"ready":true}'}}]
        }).encode())
        with (
            patch.dict(os.environ, {"OPENROUTER_API_KEY": "private-test"}, clear=True),
            patch.object(sys, "argv", ["shrinkray", "doctor", "--openrouter"]),
            patch.object(sys, "stdin", None),
            patch("urllib.request.urlopen", return_value=response) as send,
            patch.object(cloud, "DaytonaRuntime") as runtime,
            redirect_stdout(io.StringIO()) as stdout,
        ):
            self.assertEqual(main(), 0)
        send.assert_called_once()
        runtime.assert_not_called()
        self.assertIn("PASS · OpenRouter", stdout.getvalue())
        self.assertNotIn("private-test", stdout.getvalue())

    def test_openrouter_errors_are_actionable_and_redacted(self):
        model = ChatModel(url=cloud.OPENROUTER_URL, model="example/model", key="private-test")
        failure = HTTPError(model.url, 401, "private-test", {}, None)
        with patch("urllib.request.urlopen", side_effect=failure):
            with self.assertRaisesRegex(ValueError, "OPENROUTER_API_KEY") as exc:
                model.ask("Test")
            self.assertNotIn("private-test", str(exc.exception))

        for reply, hint in [
            ({"error": {"code": 402, "message": "private-test"}}, "credits"),
            ({"choices": []}, "no chat message"),
            ({"choices": [{"message": {"content": None}}]}, "empty chat message"),
            ({"choices": [{"message": {"content": "private-test"}}]}, "invalid JSON"),
            ({"choices": [{"message": {"content": "[]"}}]}, "JSON object"),
        ]:
            with self.subTest(hint=hint), patch(
                "urllib.request.urlopen", return_value=io.BytesIO(json.dumps(reply).encode())
            ):
                with self.assertRaisesRegex(ValueError, hint) as exc:
                    model.ask("Test")
                self.assertNotIn("private-test", str(exc.exception))

    def test_mutation_targets_are_unique_original_substrings(self):
        from shrinkray.agent import mutation_targets
        source = 'def example():\n    window = "9–11 am"\n    value = 1\n    value = 1\n'
        self.assertEqual(mutation_targets(source, "unittest"), ['window = "9–11 am"'])

    def test_posy_launch_without_interactive_or_billable_steps(self):
        with tempfile.TemporaryDirectory() as home:
            argv = [
                "shrinkray", "serve", "--cloud", "--example", "posy", "--home", home,
                "--workers", "auto", "--max-sandboxes", "3", "--limit", "6",
            ]
            env = dict(
                OPENROUTER_API_KEY="model-test", DAYTONA_API_KEY="box-test",
                SHRINKRAY_OPENROUTER_MODEL="example/custom-model",
            )
            with (
                patch.dict(os.environ, env, clear=True),
                patch.object(sys, "argv", argv),
                patch.object(sys, "stdin", None),
                patch("urllib.request.urlopen") as send,
                patch("shrinkray.server.serve") as launch,
                patch.object(cloud, "doctor") as doctor,
                redirect_stdout(io.StringIO()) as stdout,
            ):
                self.assertEqual(main(), 0)
                factory, source, args = launch.call_args.args
                engine = factory()
                self.assertIsInstance(engine.runtime, cloud.DaytonaRuntime)
                self.assertEqual(engine.runtime.key, "box-test")
                self.assertEqual(engine.model.url, cloud.OPENROUTER_URL)
                self.assertEqual(engine.model.key, "model-test")
                self.assertEqual(engine.model.model, "example/custom-model")
                send.assert_not_called()
                doctor.assert_not_called()
            self.assertEqual(source.name, "Posy")
            self.assertTrue(args.openrouter and args.daytona)
            self.assertFalse(args.verify or args.open)
            self.assertEqual((args.workers, args.max_sandboxes, args.limit), ("auto", 3, 6))
            self.assertEqual(args.model_label, "example/custom-model")
            self.assertIn("Execution: Daytona", stdout.getvalue().splitlines())
            for key in ("model-test", "box-test"):
                self.assertNotIn(key, stdout.getvalue())

    def test_verify_checks_the_shared_openrouter_client_once(self):
        with (
            tempfile.TemporaryDirectory() as home,
            patch.object(sys, "argv", ["shrinkray", "serve", "--cloud", "--verify", "--home", home]),
            patch.dict(os.environ, OPENROUTER_API_KEY="model-test", DAYTONA_API_KEY="box-test"),
            patch("shrinkray.server.serve") as launch,
            patch.object(cloud, "doctor", return_value=0) as doctor,
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(main(), 0)
            engine = launch.call_args.args[0]()
        doctor.assert_called_once()
        model, runtime = doctor.call_args.args
        self.assertIs(model, engine.model)
        self.assertIsNone(runtime)

    def test_openrouter_cannot_run_generated_code_locally(self):
        with (
            patch.object(sys, "argv", ["shrinkray", "serve", "--openrouter"]),
            patch.object(cloud, "openrouter") as model,
            redirect_stderr(io.StringIO()) as error,
            self.assertRaises(SystemExit),
        ):
            main()
        self.assertIn("--cloud", error.getvalue())
        model.assert_not_called()

    def test_direct_json_for_planning_and_worker_requests(self):
        model = ChatModel(url=cloud.OPENROUTER_URL, model="example/custom-model", key="test-key")
        for payload in ({"candidates": []}, {"stage": "tests"}, {"stage": "refactor"}):
            response = io.BytesIO(b'{"choices":[{"message":{"content":"{}"}}]}')
            with patch("urllib.request.urlopen", return_value=response) as send:
                self.assertEqual(model.ask("Test", **payload), {})
            request = send.call_args.args[0]
            self.assertEqual(request.full_url, cloud.OPENROUTER_URL)
            self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
            self.assertNotIn("Authorization", request.headers)
            self.assertNotIn(b"test-key", request.data)
            body = json.loads(request.data)
            self.assertEqual(body["model"], "example/custom-model")
            self.assertEqual(set(body), {"model", "messages", "response_format"})
            self.assertEqual(body["response_format"], {"type": "json_object"})
