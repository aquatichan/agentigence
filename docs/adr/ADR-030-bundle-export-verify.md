# ADR-030 Run bundles: layout, export classes, offline verification, checkpoint signing, and the package-digest limit (H10-slim; gates G2 and G3, export parts)

- **Context:**
  - ADR-019 cut H10 to H10-slim: the renderer, `bundle.json` and `ih bundle verify`. RO-Crate metadata and the in-toto Statement move to v0.2. The renderer already exists: H08 renders the brief deterministically from the ledger (ADR-029 §7).
  - docs/13 §5 fixes the layout and the verifier's checks: every file digest, the event hash chain to `event_log_head`, the signature if present, that no current claim depends on a digest absent from the bundle, and that R-levels recompute to the stored values.
  - Gate G3 leaves two items to this handoff (cross-family triage, row G3): how `never_export` maps to export classes, and how `--debug-content` relates to what is exported. Gate G2 leaves the export classes.
  - ADR-029 amendment 15 (review M8) deferred two gaps to here: a `deterministic_python` digest covers only its entry module, and the lock pins no gate policy (`policy_digest` is the null digest).
  - Acceptance: T-REP-1, T-REP-2, T-BUN-1 to T-BUN-4. T-SWAP-2 is a v0.2 test in docs/15, but its two conditions (verify works without credentials; a changed artifact is rejected) are what `ih bundle verify` does anyway, so it is tested here.

