"""Unit tests for Desktop Ghost MCP Server (pure helpers, mocks, config consistency)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import time
import unittest
from unittest import mock
import zlib

REPO_ROOT = Path(__file__).resolve().parent.parent
SERVER_DIR = REPO_ROOT / "server"
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

import desktop_ghost_mcp as dgm  # noqa: E402


class TestPngEncoding(unittest.TestCase):
    def test_png_chunk_format_and_crc(self) -> None:
        chunk = dgm._png_chunk(b"TEST", b"hello")
        length = struct.unpack(">I", chunk[:4])[0]
        tag = chunk[4:8]
        data = chunk[8 : 8 + length]
        crc = struct.unpack(">I", chunk[8 + length :])[0]

        self.assertEqual(length, 5)
        self.assertEqual(tag, b"TEST")
        self.assertEqual(data, b"hello")
        self.assertEqual(crc, zlib.crc32(b"TESThello") & 0xFFFFFFFF)

    def test_save_bgra_as_png_valid_rgb_conversion(self) -> None:
        # 2x1 pixels in BGRA: (B=10, G=20, R=30, A=255), (B=40, G=50, R=60, A=255)
        bgra = bytes([10, 20, 30, 255, 40, 50, 60, 255])
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "nested" / "sample.png"
            dgm._save_bgra_as_png(bgra, 2, 1, out)
            raw = out.read_bytes()

        self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
        ihdr_len = struct.unpack(">I", raw[8:12])[0]
        self.assertEqual(ihdr_len, 13)
        self.assertEqual(raw[12:16], b"IHDR")
        width, height, bit_depth, color_type = struct.unpack(">IIBB", raw[16:26])
        self.assertEqual((width, height, bit_depth, color_type), (2, 1, 8, 2))

        # Parse IDAT chunk and verify decompressed RGB bytes
        offset = 8 + 4 + 4 + ihdr_len + 4
        idat_len = struct.unpack(">I", raw[offset : offset + 4])[0]
        self.assertEqual(raw[offset + 4 : offset + 8], b"IDAT")
        idat_data = raw[offset + 8 : offset + 8 + idat_len]
        decompressed = zlib.decompress(idat_data)
        self.assertEqual(decompressed, bytes([0, 30, 20, 10, 60, 50, 40]))


class TestCaptureCleanup(unittest.TestCase):
    def test_cleanup_removes_expired_and_enforces_max_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cap_dir = Path(tmp)
            now = time.time()

            expired = cap_dir / "expired.png"
            expired.write_bytes(b"old")
            os.utime(expired, (now - dgm.CAPTURE_TTL_SECONDS - 10, now - dgm.CAPTURE_TTL_SECONDS - 10))

            recent_files: list[Path] = []
            total_recent = dgm.CAPTURE_MAX_FILES + 5
            for i in range(total_recent):
                p = cap_dir / f"cap_{i:02d}.png"
                p.write_bytes(b"png")
                ts = now - (total_recent - i)
                os.utime(p, (ts, ts))
                recent_files.append(p)

            with mock.patch.object(dgm, "CAPTURE_DIR", cap_dir):
                dgm._cleanup_old_captures()

            self.assertFalse(expired.exists())
            remaining = sorted(p.name for p in cap_dir.glob("*.png"))
            expected = [p.name for p in recent_files[-dgm.CAPTURE_MAX_FILES :]]
            self.assertEqual(remaining, expected)

    def test_cleanup_session_captures_deletes_tracked_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cap_dir = Path(tmp)
            tracked = cap_dir / "session.png"
            tracked.write_bytes(b"x")
            with (
                mock.patch.object(dgm, "CAPTURE_DIR", cap_dir),
                mock.patch.object(dgm, "_SESSION_CAPTURES", {tracked}),
                mock.patch.object(dgm._UIA_WORKER, "stop") as mock_stop,
            ):
                dgm._cleanup_session_captures()
                mock_stop.assert_called_once()
                self.assertFalse(tracked.exists())
                self.assertEqual(len(dgm._SESSION_CAPTURES), 0)


class TestInputHelpersAndTools(unittest.TestCase):
    def test_make_lparam(self) -> None:
        self.assertEqual(dgm._make_lparam(10, 20), (20 << 16) | 10)
        self.assertEqual(dgm._make_lparam(-1, -1), 0xFFFFFFFF)
        self.assertEqual(dgm._make_lparam(0x1234, 0x5678), 0x56781234)

    def test_bg_click_posts_messages_and_supports_double(self) -> None:
        with (
            mock.patch.object(dgm, "_resolve_child_target", return_value=(999, 12, 34)),
            mock.patch.object(dgm, "_has_user_focus", return_value=False),
            mock.patch.object(dgm.user32, "PostMessageW") as post,
        ):
            res = dgm.tool_bg_click({"hwnd": 100, "x": 12, "y": 34, "button": "left", "double": True})

        self.assertTrue(res["ok"])
        self.assertEqual(res["target_hwnd"], 999)
        self.assertFalse(res["cursor_moved"])
        self.assertFalse(res["user_focus_conflict"])
        expected_lp = dgm._make_lparam(12, 34)
        self.assertEqual(
            post.call_args_list,
            [
                mock.call(999, dgm.WM_LBUTTONDOWN, dgm.MK_LBUTTON, expected_lp),
                mock.call(999, dgm.WM_LBUTTONUP, 0, expected_lp),
                mock.call(999, dgm.WM_LBUTTONDBLCLK, dgm.MK_LBUTTON, expected_lp),
                mock.call(999, dgm.WM_LBUTTONUP, 0, expected_lp),
            ],
        )

    def test_bg_click_rejects_invalid_button(self) -> None:
        with (
            mock.patch.object(dgm, "_resolve_child_target", return_value=(100, 1, 1)),
            self.assertRaises(ValueError),
        ):
            dgm.tool_bg_click({"hwnd": 100, "x": 1, "y": 1, "button": "side"})

    def test_bg_scroll_encodes_negative_delta(self) -> None:
        def fake_client_to_screen(_hwnd, pt_ref):
            pt = pt_ref._obj
            pt.x += 50
            pt.y += 100
            return 1

        with (
            mock.patch.object(dgm, "_resolve_child_target", return_value=(555, 10, 20)),
            mock.patch.object(dgm.user32, "ClientToScreen", side_effect=fake_client_to_screen),
            mock.patch.object(dgm.user32, "PostMessageW") as post,
        ):
            res = dgm.tool_bg_scroll({"hwnd": 100, "x": 10, "y": 20, "delta": -120})

        self.assertTrue(res["ok"])
        self.assertEqual(res["screen_x"], 60)
        self.assertEqual(res["screen_y"], 120)
        expected_wp = (-120 & 0xFFFF) << 16
        expected_lp = dgm._make_lparam(60, 120)
        post.assert_called_once_with(555, dgm.WM_MOUSEWHEEL, expected_wp, expected_lp)

    def test_bg_type_stops_on_user_focus_conflict(self) -> None:
        with (
            mock.patch.object(dgm, "_has_user_focus", side_effect=[False, False, True]),
            mock.patch.object(dgm.user32, "PostMessageW") as post,
        ):
            res = dgm.tool_bg_type({"hwnd": 123, "text": "hello"})

        self.assertFalse(res["ok"])
        self.assertEqual(res["reason"], "user_focus_conflict")
        self.assertEqual(res["chars_sent"], 2)
        self.assertEqual(res["remaining_text"], "llo")
        self.assertEqual(
            post.call_args_list,
            [
                mock.call(123, dgm.WM_CHAR, ord("h"), 1),
                mock.call(123, dgm.WM_CHAR, ord("e"), 1),
            ],
        )

    def test_bg_type_ignores_focus_when_disabled_and_maps_newlines(self) -> None:
        with (
            mock.patch.object(dgm, "_has_user_focus", return_value=True),
            mock.patch.object(dgm, "_send_vk") as send_vk,
            mock.patch.object(dgm.user32, "PostMessageW") as post,
        ):
            res = dgm.tool_bg_type({"hwnd": 123, "text": "a\nè", "respect_user_focus": False})

        self.assertTrue(res["ok"])
        self.assertEqual(res["chars_sent"], 3)
        send_vk.assert_called_once_with(123, 0x0D)
        self.assertEqual(
            post.call_args_list,
            [
                mock.call(123, dgm.WM_CHAR, ord("a"), 1),
                mock.call(123, dgm.WM_CHAR, ord("è"), 1),
            ],
        )

    def test_bg_key_handles_named_char_conflict_and_unknown(self) -> None:
        with (
            mock.patch.object(dgm, "_has_user_focus", return_value=False),
            mock.patch.object(dgm, "_send_vk") as send_vk,
        ):
            res = dgm.tool_bg_key({"hwnd": 321, "key": "Enter"})
        self.assertTrue(res["ok"])
        self.assertEqual(res["vk"], dgm.VK_MAP["enter"])
        send_vk.assert_called_once_with(321, dgm.VK_MAP["enter"])

        with (
            mock.patch.object(dgm, "_has_user_focus", return_value=False),
            mock.patch.object(dgm.user32, "VkKeyScanW", return_value=0x0041),
            mock.patch.object(dgm, "_send_vk") as send_vk,
        ):
            res_char = dgm.tool_bg_key({"hwnd": 321, "key": "a"})
        self.assertTrue(res_char["ok"])
        self.assertEqual(res_char["vk"], 0x41)
        send_vk.assert_called_once_with(321, 0x41)

        with (
            mock.patch.object(dgm, "_has_user_focus", return_value=True),
            mock.patch.object(dgm, "_send_vk") as send_vk,
        ):
            res_conflict = dgm.tool_bg_key({"hwnd": 321, "key": "tab"})
        self.assertFalse(res_conflict["ok"])
        self.assertEqual(res_conflict["reason"], "user_focus_conflict")
        send_vk.assert_not_called()

        with self.assertRaises(ValueError):
            dgm.tool_bg_key({"hwnd": 321, "key": "not_a_real_key"})


class TestConfigConsistency(unittest.TestCase):
    def test_plugin_and_mcp_config_match_server_tools(self) -> None:
        plugin = json.loads((REPO_ROOT / "plugin.json").read_text(encoding="utf-8"))
        mcp_cfg = json.loads((REPO_ROOT / "mcp_config.json").read_text(encoding="utf-8"))

        self.assertEqual(plugin["name"], "desktop-ghost")
        self.assertIn("desktop", mcp_cfg["mcpServers"])

        server_tool_names = set(dgm.TOOL_HANDLERS.keys())
        self.assertEqual(len(dgm.TOOLS), len(server_tool_names), "Duplicate tool name in TOOLS")

        eager_tools = set(mcp_cfg["mcpServers"]["desktop"].get("tools", {}).keys())
        self.assertTrue(
            eager_tools.issubset(server_tool_names),
            f"Unknown eager tools in mcp_config.json: {eager_tools - server_tool_names}",
        )


if __name__ == "__main__":
    unittest.main()
