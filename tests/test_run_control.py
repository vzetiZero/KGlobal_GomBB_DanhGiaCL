"""Kiểm thử điều khiển tác vụ: chạy, tạm dừng, tiếp tục, dừng."""

from __future__ import annotations

import sys
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors.run_control import RunControl  # noqa: E402


class ControlStateTests(unittest.TestCase):
    def setUp(self):
        self.control = RunControl()

    def test_initial_state_running(self):
        self.assertEqual(self.control.state, RunControl.RUNNING)
        self.assertFalse(self.control.is_paused)
        self.assertFalse(self.control.is_stopped)
        self.assertTrue(self.control.checkpoint())

    def test_pause_and_resume(self):
        self.assertTrue(self.control.pause())
        self.assertEqual(self.control.state, RunControl.PAUSED)
        self.assertFalse(self.control.pause(), "tạm dừng lần hai phải trả False")
        self.assertTrue(self.control.resume())
        self.assertEqual(self.control.state, RunControl.RUNNING)
        self.assertFalse(self.control.resume(), "tiếp tục khi đang chạy phải trả False")

    def test_stop_returns_false_from_checkpoint(self):
        self.control.stop()
        self.assertTrue(self.control.is_stopped)
        self.assertFalse(self.control.checkpoint())
        self.assertFalse(self.control.pause(), "không tạm dừng được sau khi dừng")

    def test_stop_wakes_paused_thread(self):
        self.control.pause()
        result = {}

        def worker():
            started = time.monotonic()
            result["value"] = self.control.checkpoint()
            result["elapsed"] = time.monotonic() - started

        thread = threading.Thread(target=worker)
        thread.start()
        time.sleep(0.2)
        self.control.stop()
        thread.join(timeout=3)
        self.assertFalse(thread.is_alive(), "worker phải được đánh thức khi dừng")
        self.assertFalse(result["value"])
        self.assertLess(result["elapsed"], 3)

    def test_checkpoint_blocks_while_paused(self):
        self.control.pause()
        result = {}
        started = threading.Event()

        def worker():
            started.set()
            result["value"] = self.control.checkpoint()

        thread = threading.Thread(target=worker)
        thread.start()
        started.wait(1)
        time.sleep(0.4)
        self.assertTrue(thread.is_alive(), "phải chặn khi đang tạm dừng")
        self.control.resume()
        thread.join(timeout=3)
        self.assertTrue(result["value"])
        self.assertFalse(thread.is_alive())

    def test_pause_count(self):
        self.control.pause()
        self.control.resume()
        self.control.pause()
        self.control.resume()
        self.assertEqual(self.control.pause_count, 2)

    def test_stop_idempotent(self):
        self.assertTrue(self.control.stop())
        self.assertFalse(self.control.stop())


class CollectorControlTests(unittest.TestCase):
    def test_collector_accepts_control(self):
        import inspect

        from collectors.friends_collector import collect_friends

        params = inspect.signature(collect_friends).parameters
        self.assertIn("control", params)

    def test_enrich_accepts_control(self):
        import inspect

        from collectors.profile_signals import enrich

        self.assertIn("control", inspect.signature(enrich).parameters)

    def test_pipeline_accepts_control(self):
        import inspect

        from ffi import pipeline

        self.assertIn("control", inspect.signature(pipeline.run).parameters)


if __name__ == "__main__":
    unittest.main()
