# Beads + Agent Hub hypothesis tests

Date: 2026-12-23
Scenario: Rom coordinator, Grok research bot, Claude Code on a second laptop.

## Hypotheses

1. Beads can model multi-agent work as a dependency graph.
2. `bd ready` can gate implementation until research is done.
3. Discovered work can be linked back to the originating task.
4. Beads state can be exported/imported to other agent machines.
5. Agent Hub can execute a bead as a live card with claim/question/complete.
6. Duplicate hub submission is idempotent.
7. Multi-agent claim conflict is prevented.

## Results

| Test | Result | Evidence |
|---|---|---|
| Dependency gating | Pass | Research bead ready; implementation bead blocked until research closed |
| Unblock after close | Pass | Implementation bead appeared in `bd ready` after research closure |
| Discovered-from link | Pass | Bug bead created with `discovered-from` dependency |
| Export/import to Grok copy | Pass | 5 issues imported |
| Export/import to Claude laptop-2 copy | Pass | 5 issues imported |
| Hub bead execution | Pass | Task claimed, question asked, completed with bead_id in scope/result |
| Duplicate hub submission | Pass | Same idempotency key returned same task_id |
| Claim conflict prevention | **Fail** | Claude claimed, then Grok also claimed same task; last claim wins |
| Concurrent Beads edits without Dolt remote | **Risk** | Separate copies diverge; JSONL export/import is not merge sync |

## Implications

- Beads is a good durable project graph and memory layer.
- Agent Hub is a good live execution/event layer.
- Before adding Grok + second Claude as real writers, implement:
  - claim lease + status guard (only one active claim)
  - agent identity/auth and capability scopes
  - Beads Dolt remote sync instead of JSONL-only transfer
  - bead ↔ hub sync adapter with conflict surfacing
  - Rom wake-up on question/completed/failed

## Test IDs from simulation

- Epic: `hub-9ah`
- Research: `hub-9ah.1`
- Implementation: `hub-9ah.2`
- Decision: `hub-9ah.3`
- Discovered bug: `hub-981`
