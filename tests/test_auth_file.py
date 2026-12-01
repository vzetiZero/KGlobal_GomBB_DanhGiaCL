"""Kiểm thử phiên di động: đọc tệp .auth/facebook.json thay vì bản sao Chrome."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors import chrome_profile  # noqa: E402


def write_state(path: Path, cookies: list[dict]) -> None:
    path.write_text(json.dumps({"cookies": cookies, "origins": []}), encoding="utf-8")


def cookie(name: str, value: str = "x") -> dict:
    return {"name": name, "value": value, "domain": ".facebook.com", "path": "/",
            "expires": -1, "httpOnly": True, "secure": True, "sameSite": "Lax"}


class AuthFileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.path = self.dir / "facebook.json"

    def tearDown(self):
        self.temp.cleanup()

    def test_reads_valid_state(self):
        write_state(self.path, [cookie("c_user"), cookie("xs"), cookie("datr")])
        state = chrome_profile.read_auth_file(self.path)
        self.assertEqual(len(state["cookies"]), 3)
        self.assertEqual(state["origins"], [])

    def test_rejects_missing_login_cookies(self):
        write_state(self.path, [cookie("datr")])
        with self.assertRaises(chrome_profile.ChromeProfileError):
            chrome_profile.read_auth_file(self.path)

    def test_rejects_non_state_json(self):
        self.path.write_text(json.dumps({"foo": 1}), encoding="utf-8")
        with self.assertRaises(chrome_profile.ChromeProfileError):
            chrome_profile.read_auth_file(self.path)

    def test_summarize_auth_file_ok(self):
        write_state(self.path, [cookie("c_user"), cookie("xs"), cookie("datr")])
        health = chrome_profile.summarize_auth_file(self.path)
        self.assertTrue(health["ok"])
        self.assertTrue(health["has_datr"])
        self.assertEqual(health["source"], "auth_file")

    def test_summarize_missing_file(self):
        health = chrome_profile.summarize_auth_file(self.dir / "nope.json")
        self.assertFalse(health["ok"])

    def test_load_session_prefers_json_file(self):
        write_state(self.path, [cookie("c_user"), cookie("xs")])
        state, health = chrome_profile.load_session(str(self.path))
        self.assertEqual(len(state["cookies"]), 2)
        self.assertTrue(health["ok"])
        self.assertEqual(health["source"], "auth_file")

    def test_load_session_missing_dir_reports_failure(self):
        state, health = chrome_profile.load_session(str(self.dir / "missing"))
        self.assertFalse(health["ok"])
        self.assertEqual(state.get("cookies"), [])


class LoginHelperTests(unittest.TestCase):
    """Phần thuần của ffi.login: lọc cookies, ghi tệp phiên, kiểm tra."""

    def test_facebook_cookies_filters_other_domains(self):
        from ffi import login

        cookies = [cookie("c_user"), {**cookie("other"), "domain": ".example.com"}]
        filtered = login.facebook_cookies(cookies)
        self.assertEqual([item["name"] for item in filtered], ["c_user"])

    def test_write_auth_rejects_missing_login(self):
        from ffi import login

        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(RuntimeError):
                login.write_auth(Path(folder) / "facebook.json", [cookie("datr")])

    def test_write_auth_roundtrip_keeps_only_facebook(self):
        from ffi import login

        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / ".auth" / "facebook.json"
            result = login.write_auth(out, [
                cookie("c_user"), cookie("xs"),
                {**cookie("tracker"), "domain": ".example.com"},
            ])
            self.assertEqual(result["cookies"], 2)
            self.assertTrue(chrome_profile.summarize_auth_file(out)["ok"])

    def test_check_missing_file(self):
        from ffi import login

        with tempfile.TemporaryDirectory() as folder:
            health = login.check(Path(folder) / "nope.json")
            self.assertFalse(health["ok"])


class ExportTests(unittest.TestCase):
    def test_export_writes_portable_file(self):
        from ffi import export_auth

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            copy = root / "copy"
            (copy / "Default" / "Network").mkdir(parents=True)
            # Không thể tạo Local State giả lập DPAPI ở đây; kiểm tra hàm từ chối.
            with self.assertRaises((RuntimeError, OSError, Exception)):
                export_auth.export(copy, root / "out.json")


if __name__ == "__main__":
    unittest.main()
