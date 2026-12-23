#!/usr/bin/env python3
"""Minimal MCP stdio adapter for the agent-bridge broker.

Tools are the command/state-transition surface. Events are exposed through
experimental events/list and events/poll methods plus poll_events tool fallback,
so clients without MCP Events support can still participate.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request

BROKER = os.environ.get("AGENT_BRIDGE_URL", "http://127.0.0.1:8765")
TOKEN = os.environ.get("AGENT_BRIDGE_TOKEN")

TOOLS = [
    {"name": "submit_task", "description": "Submit a task/follow-up to another agent", "inputSchema": {"type": "object", "properties": {"title": {"type": "string"}, "body": {"type": "string"}, "requester": {"type": "string"}, "assignee": {"type": "string"}, "idempotency_key": {"type": "string"}, "scope": {"type": "object"}}, "required": ["title"]}},
    {"name": "get_task", "description": "Get task state", "inputSchema": {"type": "object", "properties": {"task_id": {"type": "string"}}, "required": ["task_id"]}},
    {"name": "claim_task", "description": "Claim a task", "inputSchema": {"type": "object", "properties": {"task_id": {"type": "string"}, "actor": {"type": "string"}}, "required": ["task_id"]}},
    {"name": "report_progress", "description": "Report progress", "inputSchema": {"type": "object", "properties": {"task_id": {"type": "string"}, "actor": {"type": "string"}, "message": {"type": "string"}}, "required": ["task_id"]}},
    {"name": "ask_question", "description": "Ask a clarifying question on a task", "inputSchema": {"type": "object", "properties": {"task_id": {"type": "string"}, "actor": {"type": "string"}, "message": {"type": "string"}}, "required": ["task_id"]}},
    {"name": "complete_task", "description": "Complete a task with a result", "inputSchema": {"type": "object", "properties": {"task_id": {"type": "string"}, "actor": {"type": "string"}, "result": {"type": "object"}}, "required": ["task_id"]}},
    {"name": "fail_task", "description": "Fail a task", "inputSchema": {"type": "object", "properties": {"task_id": {"type": "string"}, "actor": {"type": "string"}, "result": {"type": "object"}}, "required": ["task_id"]}},
    {"name": "poll_events", "description": "Poll replayable events after a cursor", "inputSchema": {"type": "object", "properties": {"after": {"type": "integer"}, "types": {"type": "array", "items": {"type": "string"}}, "task_id": {"type": "string"}, "limit": {"type": "integer"}}}},
]

EVENT_TYPES = [
    "agent.task.requested", "agent.task.claimed", "agent.task.progress",
    "agent.task.question", "agent.task.completed", "agent.task.failed",
    "agent.task.cancelled", "agent.followup.requested",
]


def call_broker(method: str, path: str, data: dict | None = None) -> dict:
    req = urllib.request.Request(
        BROKER + path,
        method=method,
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {})},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read())


def tool_call(name: str, args: dict) -> dict:
    if name == "submit_task":
        return call_broker("POST", "/tasks", args)
    if name == "get_task":
        return call_broker("GET", f"/tasks/{args['task_id']}")
    if name == "poll_events":
        q = f"?after={int(args.get('after', 0))}&limit={int(args.get('limit', 100))}"
        if args.get("types"):
            q += "&type=" + ",".join(args["types"])
        if args.get("task_id"):
            q += "&task_id=" + args["task_id"]
        return call_broker("GET", "/events" + q)
    action = {
        "claim_task": "claim", "report_progress": "progress", "ask_question": "question",
        "complete_task": "complete", "fail_task": "fail",
    }[name]
    return call_broker("POST", f"/tasks/{args['task_id']}/{action}", args)


def handle(msg: dict) -> dict | None:
    method = msg.get("method")
    mid = msg.get("id")
    params = msg.get("params") or {}
    if mid is None:
        return None
    try:
        if method == "initialize":
            result = {
                "protocolVersion": params.get("protocolVersion", "2025-11-25"),
                "capabilities": {"tools": {}, "experimental": {"events": {"list": True, "poll": True}}},
                "serverInfo": {"name": "agent-bridge", "version": "0.1.0"},
            }
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            data = tool_call(params["name"], params.get("arguments") or {})
            result = {"content": [{"type": "text", "text": json.dumps(data)}], "structuredContent": data}
        elif method == "events/list":
            result = {"events": [{"type": t, "delivery": ["poll"]} for t in EVENT_TYPES]}
        elif method == "events/poll":
            result = tool_call("poll_events", params)
        elif method == "ping":
            result = {}
        else:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}
        return {"jsonrpc": "2.0", "id": mid, "result": result}
    except Exception as exc:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32000, "message": str(exc)}}


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        resp = handle(json.loads(line))
        if resp is not None:
            print(json.dumps(resp), flush=True)


if __name__ == "__main__":
    main()
