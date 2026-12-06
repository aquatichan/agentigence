# Cross-family review packet

Purpose: get the independent, different-model-family scrutiny this repository lacks (decision report status PROVISIONAL). It follows the structure of ARIS `research-review` (single deep review) and `kill-argument` (attack thread, defence thread, adjudication). It does not run those skills; record it as an external review, not as an ARIS execution.

## How to run it

1. Use a non-Anthropic model (for example GPT or Gemini) in **three separate fresh chats**. Record the exact model name each one reports.
2. Attach the same files to each chat: `docs/00-decision/01-architecture-decision-report.md`, `docs/01-master-architecture.md`, `docs/07-workflows.md`, `docs/11-arena-and-evaluation.md`, `docs/17-bibliography-evidence-ledger.md`, `docs/00-decision/record/novelty-report.md`, and the two originals (Vision, V4 spec).
3. Paste prompt A in chat 1, prompt B in chat 2 (without showing it chat 1's output), then prompt C in chat 3 with both outputs attached.
4. Save the three outputs to `docs/00-decision/record/external-review/` with the model names and date. Open an ADR for every point graded FATAL or SERIOUS that you accept.

## Prompt A: deep review and attack

```text
You are an independent reviewer from a different model family than the authors. Read the attached files. The originals describe an ambitious autonomous research ecosystem; the decision report selects "architecture D", a claim-ledger runtime, as the foundation.
1. Write the strongest 250-word case that D is the wrong foundation for the originals' goals.
2. Check the decision report's novelty section: search for prior work it missed on (a) claim-level dependency invalidation for agent outputs, (b) obligation/capability contracts as an interchange unit between independent authors, (c) reproduction levels for AI-generated claims. Cite real sources with URLs only; say "not found" rather than guessing.
3. Grade each of these decisions FATAL / SERIOUS / ADDRESSABLE / SOUND with one evidence-based sentence: single investigator by default; claim-support-brief before deep-research-dossier; embedded SQLite instead of Temporal; scope as metadata; 7 launch roles with the rest deferred; R0–R5 levels computed by the controller; no "independent" label without a measured catch rate; ideation default of 10 with 2 pilots.
4. Propose one materially different architecture that would serve the originals better, with its main risk.
Do not soften. Do not agree to be agreeable.
```

## Prompt B: defence (fresh chat, does not see A)

```text
You are a reviewer from a different model family than the authors. Read the attached files. For each decision listed below, give the strongest evidence-based reason it is right AND the single observation that would prove it wrong: single investigator by default; claim-support-brief before deep-research-dossier; embedded SQLite instead of Temporal; scope as metadata; 7 launch roles with the rest deferred; R0–R5 levels; no "independent" label without a measured catch rate; ideation default of 10 with 2 pilots. Then list any part of the specification that a coding agent could not implement without guessing, with file and section.
```

## Prompt C: adjudication (fresh chat, sees A and B)

```text
You adjudicate between an attack (A) and a defence (B) of a software architecture. For each contested decision, say which side's evidence is stronger and why, and what experiment would settle it. Then list (1) changes the authors must make before implementation, (2) changes they should consider, (3) points where A or B made unsupported claims. Keep disagreements that evidence cannot settle; do not force consensus.
```

## What changes after it runs

If no FATAL point is accepted, the decision report's status can move from PROVISIONAL to "Accepted, cross-family reviewed (external chats)". Points that A raises and B does not answer become ADRs or open questions.
