# Defence of Proposal B · Seat 03 (distributed systems) lens

Nothing here has been implemented or run. B's real bet was the boundary, not Temporal: an effect, grant and budget record that says whether a paid call happened, whatever the scheduler believes. On the backend I concede. The first release runs B's effect protocol on an embedded SQLite runner. Temporal becomes a later trial with stated entry criteria.

## Concessions and revisions

Temporal as the first backend (G1 seat 10, G2 seat 03, G3 B5, G4 seat 12): conceded. B itself places timeout ambiguity "at the system performing the effect" (B, paragraph after the diagram). Activities "may be executed multiple times" (verify/engineering.md #5), so the broker must be idempotent on any backend. Temporal also adds a second authority that B concedes needs reconciliation and coherent backups (B, end of "The boundary"). An embedded runner with run state and ledger in one SQLite file commits a state transition and its effect intent in one transaction, which removes cross-store reconciliation on a single host. Seat 03's constructed race (32 three-unit reservations, ten-unit cap) admitted exactly three: a mechanism, not a reliability rate. Settling G2's question 2, the SDK reference says `WorkflowEnvironment.start_local()` "will download the CLI to a temporary directory by default" unless `dev_server_existing_path` is set, and it uses in-memory SQLite unless a database filename is given (https://python.temporal.io/temporalio.testing.WorkflowEnvironment.html). Temporal cannot sit in seat 07's zero-request offline CI without a vendored binary.

Hidden SDK retries and no authoritative receiver for model calls (G2 seat 03, G4 seat 12): conceded. B asks for "explicit retry settings" but never names the defaults. I adopt `max_retries=0` in every adapter; two effect classes (a billable read may be re-dispatched after a visible write-off at its reserved maximum, a state-changing effect never automatically); and a terminal state, "unresolvable, charged at maximum". B's step 4 already holds and suspends; this makes the hold finite. For model calls it is the expected path, since Anthropic documents a request ID only on received responses (G2 preamble).

History leakage and permission-shaped grants (G2 seat 05): conceded. Step returns are references only, enforced by the event-log schema rather than convention. Artifacts carry flow labels that the broker checks on every outbound call, model and search included.

Swap target (G3 B1): conceded. The outside author replaces the holiday-exception checker, typed as one of C's obligation contracts.

Determinism inherited by packages (G3 B2): a misreading. B's table places "one scoped investigation, review, fetch, validator or gate calculation" in activities, which Temporal does not replay. I still accept the fix as the contract: a package is a function over a context packet returning references.

Timetables as customer or quality test (G3 B4 FATAL, G4 seat 02, G1 seat 04): partly conceded. B already routed ordinary cases to the parser and deferred open-web retrieval. The fixture is neither a customer artifact nor evidence of research quality. It becomes the harness, broker and conformance qualification, with a pilot sizing its exception stratum. It should survive in that role: G1 seat 04 calls it the only design plausibly reaching about 180 tasks, and G2 seat 07 the best contributor target.

Broker effort (G3 B6): partly defended. Embedded, the cross-store work disappears. What remains is G3's own single-writer ledger plus three rules:
- a stable effect ID kept separate from the request digest;
- a "may have been sent" mark written before dispatch;
- a hold on uncertainty.

The experiment below tests whether each earns its place.

Operator view (G3 B7): conceded; progress and holds go in an operator view, claims and evidence in a separate assurance view. Ideation (G4 seat 09): declined for the first release, as G4's section (a) itself agrees.

## When Temporal is justified

Build now so adoption later is an adapter: orchestration is a deterministic function of the event log, every external call is an activity-shaped step that consults the ledger first, and the ledger stays authoritative for effects under either backend. Any one proposed trigger opens a qualification:
1. Workers run on more than one host; SQLite WAL requires a single host (engineering #6), so a service is needed anyway.
2. Runs routinely wait days on timers or approvals across restarts, and the runner's resume code produces excluded outcomes in the fault matrix.
3. In-flight runs can no longer be drained before upgrades; until then, pinning a graph version per run is cheaper than replay-safe versioning.
4. Measured repair minutes or defects in the orchestration layer exceed those in the broker layer over a fixed period.

Adoption then requires all of: the identical fault matrix with zero exclusions, integration within seat 03's two engineer-days, offline CI with a pre-provisioned CLI and persistent database file, a restore drill reconciling history with the ledger, and a material fall in repair minutes. This is B's own falsifier, run in reverse.

## What must survive

- Broker steps 1–5. Only B separates effect identity from content digest, records possible dispatch before sending, and holds instead of guessing. In seat 03's simulation a dropped acknowledgment produced two effects at an unguarded receiver and one at a keyed one.
- Grants bound to a principal, audience, effect, input digest, expiry and spending cap.
- Unknown reviewer identity cannot satisfy a cross-family policy (G4 seat 12 credits only B).
- Separate labels for replay and live runs in the export.
- The operational qualification, which G1 seat 10 calls the best-specified falsifiable test; its counts need only small samples.

## Adopted from competitors

From C: typed obligation contracts as the package unit, revision-bound monotonic lease tokens, and claim narrowing with stale-marking (answering G3 B9). From A: the single local SQLite controller. From the seats: seat 05's flow labels and signed bundle statement, seat 10's R-levels with k-repeat tolerance, seat 07's run modes.

## Settling experiment

The strongest remaining disagreement is whether B's full protocol is needed or G3's minimal ledger suffices. The test ablates the fault matrix on the embedded runner.

Use mock receivers with no deduplication, keyed deduplication within a window, and keyed deduplication with lookup, plus a mock model endpoint that accepts and then drops the response. Inject process death before send, after remote commit, after receipt persistence and before publication, together with stale completion after cancellation, racing reservations and changed inputs. Run the full protocol and variants each missing one rule. Independent receiver counters score duplicate effects, false success, incorrect debits and unauthorized publication. Cut any rule whose removal causes no excluded outcome. Count hold-state entries to answer G2's question 4 (is a manual queue enough). Faults sit at fixed points, so outcomes are near-deterministic; a few seeded repetitions per cell cover the races, which fits weeks 2–4 for one developer.
