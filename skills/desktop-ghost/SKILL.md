---
name: desktop-ghost
description: Inspect Windows desktop windows and automate them in the background without stealing the user's mouse cursor or keyboard focus. Uses PrintWindow capture, UI Automation patterns, and targeted Win32 PostMessage input.
---

# Desktop Ghost

Use the `desktop-ghost_desktop` MCP server whenever the user asks you to see their screen or interact with Windows desktop applications while they continue working autonomously.

## Workflow

1. **Discover windows**: Call `list_windows` (optionally with `title_filter`). Optionally call `get_active_window` to see what the user is currently focused on so you avoid disrupting it.
2. **Inspect**:
   - Prefer `ui_tree(hwnd)` to locate buttons, inputs, tabs, checkboxes, and their `name` / `automation_id` / `control_type`.
   - Call `capture_window(hwnd)` to save a PNG of the target window (even when covered by other windows) and inspect it with `read_file`. Use `capture_screen` only when you need the whole monitor or a specific region.
3. **Act in background (never steal cursor/focus)**:
   - Prefer semantic UIA actions first: `ui_invoke` and `ui_set_text`.
   - When a control does not expose a UIA pattern (custom canvas, legacy child control), send targeted Win32 messages via `bg_click`, `bg_scroll`, `bg_type`, or `bg_key` using client coordinates relative to the captured window.
4. **Verify**: Re-run `capture_window(hwnd)` or `ui_tree(hwnd)` to confirm the action took effect.

## Limitations to Respect

- Do **not** fall back to `SendInput`, `SetCursorPos`, or `SetForegroundWindow` via shell scripts unless the user explicitly consents to losing their mouse/keyboard temporarily.
- If a target app ignores background `PostMessage` (common for games, DirectX overlays, and some GPU-accelerated Electron/Chromium views), explain the limitation clearly. For web pages, prefer the built-in browser tools; for full 100% OS isolation, mention Windows Sandbox or a VM.
