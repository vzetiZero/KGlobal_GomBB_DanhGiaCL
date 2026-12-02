"""Kiểm thử trường 'Số hồ sơ mở đọc chỉ số' nhận giá trị lớn."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from ui.collect_page import CollectPage  # noqa: E402

APP = QApplication.instance() or QApplication([])


class EnrichRangeTests(unittest.TestCase):
    def setUp(self):
        self.page = CollectPage()
        # Các test dưới đây kiểm tra chế độ nhập số cố định.
        self.page.enrich_all.setChecked(False)

    def tearDown(self):
        self.page.deleteLater()

    def test_accepts_500(self):
        self.page.enrich.setValue(500)
        self.assertEqual(self.page.enrich.value(), 500)

    def test_accepts_up_to_5000(self):
        self.page.limit.setValue(5000)
        self.page.enrich.setValue(5000)
        self.assertEqual(self.page.enrich.value(), 5000)

    def test_clamped_to_limit(self):
        self.page.limit.setValue(100)
        self.page.enrich.setValue(400)
        self.assertLessEqual(self.page.enrich.value(), 100)
        self.assertEqual(self.page._effective_enrich(), 100)

    def test_effective_enrich_never_exceeds_limit(self):
        self.page.enrich.setValue(300)
        self.page.limit.setValue(50)
        self.assertEqual(self.page._effective_enrich(), self.page.enrich.value())

    def test_old_cap_200_removed(self):
        self.page.limit.setValue(2000)
        self.page.enrich.setValue(2000)
        self.assertGreater(self.page.enrich.value(), 200)


class EnrichAllTests(unittest.TestCase):
    """Mặc định: số hồ sơ đọc chỉ số = số bạn bè quét được trên profile."""

    def setUp(self):
        self.page = CollectPage()

    def tearDown(self):
        self.page.deleteLater()

    def test_default_is_all_friends(self):
        from ffi import pipeline

        self.assertTrue(self.page.enrich_all.isChecked())
        self.assertFalse(self.page.enrich.isEnabled())
        self.assertEqual(self.page._effective_enrich(), pipeline.ENRICH_ALL)

    def test_checked_box_shows_mapping_text(self):
        self.assertEqual(self.page.enrich.text(), "Bằng số bạn bè quét được")

    def test_uncheck_restores_previous_number(self):
        self.page.enrich_all.setChecked(False)
        self.assertEqual(self.page.enrich.value(), 40)
        self.page.enrich.setValue(120)
        self.page.enrich_all.setChecked(True)
        self.page.enrich_all.setChecked(False)
        self.assertEqual(self.page.enrich.value(), 120)

    def test_uncheck_uses_fixed_number(self):
        self.page.enrich_all.setChecked(False)
        self.assertTrue(self.page.enrich.isEnabled())
        self.page.enrich.setValue(25)
        self.assertEqual(self.page._effective_enrich(), 25)


class ResolveEnrichTests(unittest.TestCase):
    def test_all_maps_to_collected_count(self):
        from ffi import pipeline

        self.assertEqual(pipeline.resolve_enrich(pipeline.ENRICH_ALL, 635), 635)
        self.assertEqual(pipeline.resolve_enrich(None, 59), 59)

    def test_fixed_capped_by_collected(self):
        from ffi import pipeline

        self.assertEqual(pipeline.resolve_enrich(40, 635), 40)
        self.assertEqual(pipeline.resolve_enrich(500, 80), 80)
        self.assertEqual(pipeline.resolve_enrich(0, 80), 0)

    def test_cli_parse(self):
        import argparse

        from ffi import pipeline

        self.assertEqual(pipeline.parse_enrich("all"), pipeline.ENRICH_ALL)
        self.assertEqual(pipeline.parse_enrich("40"), 40)
        with self.assertRaises(argparse.ArgumentTypeError):
            pipeline.parse_enrich("-5")



class PipelineEnrichAllTests(unittest.TestCase):
    """Chế độ tuần tự (enrich_workers=0) với Chrome giả: đọc đủ mọi bạn bè quét được."""

    def run_pipeline(self, enrich_limit):
        import tempfile
        from unittest import mock

        from ffi import pipeline

        records = [{"id": str(100000 + i), "name": f"Bạn {i}",
                    "link": f"https://www.facebook.com/profile.php?id={100000 + i}"}
                   for i in range(7)]
        collected = {"records": records,
                     "metadata": {"profile_url": "https://www.facebook.com/profile.php?id=55555555",
                                  "displayed_total": 7, "complete": True, "missing": 0}}
        calls = []

        def fake_enrich(pairs, state, limit, **kwargs):
            calls.append((list(pairs), limit))
            return [{"id": pid} for pid, _ in pairs]

        events = []
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(pipeline.chrome_profile, "load_session",
                                  return_value=({}, {"has_login": True})), \
                mock.patch.object(pipeline.friends_collector, "collect_friends",
                                  return_value=collected), \
                mock.patch.object(pipeline.profile_signals, "enrich", side_effect=fake_enrich):
            result = pipeline.run("x.json", collected["metadata"]["profile_url"], 2000,
                                  enrich_limit, Path(tmp), headless=True,
                                  on_event=lambda kind, payload: events.append((kind, payload)),
                                  enrich_workers=0)
            import json

            report = json.loads(Path(result["json"]).read_text(encoding="utf-8"))
        return calls, report, events

    def test_all_reads_every_collected_friend(self):
        from ffi import pipeline

        calls, report, events = self.run_pipeline(pipeline.ENRICH_ALL)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(calls[0][0]), 7)
        self.assertEqual(calls[0][1], 7)
        self.assertEqual(report["metadata"]["enriched"], 7)
        self.assertEqual(report["metadata"]["enrich_mode"], "all")
        self.assertTrue(any(p.get("enrich_total") == 7 for k, p in events if k == "status"))

    def test_fixed_number_still_works(self):
        calls, report, _ = self.run_pipeline(3)
        self.assertEqual(len(calls[0][0]), 3)
        self.assertEqual(report["metadata"]["enrich_mode"], "fixed")

    def test_zero_skips_enrich(self):
        calls, report, _ = self.run_pipeline(0)
        self.assertEqual(calls, [])
        self.assertEqual(report["metadata"]["enriched"], 0)



class ParallelLogTests(unittest.TestCase):
    """Log trực tiếp hiện luồng xử lý và hàng đợi khi đọc chỉ số song song."""

    def setUp(self):
        self.page = CollectPage()

    def tearDown(self):
        self.page.deleteLater()

    def test_default_two_workers(self):
        from ffi import pipeline

        self.assertEqual(self.page.workers.value(), pipeline.DEFAULT_ENRICH_WORKERS)
        self.page.workers.setValue(0)
        self.assertEqual(self.page.workers.text(), "Tuần tự (quét xong mới đọc)")

    def test_interleaved_events(self):
        page = self.page
        page.on_event("friend", {"id": "1", "name": "An", "index": 1})
        page.on_event("friend", {"id": "2", "name": "Bình", "index": 2})
        page.on_event("enrich", {"index": 1, "total": 2, "name": "An", "friends": 120,
                                 "followers": 30, "locked": False, "worker": 2,
                                 "pending": 1, "scanning": True})
        text = page.log.toPlainText()
        self.assertIn("[luồng 2] Đọc chỉ số 1/2: An", text)
        self.assertIn("chờ 1 · đang quét song song", text)
        self.assertIn("1 đang chờ", page.log_badge.text())
        page.on_event("enrich", {"index": 2, "total": 2, "name": "Bình", "worker": 1,
                                 "pending": 0, "scanning": False})
        self.assertNotIn("đang chờ", page.log_badge.text())



class IdleStopTests(unittest.TestCase):
    """Bước quét kết thúc sau 20 vòng liên tiếp không có bạn bè mới."""

    def test_default_is_20(self):
        from collectors.friends_collector import DEFAULT_IDLE_ROUNDS, IdleStop

        self.assertEqual(DEFAULT_IDLE_ROUNDS, 20)
        stop = IdleStop()
        self.assertFalse(any(stop.update(0) for _ in range(19)))
        self.assertTrue(stop.update(0))

    def test_new_friend_resets(self):
        from collectors.friends_collector import IdleStop

        stop = IdleStop(3)
        self.assertFalse(stop.update(0))
        self.assertFalse(stop.update(0))
        self.assertFalse(stop.update(5))  # có bạn mới: đếm lại
        self.assertFalse(stop.update(0))
        self.assertFalse(stop.update(0))
        self.assertTrue(stop.update(0))

    def test_ui_default_and_passthrough(self):
        page = CollectPage()
        try:
            self.assertEqual(page.idle_rounds.value(), 20)
            self.assertEqual(page.idle_rounds.minimum(), 5)
        finally:
            page.deleteLater()

    def test_pipeline_passes_idle_rounds(self):
        import tempfile
        from unittest import mock

        from ffi import pipeline

        seen = {}

        def fake_collect(url, state, **kwargs):
            seen["idle_rounds"] = kwargs.get("idle_rounds")
            return {"records": [], "metadata": {"profile_url": url}}

        with tempfile.TemporaryDirectory() as tmp,                 mock.patch.object(pipeline.chrome_profile, "load_session",
                                  return_value=({}, {"has_login": True})),                 mock.patch.object(pipeline.friends_collector, "collect_friends",
                                  side_effect=fake_collect):
            pipeline.run("x.json", "https://www.facebook.com/profile.php?id=1234567", 10, 0,
                         Path(tmp), headless=True, enrich_workers=0)
            self.assertEqual(seen["idle_rounds"], 20)
            pipeline.run("x.json", "https://www.facebook.com/profile.php?id=1234567", 10, 0,
                         Path(tmp), headless=True, enrich_workers=0, idle_rounds=8)
            self.assertEqual(seen["idle_rounds"], 8)


if __name__ == "__main__":
    unittest.main()
