# ADR-028 Retrieval: receivers, canonical source identity, pinned extraction, search receipts and gap freshness (H07b, gate G2 part)

- **Context:**
  - ADR-019 added H07b. It covers scholarly APIs (OpenAlex, Crossref, arXiv) and one web search adapter, all through the broker under `public_search` and `read_source` grants. It also covers pinned, versioned text extraction, whose digest every locator depends on, and canonical source identity (T-DR-7).
  - External review C, required change 2 (gate G2), asks that gap claims get "an explicit freshness condition and a corresponding refresh test". Adjudication C adds the test design: insert a decisive source into a versioned corpus, leave prior source bytes unchanged, and use labelled affected and unaffected gap claims.
  - Provider facts, checked 2026-12-07:
    - OpenAlex bills per request from a daily allowance: a search costs $0.001, a list $0.0001 and a singleton $0. A key is passed as the `api_key` query parameter (help.openalex.org, authentication page). A 429 with `reason: daily_budget` means the day's allowance is spent.
    - The Crossref REST API is free. Its polite pool needs a contact email in `mailto`, and without one the public pool allows 1 list request per second.
    - The arXiv API terms allow one request every three seconds, on one connection.
    - The Brave Search API costs $5 per 1,000 requests.
    - Tavily `/search` costs 1 credit at `basic` depth and 2 at `advanced`. Pay-as-you-go credits cost $0.008, and the free plan gives 1,000 credits a month with no card. `include_answer` and `auto_parameters` can change what a call does and costs.
  - The owner chose Tavily for web search (2026-12-07), and asked that the adapter stay swappable and that every search response be cached for exact replay. Brave is kept as a second web-search receiver. Nothing outside the receiver depends on the vendor.