- **Decision:**

  1. **What can be exported.** `ih bundle export RUN --out DIR` works on a run in a final state (COMPLETED, PARTIAL, FAILED, CANCELLED). The export decision of ADR-025 §4 decides the report, never the bundle:
     - When the report is allowed, `report/brief.md` and `report/brief.json` are in the bundle.
     - When it is refused (an unanchored sentence, T-REP-1; a stale claim shown as current, T-REP-2; a FAILED run), the bundle is still written as an audit bundle, with no `report/` files. `NOTICE.md` lists the reasons. `ih brief` already refuses in the same cases.
     - **The anchor check runs again at export.** The export decision reads gate events recorded during the run, and the ledger can change after them. So the exporter also runs `export.v1` over the rendered document and the ledger as it is at export, and leaves the report out on anything but PASS or WARN, or when the document was rendered from another ledger digest.
     - A run that is not final cannot be exported. Its ledger can still change.

  2. **Layout** (docs/13 §5, without the v0.2 files):

     ```
     bundle-<run_id>/
       bundle.json            run-bundle.schema.json
       NOTICE.md              what the bundle does and does not prove (§6)
       events.jsonl           every event of the run, in order, as stored
       ledger/snapshot.json   LedgerSnapshot.to_json() at export
       ledger/claims.jsonl  ledger/reviews.jsonl  ledger/objections.jsonl  ledger/sources.jsonl  ledger/attempts.jsonl
       ledger/allowlist.json  the checker package digests the R-levels were computed with
       artifacts/<hex>        artifact bytes, by export class (§3)
       report/brief.md  report/brief.json   only when the report is allowed
       lock.json  workflow.json
       prompts/preamble.txt   the shared system preamble that `prompt` dependencies name
     ```

     Every file except `bundle.json` is listed in `bundle.json` with its sha256 and its export class. Attempts are exported without request bodies, which were never stored (only their digests).

  3. **Export classes.** Each stored artifact gets exactly one class:

     | Artifact | Class | Bytes in the bundle |
     |---|---|---|
     | retention `never_export` | `private_reference` | no (T-BUN-4) |
     | retention `delete_after_run` | `private_reference` | no |
     | retention `redact_on_export` | `redacted` | no |
     | source content, and the `sources` run input, which embeds file bytes | `private_reference` unless `--include-sources` | only with `--include-sources` |
     | everything else (draft, task results, model responses, rendered documents) | `included` | yes |

     - Raw sources are excluded by default because docs/12 §4 exports them "only when their licence permits", and the source list records no licence. `--include-sources` is the owner's statement that it does. It never overrides `never_export`.
     - The model responses quote source passages. For an ordinary source they stay `included`, because the brief quotes the same passages and the quotes are short. `NOTICE.md` says that withholding a source's bytes does not stop the report and the model replies from quoting it.
     - **A cited `never_export` source refuses the export (review B1).** Check results, objections, reviews and their events quote or summarise the sources a claim cites: a numeric check writes "cited spans have: 21 percent", a locator records quote digests of short spans. v0.1 has no redacted ledger view, so if any claim, objection or review cites a `never_export` source (or a text extracted from one), `ih bundle export` refuses and writes nothing. A redacted, separately pinned ledger view is v0.2 work. What remains possible is a run that was given a `never_export` source it did not cite.
     - **A `never_export` source taints the run.** Anything derived from it (through `artifact_parents`) is `private_reference`. Because any model reply, task result or rendered document of the run may quote it, those are `private_reference` too, as is the `sources` input, and the report is left out with the reason stated. The draft, the ledger and the events stay, since the hash chain and the R-level check need them.
     - **Which bytes count as `never_export`.** The entries marked in the source list, the sources bound to them and their extracted texts, any source registered under the same identifier (bound or not), and, when a marked entry is a URL, every fetched response that is not a known other source. The last rule fails closed because request bodies are not stored, so an unbound fetch cannot be traced to its URL (review M5).
     - **Leak scan.** Before writing, and before the pin event (§4.4), the exporter looks for the bytes of every `never_export` artifact, and for any 40-character run of its whitespace-normalised text, in every file it is about to write, including the decoded string values of JSON files, so JSON escapes do not hide a quote. A hit refuses the export and writes nothing. It is a safety net for the classification above, not a guarantee: a paraphrase is not caught.
     - **Limit: an excluded artifact's digest is still visible.** Events and ledger records name digests, and they cannot be rewritten without breaking the hash chain. A short secret stored as an artifact can therefore be guessed from its digest (docs/12, "digests of short secrets"). `NOTICE.md` says so. Short secrets do not belong in artifacts.
     - The source list (`source-list.v1`) gets an optional `retention` field per entry, so an owner can mark a source `never_export` when creating the run.

  4. **What `ih bundle verify DIR` checks.** It runs offline, needs no credentials and opens no network connection (T-BUN-1, T-SWAP-2). It fails on the first broken rule of each kind and reports them all:
     1. `bundle.json` is valid against `run-bundle.schema.json`.
     2. Every listed file that should be present (`included`) is present and matches its digest. Files marked `redacted` or `private_reference` are absent. No file is present that is not listed.
     3. The events in `events.jsonl` form an intact hash chain for this run, and the last hash equals `event_log_head`.
     4. **The ledger is bound to the chain.** Just before it reads the events, the exporter appends a `bundle.ledger_pinned` event whose payload is the snapshot's digest, so the snapshot is pinned by the chain itself. (The last `gate.evaluated` event was the first plan, but its snapshot can be older than the ledger at export.) Verify checks that `ledger/snapshot.json` hashes to the last pin's `snapshot_digest`, is canonical, and that the per-kind `.jsonl` files equal its records. Every task result named by a `task.result_committed` event is in the files list. An `artifacts/<hex>` file must be listed with digest `sha256:<hex>`, because events name artifacts by digest. `lock.json` and `workflow.json` must match `bundle.json`, and both must match the `run.created` event: that event now also records `lock_digest` (a run created before this change gets a note instead).
     5. The R-level and support status of every claim, recomputed from the snapshot and `ledger/allowlist.json` with the same functions the ledger uses, equal the stored values (T-BUN-2).
     6. No claim with status `current` depends on a digest the bundle cannot account for. A `source` or `input` dependency must be a listed file, a `package` dependency a pin in `lock.json` or the digest `ledger/allowlist.json` gives that checker or extractor, a `prompt` dependency the digest of a `prompts/` file, and a `packet` dependency the digest of a packet inside a listed task result. An unknown dependency kind fails.
     7. If there is a `report/brief.json`, its ledger digest equals the snapshot's, and `evaluate_export` passes on it again. `report/brief.md` is checked by its digest (and the signature) only: re-rendering it needs the source bytes, which a default bundle withholds. A `brief.md` without a `brief.json` fails.
     8. If there is a signature, it verifies (§5).
     9. **Every summary field of `bundle.json` is recomputed (review B2).** `mode`, `started_at` and the workflow id and version come from `run.created`; `final_state` and `ended_at` from the last `run.transition`; `incomplete_tasks` from the task events; `claims_by_level`, `not_checked` and `open_objections` from the snapshot; `spend` from `ledger/attempts.jsonl`. Each attempt row must match its `effect.reserved` event (effect id, reservation) and its last `attempt.transition` (state), and the sets of attempts must agree (review M3). Settled amounts are in no event, so they are protected by the signature only.
     10. A malformed line in any `.jsonl` file is reported as a problem, never raised (review m8).

  5. **Checkpoint signing (optional).**
     - `ih key generate --out FILE` writes an Ed25519 private key (PKCS#8 PEM, mode 0600) and prints the public key. `ih bundle export --sign FILE` signs.
     - The signature covers the whole of `bundle.json` except `checkpoint_signature`, serialised with sorted keys, no spaces and repr floats (deviation from the schema's description, which names `event_log_head` only). It includes `event_log_head` and the files list with every digest, so it binds the events, the ledger, the artifacts and every summary field. A first version signed only the head and the files list; the review (B2) showed that left `final_state`, `claims_by_level`, `spend` and the rest open to editing in a signed bundle. `checkpoint_signature` holds `ed25519:<public key, base64>:<signature, base64>`.
     - `ih bundle verify --trust PUBKEY` also checks that the signer is that key. Without `--trust`, a valid signature is reported as "signed by key X, which you have not said you trust".
     - **Key custody.** A signature means only that someone holding the private key signed this checkpoint. Nothing here protects, rotates or revokes keys.
     - `cryptography` becomes a direct dependency. It is already in the lock file as a transitive dependency.
     - T-BUN-3: after signing, an edited event breaks the chain, and a consistently rebuilt chain changes the head, so the signature fails.

  6. **`NOTICE.md` and unsigned bundles.** Every bundle states:
     - Completeness holds for brokered inputs only. A model's parametric knowledge is an undeclared read and cannot be tracked (docs/01 §8).
     - An unsigned bundle proves internal consistency only. Anyone can rebuild a consistent chain and files list, so it proves nothing about who made it.
     - Which artifacts are withheld, and that their digests stay visible (§3).
     - The run's final state and, for a PARTIAL or FAILED run, what is incomplete.
     - Why the report is absent, when it is.

  7. **Claim view.** `ih claim show RUN CLAIM_ID` prints one claim's block from the brief's renderer: claim, scopes, decisive passage with its source version, strongest objection, checks run, and why not checked. It is the same function the brief uses, so the two cannot drift.

  8. **Debug content (G3).** No content-bearing log exists in v0.1: the adapters drop SDK debug records (ADR-027), and the controller writes only events, which carry ids, digests, states and reasons. If `--debug-content` is added later, its output goes to a local file outside the artifact store, and `ih bundle export` never reads that location. A test asserts that no bundle file holds a request body or an authentication header.

  9. **Pins that cover the code that runs (closes ADR-029 amendment 15, with the limits below).**
     - A `deterministic_python` package's digest now covers its entry module and every first-party module (`intelligence_harness.*`) in that module's import closure, found by reading `import` statements, not by importing. Editing the ledger, gates or worker code changes the pins of the packages that run them. The cost is that most first-party edits now need `ih pkg lock`, which a test already enforces.
     - The lock's `policy_digest` is the digest of `{policy_id: policy_digest}` over every gate policy shipped in `policies/`. Compile refuses a lock whose policy digest is not current.
     - The checker allowlist (locator-match, numeric-unit-edition, source-existence, extract-text), which is what R2 is computed against, uses the same closure, plus the closure of `ledger/levels.py` and `ledger/support.py`, the code that turns check records into levels (review M4). Editing any of it changes every affected allowlist digest, so stored R2 levels are revoked.
     - Not covered: `Ledger.run_checks` in `ledger/store.py` and the worker host that call the checkers. Their closure is most of the package, and pinning it would revoke every R2 on any edit.
     - The lock's `python_lock_digest` is the sha256 of `uv.lock` when the lock is built from a source checkout, and stays the null digest otherwise. It is informational: compile does not check it, and it differs between a checkout and an installed wheel.
     - Compile checks `policy_digest` only when it is given the catalogue (at run creation). A gate loads its policy by name when it runs, so a policy edited in the middle of a run is used without refusal. Pinning the policy bytes per run is left for H11, with the pin rule.

- **Consequences:**
  - A recipient with only the bundle can check that its files, events, ledger and R-levels agree, without credentials or network access. They can check who produced it only when it is signed and they know the key.
  - Default bundles withhold source bytes, so a recipient cannot re-run the locator check on them. The R-level check recomputes from the recorded check reviews, not from the bytes. Verify does not re-run the locator check, even with `--include-sources`; that is left for v0.2.
  - A `source` or `input` dependency counts as accounted for when its digest is listed, also as a withheld entry (review m9). That follows docs/13, which uses private references for sources, but it means the recipient checks that the dependency is named, not that its bytes are present.
  - In an unsigned bundle, `report/brief.md`, `NOTICE.md` and the settled amounts in `ledger/attempts.jsonl` are tied only to their own digests. `NOTICE.md` says so.
  - An unsigned bundle that a forger edits and then re-hashes throughout (chain, digests, pin, head) verifies. That is the stated limit (§6), and a test shows it. A signed one does not.
  - More first-party edits change pins. That is the point of §9, and the lock test makes it visible.

- **Alternatives:**
  - Sign `event_log_head` only, as the schema describes. Rejected: it leaves the files list unbound (§5).
  - Include sources by default. Rejected: docs/12 §4 requires a licence, and v0.1 records none.
  - Pin the whole `intelligence_harness` package for every deterministic package. Simpler, but any edit anywhere would change every pin, including edits that cannot affect a checker.

- **Tests:**
  - T-REP-1 and T-REP-2 at export: a brief with an unanchored sentence, or a claim made stale after rendering, is left out of the bundle with the reason in `NOTICE.md`. A bundle whose report was edited to add an unanchored sentence, then re-hashed, fails verify.
  - T-BUN-1 and T-SWAP-2: export, then verify inside a network namespace with no credentials in the environment. A changed artifact, event, ledger line or `bundle.json` field fails verification.
  - T-BUN-2: recomputed R-levels equal the stored ones, and an inflated level fails even after the snapshot, its jsonl view, the pin event and the chain are all rewritten to match.
  - T-BUN-3: an edited event after signing fails; a rebuilt chain fails `--trust` (unsigned, or re-signed by another key), and a wrong signature fails.
  - T-BUN-4: an uncited `never_export` source is absent and listed as `private_reference`, and none of its distinctive tokens appear in any bundle file. A cited one refuses the export and adds no event. A JSON-escaped or raw quote of one stops the export. An unbound fetched response for a `never_export` URL is withheld.
  - Every summary field of `bundle.json`, edited alone, fails verify; a signed bundle with an edited spend figure fails the signature; edited attempt rows fail; a malformed `.jsonl` line is reported.
  - The pins: editing a module imported by a deterministic package's entry changes its digest, and an edited policy makes compile refuse the lock.
