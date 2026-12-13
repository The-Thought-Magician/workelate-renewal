# Agent memory: benchmarks and failure modes (as of 2026-12-13)

Scope: input for a Haiku-class procurement agent that answers "as of T" from event logs, with exact-hash grading.
Evidence grade: P = peer-reviewed or arXiv paper I read the abstract or body of; V = vendor self-report; S = search snippet only, not verified; I = my inference.
Limits: I read abstracts or partial bodies, not every table. I found no benchmark that tests Haiku-class models on as-of or time-zone reasoning. No DMR numbers found.

## Bottom line
1. Memory frameworks do not reliably beat putting the full relevant records in context. On independent tests the full-context baseline wins on accuracy; memory wins on cost and latency after roughly 10 turns. [P, Mem0 vs long context]
2. Vendor leaderboards (90%+ on LongMemEval) are not comparable to each other: different answer models, judges, retrieval depth, and subsets. [V]
3. Weakest areas across all systems: temporal reasoning, knowledge updates/supersession, selective forgetting, and dependency propagation. These are exactly this task's core.
4. For exact-match JSON, the evidence points one way: filter by time and tenant in deterministic code, compute dates and bounds in code, let the LLM only select/explain with citations. (I = my inference; the supporting studies are below.)

## 1. Benchmarks and numbers

### LongMemEval (Wu et al., ICLR 2025, arXiv 2410.10813) [P]
- 500 questions, 5 abilities: information extraction, multi-session reasoning, temporal reasoning, knowledge update, abstention. S ~115k tokens, M ~500 sessions.
- Oracle (only evidence sessions) vs full history S: GPT-4o 87.0 -> 60.6; Llama 3.1 70B 74.4 -> 33.4; Llama 3.1 8B 71.0 -> 45.4; Phi-3.5 mini 66.0 -> 34.2. Lesson: retrieval of the right records is the bottleneck; small models degrade worst with long noise.
- Commercial assistants (97-question subset): ChatGPT GPT-4o 57.7, GPT-4o-mini 71.1, Coze GPT-4o 33.0 vs offline reading 91.8.
- Time-aware query expansion helped only when a strong LLM extracted the time range; Llama 3.1 8B "often hallucinates or misses temporal cues". Direct warning for small models.
- Per-category numbers (Zep blog, V, Jan 2025): temporal reasoning, GPT-4o-mini full-context 36.5 vs Zep 54.1; GPT-4o 45.1 vs 62.4. Overall GPT-4o full-context 60.2 vs Zep 71.2; 4o-mini 55.4 vs 63.8. Temporal reasoning is the lowest category for full context.

### Later LongMemEval claims (all V or unverified)
- Mem0 (own April 2026 algorithm): LongMemEval 94.4, LoCoMo 92.5, BEAM-1M 64.1, BEAM-10M 48.6. [V, S]
- Supermemory: 94.0 LongMemEval-S; its page also says full context 60.2; a separate May 2026 report claims 100% on knowledge updates with a different metric (Recall@20). [V, S]
- Mastra Observational Memory 94.87 with GPT-5-mini, from a Chinese aggregator. [S, unconfirmed]
- Engram (arXiv 2606.09900, open source, neutral harness with official judge): lean 9.6k-token bi-temporal retrieval 83.6 vs full-context 73.2 at 79k tokens, McNemar p<1e-6. Ablation: facts alone lose recall; facts plus retrieved chunks recover it. Features "as-of" filter and supersession chains. [P, preprint]
- Zep reproduction dispute: Zep reported 94.7 LoCoMo, a third party measured 75.1. [S via Mem0-hosted page; both sides are competitors]
- Takeaway: same benchmark, same year, 49 to 94 depending on who ran it.

### Independent head-to-head: memory vs long context (Bricks Technology, arXiv 2603.04814, Mar 2026) [P]
| Dataset | Mem0 | GPT-5-mini full context | GPT-OSS-120B full context |
|---|---|---|---|
| LoCoMo | 57.7 | 92.9 | 81.7 |
| LongMemEval | 49.0 | 82.4 | 48.2 |
| PersonaMem v2 | 62.5 | 69.8 | 60.5 |
- Write cost for Mem0 extraction about $0.0435 per 100k-token conversation; read about $0.0013 vs $0.029 per long-context query. With a 90% cache discount, memory becomes cheaper after about 10 turns at 100k tokens. Assumed a fixed discount.
- Caveats: one memory system, GPT-5-mini judge (same-family bias), no per-category split, static ingestion.
- Mem0's own paper (arXiv 2504.19413) claims 91% lower p95 latency and >90% token saving vs full context, and reports no full-context accuracy comparison in the abstract. [V]

