# Research bibliography and evidence ledger

Status column: **S** = existence and the attached claim checked against the primary or registrant source on 2026-12-05 ([00-decision/record/verification/](00-decision/record/verification/)); **P** = partially checked (abstract only, or figure confirmed only in a preprint version); **E** = existence only; **U** = cited by a council memo but not independently re-checked. "Design use" is an inference or proposal and is not established by the source.

## A. Papers

| ID | Source (corrected) | What it supports | Design use | St. |
|---|---|---|---|---|
| B01 | Cemri et al., "Why Do Multi-Agent LLM Systems Fail?" (MAST taxonomy), NeurIPS 2025 (Spotlight; track unverified). arXiv 2503.13657 | 14 failure modes from 150 traces; 1,642 annotated traces; 7 frameworks | Instrument handoffs and verification failures; no headcount implication | S |
| B02 | Kim et al., arXiv 2512.08296 "Towards a Science of Scaling Agent Systems"; journal version "Capable language models can outgrow the benefits of collaboration", Nat. Mach. Intell. 8(7):1157–1172 (2026) | 260 configurations, 6 benchmarks, matched budgets; centralized coordination 34.9%→63.1% on Finance-Agent; every multi-agent variant −39.1% to −70.0% on PlanCraft; ~45% baseline threshold (figures from the arXiv body) | Task-dependent effect; single investigator default (ADR-006) | S |
| B03 | Liu et al., "Lost in the Middle", TACL 12:157–173 (2024); arXiv 2307.03172 | Position of information affects performance | Measure context placement; no optimal limit | S |
| B04 | Si, Yang, Hashimoto, "Can LLMs Generate Novel Research Ideas?", ICLR 2025, arXiv 2409.04109 | >100 NLP researchers; AI ideas rated more novel, slightly weaker feasibility; ~200 unique of 4,000 seeds | Ideation cap stays small (07 §4) | S |
| B05 | Si, Hashimoto, Yang, "The Ideation-Execution Gap", ICLR 2026, arXiv 2506.20803 | 43 executors; AI-idea scores fell more after execution; per-idea differences n.s., per-review human ideas significantly higher | Reserve budget for real pilots | P |
| B06 | AFlow, ICLR 2025, arXiv 2410.10762 | Workflow search with execution feedback | Variant evolution is prior art; offline only | S |
| B07 | Hu, Lu, Clune, ADAS, ICLR 2025 | Automated agent design | Same | S |
| B08 | AI Scientist-v2, arXiv 2504.08066 | A generated paper passed a workshop review threshold | Artifact-to-claim gates; workshop review is weak evidence | S |
| B09 | Lu et al., "Towards end-to-end automation of AI research", Nature 651:914–919 (2026) | Abstract: a generated manuscript passed first-round workshop review | Keep denominators at each selection stage | P |
| B10 | Gottweis et al., "Accelerating scientific discovery with Co-Scientist", Nature 655:487–496 (2026); arXiv 2502.18864 | Lab validation of selected hypotheses; 203-goal Elo and 11-goal blinded comparison (confirmed in arXiv only) | Separate suggestion, receipt, reproduction, external validation | P |
| B11 | Kapoor et al., "AI Agents That Matter", arXiv 2407.01502 | Cost-blind evaluation and weak holdouts favour expensive/overfit agents | Equal budgets, holdouts, repeated-generalist baseline | S |
| B12 | Yao et al., τ-bench, arXiv 2406.12045 | pass^8 < 25% in retail for state-of-the-art function-calling agents (e.g. gpt-4o) | Repeat-run reliability | S |
| B13 | Debenedetti et al., AgentDojo, NeurIPS 2024 D&B, arXiv 2406.13352 | Tool-returned data affects agents; defences limited | Broker, least privilege | S |
| B14 | Debenedetti et al., CaMeL, arXiv 2503.18813 | **77%** of AgentDojo tasks with provable security (84% undefended). Seat 05's memo said 67%; corrected | Separate authority from untrusted data; utility cost is real | S |
| B15 | Peters-Gill et al., "Can CaMeLs Talk?", arXiv 2610.05640 | Single-agent guarantees can fail at agent-to-agent handoff | Proposed obligations queued and tainted | S |
| B16 | Qi et al., "Scaling Multi-Agent Intelligence with Substrate-Centric Coordination" (ScaleMAS), arXiv 2610.16120 | Shared-datastore coordination | Competing design; claim store as substrate | E |
| B17 | ResearchClawBench, arXiv 2606.07591 | 40-task, 10-domain rediscovery benchmark | Rediscovery ≠ original finding | E |
| B18 | Chen et al., ScienceAgentBench, ICLR 2025 | 102 tasks, 44 papers; 32.4% / 34.3% best (3 attempts) | Pin dataset and grader versions | S |
| B19 | Starace et al., PaperBench, ICML 2025 (PMLR 267) | 20 papers; author-co-developed rubrics; fresh-environment reproducer | Clean replay precedent | S |
| B20 | Zheng et al., "Judging LLM-as-a-Judge", NeurIPS 2023, arXiv 2306.05685 | Position, verbosity, self-enhancement bias | ADR-009 | S |
| B21 | Amershi et al., CHI 2019, doi 10.1145/3290605.3300233 | 18 guidelines, 49 participants, 20 products | Efficient correction criterion | S |
| B22 | Buçinca, Malaya, Gajos, Proc. ACM HCI 5(CSCW1), doi 10.1145/3449287 (2021) | Cognitive forcing reduced overreliance (N=199) at a cost to subjective ratings | E6 design | S |
| B23 | Tiwari, Vass, Singh, "Assay: Claims That Decay With the Code", arXiv 2609.36170 | Cone-hash claim staleness, sound and minimal; model-free merge gate | Invalidation is prior art (ADR-012) | P (abstract) |
| B24 | Liu et al., "A Contract-Centered Architecture for Scalable and Manageable Agentic Runtimes", arXiv 2608.27086 | Effect receipts, dedup scope, dependency invalidation; finite conformance only | Effect broker is prior art | P (abstract) |
| B25 | Li et al., "Claim-Centered Research Records for AI-Assisted Theoretical Research", NeurIPS 2026 MATH-AI workshop | Per-claim AND/OR DAG with dependencies and review status | Claim ledger is prior art | P (abstract) |
| B26 | Zhang, Chang, "Component Replacement in LLM Agents: A Critical Scoping Review", arXiv 2609.39989 | Few component-swap records establish benefit with uncertainty | Swap comparisons need paired design | P (abstract) |
| B27 | Doyle, "A truth maintenance system", Artificial Intelligence 12(3):231–272 (1979) | Justification-based retraction | Invalidation lineage | E (via citing papers) |
| B28 | Miller, arXiv 2411.00640; Bowyer et al., arXiv 2503.01747 | Clustered SEs, paired analysis; CLT intervals too narrow on small benchmarks | 11 §5 | U (seat 10 opened) |

