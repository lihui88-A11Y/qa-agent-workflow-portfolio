"""End-to-end test of the MCP server over stdio JSON-RPC, exactly as an agent host would talk to it."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def talk(messages):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "mcp_server" / "server.py")],
        input="\n".join(json.dumps(m) for m in messages) + "\n",
        capture_output=True,
        text=True,
        timeout=15,
    )
    return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]


class McpServerTests(unittest.TestCase):
    def test_handshake_tool_listing_and_gate_call(self):
        pending = json.loads((ROOT / "examples" / "fail-http202-pending.json").read_text(encoding="utf-8"))
        responses = talk(
            [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "evaluate_run", "arguments": {"run": pending}}},
                {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "evaluate_run", "arguments": {}}},
                {"jsonrpc": "2.0", "id": 5, "method": "resources/list"},
            ]
        )
        by_id = {r["id"]: r for r in responses}
        self.assertEqual(len(responses), 5)  # the notification gets no reply
        self.assertEqual(by_id[1]["result"]["serverInfo"]["name"], "qa-evidence-gate")
        names = {tool["name"] for tool in by_id[2]["result"]["tools"]}
        self.assertEqual(names, {"explain_pass_requirements", "evaluate_run", "record_observation", "summarize_ledger"})
        verdict = json.loads(by_id[3]["result"]["content"][0]["text"])
        self.assertEqual(verdict["verdict"], "NOT_PASS")
        self.assertIn("VM did not reach Running", verdict["reasons"])
        self.assertTrue(by_id[4]["result"]["isError"])
        self.assertEqual(by_id[5]["error"]["code"], -32601)