### MemoryAgentBench (Hu, Wang, McAuley; ICLR 2026, arXiv 2507.05257v3) [P]
Four competencies: accurate retrieval (AR), test-time learning (TTL), long-range understanding (LRU), selective forgetting / conflict resolution (SF). Overall scores:
- Long context: GPT-4o 48.8, GPT-4o-mini 42.2, GPT-4.1-mini 46.9, Gemini-2.0-Flash 42.4, Claude-3.7-Sonnet 49.6 (TTL 53.9, LRU 62.2).
- RAG: BM25 41.5, HippoRAG-v2 41.6, text-embed-3-large 38.0, GraphRAG 23.4.
- Memory agents: Mem0 21.1, Cognee 20.6, Zep 24.0, MemGPT 28.3, MIRIX 26.2, Self-RAG 18.7.
- SF (forgetting/conflict) is weak everywhere: long-context 16.5-32.5; Mem0 10.0; Zep 5.0; multi-hop conflict at most about 7% for every method.
- Reading: commercial memory layers lose to plain long context here; RAG wins only on AR. Models are older (2025); GPT-5/Claude 4+ numbers not in the paper.

### BEAM (Tavakoli et al., ICLR 2026, arXiv 2510.27246) [P for design; numbers S]
- 100 conversations, 128K to 10M tokens, 2000 questions, 10 abilities. Finding: even 1M-context models, with or without RAG, degrade as dialogue grows. LIGHT (episodic index + working memory + scratchpad) improves 3.5-12.7% over best baseline. Vendor BEAM numbers (Mem0 64.1 at 1M) are V.
- Relevance here: our daily event log is small; the 128K tier is more representative than 10M.

### LoCoMo and its audit [P-ish, competitor-adjacent]
- Penfield Labs / dial481 audit: 99 of 1,540 answer keys score-corrupting wrong (6.4%), ceiling about 93.6%; the gpt-4o-mini judge accepted 62.8% of deliberately wrong but topical answers. Vendors disagree on whether to score 1,986 or 1,540 questions. Treat any LoCoMo number above about 90 as saturated or noisy.
- LoCoMo-Plus (arXiv 2602.10715) is a harder extension; not checked.

### MemBench, DMR
- DMR (Deep Memory Retrieval, MSC-derived, used by MemGPT/Zep): no current numbers found; ROMEM (EMNLP 2026, arXiv 2604.11544) still uses DMR-MSC. Considered easy and saturated (I; unverified).
- MemBench: I did not find a reliable source; not reported.

### 2026 benchmarks on stale facts, updates and forgetting (most relevant)
- STALE (arXiv 2605.06527, May 2026) [P]: 400 scenarios, 1,200 queries, contexts to 150K; implicit conflicts where a later observation invalidates an earlier one. Best model 55.2% overall. Models accept stale premises in the question and fail to propagate a change to related facts.
- MEME (arXiv 2605.12477) [P]: six tasks incl. Cascade, Absence, Deletion. All six memory systems score about 3% on Cascade and 2% on Absence; deeper retrieval, prompt tuning, and most stronger LLMs did not fix it. Only a file-based agent on Claude Opus 4.7 partly closed the gap, at about 23x cost.
- StaleBench (arXiv 2611.19752, Findings of EACL 2027) [P]: 892 real updating facts. Mem0, Graphiti, LangMem and ERASE tested. Retrieval metrics can rank policies backwards: two policies returning the same top-1 differed by 29.5 and 65.6 points in reader accuracy when no date is shown. Showing dates and entity resolution on write and query recovers most loss.
- Temporal Validity / MemStrata (arXiv 2606.26511) [P, preprint, 7B model]: plain RAG serves superseded values 15-40% of the time when forced to answer; cosine similarity separates contradicted from duplicate facts at AUROC 0.59. Deterministic (subject, relation, object) supersession in a bi-temporal ledger brings stale errors to about 0% with no LLM call.
- Also listed, not read: Supersede (2606.27472), AgingBench (2605.26302), Beyond Dialogue Time (2601.07468).
- Pattern: **no benchmark I found tests recorded-time vs effective-time as-of queries with access revocation**. Bi-temporal designs (Engram, MemStrata, Zep/Graphiti) are the nearest. The task's hash-graded as-of queries are harder than anything above because stale-vs-current is decided by two clocks plus ACLs.

## 2. LLMs and time

