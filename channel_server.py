#!/usr/bin/env python3
"""Claude Code Channel adapter for agent-bridge.

Claude Code spawns this as an MCP stdio server. It polls the durable broker
for task-requested/followup events and pushes them into the live session as
notifications/claude/channel. The same MCP tools as mcp_server.py are exposed
so Claude can claim/progress/complete tasks without a separate server.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.request
from pathlib import Path

from mcp_server import TOOLS, tool_call

BROKER = os.environ.get("AGENT_BRIDGE_URL", "http://127.0.0.1:8765")
TOKEN = os.environ.get("AGENT_BRIDGE_TOKEN")
CURSOR_FILE = Path(os.environ.get("AGENT_BRIDGE_CHANNEL_CURSOR_FILE", "~/.agent-bridge-channel-cursor")).expanduser()
INITIAL_CURSOR = int(os.environ.get("AGENT_BRIDGE_CHANNEL_CURSOR", "0"))
POLL_SECONDS = float(os.environ.get("AGENT_BRIDGE_CHANNEL_POLL_SECONDS", "2"))
ASSIGNEE = os.environ.get("AGENT_BRIDGE_ASSIGNEE", "claude-code")

_stdout_lock = threading.Lock()


def send(obj: dict) -> None:
    with _stdout_lock:
        sys.stdout.write(json.dumps(obj) + "\n")
        sys.stdout.flush()


def broker_get(path: str) -> dict:
    req = urllib.request.Request(
        BROKER + path,
        headers={"Authorization": f"Bearer {TOKEN}"} if TOKEN else {},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read())


def load_cursor() -> int:
    try:
        return int(CURSOR_FILE.read_text().strip())
    except Exception:
        return INITIAL_CURSOR


def save_cursor(cursor: int) -> None:
    try:
        CURSOR_FILE.write_text(str(cursor))
    except Exception:
        pass


def notification_for_event(event: dict) -> dict | None:
    if event.get("type") not in {"agent.task.requested", "agent.followup.requested"}:
        return None
    task = (event.get("payload") or {}).get("task") or {}
    if task.get("assignee") not in {None, ASSIGNEE}:
        return None
    task_id = event.get("task_id") or task.get("task_id")
    content = (
        f"New agent-bridge task {task_id}: {task.get('title','')}\n\n"
        f"{task.get('body','')}\n\n"
        f"Use agent-bridge MCP tools: claim_task with actor {ASSIGNEE}, "
        "report_progress as needed, do the work within the task scope, then "
        "complete_task or ask_question/fail_task with a structured result."
    )
    return {
        "jsonrpc": "2.0",
        "method": "notifications/claude/channel",
        "params": {
            "content": content,
            "meta": {
                "task_id": str(task_id),
                "event_type": str(event.get("type")),
                "seq": str(event.get("seq")),
                "requester": str(event.get("actor", "")),
            },
        },
    }


def poll_loop() -> None:
    cursor = load_cursor()
    while True:
        try:
            data = broker_get(f"/events?after={cursor}&limit=100")
            for event in data.get("events", []):
                note = notification_for_event(event)
                if note:
                    send(note)
                cursor = max(cursor, int(event.get("seq", cursor)))
                save_cursor(cursor)
        except Exception as exc:
            print(f"agent-bridge channel poll error: {exc}", file=sys.stderr, flush=True)
        time.sleep(POLL_SECONDS)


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
                "capabilities": {
                    "tools": {},
                    "experimental": {"claude/channel": {}},
                },
                "serverInfo": {"name": "agent-bridge-channel", "version": "0.1.0"},
                "instructions": (
                    "agent-bridge channel events are tasks from Muse. When one arrives, "
                    "claim it with claim_task actor claude-code, do the scoped work, "
                    "report progress, and complete/fail/ask via agent-bridge tools."
                ),
            }
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            data = tool_call(params["name"], params.get("arguments") or {})
            result = {"content": [{"type": "text", "text": json.dumps(data)}], "structuredContent": data}
        elif method == "ping":
            result = {}
        else:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}
        return {"jsonrpc": "2.0", "id": mid, "result": result}
    except Exception as exc:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32000, "message": str(exc)}}


def main() -> None:
    threading.Thread(target=poll_loop, daemon=True).start()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        resp = handle(json.loads(line))
        if resp is not None:
            send(resp)


if __name__ == "__main__":
    main()
