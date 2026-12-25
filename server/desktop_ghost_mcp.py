"""Desktop Ghost MCP Server (Windows, zero external dependencies).

Provides non-intrusive background screen/window capture (PrintWindow/BitBlt)
and targeted window input (UI Automation + Win32 PostMessageW) without moving
the user's physical cursor or stealing keyboard focus.
"""

from __future__ import annotations

import atexit
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zlib

# Enable Per-Monitor DPI v2 awareness when available
try:
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32

SCRIPT_DIR = Path(__file__).resolve().parent
UIA_SCRIPT = SCRIPT_DIR / "win_uia.ps1"
CAPTURE_DIR = Path(tempfile.gettempdir()) / "desktop-ghost-captures"
CAPTURE_TTL_SECONDS = 300  # 5 minuti
CAPTURE_MAX_FILES = 20
_SESSION_CAPTURES: set[Path] = set()

# Win32 constants
PW_RENDERFULLCONTENT = 0x00000002
SRCCOPY = 0x00CC0020
CAPTUREBLT = 0x40000000
DIB_RGB_COLORS = 0
BI_RGB = 0
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
CWP_SKIPINVISIBLE = 0x0001
CWP_SKIPDISABLED = 0x0002
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_CHAR = 0x0102
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_RBUTTONDBLCLK = 0x0206
WM_MBUTTONDOWN = 0x0207
WM_MBUTTONUP = 0x0208
WM_MBUTTONDBLCLK = 0x0209
WM_MOUSEWHEEL = 0x020A

MK_LBUTTON = 0x0001
MK_RBUTTON = 0x0002
MK_MBUTTON = 0x0010

VK_MAP = {
    "backspace": 0x08, "bs": 0x08,
    "tab": 0x09,
    "enter": 0x0D, "return": 0x0D,
    "shift": 0x10, "ctrl": 0x11, "control": 0x11, "alt": 0x12,
    "pause": 0x13, "capslock": 0x14,
    "esc": 0x1B, "escape": 0x1B,
    "space": 0x20,
    "pageup": 0x21, "pgup": 0x21,
    "pagedown": 0x22, "pgdn": 0x22,
    "end": 0x23, "home": 0x24,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "insert": 0x2D, "delete": 0x2E, "del": 0x2E,
    **{f"f{i}": 0x6F + i for i in range(1, 13)},
}


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hwndActive", wintypes.HWND),
        ("hwndFocus", wintypes.HWND),
        ("hwndCapture", wintypes.HWND),
        ("hwndMenuOwner", wintypes.HWND),
        ("hwndMoveSize", wintypes.HWND),
        ("hwndCaret", wintypes.HWND),
        ("rcCaret", wintypes.RECT),
    ]


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def _save_bgra_as_png(bgra: bytes, width: int, height: int, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    stride = width * 4
    raw = bytearray()
    for y in range(height):
        row = bgra[y * stride : (y + 1) * stride]
        raw.append(0)  # filter type 0 (None)
        rgb = bytearray(width * 3)
        rgb[0::3] = row[2::4]  # R
        rgb[1::3] = row[1::4]  # G
        rgb[2::3] = row[0::4]  # B
        raw.extend(rgb)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), level=1))
        + _png_chunk(b"IEND", b"")
    )
    out_path.write_bytes(png)


