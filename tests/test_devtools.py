"""Cổng DevTools cho chrome-devtools-mcp: mặc định tắt, chỉ gắn 127.0.0.1."""
from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collectors import devtools  # noqa: E402


class DevtoolsPortTest(unittest.TestCase):
    def test_disabled_by_default(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(devtools.port())
            self.assertEqual(devtools.launch_args(), [])
            self.assertIsNone(devtools.browser_url())

    def test_zero_means_off(self):
        with mock.patch.dict(os.environ, {devtools.ENV_VAR: "0"}):
            self.assertEqual(devtools.launch_args(), [])

    def test_enabled_binds_localhost(self):
        with mock.patch.dict(os.environ, {devtools.ENV_VAR: "9333"}), \
                mock.patch.object(devtools, "port_in_use", return_value=False):
            args = devtools.launch_args()
            self.assertIn("--remote-debugging-port=9333", args)
            self.assertIn("--remote-debugging-address=127.0.0.1", args)
            self.assertEqual(devtools.browser_url(), "http://127.0.0.1:9333")

    def test_invalid_port_rejected(self):
        for bad in ("abc", "80", "70000", "-1"):
            with mock.patch.dict(os.environ, {devtools.ENV_VAR: bad}):
                with self.assertRaises(ValueError):
                    devtools.launch_args()

    def test_busy_port_refused(self):
        # Cổng bận → không được âm thầm gắn MCP vào Chrome khác.
        with mock.patch.dict(os.environ, {devtools.ENV_VAR: "9333"}), \
                mock.patch.object(devtools, "port_in_use", return_value=True):
            with self.assertRaises(RuntimeError):
                devtools.launch_args()

    def test_enable_and_disable(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            devtools.enable(9444)
            self.assertEqual(devtools.port(), 9444)
            devtools.enable(None)
            self.assertIsNone(devtools.port())

    def test_mcp_config_matches_default_port(self):
        config = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))
        args = config["mcpServers"]["chrome-devtools"]["args"]
        self.assertIn("chrome-devtools-mcp@latest", args)
        url = args[args.index("--browserUrl") + 1]
        self.assertEqual(url, f"http://127.0.0.1:{devtools.DEFAULT_PORT}")
        # Phiên Facebook có cookie: luôn ẩn header nhạy cảm khi trả về cho AI.
        self.assertIn("--redactNetworkHeaders", args)


if __name__ == "__main__":
    unittest.main()
