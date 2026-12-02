"""Tách và xuất dữ liệu theo UID profile nguồn."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from services import data_store, sources  # noqa: E402


def report(url: str | None, ids: list[str], uid: str | None = None, total=None) -> dict:
    meta = {"profile_url": url} if url else {"source_name": "danh-sach.csv"}
    if uid:
        meta["source_uid"] = uid
    return {
        "metadata": meta,
        "summary": {"profiles": len(ids), "displayed_total": total},
        "results": [{"id": i, "name": f"Bạn {i}", "classification": "LOW_MATCH",
                     "reach_tier": "LOW", "locked": False} for i in ids],
    }


def save(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    time.sleep(0.02)  # thứ tự mtime ổn định
    return path


class SourceUidTest(unittest.TestCase):
    def test_numeric_profile(self):
        self.assertEqual(sources.source_uid(
            "https://www.facebook.com/profile.php?id=61577842392573&sk=friends"), "61577842392573")

    def test_username_and_subpath(self):
        self.assertEqual(sources.source_uid("https://www.facebook.com/ds.phong.837723/friends_all"),
                         "ds.phong.837723")
        self.assertEqual(sources.source_uid("m.facebook.com/Ds.Phong.837723"), "ds.phong.837723")

    def test_bare_id_and_people(self):
        self.assertEqual(sources.source_uid("100034362782633"), "100034362782633")
        self.assertEqual(sources.source_uid("https://facebook.com/people/Ten-Nguoi/100034362782633/"),
                         "100034362782633")

    def test_not_facebook(self):
        self.assertIsNone(sources.source_uid("https://example.com/profile.php?id=123456"))
        self.assertIsNone(sources.source_uid(""))
        self.assertIsNone(sources.source_uid("https://www.facebook.com/profile.php"))


class SourceIndexTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.exports = Path(self.tmp.name) / "exports"
        a = "https://www.facebook.com/profile.php?id=11111111"
        # Tệp cũ nằm phẳng (trước khi có thư mục theo UID).
        save(self.exports / "ffi-report-20261201-010000.json", report(a, ["1", "2"], total=4))
        save(self.exports / "ffi-report-20261201-020000.json",
             report("https://www.facebook.com/ten.b", ["9"]))
        # Phiên mới của A, lưu theo UID, có thêm bạn 3 và cập nhật bạn 2.
        newer = report(a, ["2", "3"], uid="11111111", total=4)
        newer["results"][0]["name"] = "Bạn 2 (mới)"
        save(sources.uid_dir(self.exports, "11111111") / "ffi-11111111-20261201-030000.json", newer)
        save(self.exports / "ffi-report-20261201-040000.json", report(None, ["x"]))

    def tearDown(self):
        self.tmp.cleanup()

    def groups(self):
        return {g["uid"]: g for g in sources.index(self.exports)}

    def test_index_groups_by_uid(self):
        groups = self.groups()
        self.assertEqual(set(groups), {"11111111", "ten.b", sources.NO_UID})
        self.assertEqual(len(groups["11111111"]["sessions"]), 2)
        self.assertEqual(groups["11111111"]["latest"]["path"].name, "ffi-11111111-20261201-030000.json")

    def test_latest_report_is_newest_file(self):
        self.assertEqual(sources.latest_report(self.exports).name, "ffi-report-20261201-040000.json")

    def test_merge_dedupes_newest_wins(self):
        merged = sources.merge(self.groups()["11111111"])
        ids = [r["id"] for r in merged["results"]]
        self.assertEqual(ids, ["1", "2", "3"])
        self.assertEqual(merged["results"][1]["name"], "Bạn 2 (mới)")
        self.assertEqual(merged["summary"]["profiles"], 3)
        self.assertEqual(merged["summary"]["missing"], 1)
        self.assertEqual(len(merged["metadata"]["merged_sessions"]), 2)

    def test_export_group_only_that_uid(self):
        out = Path(self.tmp.name) / "out"
        files = sources.export_group(self.groups()["ten.b"], out, kinds=("json", "csv"), stamp="S")
        self.assertEqual(sorted(p.name for p in files), ["ffi-ten.b-S.csv", "ffi-ten.b-S.json"])
        data = json.loads((out / "ffi-ten.b-S.json").read_text(encoding="utf-8"))
        self.assertEqual([r["id"] for r in data["results"]], ["9"])

    def test_export_all_one_folder_per_uid(self):
        out = Path(self.tmp.name) / "all"
        written = sources.export_all(self.exports, out, kinds=("json", "xlsx"))
        self.assertEqual(set(written), {"11111111", "ten.b", sources.NO_UID})
        self.assertTrue(any((out / "uid-11111111").glob("ffi-11111111-*.xlsx")))
        self.assertTrue(any((out / "uid-ten.b").glob("ffi-ten.b-*.json")))
        self.assertTrue(any((out / "nhap-tu-tep").glob("*.json")))
        # Không để lại tệp tạm của bước xuất Excel.
        self.assertFalse(list(out.rglob("._*")))

    def test_report_paths_never_overwrite(self):
        first, _ = sources.report_paths(self.exports, "11111111", stamp="T")
        first.write_text("{}", encoding="utf-8")
        second, csv = sources.report_paths(self.exports, "11111111", stamp="T")
        self.assertNotEqual(first, second)
        self.assertEqual(second.parent.name, "uid-11111111")
        self.assertEqual(csv.suffix, ".csv")

    def test_clear_all_removes_uid_folders(self):
        info = data_store.stats(self.exports)
        self.assertEqual(info["reports"], 4)
        data_store.clear_all(self.exports)
        self.assertEqual(sources.index(self.exports), [])


class ExportPageUidTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_export_selected_uid(self):
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            exports = Path(tmp) / "exports"
            save(sources.uid_dir(exports, "22222222") / "ffi-22222222-1.json",
                 report("https://www.facebook.com/profile.php?id=22222222", ["5"], uid="22222222"))
            save(exports / "ffi-report-2.json", report("https://www.facebook.com/ten.c", ["6"]))
            with mock.patch("ui.tools_pages._exports_path", return_value=exports):
                from ui.tools_pages import ExportPage

                page = ExportPage()
                self.assertEqual(page.uid_combo.count(), 2)
                page.uid_combo.setCurrentIndex(page.uid_combo.findData("22222222"))
                out = Path(tmp) / "out"
                page.pick_folder = lambda title: str(out)
                written = page.export_uid()
                self.assertTrue(all(p.name.startswith("ffi-22222222-") for p in written))
                self.assertEqual({p.suffix for p in written}, {".xlsx", ".csv", ".json"})
                opened = []
                page.open_report = opened.append
                page.open_uid()
                self.assertEqual(opened[0].name, "ffi-22222222-1.json")
                page.deleteLater()


if __name__ == "__main__":
    unittest.main()
