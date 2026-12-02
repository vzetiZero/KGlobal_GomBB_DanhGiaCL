"""Hàng đợi đọc chỉ số song song với bước quét (Chrome giả, không mở trình duyệt)."""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors.enrich_pool import MAX_WORKERS, EnrichPool  # noqa: E402
from collectors.run_control import RunControl  # noqa: E402


@contextmanager
def fake_opener(state, headless):
    yield object()


def make_reader(delay=0.0, active=None, peak=None, lock=None):
    def reader(page, user_id, url, delay_ms):
        if active is not None:
            with lock:
                active[0] += 1
                peak[0] = max(peak[0], active[0])
        time.sleep(delay)
        if active is not None:
            with lock:
                active[0] -= 1
        return {"id": user_id, "friends_count": int(user_id) * 10, "error": ""}
    return reader


def pool(**kwargs):
    kwargs.setdefault("opener", fake_opener)
    kwargs.setdefault("reader", make_reader())
    return EnrichPool({}, **kwargs)


class EnrichPoolTest(unittest.TestCase):
    def test_runs_in_parallel(self):
        active, peak, lock = [0], [0], threading.Lock()
        p = pool(workers=3, reader=make_reader(0.15, active, peak, lock)).start()
        started = time.monotonic()
        for i in range(1, 7):
            p.submit(str(i))
        p.close()
        self.assertTrue(p.join(timeout=5))
        elapsed = time.monotonic() - started
        self.assertEqual(p.done, 6)
        self.assertEqual(peak[0], 3)
        self.assertLess(elapsed, 0.15 * 6 * 0.75)  # nhanh hơn rõ so với tuần tự

    def test_dedupe_and_limit(self):
        p = pool(workers=2, max_items=3).start()
        accepted = [p.submit(i) for i in ("1", "1", "2", "3", "4")]
        p.close()
        p.join(timeout=5)
        self.assertEqual(accepted, [True, False, True, True, False])
        self.assertEqual(sorted(p.results), ["1", "2", "3"])

    def test_ordered_follows_record_order(self):
        p = pool(workers=3).start()
        for i in ("5", "1", "3"):
            p.submit(i)
        p.close()
        p.join(timeout=5)
        self.assertEqual([r["id"] for r in p.ordered(["3", "9", "5", "1"])], ["3", "5", "1"])

    def test_callback_info(self):
        seen = []
        p = pool(workers=2, on_found=lambda row, done, info: seen.append((done, info))).start()
        p.submit("1")
        p.submit("2")
        p.close()
        p.join(timeout=5)
        self.assertEqual(sorted(d for d, _ in seen), [1, 2])
        self.assertTrue(all(1 <= info["worker"] <= 2 for _, info in seen))
        self.assertEqual(seen[-1][1]["pending"], 0)

    def test_stop_drops_queue(self):
        control = RunControl()
        p = pool(workers=1, reader=make_reader(0.05), control=control).start()
        for i in range(1, 30):
            p.submit(str(i))
        time.sleep(0.12)
        control.stop()
        p.close()
        self.assertTrue(p.join(timeout=5))
        self.assertLess(p.done, 29)
        self.assertFalse(p.submit("99"))

    def test_pause_blocks_workers(self):
        control = RunControl()
        control.pause()
        p = pool(workers=2, control=control).start()
        p.submit("1")
        time.sleep(0.3)
        self.assertEqual(p.done, 0)
        control.resume()
        p.close()
        p.join(timeout=5)
        self.assertEqual(p.done, 1)

    def test_worker_crash_others_continue(self):
        calls = {"n": 0}
        lock = threading.Lock()

        @contextmanager
        def flaky(state, headless):
            with lock:
                calls["n"] += 1
                first = calls["n"] == 1
            if first:
                raise RuntimeError("Chrome không mở được")
            yield object()

        p = pool(workers=2, opener=flaky).start()
        for i in range(1, 5):
            p.submit(str(i))
        p.close()
        self.assertTrue(p.join(timeout=5))
        self.assertEqual(p.done, 4)
        self.assertEqual(len(p.errors), 1)

    def test_worker_cap(self):
        self.assertEqual(pool(workers=99).workers, MAX_WORKERS)
        self.assertEqual(pool(workers=0).workers, 1)


class PipelineParallelTest(unittest.TestCase):
    """Đọc chỉ số bắt đầu trong lúc bộ quét vẫn đang tìm bạn bè."""

    def test_enrich_overlaps_scanning(self):
        from ffi import pipeline

        timeline = []
        lock = threading.Lock()

        def fake_collect(url, state, limit, on_found=None, **kwargs):
            records = []
            for i in range(8):
                record = {"id": str(200000 + i), "name": f"Bạn {i}",
                          "link": f"https://www.facebook.com/profile.php?id={200000 + i}"}
                records.append(record)
                on_found(record, i + 1)
                time.sleep(0.05)  # bộ quét cuộn trang
            with lock:
                timeline.append(("scan_done", time.monotonic()))
            return {"records": records,
                    "metadata": {"profile_url": url, "displayed_total": 8, "complete": True}}

        def reader(page, user_id, url, delay_ms):
            time.sleep(0.03)
            with lock:
                timeline.append(("enriched", time.monotonic()))
            return {"id": user_id, "friends_count": 50, "followers_count": 5, "error": ""}

        events = []
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(pipeline.chrome_profile, "load_session",
                                  return_value=({}, {"has_login": True})), \
                mock.patch.object(pipeline.friends_collector, "collect_friends",
                                  side_effect=fake_collect), \
                mock.patch("collectors.enrich_pool.chrome_page", fake_opener), \
                mock.patch("collectors.profile_signals.read_profile", reader):
            result = pipeline.run("x.json", "https://www.facebook.com/profile.php?id=77777777",
                                  2000, pipeline.ENRICH_ALL, Path(tmp), headless=True,
                                  on_event=lambda k, p: events.append((k, p)), enrich_workers=2)
            report = json.loads(Path(result["json"]).read_text(encoding="utf-8"))

        scan_done = next(t for kind, t in timeline if kind == "scan_done")
        enriched_before_scan_done = sum(1 for kind, t in timeline if kind == "enriched" and t < scan_done)
        self.assertGreater(enriched_before_scan_done, 0, "Đọc chỉ số phải chạy song song với quét")
        self.assertEqual(report["metadata"]["enriched"], 8)
        self.assertEqual(report["metadata"]["enrich_workers"], 2)
        self.assertTrue(all(r["friends_count"] == 50 for r in report["results"]))
        enrich_events = [p for k, p in events if k == "enrich"]
        self.assertEqual(len(enrich_events), 8)
        self.assertTrue(any(p["scanning"] for p in enrich_events))
        self.assertTrue(all(p["worker"] in (1, 2) for p in enrich_events))


if __name__ == "__main__":
    unittest.main()
