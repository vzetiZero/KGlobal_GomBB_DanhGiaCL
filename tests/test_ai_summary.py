"""Kiểm thử tích hợp AI: cấu hình provider, parse phản hồi, chặn dữ liệu thiếu."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services import ai_summary  # noqa: E402


class ConfigTests(unittest.TestCase):
    def test_reads_file_placeholder(self):
        with tempfile.TemporaryDirectory() as folder:
            key = Path(folder) / "vilao.key"
            key.write_text("  secret-value  \n", encoding="utf-8")
            self.assertEqual(ai_summary.read_key(f"{{file:{key}}}"), "secret-value")

    def test_reads_env_placeholder(self):
        import os
        os.environ["FFI_TEST_KEY"] = "env-value"
        self.assertEqual(ai_summary.read_key("{env:FFI_TEST_KEY}"), "env-value")

    def test_literal_key(self):
        self.assertEqual(ai_summary.read_key("plain-key"), "plain-key")

    def test_load_provider_from_config_file(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "opencode.json"
            keyfile = Path(folder) / "k.key"
            keyfile.write_text("abc123", encoding="utf-8")
            config.write_text(json.dumps({"providers": {"vilao": {
                "settings": {"baseURL": "https://example.test/v1", "apiKey": f"{{file:{keyfile}}}"},
                "models": {"gpt-6.2-astra": {"name": "GPT-6.2 Astra"}},
            }}}), encoding="utf-8")
            provider = ai_summary.load_provider(config)
        self.assertEqual(provider["base_url"], "https://example.test/v1")
        self.assertEqual(provider["api_key"], "abc123")
        self.assertIn("gpt-6.2-astra", provider["models"])

    def test_missing_config_falls_back(self):
        provider = ai_summary.load_provider(Path("/nonexistent/opencode.json"))
        self.assertEqual(provider["base_url"], ai_summary.DEFAULT_BASE)


class ValidationTests(unittest.TestCase):
    def valid_payload(self):
        return {
            "summary": "59 hồ sơ, 12 tầm ảnh hưởng cao.",
            "groups": [{"label": "Follow cao", "count": 12, "criteria": "followers ≥ 1000", "profile_ids": ["1", "2"]}],
            "observations": ["12 hồ sơ có trên 1.000 follow"],
            "cautions": ["Không xác nhận đã lấy đủ danh sách"],
            "next_actions": ["Đối chiếu thủ công 5 hồ sơ"],
        }

    def test_accepts_complete_payload(self):
        result = ai_summary._validate(self.valid_payload(), {"total_tokens": 10})
        self.assertEqual(result["groups"][0]["count"], 12)
        self.assertEqual(len(result["observations"]), 1)

    def test_rejects_missing_fields(self):
        with self.assertRaises(RuntimeError):
            ai_summary._validate({"summary": "x"}, {})

    def test_parses_fenced_json(self):
        text = 'Đây là kết quả:\n```json\n' + json.dumps(self.valid_payload(), ensure_ascii=False) + '\n```'
        parsed = ai_summary._parse_json(text)
        self.assertEqual(parsed["summary"], self.valid_payload()["summary"])

    def test_parses_json_with_prefix(self):
        parsed = ai_summary._parse_json("Kết quả: " + json.dumps({"a": 1}))
        self.assertEqual(parsed, {"a": 1})

    def test_validate_drops_unknown_group_shapes(self):
        payload = self.valid_payload()
        payload["groups"] = [{"label": ""}, "bad", {"label": "ok", "count": 3}]
        result = ai_summary._validate(payload, {})
        self.assertEqual(len(result["groups"]), 1)
        self.assertEqual(result["groups"][0]["count"], 3)


class PayloadTests(unittest.TestCase):
    def test_payload_limits_and_redacts(self):
        rows = [{"id": i, "name": f"P{i}", "followers_count": 10, "profile_url": "https://x"} for i in range(200)]
        payload = ai_summary._payload(rows, {"profiles": 200}, {"name": "c"})
        self.assertEqual(payload["total_profiles"], 200)
        self.assertEqual(payload["sent_profiles"], 150)
        self.assertNotIn("profile_url", payload["profiles"][0])

    def test_payload_keeps_locked_flag(self):
        payload = ai_summary._payload([{"id": "1", "name": "A", "locked": True}], {}, {})
        self.assertTrue(payload["profiles"][0]["locked"])


class GuardTests(unittest.TestCase):
    def test_missing_key_raises(self):
        with self.assertRaises(RuntimeError):
            ai_summary.analyze([], {}, {}, provider={"base_url": "https://x", "api_key": "", "models": []})


if __name__ == "__main__":
    unittest.main()
