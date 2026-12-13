# Agent memory frameworks, as of December 2026

Scope: how each framework writes, stores, retrieves, updates, expires and deletes memory, judged against the procurement as-of agent.
Confidence tags: [doc] read on official docs or paper this session; [search] seen only in search snippets or third-party pages; [prior] from background knowledge, not re-checked in 2026.
Several fetches timed out or returned thin pages (Letta docs, Graphiti temporal-model page, A-MEM benchmark numbers).
Version numbers for most projects are NOT confirmed for Dec 2026.

## 1. Bottom line for our constraints

Our task is a deterministic, as-of, leak-free, exact-hash-graded query over ~3,000 docs and ~1,200 questions on JSONL logs.
No surveyed framework fits as the core store.
Every one puts an LLM in the write path (non-deterministic extraction), and none treats "never enter the trace or model input" as a guarantee.
Only Graphiti/Zep has the right data model (valid time plus ingestion time), but its invalidation is LLM-decided and "invalidated, not deleted" is the opposite of our retraction rule.

Recommendation:
- Build the memory layer ourselves: an in-process event-sourced store keyed by (org, room), with bi-temporal rows.
  Filter by `recorded_at <= T` and `effective <= T`, apply revocation and withdrawal as visibility predicates, then pass only the surviving rows to Haiku.
- Use Graphiti's field semantics (valid_at / invalid_at / created_at / expired_at) as the schema pattern, not the library.
- Take from LangGraph the idea of a namespace tuple as a mandatory key prefix (org, room), and from Mem0 the idempotency-by-key idea only as a pattern; build both ourselves.
- Reminder dedup: a primary key on (org, task_id), upsert with ignore-on-conflict. No framework offers this natively.
- Use an LLM only at answer time, on already-filtered rows. Frameworks that extract with an LLM at ingest would break hash-match determinism.

## 2. Comparison table (dense)

