#!/usr/bin/env python3
"""C-lite agent bridge broker.

Durable SQLite task/event log with a small HTTP API. This is intentionally
transport-light: MCP tools/events adapters sit in front of it, while the
broker remains the source of truth for task state and replayable events.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

EVENT_TYPES = [
    "agent.task.requested",
    "agent.task.claimed",
    "agent.task.progress",
    "agent.task.question",
    "agent.task.completed",
    "agent.task.failed",
    "agent.task.cancelled",
    "agent.followup.requested",
]

TRANSITIONS = {
    "claim": ("claimed", "agent.task.claimed"),
    "progress": ("running", "agent.task.progress"),
    "question": ("waiting", "agent.task.question"),
    "complete": ("completed", "agent.task.completed"),
    "fail": ("failed", "agent.task.failed"),
    "cancel": ("cancelled", "agent.task.cancelled"),
    "followup": ("requested", "agent.followup.requested"),
}


def now() -> float:
    return time.time()


class Broker:
    def __init__(self, db_path: str):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY,
                parent_task_id TEXT,
                status TEXT NOT NULL,
                requester TEXT NOT NULL,
                assignee TEXT,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                scope_json TEXT NOT NULL DEFAULT '{}',
                result_json TEXT,
                idempotency_key TEXT UNIQUE,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS events (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL UNIQUE,
                type TEXT NOT NULL,
                task_id TEXT,
                actor TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_events_task ON events(task_id, seq);
            CREATE INDEX IF NOT EXISTS idx_events_type ON events(type, seq);
            """
        )
        self.conn.commit()

    def _event(self, type_: str, task_id: str | None, actor: str, payload: dict) -> dict:
        event = {
            "event_id": str(uuid.uuid4()),
            "type": type_,
            "task_id": task_id,
            "actor": actor,
            "payload": payload,
            "created_at": now(),
        }
        cur = self.conn.execute(
            "INSERT INTO events(event_id,type,task_id,actor,payload_json,created_at) VALUES(?,?,?,?,?,?)",
            (event["event_id"], type_, task_id, actor, json.dumps(payload), event["created_at"]),
        )
        event["seq"] = cur.lastrowid
        return event

    def create_task(self, data: dict) -> tuple[dict, bool]:
        idem = data.get("idempotency_key")
        if idem:
            row = self.conn.execute("SELECT * FROM tasks WHERE idempotency_key=?", (idem,)).fetchone()
            if row:
                return self._task(row), False
        task_id = data.get("task_id") or str(uuid.uuid4())
        ts = now()
        task = {
            "task_id": task_id,
            "parent_task_id": data.get("parent_task_id"),
            "status": "requested",
            "requester": data.get("requester", "unknown"),
            "assignee": data.get("assignee"),
            "title": data["title"],
            "body": data.get("body", ""),
            "scope": data.get("scope", {}),
            "result": None,
            "idempotency_key": idem,
            "created_at": ts,
            "updated_at": ts,
        }
        with self.conn:
            self.conn.execute(
                """INSERT INTO tasks(task_id,parent_task_id,status,requester,assignee,title,body,scope_json,result_json,idempotency_key,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (task_id, task["parent_task_id"], task["status"], task["requester"], task["assignee"],
                 task["title"], task["body"], json.dumps(task["scope"]), None, idem, ts, ts),
            )
            event = self._event("agent.task.requested", task_id, task["requester"], {"task": dict(task)})
        task["event"] = event
        return task, True

    def _task(self, row: sqlite3.Row) -> dict:
        d = dict(row)
        d["scope"] = json.loads(d.pop("scope_json") or "{}")
        d["result"] = json.loads(d.pop("result_json")) if d.get("result_json") else None
        return d

    def get_task(self, task_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        return self._task(row) if row else None

    def transition(self, task_id: str, action: str, data: dict) -> dict:
        if action not in TRANSITIONS:
            raise ValueError(f"unknown action {action}")
        task = self.get_task(task_id)
        if not task:
            raise KeyError(task_id)
        status, event_type = TRANSITIONS[action]
        actor = data.get("actor", "unknown")
        allowed = set(task.get("scope", {}).get("allowed_actors", []))
        if allowed and actor not in allowed and actor not in {task.get("requester"), task.get("assignee")}:
            raise PermissionError(f"actor {actor} not allowed for task")
        result = data.get("result", task.get("result"))
        assignee = data.get("assignee", task.get("assignee"))
        if action == "claim" and not assignee:
            assignee = actor
        ts = now()
        with self.conn:
            self.conn.execute(
                "UPDATE tasks SET status=?, assignee=?, result_json=?, updated_at=? WHERE task_id=?",
                (status, assignee, json.dumps(result) if result is not None else None, ts, task_id),
            )
            event = self._event(event_type, task_id, actor, {"action": action, "data": data, "status": status})
        updated = self.get_task(task_id)
        updated["event"] = event
        return updated

    def poll_events(self, after: int = 0, types: list[str] | None = None, task_id: str | None = None, limit: int = 100) -> dict:
        clauses = ["seq > ?"]
        params: list = [after]
        if types:
            clauses.append("type IN (%s)" % ",".join("?" for _ in types))
            params.extend(types)
        if task_id:
            clauses.append("task_id = ?")
            params.append(task_id)
        params.append(max(1, min(limit, 500)))
        rows = self.conn.execute(
            f"SELECT * FROM events WHERE {' AND '.join(clauses)} ORDER BY seq ASC LIMIT ?", params
        ).fetchall()
        events = []
        for row in rows:
            d = dict(row)
            d["payload"] = json.loads(d.pop("payload_json"))
            events.append(d)
        return {"events": events, "next_cursor": events[-1]["seq"] if events else after}


def make_handler(broker: Broker, token: str | None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _auth_ok(self) -> bool:
            return not token or self.headers.get("Authorization") == f"Bearer {token}"

        def _json(self, code: int, obj: dict) -> None:
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(length) or b"{}")

        def do_GET(self):
            if not self._auth_ok():
                return self._json(401, {"error": "unauthorized"})
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            if parsed.path == "/health":
                return self._json(200, {"ok": True, "event_types": EVENT_TYPES})
            if parsed.path == "/events/stream":
                after = int(qs.get("after", ["0"])[0])
                timeout = min(float(qs.get("timeout", ["25"])[0]), 60)
                types = qs.get("type", [None])[0]
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                deadline = time.time() + timeout
                cursor = after
                while time.time() < deadline:
                    batch = broker.poll_events(cursor, types.split(",") if types else None,
                                               qs.get("task_id", [None])[0], 100)
                    for event in batch["events"]:
                        self.wfile.write(f"id: {event['seq']}\nevent: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())
                        cursor = event["seq"]
                    self.wfile.write(b": heartbeat\n\n")
                    self.wfile.flush()
                    if batch["events"]:
                        break
                    time.sleep(0.25)
                return
            if parsed.path == "/events":
                types = qs.get("type", [None])[0]
                return self._json(200, broker.poll_events(
                    after=int(qs.get("after", ["0"])[0]),
                    types=types.split(",") if types else None,
                    task_id=qs.get("task_id", [None])[0],
                    limit=int(qs.get("limit", ["100"])[0]),
                ))
            if parsed.path.startswith("/tasks/"):
                task = broker.get_task(parsed.path.split("/", 2)[2])
                return self._json(200 if task else 404, task or {"error": "not found"})
            return self._json(404, {"error": "not found"})

        def do_POST(self):
            if not self._auth_ok():
                return self._json(401, {"error": "unauthorized"})
            parsed = urlparse(self.path)
            try:
                data = self._body()
                if parsed.path == "/tasks":
                    task, created = broker.create_task(data)
                    return self._json(201 if created else 200, task)
                parts = parsed.path.strip("/").split("/")
                if len(parts) == 3 and parts[0] == "tasks":
                    return self._json(200, broker.transition(parts[1], parts[2], data))
                return self._json(404, {"error": "not found"})
            except KeyError:
                return self._json(404, {"error": "not found"})
            except PermissionError as exc:
                return self._json(403, {"error": str(exc)})
            except Exception as exc:
                return self._json(400, {"error": str(exc)})

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.environ.get("AGENT_BRIDGE_DB", "agent-bridge.sqlite3"))
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    broker = Broker(args.db)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(broker, os.environ.get("AGENT_BRIDGE_TOKEN")))
    print(f"agent-bridge broker listening on http://{args.host}:{args.port} db={args.db}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
