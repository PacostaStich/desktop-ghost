<p align="center">
  <img src="assets/logo.svg" alt="Desktop Ghost logo" width="112" height="112" />
</p>

<h1 align="center">Desktop Ghost</h1>

<p align="center">
  <strong>English</strong> · <a href="README.it.md">Italiano</a>
</p>

<p align="center">
  An Antigravity plugin for Windows that lets the agent see your screen and interact with desktop apps <strong>in the background</strong>,<br/>
  without moving your mouse cursor or stealing your keyboard focus.
</p>

<p align="center">
  <img alt="Platform" src="https://img.shields.io/badge/platform-Windows%2010%2F11-0ea5e9" />
  <img alt="Python" src="https://img.shields.io/badge/python-3.x%20(zero%20pip%20deps)-38bdf8" />
  <img alt="MCP" src="https://img.shields.io/badge/MCP-stdio%20server-a855f7" />
  <img alt="License" src="https://img.shields.io/badge/license-MIT-22c55e" />
</p>

---

## Key Features

- **Zero external pip dependencies**: pure Python stdio MCP server (`ctypes` + stdlib) paired with a PowerShell UI Automation worker using built-in Windows `.NET System.Windows.Automation`.
- **Non-invasive window capture**: captures specific windows to PNG via `PrintWindow` (`PW_RENDERFULLCONTENT`) **even when occluded behind other windows**, with optional `BitBlt` fallback.
- **Targeted background input** (never calls `SendInput`, `SetCursorPos`, or `SetForegroundWindow`):
  - **UI Automation**: `ui_tree`, `ui_invoke`, `ui_set_text` for Win32, WPF, WinForms, WinUI, Explorer, Office, GPUI apps, etc.
  - **Win32 Window Messages (`PostMessageW`)**: `bg_click`, `bg_scroll`, `bg_type`, `bg_key` sent directly to the target `HWND`.
- **Low-latency optimizations**:
  - Persistent PowerShell worker (line-delimited JSON over `stdin`/`stdout`) with automatic crash restart and clean shutdown (`atexit`).
  - UI Automation `CacheRequest` prefetching and opt-in `include_patterns` (default `false`).
  - Fast PNG compression (`zlib.compress(..., level=1)`).
  - Core tools configured with `eager: true` and optional `capture_after: true` to return verification screenshots in a single round-trip.
- **Automatic screenshot cleanup**: temporary PNGs in `%TEMP%\desktop-ghost-captures` are automatically pruned after 5 minutes (`TTL=300s`), capped at 20 files, and cleaned up on server exit (`atexit`).

## Benchmark (Windows 11, `1936×1096` window)

| Operation | Before (PS spawn + zlib 6) | After (persistent worker + CacheRequest + zlib 1) | Speedup |
| :--- | ---: | ---: | :--- |
| `capture_window` | `112.4 ms` | `76.0 ms` | **-32.4%** |
| `ui_tree` (subsequent calls) | `516.6 ms` | **`16.9 ms`** | **~30.6× faster** |

## Installation

Clone the repository into your Antigravity plugins directory:

```powershell
git clone https://github.com/PacostaStich/desktop-ghost.git "$env:USERPROFILE\.gemini\config\plugins\desktop-ghost"
```

Requirements:
- Windows 10/11
- Python 3.x on `PATH`
- Windows PowerShell 5.1 (built-in `.NET Framework`)

Once cloned, Antigravity automatically discovers the plugin and registers the `desktop-ghost_desktop` MCP server.

## MCP Tools (`desktop-ghost_desktop`)

| Tool | Eager | Description |
| :--- | :---: | :--- |
| `list_windows` | ✓ | List visible top-level windows (`hwnd`, title, process, class, bounds) |
| `get_active_window` |  | Read-only snapshot of the active window and physical cursor position |
| `capture_window` | ✓ | Capture a window to PNG even when covered (`PrintWindow`) |
| `capture_screen` |  | Capture the full virtual screen or a region to PNG |
| `ui_tree` | ✓ | Inspect the UI Automation tree with `CacheRequest` (optional `include_patterns`) |
| `ui_invoke` | ✓ | Invoke/Toggle/Select/Expand via UIA (optional `capture_after`) |
| `ui_set_text` |  | Set text via UIA `ValuePattern` (optional `capture_after`) |
| `bg_click` | ✓ | Left/right/middle click or double-click via `PostMessageW` (optional `capture_after`) |
| `bg_scroll` |  | Vertical scroll (`WM_MOUSEWHEEL`) via `PostMessageW` |
| `bg_type` |  | Unicode text (`WM_CHAR`) via `PostMessageW` |
| `bg_key` | ✓ | Single key (`enter`, `tab`, `esc`, arrows, `f1`–`f12`, etc.) via `PostMessageW` (optional `capture_after`) |

## Known Windows Limitations

On a single interactive Windows desktop session (`WinSta0\Default`), there is **only one physical mouse cursor and one keyboard focus**.

- This plugin **does not create a second OS-level physical cursor**: it operates in the background via UI Automation and targeted Win32 window messages.
- Some GPU/DirectX apps (games) or strict Chromium/Electron views may ignore `PostMessageW` without focus.
- For web applications, prefer the built-in browser tools (or Chrome DevTools).
- For 100% OS-level isolation with an independent cursor and keyboard for every app, use a separate session such as Windows Sandbox or a VM.

## License

Licensed under the [MIT License](LICENSE).
