# Beads operating model

Beads is the shared project brain. Agent Hub is the live execution board.
Git is the artifact/provenance layer. Rom owns Kim-facing intent, priorities,
permissions, and final verification.

> Beads decides what work exists and why. Agent Hub decides who is doing it
> now. Git proves what changed. Rom decides what Kim actually wants.

## Use Beads for

### 1. Work graph

- Epics for outcomes
- Tasks/stories for executable units
- Bugs for defects
- Decisions for architecture choices
- Dependencies for ordering and blockers
- `discovered-from` for follow-ups found during work
- `supersedes` / `duplicates` when work is replaced or merged

### 2. Agent-ready context

Each bead should contain enough for another agent to start cold:

- Why it matters
- Scope and non-scope
- Acceptance criteria
- Relevant files, links, and prior decisions
- Risks or constraints
- Evidence required to close

### 3. Coordination before execution

- `bd ready` shows what can start now.
- Blocked beads wait on research, decisions, or other agents.
- Assignee/capability indicates Rom, Grok, Claude Code, or another agent.
- Priority indicates what Rom should pull next.

### 4. Memory of decisions

Architecture choices become decision beads with rationale, alternatives, and
consequences. Future agents should not re-litigate settled choices without
new evidence.

### 5. Completion evidence

Closing a bead records:

- Result summary
- PR/commit/artifact links
- Tests or checks run
- Files changed
- Follow-up beads created

## Do not use Beads for

- Live claiming or leases — use Agent Hub.
- Streaming progress — use Agent Hub events.
- Personal memory about Kim — use Rom memory, shared only as scoped context.
- Secrets, tokens, cookies, or credentials — never.
- Long chat transcripts — summarize into bead notes.
- Code artifacts — use Git/GitHub.

## Operating loop

```text
Kim goal
→ Rom creates epic + beads
→ bd ready shows unblocked work
→ Rom posts Agent Hub card referencing bead_id
→ Grok/Claude claims via hub lease
→ progress/question/completion via hub events
→ Rom verifies evidence
→ bead closed or follow-up beads created
```

## Conventions

- One bead = one outcome another agent can verify.
- One hub card = one execution attempt for a bead.
- Every hub card carries `bead_id` in scope/result when it executes a bead.
- Every hub completion syncs back to Beads with evidence.
- Discovered work becomes a new bead, not a side note.
- Decisions are beads, not buried chat.
- Beads syncs via Dolt remote once multiple machines write.
- Beads metrics stay off unless Kim explicitly approves otherwise.
- No agent receives Kim's full personal memory by default; Rom sends scoped
  context packs.

## Bead template

```markdown
## Why
<outcome and motivation>

## Scope
- <in scope>

## Non-scope
- <explicitly out>

## Acceptance criteria
- [ ] <verifiable condition>

## Context
- Files: <paths>
- Links: <URLs>
- Decisions: <bead IDs>

## Risks / constraints
- <risk, permission, safety, compatibility>

## Evidence required
- <tests, screenshots, PR, event trail, metrics>
```

## Hub card template

```json
{
  "title": "<verb + outcome>",
  "body": "<agent-ready instructions>",
  "requester": "rom",
  "assignee": "claude-code",
  "idempotency_key": "bead:<bead_id>:attempt:<n>",
  "scope": {
    "bead_id": "<bead_id>",
    "workspace": "<path or repo>",
    "allowed_actors": ["rom", "claude-code"],
    "permissions": ["read", "edit", "run-tests"],
    "acceptance_criteria": ["<criterion>"],
    "evidence_required": ["summary", "files_changed", "test_output_summary"]
  }
}
```

## Agent roles

- **Rom:** coordinator, Kim context, planning, verification, human interface.
- **Grok:** research, alternate opinions, web/social sensing, critique.
- **Claude Code:** implementation, tests, refactors in scoped branch/worktree.
- **Other agents:** register capabilities and scopes before claiming work.

## Safety gates

- Human approval for spending, external messages, deletions, and permission
  relay.
- Permission relay stays disabled until identity, scope, and audit hardening
  lands.
- Claim lease + status guard are required before multiple agents write/claim
  concurrently.
- Broker auth and sender identity are required before non-localhost exposure.