| Framework | Write path | Store | Retrieval | Update | Expire | Delete | Bi-temporal | Tenancy | Idempotent / deterministic | Licence, maturity | Fit (1-5) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Letta (MemGPT) | Agent calls memory tools itself (core_memory_*, archival_memory_insert); sleep-time agent edits blocks async | Core blocks in prompt; recall = message history; archival = vector passages; Postgres/SQLite | Core always in context; archival_memory_search, conversation_search | Agent rewrites blocks; LLM decides | None built-in [search] | Agent or API deletes passages/blocks; message history persists | No. Message timestamps only | Per-agent state; org/project scoping on Letta Cloud; self-host is app-enforced [prior] | No. LLM-driven, non-deterministic | Apache-2.0 [prior]; 2026 pivot to Letta Code with git-backed MemFS [search] | 1 |
| Mem0 / Mem0g | LLM extracts facts. Old algorithm: ADD/UPDATE/DELETE/NOOP LLM call. April 2026 algorithm: single-pass ADD-only [search] | Vector store (+ graph in Mem0g, + entity links) | Semantic + BM25 + entity match, fused [search] | ADD-only in new algorithm; update by id; immutable flag | `expiration_date` (YYYY-MM-DD, date granularity); expired hidden from search/get_all, still fetchable by ID [doc] | delete, batch_delete (1000), delete_all by filter [doc] | No. Single timestamp; no valid-time | user_id, agent_id, app_id, run_id filters [doc]; filter-based, not enforced boundary | No. infer=True is LLM; infer=False can duplicate [doc]; async PENDING events [doc] | Apache-2.0 [prior]; very popular (~60k stars claimed [search]) | 1 |
| Zep / Graphiti | LLM does entity extraction, resolution, fact extraction, fact resolution, temporal extraction, community summaries (6 LLM stages) [doc, paper] | Neo4j / FalkorDB / Neptune / embedded [doc]; episodes, entities, edges, communities | Cosine + BM25 + BFS in parallel, reranked (RRF, MMR, cross-encoder) [doc] | New contradicting edge sets old edge's invalid_at (LLM compares) [doc] | Invalidation, not deletion; expired_at marks supersession | Old facts "invalidated, not deleted" [doc]. remove_episode exists but its semantics are unconfirmed in official docs [search] | Yes (see section 3) | group_id namespace; docs say it is not access control, app must authorise [doc] | No. LLM dedup and invalidation; add_episode_bulk skips invalidation [search] | Apache-2.0 [doc]; ~33.5k stars [doc]; Zep Community Edition deprecated Apr 2025 [search]; semver 1.0+ [doc] | 3 as design reference; 1 as dependency |
| A-MEM | LLM builds a note (keywords, tags, context), links to neighbours, may evolve old notes | In-memory notes + embeddings (Chroma) [prior] | Embedding similarity + linked-note expansion | Memory evolution rewrites existing notes via LLM | None | None documented | No | None; research code | No. LLM at write and rewrite | Research code; NeurIPS 2025 [search]; also shipped in AIOS [search] | 1 |
| LangGraph checkpointer + Store | Developer code writes. Checkpointer snapshots state per super-step; Store is KV with optional embedding index | Postgres / SQLite / in-memory [doc] | Checkpointer: by thread_id / checkpoint_id. Store: get by key, search by namespace prefix, optional semantic | put overwrites key; checkpoints are append-only history | Store TTL with `refresh_on_read` and sweeper (default 5 min) [search]; thread TTL on LangGraph Server [search] | `delete_thread`, `prune` (keep_latest / delete) [search]; store delete by key | Time travel over checkpoints (replay by checkpoint id), but that is execution time, not fact valid time [prior] | Namespace tuples e.g. (org, user); thread_id; app must enforce [doc] | Yes for checkpointer and store: no LLM in write path. Deterministic | MIT [prior]; mature, widely deployed | 3 as plumbing |
| LangMem | LLM memory manager extracts, upserts, deletes in a Store (background or hot path) [search] | LangGraph BaseStore (Postgres in prod) [search] | Store search with namespace | LLM-driven upsert / delete | Inherits Store TTL | LLM or explicit delete via store | No | Namespace templates, e.g. per user [search] | No. LLM in write path | MIT [prior]; LangChain-maintained, slow-moving [prior] | 1 |
| Cognee | `remember` / `cognify` pipeline: LLM extracts entities, builds graph + vectors; ECL (extract, cognify, load) [search] | Graph + vector; v1.0 can run all on Postgres [search] | `recall` with auto-routing across strategies [search] | `improve` enriches, applies feedback [search] | None documented | `forget` removes item or dataset [search] | No native valid-time [prior] | ENABLE_BACKEND_ACCESS_CONTROL: per-user, per-tenant datasets with permissions [search] | No. LLM extraction | Apache-2.0 [prior]; 1.x, active [search] | 2 |
| MemOS (MemTensor) | MemCube (content + provenance + version metadata) with plaintext, activation, parametric memory; MemScheduler; LLM extraction | Tree/graph plus vector; MemCube per user [paper] | Scheduler-driven retrieval | Versioned MemCubes | Lifecycle states in paper | API delete; unverified | Provenance and versioning metadata, not a valid-time model | MemCube per user/cube id | No. LLM | Apache-2.0 [prior]; v2.0 "Stardust" Dec 2025 [search]; OpenClaw plugin 2026 [search] | 1 |
| MemoryOS (BAI-LAB) | Short, mid, long-term tiers; LLM summarises and promotes by heat | Files / vector | Tiered retrieval | Heat-based promotion | Heat decay | Unverified | No | Per user_id | No | Apache-2.0 [prior]; no 2026 entries found [search] | 1 |

Fit scale: 5 = drop-in, 1 = unusable as is. Nothing scores above 3 even as a component.

## 3. Bi-temporal support and "true at T as known at T"

- Only Graphiti/Zep models both axes [doc, paper].
  - Event timeline T: `valid_at`, `invalid_at` (when the fact held in the world).
  - Ingestion timeline T': `created_at`, `expired_at` (when the system learned it and when it superseded it).
  - `reference_time` on `add_episode` becomes `valid_at` for extracted edges [search].
  - Invalidation: an LLM compares a new edge to semantically related old edges; on contradiction with overlapping validity, old `invalid_at` is set to new `valid_at` [paper].
- "True at T as known at T" needs a filter `valid_at <= T < invalid_at` AND `created_at <= T < expired_at` (or expired_at null).
  The data supports this.
  A search-filter pattern `SearchFilters(valid_time=...)` was seen in a snippet only [search, unverified]; I could not confirm a documented API for the ingestion-time half.
  Expect to write the filter yourself in Cypher over edges.
