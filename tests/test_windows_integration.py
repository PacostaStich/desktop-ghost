"""Windows integration tests against non-activating WinForms and WPF fixture windows."""

from __future__ import annotations

import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import uuid

REPO_ROOT = Path(__file__).resolve().parent.parent
SERVER_DIR = REPO_ROOT / "server"
WINFORMS_FIXTURE = REPO_ROOT / "tests" / "winforms_fixture.ps1"
WPF_FIXTURE = REPO_ROOT / "tests" / "wpf_fixture.ps1"
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

import desktop_ghost_mcp as dgm  # noqa: E402


def _read_state(state_file: Path) -> dict:
    for _ in range(5):
        if state_file.exists():
            try:
                text = state_file.read_text(encoding="utf-8-sig").strip()
                if text:
                    return json.loads(text)
            except (OSError, json.JSONDecodeError):
                pass
        time.sleep(0.05)
    return {}


def _wait_until(state_file: Path, predicate, timeout: float = 5.0) -> dict:
    deadline = time.monotonic() + timeout
    last_state: dict = {}
    while time.monotonic() < deadline:
        last_state = _read_state(state_file)
        if last_state and predicate(last_state):
            return last_state
        time.sleep(0.05)
    raise AssertionError(f"Condition not met within {timeout}s. Last state: {last_state}")


def _stop_proc(proc: subprocess.Popen[str] | None) -> None:
    if proc is None:
        return
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    if proc.stderr is not None:
        proc.stderr.close()


