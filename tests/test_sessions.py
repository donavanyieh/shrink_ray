"""Exercise live session reporting without cloud credentials or network calls."""

import tempfile
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from shrinkray.engine import Engine
from shrinkray.repo import demo


class Runtime:
    budget = notify = None
    fail_cleanup = False

    @contextmanager
    def session(self, snapshot, *, integration):
        sid = "coordinator" if integration else "worker"
        self.notify("Created", sid)
        try:
            yield
        finally:
            if self.fail_cleanup and not integration:
                self.notify("Cleanup failed", sid)
                raise RuntimeError("Cleanup failed")
            self.notify("Deleted", sid)


class SessionTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.engine = Engine(demo(), home.name, limit=1, runtime=Runtime())
        self.engine.baseline = lambda: dict(count=1, log="")

    def test_worker_and_integration_are_independent(self):
        engine = self.engine
        snapshots = []

        def work(task, snapshot):
            engine.event(task, "Testing", "Running tests")
            snapshots.append(engine.view())
            engine.event(task, "Verifying", "Checking a change")

        def integrate(task, result):
            engine.event(task, "Integrating", "Checking the whole suite")
            snapshots.append(engine.view())
            engine.event(task, "Merged", "All passed")

        engine.worker = work
        engine.integrate = integrate
        with patch("shrinkray.engine.export", return_value=None):
            final = engine.run()
        self.assertEqual(final["status"], "Complete", final.get("error"))
        active, checking = (s["sessions"] for s in snapshots)
        self.assertEqual(active["T01"]["stage"], "Testing")
        self.assertEqual(active["T01"]["worker"], 1)
        self.assertEqual(active["T01"]["sandbox_id"], "worker")
        self.assertEqual(active["SYS"]["stage"], "Ready")
        self.assertEqual(checking["T01"]["stage"], "Closed")
        self.assertEqual(checking["SYS"]["stage"], "Integrating")
        self.assertEqual(final["sessions"]["SYS"]["stage"], "Closed")
        self.assertEqual(final["tasks"]["T01"]["stage"], "Merged")
        self.assertEqual(
            [h["stage"] for h in final["sessions"]["T01"]["history"]],
            [
                "Queued", "Assigned", "Provisioning", "Created", "Running",
                "Testing", "Verifying", "Cleaning up", "Closed",
            ],
        )

    def test_failed_baseline_blocks_unstarted_tasks(self):
        with patch.object(self.engine, "baseline", side_effect=ValueError("broken")):
            sessions = self.engine.run()["sessions"]
        self.assertEqual(sessions["SYS"]["stage"], "Failed")
        self.assertEqual(sessions["T01"]["stage"], "Blocked")
        self.assertIsNone(sessions["T01"]["sandbox_id"])

    def test_failed_cleanup_remains_visible(self):
        self.engine.runtime.fail_cleanup = True
        self.engine.worker = lambda task, snapshot: None
        result = self.engine.run()
        self.assertEqual(result["status"], "Failed")
        worker = result["sessions"]["T01"]
        self.assertEqual(worker["stage"], "Failed")
        self.assertIn("Deletion failed", worker["message"])
        self.assertEqual(result["sandboxes"]["worker"]["stage"], "Cleanup failed")

    def test_elapsed_advances_between_events_and_stops_on_completion(self):
        engine = self.engine
        with patch("shrinkray.engine.time.monotonic", return_value=engine.start + 2):
            self.assertEqual(engine.view()["elapsed"], 2)
            engine.update(status="Complete")
        self.assertEqual(engine.view()["elapsed"], 2)