- Caveats that break our use:
  - Dates come from LLM temporal extraction, so they can be wrong or vary between runs.
  - Retroactive episodes (a doc recorded at `at` = 10:00 but effective from 09:00) are handled by LLM contradiction logic, not by rule.
  - `add_episode_bulk` does no invalidation [search].
  - Invalidated edges stay in the graph and are retrievable by default only if the query filter omits them; a missing filter leaks.
- Mem0 (single timestamp, `expiration_date` at date granularity), Letta, A-MEM, LangMem, Cognee, MemOS, MemoryOS: no valid-time axis.
- LangGraph checkpoint history gives "state as of checkpoint N" (ingestion-like order), not event time.
  With a custom store you can add both timestamps yourself; that is what we should do.
- Our data already carries `at` (recorded) and `effective`, which map one-to-one to Graphiti's `created_at` and `valid_at`.
  The real work is the visibility rule (revocation and withdrawal as of T), which no framework supplies.

## 4. Retraction, deletion, leakage

| Framework | Retracted fact | Can it reach a later prompt? |
|---|---|---|
| Graphiti/Zep | Edge invalidated, kept. Episodes can be removed (remove_episode; semantics unverified) | Yes, if search lacks a validity filter or if node summaries and community summaries (LLM-written, aggregate text) retain the retracted content. Derived summaries are the main leak path |
| Mem0 | Hard delete by id/filter [doc]; `expiration_date` hides but keeps, and get-by-id still returns it [doc] | Derived memories extracted from the withdrawn source remain unless also deleted; no provenance cascade |
| Letta | Delete passage/block; raw message history and any agent-written core block text persist | Yes: sleep-time agent may already have folded the fact into a core block, and recall memory keeps the original message |
| LangGraph | Delete thread/checkpoint; Store delete by key | Checkpoints store full state history; unpruned older checkpoints retain it. Time travel replays it |
| LangMem | LLM-decided delete | Not guaranteed; model may skip the delete |
| Cognee | `forget` by item or dataset [search] | Derived graph nodes and chunks may persist; cascade not verified |
| A-MEM | No delete path; evolution rewrites neighbours | Yes, absorbed into linked notes |
| MemOS / MemoryOS | Unverified | Unknown |

Key point: all LLM-derived memory is a lossy copy.
Deleting the source does not delete what the LLM already distilled from it.
For "never in the answer, trace or model input" the only safe design is filter-at-read over immutable raw events, with no derived stores.
The Dec 2026 survey paper (arXiv 2604.01707) states that deletion is not evaluated by any of the ten methods it compares [doc].

## 5. Write-path determinism and idempotency

- No LLM in write path: LangGraph checkpointer and Store (developer code); Mem0 with `infer=False`.
- LLM in write path: Graphiti/Zep (6 stages [paper]), Mem0 default, Letta, LangMem, A-MEM, Cognee, MemOS, MemoryOS.
- Dedup:
  - Graphiti: embedding + full-text candidates then LLM judgment for entities and facts [paper]; `identity_properties` matching on Neo4j/FalkorDB is mentioned in the repo page but I could not verify it [doc, uncertain].
  - Mem0: old algorithm LLM-chosen NOOP/UPDATE; new algorithm ADD-only, so replays append duplicates [search]; `infer=False` duplicates warned in docs [doc].
  - LangGraph Store: same namespace+key overwrites, so it is idempotent by construction.
  - Others: similarity-based or none.
- Replayed events:
  - None offers event-ID idempotency (dedup by source event id).
  - Our rule (one reminder per org+task) needs a unique key; LangGraph Store keyed on (org, task_id) does it; so does SQLite `INSERT OR IGNORE`.
- Temperature 0 does not make hosted-LLM extraction byte-stable, so hash-matched fields cannot depend on extracted text.

## 6. Multi-tenancy

