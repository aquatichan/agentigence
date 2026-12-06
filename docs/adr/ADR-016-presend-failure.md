# ADR-016 A NOT_SENT terminal attempt state for definite pre-send failures

- Context: I5 allows a retry after a failure that is proven to have happened before sending, "reusing the effect id". But DNS errors and refused connections happen after DISPATCHED is committed. The attempt machine has no edge out of DISPATCHED except UNCERTAIN, and the partial unique index allows only one row per effect id that is not REFUSED. HTTP error responses (429, 5xx, 4xx) are not classified at all.
- Decision:
  1. Add the terminal attempt state `NOT_SENT`, with the edge `DISPATCHED → NOT_SENT`. It is allowed only when the adapter reports that the request never left (DNS failure, connection refused before write, TLS handshake failure). The charge is 0 and the reservation is released.
  2. The unique index becomes `WHERE state NOT IN ('REFUSED','NOT_SENT')`. A retry inserts a new attempt row with the same `effect_id` and `request_digest`.
  3. An HTTP response with a status code is a response: the receiver processed it. 4xx goes to SETTLED (cost per the provider's billing rule, normally 0), and the task FAILs with the error recorded. 429 and 529 go to SETTLED at 0, and then to RETRY_WAIT, with backoff controlled by the broker. Other 5xx go to UNCERTAIN, because the provider may have done the work.
  4. A crash at K3 (dispatch committed, never sent) recovers as UNCERTAIN, then UNRESOLVABLE, charged at the reservation. The broker cannot prove the call did not go out. This is stated in the recovery report.
- Alternatives: reuse the row with DISPATCHED → RESERVED. Rejected: it hides history (I13).
- Consequences: Changes to the attempt schema enum, the DDL index and the docs/01 §5 machine. These are spec interface changes, reported to the owner.
- Evidence: independent review D2; the Anthropic SDK retries 408/409/429/5xx by default, which means those codes are ambiguous enough that providers expect retries.
- Status: Proposed. Adopted in H05 unless the owner objects.

## Amendment (2026-12-06, H04 review m4)

- Add the edge `RESERVED → NOT_SENT`. The broker commits DISPATCHED before it sends anything, so an attempt still RESERVED provably never left. When the controller releases its task (lease expiry, recovery), the attempt goes NOT_SENT with charge 0 and the reservation is released. Without this edge a reservation leaked for the life of the run.
- `NOT_SENT` is terminal and joins the frozen-attempt trigger. The unique index on `effect_id` excludes it, as point 2 says (applied in schema version 2).