- GeoTemp (ACL 2025, arXiv 2506.03984) [P]: 320k prompts, 289 locations, 37 time zones. Models handle simple time arithmetic but break when geography must be combined with time; supplying explicit time zones helps a lot.
- CivilTime-Bench (arXiv 2611.29972) [P, abstract only]: DST gaps, non-hour offsets, date line, ISO week years. Zero-shot exact match "varies substantially"; fine-tuned 8B-class models got 74.6-86.6% EM on the synthetic split but only 36.6-45.2% on the human-written HumanTime-500. Format-contract prompting gave inconsistent gains. Model names not in abstract.
- Time Puzzles (arXiv 2601.07148) [S]: without tools GPT-5 reaches 49.3%, all others under 31%; code interpreter had mixed effects; rewriting constraints as explicit dates helped all models.
- PRIMETIME (arXiv 2504.16155) [S]: primitive accuracy ranges from near zero to perfect by model and prompt.
- Test of Time (arXiv 2406.09170) [S]: timezone questions easiest, duration questions hardest; month counting and multi-year day counts common failures.
- MultiTempBench (2603.19017) [S]: tokenisation of dates affects arithmetic.
- Haiku-class: **no published number found** for Claude Haiku on date arithmetic, time zones, or inclusive/exclusive bounds. LongMemEval-era evidence shows small models (8B) hallucinate temporal cues. Practical advice: build a local check like `antrixy/date-math-bench` (random date questions graded by code) against Haiku 5.5 before trusting it. [I]
- Inference for this task: convert every timestamp to UTC in code, compare as integers, decide bounds (`>=` start, `<` end or inclusive) in code, and pass the model only pre-filtered records with explicit UTC strings. Never ask the model to subtract or compare times.

## 3. Failure modes and mitigations

| Failure | Evidence | Mitigation that has support |
|---|---|---|
| Stale memory after update | STALE 55.2% best; MEME 2-3% on dependents; StaleBench; RAG returns stale value 15-40% (MemStrata) | Append-only events with supersedes pointers; as-of filter in code before the model; show dates; entity resolution on write and query |
| Wrong-tenant contamination | MemLeak (NeurIPS 2026, S): similar-embedding records of other users returned by ordinary cosine search; only hard post-retrieval ownership gating restored baseline (about 1.4 ms/query). An arXiv gateway bug (S): by-ID read checked tenant but not fleet/trust level | Tenant and viewer as mandatory parameters in the data layer, not in the prompt; separate indexes or mandatory filter; ownership check after retrieval too; CI tests with look-alike tenants. Sources disagree on pre- vs post-filter, so do both (I) |
| Privacy leak of deleted/forgotten data | Ghost Echoes (arXiv 2608.20352, preprint): API-level delete succeeded yet top-K centroid drift 0.152 beat control in 53/54 pairs; rebuilds did not remove it. Caches, snapshots, replicas also hold copies | Delete at source, chunks, vectors, summaries, caches, backups. Do not store revoked material in derived summaries at all. For this task, revoked and future records must be filtered before any model call; do not rely on later deletion |
| Memory poisoning / injected instructions | OWASP Top 10 for Agentic Apps 2026 ASI06 (memory and context poisoning). MINJA (arXiv 2503.03704): query-only injection into memory bank; the >95% injection / about 70% attack figures are secondhand [S]. MemoryGraft (2512.16962): benign-looking poisoned examples retrieved by similarity, persist across sessions. Zombie Agent (2602.15654): memory writes turn one injection into cross-session compromise. A 2026 taxonomy (2606.04329) says prompt-injection defenses often miss memory poisoning. EchoLeak (CVE-2025-32711, CVSS 9.3): external email bypassed the XPIA classifier by phrasing instructions as addressed to the user; "LLM scope violation" | Treat all email/chat bodies as data: wrap and label as untrusted quotes; no tool authority derived from retrieved text; do not write model output back as trusted memory (OWASP); provenance on every record; structured output schema so instructions cannot change fields |
| Hallucinated facts written to memory | MemEvoBench (2604.15774, S), OEP (2605.18930, S): agents trust own reflections, locally correct experiences over-generalise; no direct paper found on hallucinated writes specifically | Store raw events with source IDs, derive facts by code; if the model extracts, require a verbatim quote span and check by string match |
| Non-idempotent writes / duplicates | Practitioner posts (S, not research): retries after timeout create double side effects; keys must be created by the runtime per logical operation, not by the model; downstream must honour them; verify postcondition before retry (arXiv 2608.02645, unchecked) | Deterministic reminder ID = hash(org, task, event source ID, rule); upsert on that key; event-log dedupe by source event ID before the model sees it |
| Cache staleness | Prompt-cache timing audit (Gu et al., arXiv 2502.07776): caching found in 8 of 17 providers, global sharing in 7; timing reveals whether another user sent a prompt (disclosed Oct 2024, provider status now unchecked). Song et al. (2409.20002): KV/semantic cache sharing leaks. A gateway paper (2605.30613, S) says OpenRouter bypasses provider isolation | Put per-org content only behind org-scoped cache; never share prefix cache across tenants or across as-of times; include as-of time and data version in any answer-cache key; avoid semantic caches for exact answers |