def _get_window_text(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def _get_class_name(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _get_process_name(pid: int) -> str:
    if not pid:
        return ""
    hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not hproc:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(512)
        size = wintypes.DWORD(512)
        if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value)
        return ""
    finally:
        kernel32.CloseHandle(hproc)


def _get_window_rect(hwnd: int) -> dict:
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return {
        "left": rect.left,
        "top": rect.top,
        "right": rect.right,
        "bottom": rect.bottom,
        "width": rect.right - rect.left,
        "height": rect.bottom - rect.top,
    }


def _window_info(hwnd: int, fg_hwnd: int) -> dict:
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return {
        "hwnd": int(hwnd),
        "hwnd_hex": hex(int(hwnd)),
        "title": _get_window_text(hwnd),
        "class_name": _get_class_name(hwnd),
        "pid": int(pid.value),
        "process": _get_process_name(int(pid.value)),
        "rect": _get_window_rect(hwnd),
        "minimized": bool(user32.IsIconic(hwnd)),
        "maximized": bool(user32.IsZoomed(hwnd)),
        "is_foreground": int(hwnd) == int(fg_hwnd),
    }


def _read_dib(hdc_mem, bmp, width: int, height: int) -> bytes:
    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = width
    bmi.bmiHeader.biHeight = -height  # top-down
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = BI_RGB
    buf = ctypes.create_string_buffer(width * height * 4)
    lines = gdi32.GetDIBits(hdc_mem, bmp, 0, height, buf, ctypes.byref(bmi), DIB_RGB_COLORS)
    if lines == 0:
        raise RuntimeError("GetDIBits failed")
    return buf.raw


def _cleanup_old_captures() -> None:
    if not CAPTURE_DIR.exists():
        return
    now = time.time()
    files = []
    for p in CAPTURE_DIR.glob("*.png"):
        try:
            st = p.stat()
        except OSError:
            continue
        if now - st.st_mtime > CAPTURE_TTL_SECONDS:
            try:
                p.unlink()
            except OSError:
                pass
        else:
            files.append((st.st_mtime, p))
    files.sort(key=lambda item: item[0], reverse=True)
    for _, p in files[CAPTURE_MAX_FILES:]:
        try:
            p.unlink()
        except OSError:
            pass


def _cleanup_session_captures() -> None:
    _UIA_WORKER.stop()
    for p in list(_SESSION_CAPTURES):
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass
    _SESSION_CAPTURES.clear()
    _cleanup_old_captures()


class _UIAWorker:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None

    def _start(self) -> subprocess.Popen[str]:
        if self._proc is not None and self._proc.poll() is None:
            return self._proc
        self._proc = subprocess.Popen(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy", "Bypass",
                "-File", str(UIA_SCRIPT),
                "-Server",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        return self._proc

    def stop(self) -> None:
        with self._lock:
            proc = self._proc
            self._proc = None
            if proc is None:
                return
            try:
                if proc.poll() is None and proc.stdin is not None:
                    proc.stdin.write(json.dumps({"action": "quit"}) + "\n")
                    proc.stdin.flush()
                    proc.stdin.close()
                proc.wait(timeout=2)
            except Exception:
                try:
                    proc.terminate()
                    proc.wait(timeout=2)
                except Exception:
                    pass
            finally:
                for stream in (proc.stdin, proc.stdout, proc.stderr):
                    if stream is not None:
                        try:
                            stream.close()
                        except Exception:
                            pass

    def call(self, payload: dict) -> dict:
        line = json.dumps(payload, ensure_ascii=False) + "\n"
        with self._lock:
            last_err: Exception | None = None
            for _ in range(2):
                proc = self._start()
                try:
                    assert proc.stdin is not None and proc.stdout is not None
                    proc.stdin.write(line)
                    proc.stdin.flush()
                    resp = proc.stdout.readline()
                    if not resp:
                        err = proc.stderr.read().strip() if proc.stderr else ""
                        raise RuntimeError(err or "UIA worker exited unexpectedly")
                    return json.loads(resp)
                except Exception as exc:
                    last_err = exc
                    try:
                        proc.kill()
                    except Exception:
                        pass
                    self._proc = None
            raise RuntimeError(str(last_err))


_UIA_WORKER = _UIAWorker()


atexit.register(_cleanup_session_captures)


def _default_capture_path(prefix: str) -> Path:
    CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
    _cleanup_old_captures()
    path = CAPTURE_DIR / f"{prefix}_{int(time.time() * 1000)}.png"
    _SESSION_CAPTURES.add(path)
    return path


def _make_lparam(x: int, y: int) -> int:
    return ((y & 0xFFFF) << 16) | (x & 0xFFFF)


def _resolve_child_target(hwnd: int, x: int, y: int, use_child: bool) -> tuple[int, int, int]:
    if not use_child:
        return hwnd, x, y
    pt_screen = wintypes.POINT(x, y)
    user32.ClientToScreen(hwnd, ctypes.byref(pt_screen))
    cur = hwnd
    for _ in range(16):
        pt_local = wintypes.POINT(pt_screen.x, pt_screen.y)
        user32.ScreenToClient(cur, ctypes.byref(pt_local))
        child = user32.ChildWindowFromPointEx(
            cur, pt_local, CWP_SKIPINVISIBLE | CWP_SKIPDISABLED
        )
        if not child or int(child) == int(cur):
            return int(cur), int(pt_local.x), int(pt_local.y)
        cur = int(child)
    pt_local = wintypes.POINT(pt_screen.x, pt_screen.y)
    user32.ScreenToClient(cur, ctypes.byref(pt_local))
    return int(cur), int(pt_local.x), int(pt_local.y)


def _run_uia(payload: dict) -> dict:
    return _UIA_WORKER.call(payload)


def _maybe_capture_after(result: dict, hwnd: int, args: dict) -> dict:
    if not args.get("capture_after"):
        return result
    try:
        result["capture"] = tool_capture_window({"hwnd": hwnd})
    except Exception as exc:
        result["capture"] = {"ok": False, "error": str(exc)}
    return result


# ---- Tool implementations ----

def tool_list_windows(args: dict) -> dict:
    include_untitled = bool(args.get("include_untitled", False))
    title_filter = str(args.get("title_filter", "")).lower()
    fg_hwnd = user32.GetForegroundWindow()
    results = []

    enum_proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        title = _get_window_text(hwnd)
        if not include_untitled and not title.strip():
            return True
        if title_filter and title_filter not in title.lower():
            return True
        results.append(_window_info(int(hwnd), int(fg_hwnd)))
        return True

    user32.EnumWindows(enum_proc_type(callback), 0)
    return {"ok": True, "count": len(results), "windows": results}


def tool_get_active_window(_args: dict) -> dict:
    fg = int(user32.GetForegroundWindow())
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return {
        "ok": True,
        "cursor": {"x": int(pt.x), "y": int(pt.y)},
        "active_window": _window_info(fg, fg) if fg else None,
    }


def tool_capture_window(args: dict) -> dict:
    hwnd = int(args["hwnd"])
    if not user32.IsWindow(hwnd):
        raise ValueError(f"Invalid hwnd: {hwnd}")
    rect = _get_window_rect(hwnd)
    width, height = rect["width"], rect["height"]
    if width <= 0 or height <= 0:
        raise RuntimeError(f"Window has invalid size ({width}x{height}); it may be minimized.")

    fallback_screen = bool(args.get("fallback_screen", True))
    out_path = Path(args["output_path"]) if args.get("output_path") else _default_capture_path(f"win_{hwnd}")

    hdc_win = user32.GetWindowDC(hwnd)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_win)
    bmp = gdi32.CreateCompatibleBitmap(hdc_win, width, height)
    old = gdi32.SelectObject(hdc_mem, bmp)
    method = "print_window"
    try:
        ok = bool(user32.PrintWindow(hwnd, hdc_mem, PW_RENDERFULLCONTENT))
        bgra = _read_dib(hdc_mem, bmp, width, height) if ok else b""
        # Detect empty/black buffer from windows that refuse PrintWindow
        is_blank = (not ok) or (not any(bgra[::max(1, len(bgra) // 4096)]))
        if is_blank and fallback_screen:
            hdc_scr = user32.GetDC(0)
            try:
                gdi32.BitBlt(hdc_mem, 0, 0, width, height, hdc_scr, rect["left"], rect["top"], SRCCOPY | CAPTUREBLT)
            finally:
                user32.ReleaseDC(0, hdc_scr)
            bgra = _read_dib(hdc_mem, bmp, width, height)
            method = "screen_bitblt"
        elif not ok:
            raise RuntimeError("PrintWindow failed and fallback_screen is disabled")
    finally:
        gdi32.SelectObject(hdc_mem, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(hwnd, hdc_win)

    _save_bgra_as_png(bgra, width, height, out_path)
    return {
        "ok": True,
        "hwnd": hwnd,
        "title": _get_window_text(hwnd),
        "path": str(out_path),
        "width": width,
        "height": height,
        "rect": rect,
        "method": method,
        "hint": "Inspect this PNG using read_file.",
    }


def tool_capture_screen(args: dict) -> dict:
    x = int(args.get("x", user32.GetSystemMetrics(SM_XVIRTUALSCREEN)))
    y = int(args.get("y", user32.GetSystemMetrics(SM_YVIRTUALSCREEN)))
    width = int(args.get("width", user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)))
    height = int(args.get("height", user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)))
    if width <= 0 or height <= 0:
        raise ValueError("Capture width/height must be positive")
    out_path = Path(args["output_path"]) if args.get("output_path") else _default_capture_path("screen")

    hdc_scr = user32.GetDC(0)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_scr)
    bmp = gdi32.CreateCompatibleBitmap(hdc_scr, width, height)
    old = gdi32.SelectObject(hdc_mem, bmp)
    try:
        gdi32.BitBlt(hdc_mem, 0, 0, width, height, hdc_scr, x, y, SRCCOPY | CAPTUREBLT)
        bgra = _read_dib(hdc_mem, bmp, width, height)
    finally:
        gdi32.SelectObject(hdc_mem, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(0, hdc_scr)

    _save_bgra_as_png(bgra, width, height, out_path)
    return {
        "ok": True,
        "path": str(out_path),
        "x": x,
        "y": y,
        "width": width,
        "height": height,
        "hint": "Inspect this PNG using read_file.",
    }


def tool_ui_tree(args: dict) -> dict:
    payload = {
        "action": "tree",
        "hwnd": int(args["hwnd"]),
        "max_depth": int(args.get("max_depth", 4)),
        "max_items": int(args.get("max_items", 120)),
        "include_patterns": bool(args.get("include_patterns", False)),
    }
    if args.get("name_filter"):
        payload["name_filter"] = str(args["name_filter"])
    return _run_uia(payload)


def tool_ui_invoke(args: dict) -> dict:
    hwnd = int(args["hwnd"])
    payload = {
        "action": "invoke",
        "hwnd": hwnd,
        "index": int(args.get("index", 0)),
    }
    for key in ("name", "automation_id", "control_type"):
        if args.get(key):
            payload[key] = str(args[key])
    return _maybe_capture_after(_run_uia(payload), hwnd, args)


def tool_ui_set_text(args: dict) -> dict:
    hwnd = int(args["hwnd"])
    payload = {
        "action": "set_text",
        "hwnd": hwnd,
        "text": str(args["text"]),
        "index": int(args.get("index", 0)),
    }
    for key in ("name", "automation_id", "control_type"):
        if args.get(key):
            payload[key] = str(args[key])
    return _maybe_capture_after(_run_uia(payload), hwnd, args)


def tool_bg_click(args: dict) -> dict:
    hwnd = int(args["hwnd"])
    x, y = int(args["x"]), int(args["y"])
    button = str(args.get("button", "left")).lower()
    double = bool(args.get("double", False))
    use_child = bool(args.get("use_child", True))
    target, tx, ty = _resolve_child_target(hwnd, x, y, use_child)
    lp = _make_lparam(tx, ty)

    mapping = {
        "left": (WM_LBUTTONDOWN, WM_LBUTTONUP, WM_LBUTTONDBLCLK, MK_LBUTTON),
        "right": (WM_RBUTTONDOWN, WM_RBUTTONUP, WM_RBUTTONDBLCLK, MK_RBUTTON),
        "middle": (WM_MBUTTONDOWN, WM_MBUTTONUP, WM_MBUTTONDBLCLK, MK_MBUTTON),
    }
    if button not in mapping:
        raise ValueError(f"Unsupported button: {button}")
    down_msg, up_msg, dbl_msg, mk = mapping[button]

    user_focus_conflict = _has_user_focus(target)
    user32.PostMessageW(target, down_msg, mk, lp)
    user32.PostMessageW(target, up_msg, 0, lp)
    if double:
        user32.PostMessageW(target, dbl_msg, mk, lp)
        user32.PostMessageW(target, up_msg, 0, lp)
    return _maybe_capture_after({
        "ok": True,
        "target_hwnd": target,
        "client_x": tx,
        "client_y": ty,
        "button": button,
        "double": double,
        "cursor_moved": False,
        "user_focus_conflict": user_focus_conflict,
    }, hwnd, args)


def tool_bg_scroll(args: dict) -> dict:
    hwnd = int(args["hwnd"])
    x, y = int(args["x"]), int(args["y"])
    delta = int(args.get("delta", -120))
    use_child = bool(args.get("use_child", True))
    target, _, _ = _resolve_child_target(hwnd, x, y, use_child)
    pt = wintypes.POINT(x, y)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    wp = (delta & 0xFFFF) << 16
    lp = _make_lparam(pt.x, pt.y)
    user32.PostMessageW(target, WM_MOUSEWHEEL, wp, lp)
    return {"ok": True, "target_hwnd": target, "screen_x": pt.x, "screen_y": pt.y, "delta": delta}


def _get_user_focus_hwnd() -> int:
    fg = user32.GetForegroundWindow()
    if not fg:
        return 0
    tid = user32.GetWindowThreadProcessId(fg, None)
    if not tid:
        return 0
    info = GUITHREADINFO()
    info.cbSize = ctypes.sizeof(GUITHREADINFO)
    if not user32.GetGUIThreadInfo(tid, ctypes.byref(info)):
        return 0
    return int(info.hwndFocus or 0)


def _has_user_focus(target: int) -> bool:
    focus_hwnd = _get_user_focus_hwnd()
    return bool(focus_hwnd and focus_hwnd == int(target))


def _send_vk(target: int, vk: int) -> None:
    scan = user32.MapVirtualKeyW(vk, 0) & 0xFF
    down_lp = 1 | (scan << 16)
    up_lp = down_lp | (1 << 30) | (1 << 31)
    user32.PostMessageW(target, WM_KEYDOWN, vk, down_lp)
    user32.PostMessageW(target, WM_KEYUP, vk, up_lp)


def tool_bg_type(args: dict) -> dict:
    hwnd = int(args["hwnd"])
    text = str(args["text"])
    use_child = bool(args.get("use_child", True))
    respect_user_focus = bool(args.get("respect_user_focus", True))
    if "x" in args and "y" in args:
        target, _, _ = _resolve_child_target(hwnd, int(args["x"]), int(args["y"]), use_child)
    else:
        target = hwnd
    for idx, ch in enumerate(text):
        if respect_user_focus and _has_user_focus(target):
            return {
                "ok": False,
                "reason": "user_focus_conflict",
                "target_hwnd": target,
                "chars_sent": idx,
                "remaining_text": text[idx:],
            }
        if ch in ("\n", "\r"):
            _send_vk(target, 0x0D)
        else:
            user32.PostMessageW(target, WM_CHAR, ord(ch), 1)
    return {"ok": True, "target_hwnd": target, "chars_sent": len(text), "focus_stolen": False}


def tool_bg_key(args: dict) -> dict:
    hwnd = int(args["hwnd"])
    key_raw = str(args["key"]).strip().lower()
    use_child = bool(args.get("use_child", True))
    respect_user_focus = bool(args.get("respect_user_focus", True))
    if "x" in args and "y" in args:
        target, _, _ = _resolve_child_target(hwnd, int(args["x"]), int(args["y"]), use_child)
    else:
        target = hwnd

    if key_raw in VK_MAP:
        vk = VK_MAP[key_raw]
    elif len(key_raw) == 1:
        vk = user32.VkKeyScanW(ord(key_raw)) & 0xFF
    else:
        raise ValueError(f"Unknown key: {args['key']}")
    if respect_user_focus and _has_user_focus(target):
        return {
            "ok": False,
            "reason": "user_focus_conflict",
            "target_hwnd": target,
            "key": key_raw,
        }
    _send_vk(target, vk)
    return _maybe_capture_after({
        "ok": True,
        "target_hwnd": target,
        "key": key_raw,
        "vk": vk,
        "focus_stolen": False,
    }, hwnd, args)


TOOLS = [
    (
        "list_windows",
        "List visible top-level desktop windows with HWND, title, class, process, and bounds.",
        {
            "type": "object",
            "properties": {
                "include_untitled": {"type": "boolean", "default": False},
                "title_filter": {"type": "string"},
            },
        },
        tool_list_windows,
    ),
    (
        "get_active_window",
        "Read-only snapshot of the user's current foreground window and physical cursor position.",
        {"type": "object", "properties": {}},
        tool_get_active_window,
    ),
    (
        "capture_window",
        "Capture a window to PNG even when covered/behind other windows using PrintWindow (PW_RENDERFULLCONTENT), without stealing focus.",
        {
            "type": "object",
            "required": ["hwnd"],
            "properties": {
                "hwnd": {"type": "integer"},
                "output_path": {"type": "string"},
                "fallback_screen": {"type": "boolean", "default": True},
            },
        },
        tool_capture_window,
    ),
    (
        "capture_screen",
        "Capture the virtual screen or a specific rectangle to PNG without disturbing the user.",
        {
            "type": "object",
            "properties": {
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "output_path": {"type": "string"},
            },
        },
        tool_capture_screen,
    ),
    (
        "ui_tree",
        "Inspect the UI Automation control tree of a desktop window.",
        {
            "type": "object",
            "required": ["hwnd"],
            "properties": {
                "hwnd": {"type": "integer"},
                "max_depth": {"type": "integer", "default": 4},
                "max_items": {"type": "integer", "default": 120},
                "name_filter": {"type": "string"},
                "include_patterns": {"type": "boolean", "default": False},
            },
        },
        tool_ui_tree,
    ),
    (
        "ui_invoke",
        "Invoke/toggle/select/expand a UI Automation control in background without moving the user's mouse.",
        {
            "type": "object",
            "required": ["hwnd"],
            "properties": {
                "hwnd": {"type": "integer"},
                "name": {"type": "string"},
                "automation_id": {"type": "string"},
                "control_type": {"type": "string"},
                "index": {"type": "integer", "default": 0},
                "capture_after": {"type": "boolean", "default": False},
            },
        },
        tool_ui_invoke,
    ),
    (
        "ui_set_text",
        "Set text on a UI Automation control supporting ValuePattern without stealing keyboard focus.",
        {
            "type": "object",
            "required": ["hwnd", "text"],
            "properties": {
                "hwnd": {"type": "integer"},
                "text": {"type": "string"},
                "name": {"type": "string"},
                "automation_id": {"type": "string"},
                "control_type": {"type": "string"},
                "index": {"type": "integer", "default": 0},
                "capture_after": {"type": "boolean", "default": False},
            },
        },
        tool_ui_set_text,
    ),
    (
        "bg_click",
        "Send a background mouse click via PostMessageW directly to a target window/child at client (x, y). Never moves the real cursor or steals focus.",
        {
            "type": "object",
            "required": ["hwnd", "x", "y"],
            "properties": {
                "hwnd": {"type": "integer"},
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "button": {"type": "string", "enum": ["left", "right", "middle"], "default": "left"},
                "double": {"type": "boolean", "default": False},
                "use_child": {"type": "boolean", "default": True},
                "capture_after": {"type": "boolean", "default": False},
            },
        },
        tool_bg_click,
    ),
    (
        "bg_scroll",
        "Send WM_MOUSEWHEEL directly to a target window/child without moving the real cursor.",
        {
            "type": "object",
            "required": ["hwnd", "x", "y"],
            "properties": {
                "hwnd": {"type": "integer"},
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "delta": {"type": "integer", "default": -120},
                "use_child": {"type": "boolean", "default": True},
            },
        },
        tool_bg_scroll,
    ),
    (
        "bg_type",
        "Send Unicode text via WM_CHAR directly to a target window/child without stealing keyboard focus. Stops immediately if the user has keyboard focus on the exact same control when respect_user_focus is true (default).",
        {
            "type": "object",
            "required": ["hwnd", "text"],
            "properties": {
                "hwnd": {"type": "integer"},
                "text": {"type": "string"},
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "use_child": {"type": "boolean", "default": True},
                "respect_user_focus": {"type": "boolean", "default": True},
            },
        },
        tool_bg_type,
    ),
    (
        "bg_key",
        "Send a named key (enter, tab, esc, arrows, f1-f12, or single char) via PostMessageW without stealing focus. Skips sending if the user has keyboard focus on the exact same control when respect_user_focus is true (default).",
        {
            "type": "object",
            "required": ["hwnd", "key"],
            "properties": {
                "hwnd": {"type": "integer"},
                "key": {"type": "string"},
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "use_child": {"type": "boolean", "default": True},
                "respect_user_focus": {"type": "boolean", "default": True},
                "capture_after": {"type": "boolean", "default": False},
            },
        },
        tool_bg_key,
    ),
]

TOOL_HANDLERS = {name: fn for name, _, _, fn in TOOLS}


def _send(msg: dict) -> None:
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> None:
    _cleanup_old_captures()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue

        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        if req_id is None:
            # Notification (e.g. notifications/initialized)
            continue

        if method == "initialize":
            _send({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": params.get("protocolVersion", "2024-11-05"),
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "desktop-ghost", "version": "1.0.1"},
                },
            })
        elif method == "ping":
            _send({"jsonrpc": "2.0", "id": req_id, "result": {}})
        elif method == "tools/list":
            _send({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "tools": [
                        {"name": name, "description": desc, "inputSchema": schema}
                        for name, desc, schema, _ in TOOLS
                    ]
                },
            })
        elif method == "tools/call":
            name = params.get("name", "")
            tool_args = params.get("arguments") or {}
            handler = TOOL_HANDLERS.get(name)
            if not handler:
                _send({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Unknown tool: {name}"},
                })
                continue
            try:
                result = handler(tool_args)
                _send({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2)}],
                        "isError": not bool(result.get("ok", True)),
                    },
                })
            except Exception as exc:
                _send({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)}],
                        "isError": True,
                    },
                })
        else:
            _send({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            })


if __name__ == "__main__":
    main()
