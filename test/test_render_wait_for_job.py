"""_wait_for_job (server/core/render.py) follows a PromptForge job with a deadline and a heartbeat (2026-12-24, observability triage:
unguarded-long-running-loop). PromptForge is faked: _get is patched, time.monotonic and time.sleep run on a fake clock, and every fake
response counts calls against a guard so a regression that never finishes fails instead of hanging.
(python3 -m unittest test/test_render_wait_for_job.py) -- no PromptForge, no GPU."""
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import render  # noqa: E402

CALL_GUARD = 10000


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class FakePF:
    """Serves `statuses` in order to /api/job/<id>, then keeps serving the last one; serves a fake PNG for /api/image/."""

    def __init__(self, statuses, last):
        self.statuses = list(statuses)
        self.last = last
        self.calls = 0

    def get(self, base, path, timeout=60):
        self.calls += 1
        if self.calls > CALL_GUARD:
            raise AssertionError("call guard: _get called more than %d times" % CALL_GUARD)
        if path.startswith("/api/image/"):
            return b"PNG"
        if self.statuses:
            self.last = self.statuses.pop(0)
        return json.dumps(self.last).encode()


class WaitForJobTests(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        for name, fn in (("monotonic", self.clock.monotonic), ("sleep", self.clock.sleep)):
            p = mock.patch.object(render.time, name, fn)
            p.start()
            self.addCleanup(p.stop)

    def use(self, pf):
        p = mock.patch.object(render, "_get", pf.get)
        p.start()
        self.addCleanup(p.stop)

    def test_job_that_never_finishes_raises_with_job_id(self):
        pf = FakePF([], {"status": "running"})
        self.use(pf)
        with self.assertRaises(RuntimeError) as cm:
            render._wait_for_job({"job_id": "j1"})
        self.assertIn("j1", str(cm.exception))
        self.assertGreaterEqual(self.clock.now, render.JOB_DEADLINE_S)
        self.assertLess(pf.calls, CALL_GUARD)

    def test_long_running_job_emits_info_heartbeat_with_job_id(self):
        running = {"status": "running"}
        done = {"status": "done", "images": ["x.png"]}
        pf = FakePF([running] * 30 + [done], done)
        self.use(pf)
        with self.assertLogs(render.log, level="INFO") as cm:
            render._wait_for_job({"job_id": "j2"})
        self.assertTrue(any("j2" in rec.getMessage() for rec in cm.records))
        self.assertLess(pf.calls, CALL_GUARD)

    def test_job_done_after_a_few_polls_returns_result(self):
        running = {"status": "running"}
        done = {"status": "done", "images": ["x.png"]}
        pf = FakePF([running, running, done], done)
        self.use(pf)
        png, result = render._wait_for_job({"job_id": "j3"})
        self.assertEqual(png, b"PNG")
        self.assertEqual(result["gallery_file"], "x.png")

    def test_job_error_raises_with_promptforge_message(self):
        pf = FakePF([], {"status": "error", "error": "VRAM out of memory"})
        self.use(pf)
        with self.assertRaises(RuntimeError) as cm:
            render._wait_for_job({"job_id": "j4"})
        self.assertIn("VRAM out of memory", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