- **Decision:**

  1. **Receivers.** All are broker receivers with retries off, no redirects followed by an HTTP client, and failures classified with the hop counter from ADR-027.

     | Receiver | Effect | Destination | Price per request (max exposure = settlement) |
     |---|---|---|---|
     | `http.fetch` | `read_source` | `public_web` | 0 (cost-free by class) |
     | `openalex.works` | `public_search` | `public_web` | from `prices.yaml` fees: search 1,000 µ$, list 100 µ$, singleton 0 |
     | `crossref.works` | `public_search` | `public_web` | 0 (cost-free by class) |
     | `arxiv.query` | `public_search` | `public_web` | 0 (cost-free by class) |
     | `tavily.search` (default web search) | `public_search` | `public_web` | from `prices.yaml` fees: basic 8,000 µ$, advanced 16,000 µ$ |
     | `brave.web_search` (alternative) | `public_search` | `public_web` | from `prices.yaml` fees: 5,000 µ$ |

     - **Tavily requests** allow only `query`, `limit` (1 to 20), `search_depth` (`basic` or `advanced`), `topic`, `time_range` and `include_raw_content` (`false` or `"text"`). The receiver always sends `include_answer: false` and `auto_parameters: false`, so the price at admission is the price charged. Result text, `raw_content` included, is search output and never a source.

     - **What leaves the process.** Every query string leaves to a public host. That is why the destination is `public_web`. The flow rule (I5) therefore refuses a search whose run data is not permitted to go to `public_web`. A private draft cannot leak into a query unless the person allowed it.
     - **`http.fetch` limits:**
       - It fetches `http` and `https` URLs only. It resolves the host itself and refuses the URL unless every address is global. An IPv6 address that carries an IPv4 address (mapped, 6to4, NAT64, IPv4-compatible) is judged by that IPv4 address. Numeric host forms other than a dotted quad (`2130706433`, `0x7f000001`, `127.1`) are refused outright, as are local names and URLs with user information (review B1).
       - DNS rebinding between the check and the connection is a known gap in v0.1. Closing it needs a connection pinned to the checked address.
       - It follows at most 5 redirects itself, recording each hop. A redirect to a refused address is refused. `usage` keeps the URLs without user information.
       - A 5xx answer, or a failure after a hop, is treated by the broker as for any receiver: UNRESOLVABLE, and the task waits for a human (review m6). A GET has no side effects, so an automatic re-dispatch for side-effect-free reads is safe in principle. It is not built here: it changes broker rules (ADR-023) and belongs with H08, where real pages first arrive.
     - **Effects are bound to receivers (review M2).** Each shipped receiver declares the grant effects it performs: `http.fetch` performs `read_source`, the search receivers `public_search`, the model adapters `model_call`. The broker refuses any other effect, so a grant cannot turn search output into a fetched source.
     - **Request shapes.** Each receiver accepts only its documented request shapes, so a receipt states exactly what was sent (review m5). A DOI in a request must be a DOI with no dot segments (review M1: `../` in a "singleton" DOI reached paid OpenAlex list endpoints at a zero reservation).
       - It caps the body at 25 MB.
       - It records the final URL, status, content type and the redirect chain in `usage`.
     - **Rate limits.** Each receiver class keeps a minimum interval between its requests, shared by every instance in the process: arXiv 3 s, Crossref 1 s without `mailto`, OpenAlex, Tavily and Brave 0.1 s. The sleep function can be injected for tests.
     - **Contact data.** No contact email is sent unless the operator sets `IH_CROSSREF_MAILTO`. Keys come from `OPENALEX_API_KEY`, `TAVILY_API_KEY` and `BRAVE_SEARCH_API_KEY`. A web search without its key is refused before send.
     - **Results.** Search responses are stored as the attempt's response artifact. A parser turns them into result rows: title, canonical id, URL, and for papers the DOI or arXiv id. A search result is never a source. Only a `read_source` fetch, or ingestion, makes a source (I3, T-EV-1 unchanged).

  2. **Canonical identity (T-DR-7).** `canonical_id(identifier)` returns exactly one of:
     - `doi:<lowercased DOI>`. It accepts `doi:`, `https://doi.org/` and `dx.doi.org` forms, and decodes percent-encoding.
     - `arxiv:<id>`, with the version dropped. It accepts `arXiv:`, `/abs/` and `/pdf/` URLs, and DOI `10.48550/arXiv.<id>`. The version is kept as the edition.
     - `url:<normalized URL>`:
       - the scheme is folded to https;
       - the host is lowercased with any leading `www.` removed;
       - default ports and the fragment are dropped;
       - `utm_*`, `fbclid` and `gclid` parameters are removed, and the remaining query parameters are sorted;
       - a trailing slash is dropped, except on the root.
     - `sha256:<digest>` for content without an identifier.

     The ledger keeps one source record per canonical id within a run. A second registration adds the retrieving lane to `retrieved_by` and stores nothing new. Two lanes retrieving the same work therefore count as one source, never as corroboration. Two cases need a rule:
     - A work named in the input (unverified) and fetched later: the record takes the fetch's bytes and proof in place.
     - Two verified retrievals with different bytes (an HTML landing page and the PDF under one DOI): the first bytes are kept, and the event says so (`kept_first_bytes`). A caller that needs the other form must register it under its own identifier. This is a known v0.1 limit.
     - A merge that would hand a lane another edition than the one it states (`edition` or `requested_edition` differs) is refused, because the edition check would otherwise pass on the wrong bytes (review M4). An upgrade in place takes the retrieval's identifier and edition.
     - A failed retrieval does not add its lane to a verified record (review m8).
     - **Identity comes from the fetch (review M3).** For `http.fetch`, the identifier given at registration must have the canonical id of the URL requested or the URL finally served. A DOI fetched through `doi.org` keeps the DOI.
     - An identifier that is not a DOI, arXiv id or URL (a local path) falls back to the content digest, or to no canonical id for an unretrieved source.

  3. **Pinned extraction.**
     - An extractor is a first-party package, `agentigence/extract-text`, with a manifest and a digest computed like a checker's: manifest plus module bytes, plus the versions of the libraries it uses and of Python (the HTML parser and codecs are in the standard library; review m9). A charset the server declares is used only when it is a real text encoding; `unicode_escape`, `punycode`, `idna` and `utf-7` fall back to UTF-8. Any failure on malformed input is an extraction error, never another exception.
     - It turns stored source bytes into UTF-8 text by media type:
       - `text/plain` and `text/markdown`: decoded, with newlines normalised;
       - `text/html`: a deterministic standard-library parser that drops `script` and `style` and emits a block-level newline;
       - `application/pdf`: `pypdf`, text in page order, pages separated by form feeds.
     - The extracted text is stored as an artifact and registered as a **derived source**:
       - `retrieval_kind = "extraction"`;
       - `retrieval_ref` names the parent source;
       - `extractor_id` and `extractor_digest` are recorded;
       - `content_digest` and `retrieval_digest` are the text digest;
       - its canonical id is `extract:<first 16 hex digits of the extractor digest>:<parent canonical id>`, a prefix no identifier can produce (review m7). Extracting the same parent twice with the same extractor returns the same derived source.
     - Locators point into the derived source with the existing byte and line ranges.
     - **ADR-024 amendment, R1 for a derived source.** All of these must hold:
       1. the parent source is verified;
       2. the controller wrote an extraction record whose digest is in the first-party allowlist;
       3. the extraction reproduces when re-run on the parent's stored bytes. The controller re-runs it once when registering the source, and records the result.
       4. the claim's `depends_on` holds the parent's content digest, the text digest, and the extractor package digest.

       R2 is unchanged: the locator check runs on the text bytes.

  4. **Search receipts.** Every settled search attempt can become a receipt, stored as an artifact (`search-receipt.v1`). A receipt records:
     - the receiver, and the query as sent (its normalized text, and the digest of its request);
     - the corpus. This is the receiver name plus a corpus version when the provider reports one. Otherwise it is the retrieval date.
     - `searched_at`, the result count, and the sorted canonical ids of the results;
     - the attempt id.

     The controller checks the request bytes against the attempt's request digest before it writes a receipt. Receipts also go in a `search_receipts` table, which triggers keep immutable. `searched_at` is the recording time when the response came from a recording (§6), so a replayed search keeps its original date.

     A negative search is a receipt whose results the investigator found irrelevant to the gap. That judgement is a claim, not a property of the receipt.

  5. **Gap claims and freshness (G2).**
     - A gap claim is a claim whose `depends_on` includes one or more receipts (`kind: "artifact"`, `ref: "search_receipt:<id>"`).
     - It is **fresh** at time *t* only if every receipt it depends on satisfies both conditions:
       1. *t − searched_at* ≤ `max_receipt_age_days`, which `brief.v1` and `dossier.v1` set to 30.
       2. No later receipt for the same receiver and query key in the run's ledger has returned a canonical id absent from the receipt it depends on, unless that id has been dispositioned. A disposition is a claim or a recorded human note saying the work is irrelevant or already covered.
     - Refresh has two steps. The workflow re-runs the queries through the broker and records new receipts. Then `Ledger.refresh_gaps(run_id, now, max_age_days)` evaluates every current gap claim:
       - if condition 2 fails, the claim becomes `stale` with an open controller objection naming `new_evidence_unreviewed` and the new ids;
       - if a receipt only aged out, the claim becomes `stale` with `receipt_expired`;
       - a dependency on a receipt that is not in the run at that digest gives `receipt_unknown`;
       - every other gap claim keeps its status.
     - The query key is the receiver, the normalized query text (case-folded, spaces collapsed) and every other parameter with the receiver's defaults filled in, except `limit` (review m4). A larger later search is the same query, and what it adds counts as new evidence.
     - Times must carry a zone; a naive time is refused (review m3).
     - The objection kind is `omission`, from the existing enum in `objection.schema.json`; the reason is the first words of the statement. No schema change was needed.
     - `max_age_days` defaults to 30 in code. H08 puts it in `brief.v1` and `dossier.v1` when it wires the brief workflow; until then the caller passes it.
     - A work counts as dispositioned when a human recorded a note for it (`Ledger.disposition`, `human:` actors only), or when a current claim cites a source with that canonical id. The second rule is generous: any citing claim counts, whatever it says about the work.
     - Refresh never deletes or rewrites earlier receipts or source bytes.
     - The gate maps a stale gap claim to STALE, so it is not rendered as current (ADR-025).
     - **Refresh test (adjudication C).** A versioned mock corpus is used.
       1. Two gap claims rest on different queries, and each is labelled affected or unaffected in advance.
       2. A decisive source is inserted that matches only the affected query, and prior source bytes are left unchanged.
       3. The test passes when refresh marks exactly the affected claim stale and leaves the unaffected one current, every earlier source digest is unchanged, and the cost of the refresh is recorded.
       4. The comparison with a full re-search (missed stale claims, needless reopenings, cost) belongs to E3 (H11), not here.

  6. **Record and replay (owner requirement, 2026-12-07).**
     - A `Recording` is a directory of content-addressed response bodies and an append-only `index.jsonl`. Each line holds the receiver, the request as a canonical JSON object (the query and every parameter), its digest, the recording time, the status, the body digest, the reported usage and the fee.
     - `RecordingReceiver` wraps a live retrieval receiver and records each outcome before the broker sees it: responses, and `NotSent` and `Uncertain` outcomes, which replay raises again (review m10). Model adapters cannot be wrapped, so prompts never leave the artifact store this way. Live search receivers are built with `search_receiver(make, recording)`, which has no unrecorded form. H08 wires the CLI through it. Keys never reach the index, because receivers read them from the environment and they are not part of the request object.
     - `ReplayReceiver` has the live receiver's name and destination, so the same grants apply. It serves recorded responses for each request digest in recorded order, at zero cost. A request with nothing left to serve is `NotSent`, so a replay never reaches the network. A body that does not match its digest, or a damaged index line, raises `RecordingError`.

  7. **Price table.** A `fees` section, priced per request or per use, sits beside the token prices, with the same date and source rules. Unknown fees refuse the call (ADR-027 §6).

  8. **Schema v4.**
     - `sources` gains `canonical_id`, `retrieved_by_json`, `extractor_id` and `extractor_digest`. `retrieval_kind` may be `extraction`.
     - A unique index on (`run_id`, `canonical_id`) enforces one record per work per run.
     - New tables `search_receipts` (immutable) and `search_dispositions` (never deleted).
     - There is no migration from v3; pre-release databases are recreated.

- **Consequences:**
  - Gate G2 is met for gap freshness. Invalidation (H09) and export classes (H10-slim) are still open.
  - The brief workflow (H08) can now fetch sources named in a draft and check locators inside HTML and PDF documents.
  - `pypdf` becomes a runtime dependency, pinned in the lock file. Its version is part of the extractor digest, so a `pypdf` upgrade changes every PDF-derived locator's dependency. That is intended: H09 invalidation will make them stale.
  - Open from the review, kept deliberately: DNS rebinding (§1); a fetch timeout per read rather than in total; extraction runs twice inside the write transaction, which holds the lock for seconds on a large PDF; `searched_at` mixes the recording's wall clock with the controller clock, and an edited recording can postdate a receipt; `FirstPartyReceiver` is a convention, not a boundary. Each is listed in docs/reviews/2026-12-07-H07b-review.md with the handoff that should close it.
  - The freshness rule is a policy, not a measured optimum. E3 measures whether 30 days and refresh-on-demand miss stale gap claims.
- **Status:** Proposed 2026-12-07 (H07b). Amends ADR-024 §2 (R1 for derived sources). Tavily is the web-search vendor (owner, 2026-12-07).