V4 §26 B references, all confirmed to exist (seat 12; papers crosscheck #23): Zhu et al., Future Internet 18(6):326 (2026); Bertalanič & Fortuna, Proc. ACM Conf. AI and Agentic Systems (2026), doi 10.1145/3786335.3813137, which tested 7–8B homogeneous models, a scale caveat V4 §1.2 omits; Gao, Yu, Li, J. Superintelligence 1(2):8 (2026); Sun et al., arXiv 2502.14743.

## B. Engineering documentation (checked 2026-12-05)

| ID | Source | Fact used | St. |
|---|---|---|---|
| D01 | Anthropic Python SDK docs | 2 default retries (connection, 408, 409, 429, ≥500, timeouts); `with_options(max_retries=0)`; 10 min timeout; request id | S |
| D02 | OpenAI Python SDK source/README | 2 default retries; idempotency header not sent | S |
| D03 | Claude Agent SDK (github.com/anthropics/claude-agent-sdk-python, docs) | Permission order; `disallowed_tools` semantics; `allowed_tools` ignored under bypassPermissions; PreToolUse hooks | S |
| D04 | LangGraph persistence and interrupts docs | SqliteSaver "for development"; replay re-executes; node restarts on resume | S |
| D05 | Temporal docs; temporalio.testing docs (via defence B) | Activities may execute multiple times; dev server needs `--db-filename`; `start_local()` downloads CLI (defence B, unverified by crosscheck) | S / U |
| D06 | sqlite.org/wal.html | One writer; same host only | S |
| D07 | uv docs | `--optional`, `sync` exact, `--locked`, `--extra` | S |
| D08 | MCP Registry | Preview; metadata only; no security scanning | S |
| D09 | A2A spec v1.0.0 | Agent Card at `/.well-known/agent-card.json` (§8.2) | S |
| D10 | Inspect AI docs | `.eval` logs; `sandbox_agent_bridge`; local sandbox not isolated; custom compose drops `network_mode: none` | S |
| D11 | RO-Crate 1.2; Workflow Run Crate profiles | `ro-crate-metadata.json` | S |
| D12 | in-toto Statement v1; SLSA v1.2 | subject/predicateType/predicate; `https://slsa.dev/provenance/v1` | S |
| D13 | Sigstore bundle; TUF spec | Bundle verification material; roles and expiry | S |
| D14 | Wasmtime security docs | WASI capabilities; CPU unbounded without fuel/epoch | P |
| D15 | OWASP Logging Cheat Sheet | Exclude secrets and sensitive data | S |
| D16 | OTel GenAI semconv (github.com/open-telemetry/semantic-conventions-genai) | Development status; `gen_ai.provider.name` | P |
| D17 | CAMEL Workforce source | CREATE_WORKER among 5 recovery strategies | S |
| D18 | Bazel Skyframe | Dependency tracking and invalidation | S |
| D19 | ACM Artifact Review and Badging v1.1 | Reproduced vs replicated | U (seat 10 opened) |
| D20 | Thinking Machines, "Defeating nondeterminism in LLM inference" | 80 distinct completions in 1,000 temperature-0 samples | U (seat 10 opened) |

## C. Ledger of decisions to evidence

| Decision | Evidence IDs | Uncertainty label |
|---|---|---|
| Single investigator default | B02, B11, Anthropic report (90.2%, ~15× tokens; checked) | Task-dependent; unmeasured on our tasks |
| Effect broker | D01, D02, D05, B24 | No provider lookup known (Q1) |
| Embedded SQLite | D06, D04, D05 | Disagreement preserved |
| R0–R5 | D19, D20, B19 | Integration of existing terms |
| No "independent" label | B20 | Q3 |
| Ideation cap 10 + 2 pilots | B04, B05 | Threshold uncalibrated |
| Flow labels, queued child obligations | B13, B14, B15 | Q9 |
| Invalidation as feature | B23, B27, D18 | Q4 |
| Formats, not registry | D08, D09, D10 | Q5, Q6 |