- Graphiti: `group_id` on nodes and edges; `search(group_ids=[...])`; docs state it is NOT access control and apps must authorise each id from authenticated state [doc]. Reference MCP server has no authentication [doc]. Shared-graph entity resolution across groups is avoided by group scoping, but one misplaced id leaks.
- Mem0: user_id / agent_id / app_id / run_id filters [doc]; OSS is filter-level; hosted adds org/project [prior].
- Letta: agent-scoped; shared blocks possible [prior]; multi-tenant is app responsibility.
- LangGraph: namespace tuples (org, room, ...) and thread_id; strictly by convention [doc].
- Cognee: built-in user/tenant/dataset permissions when ENABLE_BACKEND_ACCESS_CONTROL is on; separate DB per dataset [search; the per-dataset database detail is from [prior]].
- Our case: isolation key is (org, room).
  Make it a physical partition (one dict or one table partition per key) so a missed filter returns nothing instead of leaking.

## 7. Published performance, cost and disputes

Treat all as vendor-reported; backbones, judges and prompts differ.

- MemGPT paper (2310.08560, 2023): Deep Memory Retrieval benchmark; old [prior].
- Zep paper (2501.13956) [doc]: DMR 94.8% (gpt-4-turbo) vs MemGPT 93.4%; LongMemEval 71.2% (gpt-4o) vs 60.2% full-context, 63.8% vs 55.4% (gpt-4o-mini); latency 31.3 s to 3.20 s, context 115k to 1.6k tokens. Authors note DMR is weak.
- Mem0 paper (2504.19413) [doc]: +26% relative LLM-judge vs OpenAI memory; 91% lower p95 latency and >90% lower tokens vs full context; Mem0g about +2% over Mem0. Paper reported Zep at 65.99% J on LoCoMo; Mem0g 68.44% [via Zep's post].
- Zep rebuttal (blog, 2025) [doc]:
  - Corrected Zep LoCoMo J = 75.14% (+/-0.17) vs Mem0g 68.44%.
  - Zep p95 search 0.632 s vs 0.778 s in Mem0's paper (Mem0 ran searches sequentially); Mem0 base 0.200 s.
  - Mem0's harness: both speakers as user role, timestamps appended to text instead of `created_at`, sequential searches.
  - LoCoMo conversations are 16-26k tokens, and full-context (~73%) beats Mem0's best (~68%); no knowledge-update questions; category 5 excluded.
  - The post's own summary figure (24% gap) conflicts with its body (10%).
  - Zep prefers LongMemEval.
- Mem0 April 2026 algorithm (vendor research page) [search]: LoCoMo 71.4 to 92.5 and LongMemEval 67.8 to 94.4 at about 6.8-7k tokens/query; BEAM 64.1 (1M) and 48.6 (10M). Hosted platform has proprietary optimisations. GitHub mirrors quote different numbers (91.6-93.4).
  Mem0 pages cite Zep at about 80% (up to 83%); also vendor-reported.
- Independent evidence:
  - arXiv 2604.01707 (unified reimplementation of ten methods on LoCoMo and LongMemEval, Qwen2.5 backbones) [doc]: MemOS led LoCoMo F1 (37.05 at 7B, 42.79 at 72B); MemTree led LongMemEval at 7B; MemoryOS best accuracy per cost; Zep could not finish LongMemEval in two days; knowledge-update accuracy drops as memory grows; deletion untested. All are reimplementations, F1 and BLEU only.
  - Penfield Labs audit of LoCoMo [search, self-interested]: 6.4% of the answer key wrong (99 of 1,540), judge accepts up to ~63% of intentionally vague wrong answers; cites unreproducible results in Mem0 (#3944), Zep (zep-papers #5) and EverMemOS (#73).
  - LazyMem (arXiv 2607.22690) [search]: human re-audit found 19 gold-answer errors and judge noise skewed to false negatives (293 of 294 flips). This contradicts Penfield's leniency direction.
- Newcomers' claims [search, vendor-reported]: Hindsight (arXiv 2512.12818) 89.0% LongMemEval-S with OSS-120B, 91.4% with Gemini-3 Pro; Supermemory 81.6-84.6%; MIRIX-2.0 72.6% on a 300-question subset; Memobase 75.78% LoCoMo.
- Cost shape: extraction-heavy systems (Graphiti: about 6 LLM calls per episode) pay at ingest; Mem0 new algorithm one call per add. For 3,000 docs that is trivial in dollars but adds hours of wall time at default concurrency (Graphiti `max_coroutines` default 20 [doc]) and run-to-run drift. Query-time retrieval is sub-second to a few seconds in vendor numbers.
- No benchmark tests our scenario (as-of visibility, revocation, replay). LongMemEval's temporal and knowledge-update categories are the nearest.

## 8. Notable newcomers (2025-2026)

- Hindsight (retain / recall / reflect; arXiv 2512.12818): strong LongMemEval claim, vendor-reported. [search]
- Supermemory: hosted memory API; scores differ across published tables. [search]
- MIRIX (multi-agent, six memory types; 2.0 adds graph and "dream"). [search]
- Memobase: profile-style user memory. [search]
- EverMemOS, MemTree, MemoChat, MemoryBank (benchmarked in 2604.01707). [search]
- Letta Code and MemFS (March 2026): memory as git-backed markdown files edited with bash. This is the closest to our need in spirit (versioned, diffable files), but the agent edits it, so it is non-deterministic. [search]
- Mem0 plugin and MCP ecosystems; MemOS OpenClaw plugin (2026). [search]
- Not checked: Memori, Atomic Memory, Gralkor (Graphiti wrapper).

## 9. Fit rating against our constraints

| Constraint | Best available | Gap |
|---|---|---|
| As-of visibility at T (both axes) | Graphiti fields | LLM-derived dates; no revocation predicate |
| Withdrawn / revoked never in answer, trace, or input | None | Needs filter-at-read plus no derived summaries |
| Future records excluded | Graphiti (with filter), custom | Must be enforced per query |
| Idempotent replay, one reminder per (org, task) | LangGraph Store key, DB unique key | Not a feature of any memory framework |
| Org and room isolation | Cognee (permissions), LangGraph namespaces | Convention-based everywhere else |
| Determinism for hash match | Developer-written store only | All LLM-extraction systems fail |
| Cost and latency at 3k docs / 1.2k questions | Any | Not a differentiator |
| Maturity | LangGraph, Mem0, Graphiti, Letta | Maturity does not address the rules above |

Overall: use none as the system of record.
Optional use: Graphiti only as an offline experiment for fuzzy retrieval over visible text, after the filter has run; not worth the added non-determinism.

## 10. Open items to verify

- Graphiti: exact `remove_episode` behaviour, ingestion-time filter API, and the current release number (the repo page fetched showed none).
- Mem0: whether `timestamp` exists on add (page fetched did not mention it) and what changed in mem0ai 2.0.0.
- Letta current docs (fetch timed out), Cognee 1.x stable release, A-MEM benchmark figures, MemOS delete semantics.
- Licences marked [prior] were not re-checked.

## Sources

- Zep paper: https://arxiv.org/html/2501.13956
- Mem0 paper: https://arxiv.org/abs/2504.19413
- Zep rebuttal: https://www.getzep.com/blog/lies-damn-lies-statistics-is-mem0-really-sota-in-agent-memory/
- Graphiti repo: https://github.com/getzep/graphiti ; namespacing: https://help.getzep.com/graphiti/graphiti/graph-namespacing ; docs mirror: https://mintlify.com/getzep/graphiti/concepts/temporal-model
- Mem0 docs: https://docs.mem0.ai/core-concepts/memory-operations/add , .../delete ; research page: https://mem0.ai/research
- Unified reimplementation study: https://arxiv.org/html/2604.01707v2
- LoCoMo audit: https://dev.to/penfieldlabs/we-audited-locomo-64-of-the-answer-key-is-wrong-and-the-judge-accepts-up-to-63-of-intentionally-33lg ; LazyMem: https://arxiv.org/pdf/2607.22690
- Hindsight: https://arxiv.org/pdf/2512.12818 ; MIRIX-2.0: https://arxiv.org/pdf/2611.12068
- A-MEM: https://arxiv.org/abs/2502.12110
- LangGraph persistence: https://docs.langchain.com/oss/python/langgraph/persistence ; store TTL: https://reference.langchain.com/python/langgraph.store/base/TTLConfig ; LangMem: https://www.langchain.com/blog/langmem-sdk-launch
- Letta: https://docs.letta.com/guides/agents/architectures/memgpt ; https://www.letta.com/blog/agent-memory
- MemOS: https://github.com/MemTensor/MemOS ; paper https://arxiv.org/pdf/2507.03724
