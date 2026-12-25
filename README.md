<p align="center">
  <img src="assets/logo.svg" alt="Desktop Ghost logo" width="112" height="112" />
</p>

<h1 align="center">Desktop Ghost</h1>

<p align="center">
  <strong>English</strong> · <a href="README.it.md">Italiano</a>
</p>

<p align="center">
  Let any MCP-compatible AI agent see and use your Windows apps <strong>in the background</strong>,<br/>
  without moving your mouse or interrupting what you are typing.
</p>

<p align="center">
  <img alt="Platform" src="https://img.shields.io/badge/platform-Windows%2010%2F11-0ea5e9" />
  <img alt="Compatibility" src="https://img.shields.io/badge/works%20with-any%20MCP%20AI%20agent-8b5cf6" />
  <img alt="License" src="https://img.shields.io/badge/license-MIT-22c55e" />
</p>

---

## Preview

<p align="center">
  <a href="assets/preview.mp4">
    <img src="assets/preview.webp" alt="Desktop Ghost intro video preview" width="840" />
  </a>
</p>

<p align="center">
  <a href="assets/preview.mp4">Watch the 30-second intro video (with sound)</a>
</p>

---

## What It Does

Normally, if an AI assistant wants to click a button in a desktop app, it has to take over your mouse and keyboard. **Desktop Ghost** avoids that: it works quietly behind the scenes so you can keep working on something else at the same time.

<p align="center">
  <img src="assets/how-it-works.jpg" alt="How Desktop Ghost works: your active app stays untouched while the AI agent sees and controls a covered app in the background" width="840" />
</p>

- **See any window, even if it is covered**: take a screenshot of a specific app window without bringing it to the front.
- **Click, scroll, and type in the background**: press buttons, fill in text boxes, scroll pages, and send keyboard shortcuts directly to the target app without moving your real cursor.
- **Avoids typing over you**: by default, if you are already typing in the exact same text field, the assistant pauses immediately instead of mixing its text with yours.
- **Fast and responsive**: stays ready in the background so reading a window's controls takes a fraction of a second instead of restarting every time. Can also take a quick confirmation screenshot right after an action.
- **Works with any MCP-compatible AI agent**: runs as a standard MCP server, so you can connect it to any assistant that supports MCP.
- **No clutter left behind**: temporary screenshots are automatically deleted after 5 minutes (at most 20 are kept at once) and cleaned up when the server closes.
- **Nothing extra to install**: uses only Python and tools already built into Windows.

## What It Can Speed Up

In a test on Windows 11 with a large window (`1936×1096`), optimizing how Desktop Ghost works made common actions noticeably faster:

<p align="center">
  <img src="assets/benchmarks.jpg" alt="Desktop Ghost speed comparison: capture a window 112 ms to 76 ms (~32% faster), read window buttons and fields after startup 517 ms to 17 ms (~30x faster)" width="840" />
</p>

## Important Safety Warning

> [!WARNING]
> **Read this before installing.** Desktop Ghost gives an AI assistant the same ability to see your screen and use your desktop apps as **you** have with your Windows user account.
>
> This means the AI can potentially:
> - **See sensitive information** in screenshots—even from windows covered by other apps—such as **passwords, password managers, banking apps, credit card details, private chats, emails, and confidential documents**.
> - **Click, type, and send keys in your apps**, including irreversible actions like confirming payments, sending messages, deleting files, or changing settings.
>
> **How to stay safe:**
> - **Close sensitive apps** (banking, password managers, email, work documents) before letting the AI use your desktop.
> - **Never leave it unsupervised** and review what the assistant is about to do before approving sensitive actions.
> - **Do not share passwords or secret codes** in your prompts or keep them visible in open windows.
> - For stronger isolation, run the apps you want to automate inside **Windows Sandbox** or a **virtual machine** without personal accounts or saved passwords.
> - To report a security issue, see [SECURITY.md](SECURITY.md).

## Installation

Make sure you have **Windows 10 or 11** and **Python 3** installed (PowerShell is already included in Windows). No extra packages are needed.

### Any MCP-compatible AI agent

1. Clone this repository anywhere on your PC:

```powershell
git clone https://github.com/PacostaStich/desktop-ghost.git
```

2. Add this server to your AI agent's MCP configuration file, replacing `<path-to-desktop-ghost>` with the folder where you cloned it:

```json
{
  "mcpServers": {
    "desktop-ghost": {
      "command": "python",
      "args": ["<path-to-desktop-ghost>/server/desktop_ghost_mcp.py"]
    }
  }
}
```

### Antigravity (automatic plugin setup)

Clone the repository directly into your Antigravity plugins folder:

```powershell
git clone https://github.com/PacostaStich/desktop-ghost.git "$env:USERPROFILE\.gemini\config\plugins\desktop-ghost"
```

Antigravity detects it automatically—no extra setup is needed.

## Available Actions

Once installed, the assistant can use these actions on your desktop apps:

| Action | What it does |
| :--- | :--- |
| `list_windows` | Lists all open, visible windows with their title and position |
| `get_active_window` | Checks which window is currently active and where your mouse is (read-only) |
| `capture_window` | Takes a screenshot of one window, even if another window is on top of it |
| `capture_screen` | Takes a screenshot of your full screen or a selected area |
| `ui_tree` | Reads the structure of a window (buttons, menus, text fields, labels) |
| `ui_invoke` | Clicks a button, toggles a switch, selects an item, or expands a menu |
| `ui_set_text` | Writes text directly into a text field |
| `bg_click` | Sends a left, right, middle, or double click to a spot inside a window |
| `bg_scroll` | Scrolls up or down inside a window |
| `bg_type` | Types text directly into a window |
| `bg_key` | Presses a key such as Enter, Tab, Esc, arrows, or F1–F12 |

The main actions (`ui_invoke`, `ui_set_text`, `bg_click`, `bg_key`) can optionally take a screenshot right after running so the assistant can verify the result right away.

## What to Expect (Limits)

Windows only has **one real mouse cursor and one keyboard focus** at a time.

- Desktop Ghost **does not add a second real mouse pointer**. It sends actions directly to apps in the background using standard Windows features.
- Most regular desktop apps work well (File Explorer, Office, Settings, standard Windows apps, and more).
- **Some apps may not respond in the background**: video games, heavy 3D/graphics apps, and some web-style desktop apps (such as Chrome or Electron apps) may ignore background clicks or keys unless they are in front.
- For **websites**, use the built-in browser tools instead.
- If you ever need complete separation with an independent mouse and keyboard for every single app, run the app inside **Windows Sandbox** or a **virtual machine**.

## License

MIT License — see [LICENSE](LICENSE).
