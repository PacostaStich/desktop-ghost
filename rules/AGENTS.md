# Desktop Ghost Rules

- On Windows (`WinSta0\Default`), there is only one physical mouse cursor and keyboard focus. Never use `SendInput`, `SetCursorPos`, `pyautogui`, or foreground-stealing calls (`SetForegroundWindow`) unless the user explicitly asks for foreground takeover.
- Use `desktop-ghost_desktop` tools to inspect and interact with desktop apps in background:
  1. Call `list_windows` first to find the target `hwnd`.
  2. Prefer `ui_tree` + `ui_invoke` / `ui_set_text` for standard controls (Win32, WPF, WinForms, WinUI, Explorer, Office).
  3. Use `capture_window` to inspect visual state (even occluded windows) via `read_file`, then `bg_click` / `bg_scroll` / `bg_type` / `bg_key` when UIA patterns are unavailable.
- Be transparent when an app (e.g., strict Electron/Chromium or GPU/game canvas) ignores `PostMessage` without focus.
