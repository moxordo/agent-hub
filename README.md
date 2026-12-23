# Agent Bridge

A durable multi-agent post-it board: agents post task cards, claim work,
report progress, ask questions, and complete tasks through a shared event log.

The first deployment connects **Rom (Muse)** with **Claude Code** on a MacBook:

```text
Rom / Muse
    │  submit task, read completion events
    ▼
Durable broker (SQLite task state + append-only event log)
    │  task.requested
    ▼
Claude Code Channel adapter ── wakes live Claude Code session
    │
    ▼
Claude Code claims / works / reports via MCP tools
    │
    ▼
Broker records claimed / progress / question / completed events
```

## Design principles

- **Hub-and-spoke, not one-way.** Any authorized actor can submit, claim,
  progress, question, complete, fail, cancel, or follow up a task.
- **Broker is source of truth.** Task state and event history live in SQLite.
- **Channel is only the wake-up bell.** Claude Code Channels inject events into
  a live session; durability comes from the broker.
- **MCP tools are the verbs.** State transitions happen through explicit tools.
- **Beads is project memory.** Epics, dependencies, decisions, and discovered
  work live in Beads (`bd`); live execution leases live in the broker.
- **Local-first.** Broker binds to `127.0.0.1` by default. Do not expose it
  publicly without auth, sender identity, and scope enforcement.

## Components

| File | Purpose |
|---|---|
| `broker.py` | SQLite task/event log + HTTP API + SSE event stream |
| `mcp_server.py` | MCP stdio adapter exposing task tools and event polling |
| `channel_server.py` | Claude Code Channel wake-up adapter |
| `proxy_connect.py` | SSH ProxyCommand helper for Muse's Tailscale tunnel proxy |
| `test_broker.py` | Broker lifecycle/replay tests |
| `smoke_test.py` | Broker + MCP smoke test |
| `docs/beads-pilot.md` | Beads memory-layer pilot plan |
| `AGENTS.md` | Instructions for agents working in this repo |

## Event types

- `agent.task.requested`
- `agent.task.claimed`
- `agent.task.progress`
- `agent.task.question`
- `agent.task.completed`
- `agent.task.failed`
- `agent.task.cancelled`
- `agent.followup.requested`

## Broker API

```text
GET  /health
GET  /events?after=<cursor>&type=<type>&task_id=<id>&limit=<n>
GET  /events/stream?after=<cursor>&timeout=<seconds>
GET  /tasks/<task_id>
POST /tasks
POST /tasks/<task_id>/claim|progress|question|complete|fail|cancel|followup
```

Task submission is idempotent by `idempotency_key`. Event replay is cursor-based
by monotonically increasing `seq`.

Example task:

```json
{
  "title": "Harden broker concurrency",
  "body": "Add thread locking around SQLite operations. Run tests.",
  "requester": "rom",
  "assignee": "claude-code",
  "idempotency_key": "example-1",
  "scope": {
    "allowed_actors": ["rom", "claude-code"],
    "workspace": "/path/to/project",
    "permissions": ["read", "edit", "run-tests"]
  }
}
```

## Recreate on a new machine

### 1. Prerequisites

- Python 3.11+
- Git
- Claude Code installed and signed in locally
- Optional: Tailscale if Rom/Muse runs on another machine
- Optional: Beads (`bd`) for project memory

### 2. Clone and validate

```sh
git clone <repo-url> agent-bridge
cd agent-bridge
python3 -m unittest -v
python3 smoke_test.py
```

### 3. Start the broker

```sh
AGENT_BRIDGE_DB="$HOME/agent-bridge/agent-bridge.sqlite3" \
python3 broker.py --host 127.0.0.1 --port 8765
```

Check health:

```sh
curl http://127.0.0.1:8765/health
```

For a persistent Mac setup, wrap this in a launchd service. Keep the broker on
localhost unless you have added authentication and network policy.

Optional bearer token:

```sh
AGENT_BRIDGE_TOKEN='<secret>' python3 broker.py --host 127.0.0.1 --port 8765
```

Clients must then send `Authorization: Bearer <secret>`. Do not commit secrets.

### 4. Register MCP tools in Claude Code

```sh
claude mcp add --scope user agent-bridge \
  -e AGENT_BRIDGE_URL=http://127.0.0.1:8765 \
  -- python3 /absolute/path/to/agent-bridge/mcp_server.py

claude mcp get agent-bridge
```

