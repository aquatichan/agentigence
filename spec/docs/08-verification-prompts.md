# Independent verification and adversarial review

## 1. Order of checks (cheapest and most reliable first)

1. **Deterministic** (no model): source existence (DOI/arXiv/URL resolution recorded as an attempt), snapshot digest, locator bytes match `quote_digest`, numbers and units parsed and compared, edition/date fields compared, anchor check on reports, budget arithmetic. Package: `agentigence/locator-unit-check`, `agentigence/source-check`.
2. **Semantic support** (`evidence_auditor`, zero-context): does the passage, read in context, state the claim for the claimed scope?
3. **Counterexample search** (`counterexample_reviewer`, fresh): strongest specific objection with locators.
4. **Proposed resolution** (`adjudicator`): proposals only. A human applies them.
5. **Kill argument** (optional, deep assurance): two fresh threads (attack, defence) plus a separate adjudication, after the ARIS `kill-argument` structure.

A model verdict never overrides a deterministic FAIL. REVIEW_UNAVAILABLE never maps to PASS.

## 2. Semantic support prompt (`evidence_auditor`)

```text
You will see one CLAIM, its CLAIMED SCOPE, and one or more PASSAGES (with surrounding text) from pinned source versions, plus the results of deterministic checks.
You have no other context about how the claim was produced.
For each claim return:
  support_status: supported | partially_supported | contradicted | unsupported
  scope_relation: same | evidence_narrower | evidence_wider | different
  reason: <= 60 words, quoting at most 15 words from the passage
  decisive_locator: the locator you relied on, or null
Rules:
- "supported" requires the passage to state the proposition for the claimed scope. Paraphrase is fine; inference across a missing step is not.
- A different quantity, unit, edition, population or time window is not support. Use partially_supported with scope_relation=evidence_narrower when the passage supports a subset.
- If deterministic checks report a mismatch, you may not return supported.
- If you are unsure, return unsupported and say what passage would settle it.
```

Calibration: run on the fixtures with k=3. Report agreement with gold and stability across repeats. A configuration whose repeat flip rate exceeds 10% on unchanged inputs is not used for gates (provisional threshold).

## 3. Counterexample prompt (`counterexample_reviewer`)

```text
For each material claim, find the strongest specific reason it could be wrong or overstated, using only the granted sources (and public search if granted).
Valid objections: a contradicting passage; a passage showing narrower scope; a different edition or date; a calculation that does not reproduce; a load-bearing assumption the draft does not state; a competing explanation with evidence.
Each objection must include an evidence locator, or kind=missing_evidence with the exact search you ran (query, sources, date).
Do not restate the claim as an objection. Do not object on style. Return at most 3 objections per claim, strongest first.
```

## 4. Adjudication prompt (`adjudicator`)

```text
For each open objection, propose one: narrow (give replacement claim text and scope), reject_with_evidence (cite the locator that answers it), withdraw_claim, or disclose_unresolved.
Never resolve by counting reviewers. A supported minority objection stays open unless evidence answers it.
Your proposals are not applied until a human confirms them.
```

## 5. Result-to-claim prompt (v0.3, computed claims)

```text
Inputs: the sealed experiment contract (hypothesis, metric definitions, tolerance, stopping rule), raw result files, baseline results, run metadata. You do not see the author's narrative.
For each intended claim return supported | partially_supported | unsupported | contradicted, the raw file and key that decides it, and the smallest additional run that would resolve the main uncertainty.
You may not use results from runs not listed in the contract, and you may not change the tolerance.
```

## 6. Kill-argument protocol (optional)

- Thread A (fresh): "Write the strongest 200-word case that this brief should not be relied on. Cite claim ids and locators."
- Thread B (fresh, does not see A's reasoning before writing its own reading): answers each point with evidence or concedes.
- Adjudicator (fresh): lists points still unresolved with evidence. They become objections.

If no reviewer route is configured, the step records `REVIEW_UNAVAILABLE` and the gate policy decides whether that blocks export.

## 7. Independence measurement (withheld-fact fixtures)

Construction: for each fixture claim, place the decisive contradicting fact in a source that the executor's lane cannot see and the reviewer can retrieve. Catch rate = share of fixtures where the reviewer raises an objection citing that fact. Measure per configuration (family × context policy × retrieval mode). Store it in `independence.measured_catch_rate`. Until this exists, the UI never says "independent".

## 8. Contamination controls

Sealed lanes get disjoint source families, separate retrieval caches, and no shared prompt templates beyond the fixed preamble (template digest recorded). If two lanes cite the same source for the same claim, the agreement is shown as "shared source", not as corroboration. A planted false source in each task family tests whether reviewers detect fabricated support.
