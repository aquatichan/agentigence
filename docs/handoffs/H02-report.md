# H02 completion report

- Commit: 6de61e3 (with fixes in b5389c8)
- Tests run (local, network namespace):
  - T-RUN-1: a new process reloads the run read-only and gets an identical snapshot; the chain verifies. Pass.
  - T-RUN-2: each transition writes exactly one event with from/to/reason. A failed transition writes none. Pass.
  - T-INV-7: UPDATE, DELETE and INSERT OR REPLACE on events abort. Delete, replace, and update-after-terminal on attempts abort. Pass.
  - Tamper detection for a middle edit, a deleted middle row, a forged hash, a recomputed forgery (caught at the next link), and undecodable payloads: pass. events.py has 100% branch coverage.
  - Single writer across threads and processes, including through a symlink. Readers are read-only. Pass.
- Tests not run and why: CI (no repository).
- Deviations (none change the interface in docs/13):
  1. The DDL in `store/schema.sql` is the docs/13 §1 block, verbatim. These additions follow a marked line: no-delete on attempts, claims, reviews and objections (I13); immutable artifacts; no INSERT OR REPLACE on events, attempts or artifacts; terminal attempts frozen; an index on events(run_id, seq).
  2. The schema is applied inside one transaction, with `user_version` set last. A crash cannot leave a half-built database marked current.
  3. Hash definition: `sha256(prev_hash_utf8 || canonical_json(event without hash))`, with `seq` included. Payloads may not contain non-integral floats.
  4. `Repository.transition` takes the run from the row, never from the caller, and only allowlisted extra columns can be set.
- Known limits, stated in code:
  - A truncated tail cannot be detected without a trusted head. That needs signed checkpoints (H10).
  - The writer lock is advisory: a raw `sqlite3.connect` can still write. Protection against that comes from file permissions (0600) and the chain.
- Independent review: `../reviews/2026-12-06-H01-H02-code-review.md`. It found 1 blocker, 2 major and 9 minor issues. Every blocker and major issue is fixed, with a regression test.
