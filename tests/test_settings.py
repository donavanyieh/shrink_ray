"""Read cloud settings without contacting any provider."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from shrinkray import cloud
from shrinkray.repo import example


class CloudSettings(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / ".env"
        for context in [
            patch.object(cloud, "ENV_PATH", self.path),
            patch.dict(os.environ, {}, clear=True),
        ]:
            context.start()
            self.addCleanup(context.stop)

    def test_template_and_setup(self):
        template = (Path(__file__).resolve().parents[1] / ".env.example").read_text()
        self.assertEqual(
            [l for l in template.splitlines() if l and not l.startswith("#")],
            [
                "OPENROUTER_API_KEY=",
                "SHRINKRAY_OPENROUTER_MODEL=" + cloud.DEFAULT_MODEL,
                "DAYTONA_API_KEY=",
            ],
        )
        self.path.write_text(
            template.replace("OPENROUTER_API_KEY=", "OPENROUTER_API_KEY='test==#q'")
            .replace("DAYTONA_API_KEY=", "DAYTONA_API_KEY=demo-d")
        )
        with patch("getpass.getpass", side_effect=AssertionError):
            self.assertEqual(cloud.openrouter().model, cloud.DEFAULT_MODEL)
            self.assertEqual(cloud.openrouter().key, "test==#q")
            self.assertEqual(cloud.credential("DAYTONA_API_KEY"), "demo-d")
        self.assertFalse(os.environ)
        for name in ["parcel", "posy"]:
            self.assertNotIn(".env", example(name).files)
        with self.assertRaises(ValueError):
            cloud.archive({".env": b"placeholder"})

    def test_model_setting(self):
        self.path.write_text("OPENROUTER_API_KEY=test-q\nSHRINKRAY_OPENROUTER_MODEL=file-model\n")
        self.assertEqual(cloud.openrouter().model, "file-model")
        os.environ["SHRINKRAY_OPENROUTER_MODEL"] = "shell-model"
        self.assertEqual(cloud.openrouter().model, "shell-model")

    def test_override_and_prompt(self):
        self.assertEqual(cloud.setting("DAYTONA_API_KEY"), "")
        self.path.write_text("OPENROUTER_API_KEY=local\nDAYTONA_API_KEY=\n")
        os.environ["OPENROUTER_API_KEY"] = "from-shell"
        self.assertEqual(cloud.openrouter().key, "from-shell")
        with patch("sys.stdin.isatty", return_value=True), patch(
            "getpass.getpass", return_value="typed"
        ):
            self.assertEqual(cloud.credential("DAYTONA_API_KEY"), "typed")

    def test_bad_quote_is_redacted(self):
        self.path.write_text("DAYTONA_API_KEY='sample-secret")
        with self.assertRaises(ValueError) as captured:
            cloud.setting("DAYTONA_API_KEY")
        self.assertNotIn("sample-secret", str(captured.exception))

    def test_missing_or_malformed_key_without_console(self):
        for name in ("OPENROUTER_API_KEY", "DAYTONA_API_KEY"):
            with self.subTest(name=name), patch("sys.stdin", None):
                with self.assertRaisesRegex(ValueError, "Missing " + name):
                    cloud.credential(name)
                with patch.dict(os.environ, {name: "secret\nvalue"}):
                    with self.assertRaisesRegex(ValueError, "Malformed " + name) as exc:
                        cloud.credential(name)
                    self.assertNotIn("secret", str(exc.exception))