@unittest.skipUnless(os.name == "nt", "Windows-only integration tests")
class TestWinFormsBackgroundInputAndCapture(unittest.TestCase):
    proc: subprocess.Popen[str] | None = None
    temp_dir: tempfile.TemporaryDirectory[str] | None = None
    state_file: Path
    window_title: str
    hwnd: int
    initial_state: dict

    @classmethod
    def setUpClass(cls) -> None:
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.state_file = Path(cls.temp_dir.name) / "winforms_state.json"
        cls.window_title = f"DesktopGhostWinForms-{uuid.uuid4().hex[:8]}"
        cls.proc = subprocess.Popen(
            [
                "powershell",
                "-NoProfile",
                "-STA",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(WINFORMS_FIXTURE),
                "-Title",
                cls.window_title,
                "-StateFile",
                str(cls.state_file),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        cls.initial_state = _wait_until(cls.state_file, lambda s: s.get("ready") is True, timeout=15.0)
        cls.hwnd = int(cls.initial_state["hwnd"])

    @classmethod
    def tearDownClass(cls) -> None:
        _stop_proc(cls.proc)
        if cls.temp_dir is not None:
            cls.temp_dir.cleanup()

    def test_01_list_windows_finds_fixture(self) -> None:
        res = dgm.tool_list_windows({"title_filter": self.window_title})
        self.assertTrue(res["ok"])
        hwnds = [w["hwnd"] for w in res["windows"]]
        self.assertIn(self.hwnd, hwnds)

    def test_02_bg_click_type_key_and_scroll(self) -> None:
        # bg_click on button through child resolution
        before_clicks = _read_state(self.state_file)["button_clicks"]
        btn_pt = self.initial_state["button_center"]
        click_res = dgm.tool_bg_click({"hwnd": self.hwnd, "x": btn_pt["x"], "y": btn_pt["y"]})
        self.assertTrue(click_res["ok"], click_res)
        self.assertEqual(click_res["target_hwnd"], self.initial_state["button_hwnd"])
        _wait_until(self.state_file, lambda s: s["button_clicks"] == before_clicks + 1)

        # bg_type targeting textbox through child resolution
        txt_pt = self.initial_state["textbox_center"]
        type_res = dgm.tool_bg_type({
            "hwnd": self.hwnd,
            "x": txt_pt["x"],
            "y": txt_pt["y"],
            "text": "ciao",
            "respect_user_focus": True,
        })
        self.assertTrue(type_res["ok"], type_res)
        _wait_until(self.state_file, lambda s: s["textbox_text"] == "ciao")

        # bg_key directly targeting textbox hwnd (use F2 because WinForms treats Enter as dialog key)
        before_keys = _read_state(self.state_file)["key_down_events"]
        key_res = dgm.tool_bg_key({
            "hwnd": self.initial_state["textbox_hwnd"],
            "key": "f2",
            "use_child": False,
            "respect_user_focus": True,
        })
        self.assertTrue(key_res["ok"], key_res)
        _wait_until(
            self.state_file,
            lambda s: s["key_down_events"] > before_keys and s["last_key_down_vk"] == dgm.VK_MAP["f2"],
        )

        # bg_scroll targeting wheel panel
        before_wheel = _read_state(self.state_file)["wheel_events"]
        panel_pt = self.initial_state["panel_center"]
        scroll_res = dgm.tool_bg_scroll({
            "hwnd": self.hwnd,
            "x": panel_pt["x"],
            "y": panel_pt["y"],
            "delta": -120,
        })
        self.assertTrue(scroll_res["ok"], scroll_res)
        _wait_until(
            self.state_file,
            lambda s: s["wheel_events"] == before_wheel + 1 and s["last_wheel_delta"] == -120,
        )

    def test_03_capture_window_creates_valid_png(self) -> None:
        assert self.temp_dir is not None
        out_path = Path(self.temp_dir.name) / "capture.png"
        res = dgm.tool_capture_window({
            "hwnd": self.hwnd,
            "output_path": str(out_path),
            "fallback_screen": False,
        })
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["method"], "print_window")
        self.assertTrue(out_path.exists())

        data = out_path.read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        width, height = struct.unpack(">II", data[16:24])
        self.assertEqual((width, height), (res["width"], res["height"]))
        self.assertGreater(width, 0)
        self.assertGreater(height, 0)


@unittest.skipUnless(os.name == "nt", "Windows-only integration tests")
class TestWpfUiAutomation(unittest.TestCase):
    proc: subprocess.Popen[str] | None = None
    temp_dir: tempfile.TemporaryDirectory[str] | None = None
    state_file: Path
    window_title: str
    hwnd: int

    @classmethod
    def setUpClass(cls) -> None:
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.state_file = Path(cls.temp_dir.name) / "wpf_state.json"
        cls.window_title = f"DesktopGhostWpf-{uuid.uuid4().hex[:8]}"
        cls.proc = subprocess.Popen(
            [
                "powershell",
                "-NoProfile",
                "-STA",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(WPF_FIXTURE),
                "-Title",
                cls.window_title,
                "-StateFile",
                str(cls.state_file),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        initial_state = _wait_until(cls.state_file, lambda s: s.get("ready") is True, timeout=15.0)
        cls.hwnd = int(initial_state["hwnd"])

    @classmethod
    def tearDownClass(cls) -> None:
        dgm._UIA_WORKER.stop()
        _stop_proc(cls.proc)
        if cls.temp_dir is not None:
            cls.temp_dir.cleanup()

    def test_ui_tree_invoke_toggle_and_set_text(self) -> None:
        tree = dgm.tool_ui_tree({"hwnd": self.hwnd, "max_depth": 4, "include_patterns": True})
        self.assertTrue(tree["ok"], tree)
        for item in tree["items"]:
            self.assertIsInstance(item["patterns"], list, f"patterns must always be a list: {item}")
        by_auto_id = {item["automation_id"]: item for item in tree["items"] if item["automation_id"]}
        self.assertIn("TestButton", by_auto_id)
        self.assertIn("TestCheckBox", by_auto_id)
        self.assertIn("TestTextBox", by_auto_id)
        self.assertEqual(by_auto_id["TestButton"]["type"], "Button")
        self.assertEqual(by_auto_id["TestCheckBox"]["type"], "CheckBox")
        self.assertEqual(by_auto_id["TestTextBox"]["type"], "Edit")

        filtered = dgm.tool_ui_tree({"hwnd": self.hwnd, "name_filter": "Enable"})
        self.assertTrue(filtered["ok"], filtered)
        self.assertTrue(any(item["name"] == "Enable Option" for item in filtered["items"]))

        before_clicks = _read_state(self.state_file)["button_clicks"]
        inv_btn = dgm.tool_ui_invoke({"hwnd": self.hwnd, "name": "Run Action", "control_type": "Button"})
        self.assertTrue(inv_btn["ok"], inv_btn)
        self.assertEqual(inv_btn["pattern"], "Invoke")
        _wait_until(self.state_file, lambda s: s["button_clicks"] == before_clicks + 1)

        inv_chk = dgm.tool_ui_invoke({"hwnd": self.hwnd, "name": "Enable Option", "control_type": "CheckBox"})
        self.assertTrue(inv_chk["ok"], inv_chk)
        self.assertEqual(inv_chk["pattern"], "Toggle")
        _wait_until(self.state_file, lambda s: s["checkbox_checked"] is True)

        set_res = dgm.tool_ui_set_text({"hwnd": self.hwnd, "automation_id": "TestTextBox", "text": "hello uia"})
        self.assertTrue(set_res["ok"], set_res)
        self.assertEqual(set_res["pattern"], "Value")
        _wait_until(self.state_file, lambda s: s["textbox_text"] == "hello uia")


if __name__ == "__main__":
    unittest.main()