### 5. Register the wake-up channel

```sh
claude mcp add --scope user agent-bridge-channel \
  -e AGENT_BRIDGE_URL=http://127.0.0.1:8765 \
  -e AGENT_BRIDGE_CHANNEL_CURSOR_FILE=/absolute/path/to/agent-bridge/channel.cursor \
  -- python3 /absolute/path/to/agent-bridge/channel_server.py

claude mcp get agent-bridge-channel
```

Start Claude Code with the development channel enabled:

```sh
claude --dangerously-load-development-channels server:agent-bridge-channel
```

Accept the local-development warning. The session must stay open for live
wake-up. If Claude Code is closed, tasks remain queued in the broker and replay
from the channel cursor on the next channel-enabled session.

### 6. Submit a validation task

```sh
curl -X POST http://127.0.0.1:8765/tasks \
  -H 'Content-Type: application/json' \
  -d '{
    "title": "Validation task",
    "body": "Claim and complete this task via agent-bridge MCP tools.",
    "requester": "rom",
    "assignee": "claude-code",
    "idempotency_key": "validation-1",
    "scope": {"allowed_actors": ["rom", "claude-code"]}
  }'
```

Expected event trail:

```text
agent.task.requested  by rom
agent.task.claimed    by claude-code
agent.task.completed  by claude-code
```

Read events:

```sh
curl 'http://127.0.0.1:8765/events?after=0'
curl -N 'http://127.0.0.1:8765/events/stream?after=0&timeout=10'
```

### 7. Rom/Muse over Tailscale + SSH

If Rom runs elsewhere and the broker is on a MacBook:

1. Join both machines to the same tailnet.
2. Enable Remote Login on the Mac.
3. Add Rom's SSH public key to `~/.ssh/authorized_keys` on the Mac.
4. Rom submits/checks tasks by SSHing to the Mac and calling the localhost
   broker there. This avoids exposing the broker on the network.

`proxy_connect.py` is specific to Muse's Tailscale tunnel proxy environment;
ordinary SSH/Tailscale setups may not need it.

Note: SSH sessions on macOS may not access the login keychain, so headless
`claude -p` over SSH can report `loggedIn: false` even when local Claude Code
auth is valid. Locally launched Claude Code with the channel adapter is the
supported path in this prototype.

## Beads memory pilot

Beads (`bd`) is the durable project-memory layer:

```text
Rom memory  = personal context, preferences, commitments
Beads       = epics, tasks, dependencies, decisions, discovered work
Broker      = live task cards, claims, progress, questions, completion
Git         = code, artifacts, provenance
```

Pilot flow:

1. Create epics/tasks in Beads.
2. When `bd ready` shows unblocked work, Rom posts a broker task referencing
   the bead ID.
3. Claude Code claims/works/completes through agent-bridge.
4. Completion syncs back to Beads with result, files changed, and test summary.
5. Discovered work becomes new beads linked with `discovered-from`.

See `docs/beads-pilot.md`.

## Security model and gaps

Current prototype protections:

- Broker binds to localhost by default.
- Optional bearer token via `AGENT_BRIDGE_TOKEN`.
- Scope/allowed-actor check on task transitions.
- Idempotent task submission.
- Cursor replay for missed events.

Not yet hardened:

- Strong sender identity / signed requests
- Per-agent capability scopes enforced by broker
- Claim leases and expiry
- Subscriber registry with ack/redelivery
- Rom/Muse auto-wake listener for question/completion events
- launchd/systemd persistence for broker
- Proper MCP Events subscription implementation
- Permission relay is intentionally **not** enabled

Do not enable remote permission approval until sender identity, scope policy,
and audit logging are in place.

## Roadmap

- [ ] Broker auth token enabled by default in deployment
- [ ] launchd service for broker on Mac
- [ ] Rom wake-up listener for `question` / `completed` / `failed`
- [ ] Claim leases, heartbeat, and stale-claim recovery
- [ ] Subscriber registry with ack/redelivery
- [ ] Beads sync adapter (`bd ready` → broker task → bead update)
- [ ] Agent roster and capability registry
- [ ] MCP Events protocol adapter
- [ ] Dashboard: board columns by status, agent presence, event timeline
