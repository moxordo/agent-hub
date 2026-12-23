# Beads pilot

Goal: add a persistent project-memory/context layer that grows with Rom, Kim,
Claude Code, and future agents.

## Layer split

| Layer | Owns |
|---|---|
| Rom memory | Personal context, preferences, commitments |
| Beads (`bd`) | Epics, tasks, dependencies, decisions, discovered work |
| Agent-bridge broker | Live cards, claims, progress, questions, completion events |
| Git | Code, artifacts, provenance |

## Pilot scope

Start with agent-bridge itself as the first Beads project.

Initial epics:

1. Broker hardening
   - Auth token by default
   - Thread/concurrency safety
   - Claim leases and stale-claim recovery
   - Subscriber ack/redelivery
2. Wake-up paths
   - Claude Code Channel adapter
   - Rom wake-up listener
   - MCP Events adapter
3. Identity and scope
   - Agent roster
   - Capability scopes
   - Signed/verified sender identity
   - Audit log
4. Memory layer
   - Beads initialization
   - Beads ↔ broker sync adapter
   - Context packs for task submission
   - Search/index over beads, docs, and decisions
5. Operations
   - launchd broker service
   - Health checks and restart recovery
   - Dashboard/board view

## Sync model

```text
bd ready
   │
   ▼
Rom posts broker task with bead_id in scope/body
   │
   ▼
Claude Code claims and works
   │
   ├─ progress/question events stay in broker
   ├─ discovered work creates new beads
   ▼
Completion syncs back to bead: result, files changed, tests, artifacts
```

Broker task scope should include:

```json
{
  "bead_id": "bd-xxxx",
  "allowed_actors": ["rom", "claude-code"],
  "workspace": "/path/to/project",
  "permissions": ["read", "edit", "run-tests"]
}
```

## Guardrails

- Beads contains project context only; no secrets or personal data.
- Pin the Beads version used for the pilot.
- Prefer the `bd` CLI with `--json` for agent integration until MCP routing is
  validated for multi-project use.
- Keep broker event log as execution truth; Beads is planning/memory truth.
- If sync conflicts occur, do not silently overwrite: surface the conflict as a
  question card.
