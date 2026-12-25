"""End-to-end JSON-RPC stdio protocol tests for server/desktop_ghost_mcp.py."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
SERVER_SCRIPT = REPO_ROOT / "server" / "desktop_ghost_mcp.py"


class TestMcpProtocol(unittest.TestCase):
    def _run_session(self, lines: list[str]) -> list[dict]:
        proc = subprocess.run(
            [sys.executable, str(SERVER_SCRIPT)],
            input="\n".join(lines) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"stderr: {proc.stderr}")
        return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]

    def test_initialize_ping_list_errors_and_notifications(self) -> None:
        plugin = json.loads((REPO_ROOT / "plugin.json").read_text(encoding="utf-8"))
        messages = [
            json.dumps({
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2024-11-05"},
            }),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            "{malformed json",
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}),
            json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/list"}),
            json.dumps({
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "nonexistent_tool", "arguments": {}},
            }),
            json.dumps({
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {"name": "bg_key", "arguments": {"hwnd": 0, "key": "invalid_key"}},
            }),
            json.dumps({"jsonrpc": "2.0", "id": 6, "method": "unknown/method"}),
        ]

        responses = self._run_session(messages)
        by_id = {resp["id"]: resp for resp in responses}
        self.assertEqual(sorted(by_id.keys()), [1, 2, 3, 4, 5, 6])

        # initialize
        init_res = by_id[1]["result"]
        self.assertEqual(init_res["protocolVersion"], "2024-11-05")
        self.assertEqual(init_res["serverInfo"]["name"], "desktop-ghost")
        self.assertEqual(init_res["serverInfo"]["version"], plugin["version"])

        # ping
        self.assertEqual(by_id[2]["result"], {})

        # tools/list
        tools = by_id[3]["result"]["tools"]
        names = {t["name"] for t in tools}
        self.assertTrue({
            "list_windows",
            "get_active_window",
            "capture_window",
            "capture_screen",
            "ui_tree",
            "ui_invoke",
            "ui_set_text",
            "bg_click",
            "bg_scroll",
            "bg_type",
            "bg_key",
        }.issubset(names))
        for tool in tools:
            self.assertIn("description", tool)
            self.assertEqual(tool["inputSchema"].get("type"), "object")

        # unknown tool
        self.assertEqual(by_id[4]["error"]["code"], -32601)

        # tool error returned as isError=True JSON payload
        call_err = by_id[5]["result"]
        self.assertTrue(call_err["isError"])
        payload = json.loads(call_err["content"][0]["text"])
        self.assertFalse(payload["ok"])
        self.assertIn("Unknown key", payload["error"])

        # unknown method
        self.assertEqual(by_id[6]["error"]["code"], -32601)


if __name__ == "__main__":
    unittest.main()
