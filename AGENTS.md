# Agent instructions

You are working on agent-bridge, a durable multi-agent post-it board.

## Rules

- Read `README.md`, `docs/beads-pilot.md`, and
  `docs/beads-operating-model.md` before making changes.
- Beads is the shared project brain; Agent Hub is the live execution board.
  One bead is one verifiable outcome. One hub card is one execution attempt
  and must carry `bead_id` when executing a bead.
- Keep the broker localhost-first. Do not expose it publicly without auth,
  sender identity, and scope enforcement.
- Do not commit secrets, tokens, cookies, SQLite databases, logs, or cursor files.
- Preserve the public broker API and event format unless the task explicitly
  says to change them.
- Run `python3 -m unittest -v` and `python3 smoke_test.py` after code changes.
- When working through agent-bridge, claim the task first, report progress for
  long work, ask a question instead of guessing on scope, and complete with a
  structured result: summary, files_changed, test_output_summary.
- Discovered follow-up work should become a Beads issue linked to the current
  task/bead when Beads is available.
- Permission relay must stay disabled until identity/scope/audit hardening lands.
