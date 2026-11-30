"""Kiểm thử đường dẫn bản build và thứ tự tìm API key (bản di động)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app_paths  # noqa: E402
from services import ai_summary  # noqa: E402


class AppPathsTests(unittest.TestCase):
    def test_app_dir_is_project_root_when_not_frozen(self):
        self.assertEqual(app_paths.app_dir(), ROOT)
        self.assertFalse(app_paths.is_frozen())

    def test_auth_and_key_live_in_app_dir(self):
        self.assertEqual(app_paths.auth_file(), app_paths.app_dir() / ".auth" / "facebook.json")
        self.assertEqual(app_paths.api_key_file(), app_paths.app_dir() / "vilao.key")

    def test_exports_dir_is_created(self):
        self.assertTrue(app_paths.exports_dir().is_dir())

    def test_describe_hides_secret_values(self):
        info = app_paths.describe()
        for key in ("frozen", "app_dir", "api_key_found", "auth_file_found"):
            self.assertIn(key, info)
        self.assertNotIn("api_key", info)


class ProviderKeyTests(unittest.TestCase):
    def test_bundled_key_wins_over_missing_config(self):
        with tempfile.TemporaryDirectory() as folder:
            key = Path(folder) / "vilao.key"
            key.write_text("sk-bundled-123\n", encoding="utf-8")
            original = ai_summary.BUNDLED_KEY
            ai_summary.BUNDLED_KEY = key
            try:
                provider = ai_summary.load_provider(Path(folder) / "none.json")
            finally:
                ai_summary.BUNDLED_KEY = original
        self.assertEqual(provider["api_key"], "sk-bundled-123")
        self.assertEqual(provider["source"], "bundled_key")

    def test_missing_key_reports_not_configured(self):
        original = ai_summary.BUNDLED_KEY
        ai_summary.BUNDLED_KEY = Path(tempfile.gettempdir()) / "khong-ton-tai.key"
        try:
            provider = ai_summary.load_provider(Path(tempfile.gettempdir()) / "none.json")
        finally:
            ai_summary.BUNDLED_KEY = original
        self.assertFalse(ai_summary.is_configured(provider))


if __name__ == "__main__":
    unittest.main()
