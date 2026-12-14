#!/usr/bin/env python3
"""Minimal zero-dependency MCP server (stdio, JSON-RPC 2.0) exposing the QA evidence gate to any agent."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from qa_agent.gate import evaluate  # noqa: E402
from qa_agent.ledger import record_observation, summarize_ledger  # noqa: E402

SERVER_INFO = {"name": "qa-evidence-gate", "version": "0.3.0"}
SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")

PASS_REQUIREMENTS = [
    "run.status must be 'review_ready' (a 'blocked' run can never pass)",
    "create_http_status == 202 only proves the request was accepted; it is not enough on its own",
    "create_task_state == 'Success'",
    "vm_state == 'Running' and nic_state == 'Allocated'",
    "cleanup_task_state == 'Success', cleanup_state == 'Destroyed', cleanup_nic_state == 'Released'",
    "observations must be a non-empty list of what was actually checked",
    "review.run_id must equal run.run_id",
    "review.evidence_sha256 must equal the SHA-256 of the current evidence (any edit invalidates the review)",
    "review.decision must be 'accepted'",
]

TOOLS = [
    {
        "name": "explain_pass_requirements",
        "description": "List every condition a VM provisioning run must satisfy before it may be called PASS. Call this before writing a conclusion.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "evaluate_run",
        "description": "Evaluate a run against the evidence gate. Returns PASS or NOT_PASS with every missing prerequisite.",
        "inputSchema": {
            "type": "object",
            "properties": {"run": {"type": "object", "description": "Run JSON with run_id, status, evidence and review."}},
            "required": ["run"],
        },
    },
    {
        "name": "record_observation",
        "description": "Record a daily execution observation in an append-only ledger. It never grants review or release approval. Use apply=false to preview.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Directory that evidence_refs are relative to."},
                "ledger": {"type": "string", "description": "Path of the ledger JSON file."},
                "observation": {
                    "type": "object",
                    "description": "run_id, case_id, outcome (passed/failed/partial/blocked), environment_id, build_key, evidence_refs.",
                },
                "apply": {"type": "boolean", "default": False},
            },
            "required": ["workspace", "ledger", "observation"],
        },
    },
    {
        "name": "summarize_ledger",
        "description": "Summarize direct observations separately from reviewed conclusions, including release_ready.",
        "inputSchema": {
            "type": "object",
            "properties": {"ledger": {"type": "string"}},
            "required": ["ledger"],
        },
    },
]


def _text_result(payload, is_error: bool = False) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}], "isError": is_error}


def call_tool(name: str, arguments: dict) -> dict:
    try:
        if name == "explain_pass_requirements":
            return _text_result({"pass_requires_all_of": PASS_REQUIREMENTS})
        if name == "evaluate_run":
            return _text_result(evaluate(arguments["run"]))
        if name == "record_observation":
            result = record_observation(
                Path(arguments["workspace"]),
                Path(arguments["ledger"]),
                arguments["observation"],
                apply=bool(arguments.get("apply", False)),
            )
            return _text_result(result)
        if name == "summarize_ledger":
            return _text_result(summarize_ledger(Path(arguments["ledger"])))
        return _text_result({"error": f"unknown tool: {name}"}, is_error=True)
    except (KeyError, ValueError, OSError, TypeError) as exc:
        return _text_result({"error": f"{type(exc).__name__}: {exc}"}, is_error=True)


def handle(message: dict) -> dict | None:
    method = message.get("method")
    msg_id = message.get("id")
    if msg_id is None:  # notifications such as notifications/initialized need no reply
        return None
    params = message.get("params") or {}
    if method == "initialize":
        requested = params.get("protocolVersion")
        version = requested if requested in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[-1]
        result = {"protocolVersion": version, "capabilities": {"tools": {}}, "serverInfo": SERVER_INFO}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        result = call_tool(params.get("name", ""), params.get("arguments") or {})
    else:
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"parse error: {exc}"}}
        else:
            response = handle(message)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