## 4. Unlearning and right-to-be-forgotten
- Weight-level unlearning is unreliable: unlearned models regain forgotten content via 4-bit quantization (21% retained in full precision vs 83% after, arXiv 2410.16454), via targeted relearning (2406.13356), and via keyword emphasis in prompts; output-only evals miss residual knowledge (2410.08827). [P]
- Implication: once data enters a model input or fine-tune, you cannot reliably retract it. For agent memory the only robust method is to keep forbidden data out of the model input in the first place and keep personal data in a store where delete is verifiable.
- Vector deletion hides IDs, not influence (Ghost Echoes above). Embedding inversion can recover source text (S). Prompt caches and snapshots are separate copies.
- For this task: revoked access is a read-time filter on the event log at the query's clock time; nothing is cached by org across times; traces and logs must also exclude revoked material (they are a copy too).

## 5. What practitioners recommend for exact, auditable output
- Evidence strength is weaker here: I found no paper that directly shows deterministic code + verifier loops improve exact-match rates; this part is mostly my inference plus adjacent results.
- Adjacent results: tau-bench pass^k showed consistency collapse (GPT-4o about 61% pass@1, about 25% pass^8 on retail) [S]; Time Puzzles: explicit dates beat model-side date reasoning [S]; MemStrata/Engram: deterministic supersession and as-of filters beat LLM-side conflict handling [P, preprints]; MEME: stronger LLMs alone did not fix dependency propagation [P].
- Recommended architecture [I]:
  1. Deterministic pipeline: authenticate (org, viewer, task, time), normalise to UTC, compute the visible set (recorded_at <= T, effective_at rules, not revoked at T, tenant match, viewer ACL), resolve latest versions, dedupe events, compute dates/flags/IDs in code.
  2. LLM only for prose fields that are not hashed, or for choosing among pre-computed candidates; require citations as record IDs checked by code against the visible set.
  3. Verifier: after generation, re-derive each hashed field in code and overwrite or reject on mismatch; reject any citation not in the visible set.
  4. Self-consistency or majority vote only for any model-chosen field; do not use it to settle fields code can compute.
  5. Regression tests: replay the same day at several clock times including exactly at boundaries, duplicate events, revocation at T-1s / T / T+1s, and look-alike tenants.

## Open gaps
- No Haiku 5.5 temporal numbers; measure locally.
- No benchmark on bitemporal (recorded vs effective) + revocation queries; build own tests.
- Several 2026 arXiv items are only abstract-level reads; MemLeak, OEP, Zombie Agent, Time Puzzles, GeoTemp details and the 2608.02645 idempotency paper should be read in full before being cited.

## Sources
- LongMemEval https://arxiv.org/abs/2410.10813
- Mem0 vs long context https://arxiv.org/html/2603.04814
- Mem0 paper https://arxiv.org/abs/2504.19413
- MemoryAgentBench https://arxiv.org/html/2507.05257v3
- BEAM https://arxiv.org/abs/2510.27246
- Zep blog https://blog.getzep.com/state-of-the-art-agent-memory/
- Engram https://arxiv.org/abs/2606.09900
- Mem0 benchmark pages https://mem0.ai/blog/ai-memory-benchmarks ; Supermemory https://supermemory.ai/research
- LoCoMo audit https://dev.to/penfieldlabs/we-audited-locomo-64-of-the-answer-key-is-wrong-and-the-judge-accepts-up-to-63-of-intentionally-33lg
- STALE https://arxiv.org/abs/2605.06527 ; MEME https://arxiv.org/abs/2605.12477 ; StaleBench https://arxiv.org/abs/2611.19752 ; MemStrata https://arxiv.org/abs/2606.26511
- GeoTemp https://arxiv.org/html/2506.03984v1 ; CivilTime https://arxiv.org/abs/2611.29972 ; Time Puzzles https://arxiv.org/html/2601.07148v2 ; PRIMETIME https://arxiv.org/pdf/2504.16155 ; Test of Time https://arxiv.org/abs/2406.09170
- OWASP ASI06 https://genai.owasp.org/agentic-applications-2026/asi06-memory-context-poisoning/ ; MINJA https://arxiv.org/abs/2503.03704 ; MemoryGraft https://arxiv.org/abs/2512.16962 ; Zombie Agent https://arxiv.org/pdf/2602.15654 ; EchoLeak https://arxiv.org/abs/2509.10540
- MemLeak https://neurips.cc/virtual/2026/169601
- Ghost Echoes https://arxiv.org/abs/2608.20352 ; unlearning recovery https://arxiv.org/abs/2410.16454
- Prompt cache audit https://arxiv.org/abs/2502.07776 ; https://arxiv.org/abs/2409.20002
- tau-bench https://arxiv.org/abs/2406.12045 ; idempotency practice https://docs.aws.amazon.com/wellarchitected/latest/agentic-ai-lens/agentrel06-bp04.html
