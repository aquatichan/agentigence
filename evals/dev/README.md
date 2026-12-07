# H08 development tasks

Three small claim-support-brief tasks for the live development run (H08 artifact). They are development
material, not an evaluation set: they were written by the people building the system, the defects are seeded on
purpose, and nothing measured on them supports a product claim (ADR-026).

| Task | Sources | Seeded defects |
|---|---|---|
| `commute-synthetic` | one synthetic local survey (text), one unreachable URL | wrong number, scope inflation, unreadable source, injection line in a source |
| `clinic-synthetic` | two synthetic local notes (markdown) | claim the cited note does not make, national claim from a regional note, data-delimiter injection |
| `rfc8259` | RFC 8259 fetched from rfc-editor.org | wrong year, overstated requirement, claim the RFC does not make |

Each folder has `draft.md`, `sources.json` (a list of entries with `path`, `url` or `doi`) and `EXPECTED.md`,
which says what a correct brief should show. Run one with:

    ih run create --draft evals/dev/rfc8259/draft.md --sources evals/dev/rfc8259/sources.json \
        --project /tmp/ih-dev --record /tmp/ih-dev/rfc8259.rec.json --budget 1.6

`--budget 1.6` caps each run at $1.60, so the three runs together stay under the handoff's $5. The cap is hard:
the broker refuses any call whose reservation would pass it, and a run that reaches it ends with the remaining
claims listed as not checked. Without `--budget`, a run may spend up to the workflow's $4.00.

The synthetic documents describe no real place, survey or clinic.
