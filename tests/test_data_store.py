"""Xoá toàn bộ dữ liệu: chỉ xoá tệp dữ liệu trong exports, giữ phần còn lại."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from services import data_store  # noqa: E402


def make_exports(base: Path) -> Path:
    exports = base / "exports"
    exports.mkdir()
    (exports / ".gitkeep").write_text("")
    (exports / "ffi-report-20261201-010101.json").write_text(json.dumps({"results": []}))
    (exports / "ffi-report-20261201-010101.csv").write_text("id,name\n")
    (exports / "ffi-report-20261201-010101.xlsx").write_bytes(b"PK")
    (exports / "._export-source.json").write_text("{}")
    (exports / "ghi-chu.txt").write_text("không phải dữ liệu báo cáo", encoding="utf-8")
    selfcheck = exports / "_selfcheck"
    selfcheck.mkdir()
    (selfcheck / "ffi-report-x.json").write_text("{}")
    other = exports / "thu-muc-khac"
    other.mkdir()
    (other / "a.json").write_text("{}")
    # Phiên đăng nhập nằm cạnh exports, không bao giờ được xoá.
    auth = base / ".auth"
    auth.mkdir()
    (auth / "facebook.json").write_text("{}")
    return exports


class DataStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.exports = make_exports(self.base)

    def tearDown(self):
        self.tmp.cleanup()

    def test_stats_counts_reports_and_files(self):
        info = data_store.stats(self.exports)
        self.assertEqual(info["reports"], 1)
        # 4 tệp dữ liệu ở cấp đầu + 1 tệp trong _selfcheck.
        self.assertEqual(info["files"], 5)
        self.assertGreater(info["bytes"], 0)

    def test_clear_all_removes_only_data(self):
        result = data_store.clear_all(self.exports)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["removed"], 5)
        left = sorted(p.name for p in self.exports.iterdir())
        self.assertEqual(left, [".gitkeep", "ghi-chu.txt", "thu-muc-khac"])
        self.assertTrue((self.exports / "thu-muc-khac" / "a.json").is_file())
        self.assertTrue((self.base / ".auth" / "facebook.json").is_file())
        self.assertEqual(data_store.stats(self.exports)["files"], 0)

    def test_missing_folder_is_empty(self):
        missing = self.base / "khong-co"
        self.assertEqual(data_store.data_entries(missing), [])
        self.assertEqual(data_store.clear_all(missing), {"removed": 0, "errors": []})

    def test_human_size(self):
        self.assertEqual(data_store.human_size(500), "500 B")
        self.assertEqual(data_store.human_size(2048), "2.0 KB")


class SettingsPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.exports = make_exports(Path(self.tmp.name))
        from ui.settings_page import SettingsPage

        self.page = SettingsPage(exports_dir=self.exports)
        self.cleared = []
        self.page.data_cleared.connect(lambda: self.cleared.append(True))

    def tearDown(self):
        self.page.deleteLater()
        self.tmp.cleanup()

    def test_button_needs_acknowledgement(self):
        self.assertFalse(self.page.clear_button.isEnabled())
        self.page.ack.setChecked(True)
        self.assertTrue(self.page.clear_button.isEnabled())

    def test_cancel_keeps_data(self):
        self.page.confirm = lambda info: False
        self.page.ack.setChecked(True)
        self.assertIsNone(self.page.clear_all())
        self.assertEqual(data_store.stats(self.exports)["files"], 5)
        self.assertEqual(self.cleared, [])

    def test_confirm_clears_and_emits(self):
        self.page.confirm = lambda info: True
        self.page.ack.setChecked(True)
        result = self.page.clear_all()
        self.assertEqual(result["removed"], 5)
        self.assertEqual(self.cleared, [True])
        self.assertFalse(self.page.ack.isChecked())
        self.assertFalse(self.page.clear_button.isEnabled())
        self.assertIn("Chưa có dữ liệu", self.page.stats_label.text())

    def test_blocked_while_collecting(self):
        from unittest import mock

        self.page.is_busy = lambda: True
        self.page.confirm = lambda info: True
        with mock.patch("ui.settings_page.QMessageBox.information") as info:
            self.assertIsNone(self.page.clear_all())
            info.assert_called_once()
        self.assertEqual(data_store.stats(self.exports)["files"], 5)


if __name__ == "__main__":
    unittest.main()
