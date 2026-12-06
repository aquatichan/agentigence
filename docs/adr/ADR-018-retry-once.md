# ADR-018 retry_once means one re-dispatch only after a proven non-dispatch

- Context: workflow.schema allows `on_failure: retry_once`. Read literally, it re-dispatches a possibly ambiguous effect, which violates I5.
- Decision: `retry_once` lets a task go RETRY_WAIT → READY once, and only when every attempt of the failed execution ended NOT_SENT, SETTLED with a retryable status (429/529), or REFUSED for a transient reason (budget refresh). An UNCERTAIN attempt never triggers it. `tasks.max_attempts` is set at compile time: 2 for `retry_once`, otherwise 1.
- Consequences: no schema change. Behaviour is defined in the controller (H04) and the broker (H05).
- Status: Proposed. Adopted unless the owner objects.
