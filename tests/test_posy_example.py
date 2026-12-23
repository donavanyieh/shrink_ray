"""A bundled code snapshot should run without a web server or a live database."""

import tempfile
import unittest

from pathlib import Path

from shrinkray.engine import Engine
from shrinkray.repo import example


class PosyExampleTests(unittest.TestCase):
    def test_five_tasks_can_share_three_workers(self):
        with tempfile.TemporaryDirectory() as home:
            result = Engine(example("posy"), home, limit=5, max_sandboxes=5).run()
        self.assertEqual(result["status"], "Complete", result.get("error"))
        self.assertEqual(result["workers"], 3)
        self.assertEqual(result["sandbox_requests"], 5)
        self.assertEqual(result["accepted"], 5)

    def test_example_scope_and_offline_budget(self):
        src = example("posy")
        self.assertIn("catalog.json", src.files)
        self.assertIn("test_posy.py", src.files)
        self.assertEqual(
            src.scope,
            {
                "arrangements.py",
                "delivery.py",
                "promotions.py",
                "workbench.py",
                "sales.py",
                "dispatch_sheet.py",
            },
        )
        self.assertTrue(all(path.endswith((".py", ".json")) for path in src.files))
        with tempfile.TemporaryDirectory() as home:
            result = Engine(src, Path(home), max_sandboxes=3).run()
        self.assertEqual(result["status"], "Complete", result.get("error"))
        self.assertEqual(result["accepted"], 3)
        self.assertGreater(result["passed"], 8)
        self.assertGreater(result["removed"], 0)
        self.assertEqual(src.files, example("posy").files)

    def test_example_names(self):
        self.assertEqual(example("parcel").name, "parcel-service")
        with self.assertRaises(ValueError):
            example("../")
