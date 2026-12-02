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



class LiveStatusTests(unittest.TestCase):
    """Nhận biết phiên bị Facebook huỷ dù cookie trong tệp chưa hết hạn."""

    class FakeLocator:
        def __init__(self, n):
            self.n = n

        def count(self):
            return self.n

    class FakePage:
        def __init__(self, url, form=0):
            self.url = url
            self.form = form

        def locator(self, _selector):
            return LiveStatusTests.FakeLocator(self.form)

    class FakeContext:
        def __init__(self, names):
            self.names = names

        def cookies(self):
            return [{"name": n, "value": "x", "domain": ".facebook.com"} for n in self.names]

    def status(self, names, url="https://www.facebook.com/", form=0):
        from ffi import login

        return login.live_status(self.FakeContext(names), self.FakePage(url, form))

    def test_logged_in(self):
        result = self.status(["c_user", "xs", "datr"])
        self.assertEqual(result["state"], "logged_in")

    def test_facebook_removed_cookies(self):
        # Trường hợp thật: Facebook xoá c_user/xs ngay khi tải trang.
        result = self.status(["datr", "fr"])
        self.assertEqual(result["state"], "logged_out")
        self.assertFalse(result["has_c_user"])

    def test_login_form_means_logged_out(self):
        self.assertEqual(self.status(["c_user", "xs"], form=1)["state"], "logged_out")

    def test_checkpoint(self):
        result = self.status(["c_user", "xs"], url="https://www.facebook.com/checkpoint/123")
        self.assertEqual(result["state"], "checkpoint")

    def test_public_result_has_no_cookie_values(self):
        from ffi import login

        public = login._public(self.status(["c_user", "xs"]))
        self.assertNotIn("cookies", public)



class SessionLostTests(unittest.TestCase):
    def test_detects_removed_login_cookies(self):
        from collectors.friends_collector import session_lost

        self.assertEqual(session_lost([{"name": "datr"}, {"name": "fr"}]), ["c_user", "xs"])
        self.assertEqual(session_lost([{"name": "c_user"}, {"name": "xs"}]), [])


if __name__ == "__main__":
    unittest.main()
