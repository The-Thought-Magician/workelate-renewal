# Compute state in code, let the model read

The Renewal agent should not use an LLM memory framework.
Its memory should be an immutable, per-(org, room) JSONL event log folded by plain Python into a bi-temporal store, read only through one `View(org, room, viewer, T)` object, with every graded JSON group computed in code.
The model, Gemini 3.1 Flash-Lite in the built product, sees only fact lines made from the rows that View returns, with record IDs, and writes prose.
Chat memory is rebuilt from the View on every turn and nothing is stored as model prose.
Nothing I surveyed supplies the required rules.
Anthropic's memory tool is client-side file storage that persists outside any as-of filter.
MemGPT/Letta, Mem0, A-MEM and LangMem put an LLM in the write path.
Zep/Graphiti has the right two time axes but lets an LLM decide invalidation and keeps retracted facts.
LangGraph offers namespaces and keyed upserts but leaves enforcement to convention.
The benchmark record points the same way: memory layers lose to plain long context on independent tests, and every system scores worst on updates, forgetting and dependent facts, which are the core of this task.
The cost of this design is that I write the visibility rules, dedupe and dependency index myself, and one misread rule fails every hash that depends on it.
The earlier Cleopatra memory design (b) shares most of these instincts.
The differences are covered below.

## No surveyed memory system meets the hard constraints

The frameworks fail on three requirements at once: determinism, retraction and tenancy.
On determinism, Graphiti uses six LLM stages per episode, Mem0 extracts facts with an LLM, and Letta, A-MEM, LangMem and Cognee all write through a model ([framework survey: Zep paper](https://arxiv.org/html/2501.13956), [Mem0 paper](https://arxiv.org/abs/2504.19413)).
Hosted-model temperature 0 does not make extraction byte-stable, and some hosted models reject non-default sampling settings (one example is documented in the [Haiku 5.5 migration guide](https://platform.claude.com/docs/en/models/haiku-5-5/migration-guide)), so repeats of a model call cannot be assumed identical.
Anything hashed therefore cannot depend on model-extracted text.

On retraction, all LLM-derived memory is a lossy copy: deleting the source does not delete what the model already distilled from it.
Graphiti keeps invalidated edges and writes LLM summaries of nodes and communities.
Mem0's `expiration_date` hides a memory from search but it can still be fetched by ID. Letta's sleep-time agent may already have folded a fact into a core block ([Mem0 delete docs](https://docs.mem0.ai/core-concepts/memory-operations/delete), [Graphiti repo](https://github.com/getzep/graphiti)).
A 2026 reimplementation study of ten memory methods found that none evaluates deletion ([arXiv 2604.01707](https://arxiv.org/html/2604.01707v2)).
A separate preprint reports that vector deletion can leave residual influence, with centroid drift beating a control in 53 of 54 pairs after an API-level delete ([Ghost Echoes](https://arxiv.org/abs/2608.20352)).
The requirement that withdrawn material never enter context or caches can therefore only be met by filtering at read time over immutable raw events and keeping no derived summary stores.

On tenancy, Graphiti's `group_id` is documented as not access control ([Graphiti namespacing](https://help.getzep.com/graphiti/graphiti/graph-namespacing)), Mem0 isolates by filter, and LangGraph namespaces work by convention ([LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence)).
A preprint on cross-tenant leaks reports that similar-embedding records from other users come back from ordinary cosine search, and that only hard ownership gating restored baseline (MemLeak, NeurIPS 2026, a search-snippet-level source in the notes, so treat as indicative).
For us the isolation key (org, room) should be a physical partition, one dict per key, so a forgotten filter returns nothing instead of leaking.

The table gives the verdict per option.
Fit is for use as the system of record.

| Option | What it gives | Why it fails as the core | Use it for |
|---|---|---|---|
| Anthropic memory tool (`memory_20250818`) | Six file commands, client-side, you store everything ([docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)) | Model-written notes persist across questions, so a note from a 10:00 question can carry a record later withdrawn or "future" for an earlier clock | Optional read-only virtual `view` of the filtered projection, reject `create`, `str_replace`, `delete` |
| Context editing and compaction | Rule-cleared tool results, model-written summaries ([compaction](https://platform.claude.com/docs/en/build-with-claude/compaction-threshold)) | A summary is model-generated and can carry material forward, unneeded at about 3,000 docs | Nothing |
| MemGPT/Letta | Agent edits its own core blocks | LLM decides updates, no valid-time axis, message history persists | Nothing |
| Mem0 | LLM fact extraction, vector search | New ADD-only algorithm appends duplicates on replay, single timestamp | Nothing |
| Zep/Graphiti | Valid_at, invalid_at, created_at, expired_at | LLM dates and invalidation, retracted edges retained, bulk add skips invalidation | Field names for our schema |
| A-MEM, LangMem | LLM-evolved notes, LLM upsert and delete | Non-deterministic writes, no delete path in A-MEM | Nothing |
| LangGraph Store and checkpointer | Developer-written KV, keyed upsert is idempotent | Checkpoints retain full state history, time travel is execution time, not fact time, namespaces by convention | The (org, room) prefix idea |
| Event sourcing plus views | Replay, as-of, dedupe by key | I build it | The core |

This paragraph was written when a Claude model was the planned stand-in.
The built product calls Gemini 3.1 Flash-Lite over plain REST, one stateless call per turn, with no session files and no agent harness.
It stays as research on why a hosted agent harness is a poor memory store.
Two facts about one such harness (Anthropic's): the Agent SDK, which is Claude Code as a library, writes every prompt, tool call and result to disk under `~/.claude/projects/<cwd>/*.jsonl`, replays them on resume, continue or fork, and injects CLAUDE.md and system reminders the SDK stream does not show ([sessions](https://code.claude.com/docs/en/agent-sdk/sessions), [system prompts](https://code.claude.com/docs/en/agent-sdk/modifying-system-prompts)).
Those are uncontrolled copies of model input.
The inference at the time was that each question should be a fresh stateless call with persistence off, so no withdrawn record can persist in a transcript.
The built product does exactly that through a direct API call, and schema validity would not be value correctness in any case.

## The recommended design is a fold, a View and a verifier

The design has five parts, all standard library, Python 3.9+.

The first part is the immutable log and the fold.
Each event gets an ID that is a SHA-256 of its canonical JSON (sorted keys, no whitespace) with transport fields removed, or its source event ID where one exists.
Load streams the JSONL, skips seen IDs, appends to per-key lists and sorts once by (time, sequence), using stable `list.sort` rather than per-event `insort`, which is O(n) per insert ([Python bisect](https://docs.python.org/3/library/bisect.html)).
Exactly-once effect is at-least-once input plus idempotent apply, which is Fowler's replay model ([Fowler](https://martinfowler.com/eaaDev/EventSourcing.html)).
Timestamps become integer UTC epoch seconds once, at load.
Python 3.9 has no `key=` on `bisect`, so each key keeps parallel `times` and `records` lists.
The notes found no published result for the Claude model then considered on date arithmetic or time zones, and general evidence is poor: models break when geography meets time, and explicit time zones help a lot ([GeoTemp](https://arxiv.org/html/2506.03984v1)), while small models hallucinate temporal cues ([LongMemEval](https://arxiv.org/abs/2410.10813)).
So the model never subtracts or compares times.

The second part is the bi-temporal rule.
XTDB's model is the template: system time (my recorded time) is automatic, valid time (my effective time) is user-managed, both are closed-open periods and updates are non-destructive ([XTDB](https://docs.xtdb.com/concepts/key-concepts.html)).
As of T, a record is known if `recorded_at <= T`, in force if `effective <= T < ends`, and visible if the viewer's grant events, resolved by bisect with the last event deciding, allow it at T and it is not withdrawn at T. Revocation and withdrawal are events with times, not deletions, because dropping them at ingest would break questions asked about times before the revocation.
The unresolved rule is the fallback case: the latest recorded version may not yet be effective while an older recorded one is.
The notes' reading is that, among records with `at <= T`, the one with the greatest `effective <= T` wins, ties by `at`, and this must be checked against the challenge's examples because it is the main correctness risk.
The matching Zep/Graphiti semantics (valid_at, created_at, invalid_at, expired_at) validate the two-axis schema, but I apply the rules in code.
A 2026 preprint on deterministic (subject, relation, object) supersession in a bi-temporal ledger reports stale answers falling to about 0% with no LLM call, against 15-40% for plain RAG ([MemStrata, arXiv 2606.26511](https://arxiv.org/abs/2606.26511), a preprint on a 7B model).

The third part is the View, a filtered database value in the spirit of Datomic's `d/filter` ([Datomic filters](https://docs.datomic.com/reference/filters.html)).
Every read, by code or by a tool the model calls, goes through `View(org, room, viewer, T)`.
It returns rows carrying record ID, recorded and effective times, and source.
Prompts, traces and logs are built from View output only, never from the raw store.
After generation, code checks every cited ID is in the View's returned set and scans prompt, trace and answer strings for any ID that is future, revoked, withdrawn or from another org.
Email and chat bodies are wrapped as untrusted quotes with no tool authority, since memory poisoning is in OWASP's 2026 agentic top ten ([OWASP ASI06](https://genai.owasp.org/agentic-applications-2026/asi06-memory-context-poisoning/)).
Model output is never written back as trusted state.

The fourth part is the reminder ledger.
It is a map keyed `(org, task_id)` with `setdefault` semantics, so a replayed create event is a no-op and a duplicate event cannot create a second reminder.
This is a key LangGraph's Store or SQLite `INSERT OR IGNORE` would provide, and no memory framework offers it as a feature.
Two decisions need the exercise text: whether a close event keeps the entry in a closed state so replay cannot reopen it, and, more important, what "across questions" means.
If a reminder fires the first time a question touches the task, the answer to question N depends on which earlier questions ran, which breaks both reproducibility and cheap re-answering.
The safer reading, to confirm, is to derive the ledger as a pure function of the event log and T (the earliest qualifying reminder event wins per (org, task)) so any question can be answered alone and in any order.

The fifth part is the answer path.
Plain code computes each graded JSON group from the View.
The LLM's job is to route the question, call View tools, and explain.
If the mix leaves a hashed field to the model, restrict it to choosing among code-computed candidates, because run-to-run variation is possible.
A verifier re-derives every hashed field in code and overwrites or rejects on mismatch.
The scale makes this cheap: one day, about 3,000 docs and 3,300 emails fit in memory, and at Gemini 3.1 Flash-Lite prices of $0.25 input and $1.50 output per million tokens (`renewal/models.json`) a worst case of 1,200 questions at 30K input tokens is about $9.00 of input.
The built product sends only fact lines and costs about $0.001 per explained question (SUBMISSION.md).
Cost is not the constraint, correctness is.

## Re-answering after one change uses a dependency index, not a cache of text

Prompt caching is the wrong tool for the "cheap re-answer" requirement.
It is a byte-exact prefix match, so changing one document inside the cached prefix re-writes everything after it, and any as-of-dependent content differs per question anyway ([prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)).
Caching is safe only for a static prefix of tools, schema and rules that is never withdrawn or time-dependent.
The cache is isolated per organization and, on the Claude API, per workspace, but the task's "never in caches" rule is met by keeping as-of-sensitive content after the last breakpoint, where it is not cached by that entry.
At these prices skipping provider-side caching entirely is acceptable.
The built product caches finished explanations by their fact lines in an LRU plus a disk cache instead.

The cheap re-answer belongs in code, borrowing Salsa's idea: record which inputs each computation read, and on an input change re-run only the dependents, stopping when a recomputed value is unchanged ([Salsa overview](https://salsa-rs.github.io/salsa/overview.html)).
Each answer stores its output hash and the set of (key, chosen version) it read, including negative lookups and the grant list of the viewer, with a reverse index from key to questions.
A new or changed record can only affect a question if its recorded time is at or before the question's T, or if it alters a grant or withdrawal window covering T, so most future-dated edits invalidate nothing.
This as-of filter is a larger saving than generic incremental view maintenance, and it is exact, so the heavy engines (Differential Dataflow, DBSP, Materialize) are unnecessary ([DBSP](https://arxiv.org/abs/2203.16684)).
The dependency set holds IDs, never content, and caches keyed by questions must include org, room, viewer, T and a data version.
Measure the saving honestly: time only invalidate-plus-recompute against a full rerun, each variant in a fresh process, using `perf_counter` and `ru_maxrss` (KB on Linux), and do not time with `tracemalloc` on ([Python tracemalloc](https://docs.python.org/3/library/tracemalloc.html)).

## Benchmarks say memory layers underperform and nobody tests this task

The independent evidence does not support swapping in a memory framework.
In an independent head-to-head, Mem0 scored 57.7 on LoCoMo and 49.0 on LongMemEval against 92.9 and 82.4 for GPT-5-mini with the full conversation in context.
Memory only wins on cost, becoming cheaper after roughly 10 turns at 100K tokens under an assumed cache discount ([arXiv 2603.04814](https://arxiv.org/html/2603.04814)).
On MemoryAgentBench, memory agents scored 20-28 overall (Mem0 21.1, Zep 24.0, MemGPT 28.3) against about 42-50 for long-context models, and selective forgetting was weak everywhere, with Zep at 5.0 and Mem0 at 10.0 ([MemoryAgentBench](https://arxiv.org/html/2507.05257v3)).
Vendor numbers above 90% on LongMemEval are not comparable: Zep's LoCoMo score was reported as 94.7 by one party and 75.1 by a third ([Zep rebuttal](https://www.getzep.com/blog/lies-damn-lies-statistics-is-mem0-really-sota-in-agent-memory/)), and an audit found 6.4% of LoCoMo answer keys wrong ([Penfield audit](https://dev.to/penfieldlabs/we-audited-locomo-64-of-the-answer-key-is-wrong-and-the-judge-accepts-up-to-63-of-intentionally-33lg)), while a later re-audit disputes the direction of the judge's error ([LazyMem](https://arxiv.org/pdf/2607.22690)).
Treat any score as pinned to its harness.

The 2026 benchmarks on stale and updated facts match this task's core.
STALE finds the best model at 55.2% overall, with models accepting stale premises and failing to propagate changes ([STALE](https://arxiv.org/abs/2605.06527)).
MEME reports six memory systems at about 3% on cascading dependents and 2% on absence, with deeper retrieval and most stronger models not fixing it ([MEME](https://arxiv.org/abs/2605.12477)).
StaleBench shows retrieval metrics can rank policies backwards, with reader accuracy differing by 29.5 and 65.6 points between policies returning the same top-1 when dates are not shown, and dates plus entity resolution recovering most of the loss ([StaleBench](https://arxiv.org/abs/2611.19752)).
On LongMemEval, small models degrade worst with long noise (Llama 3.1 8B fell from 71.0 with only evidence sessions to 45.4 with full history), which argues for handing the model a few visible rows, not the whole day ([LongMemEval](https://arxiv.org/abs/2410.10813)).
One preprint with a neutral harness found a lean bi-temporal retrieval of 9.6K tokens beating full context at 79K, 83.6 against 73.2 ([Engram](https://arxiv.org/abs/2606.09900)).
That supports filtering first, with the caveat that it is a single preprint.
No benchmark found tests recorded-versus-effective as-of queries combined with access revocation, so I must build that test set myself.

The failure modes to design tests for, with the mitigation each implies, are these.
Stale-after-update: supersession by pointer in code, dates shown.
Wrong-tenant contamination: tenant as a mandatory parameter plus a post-read ownership check, tested with look-alike orgs.
Leak after delete: keep revoked material out of every model input and trace, since once data is in a prompt it cannot be reliably retracted ([unlearning recovery](https://arxiv.org/abs/2410.16454)).
Poisoning: bodies as untrusted data, no write-back, structured schema.
Non-idempotent writes: runtime-derived keys, never model-chosen.
Boundary errors: closed-open comparison decided once in code and tested at T-1s, T and T+1s.
The notes found no paper that directly proves code-plus-verifier beats alternatives for exact-match grading, so that claim is inference from adjacent results, not established.

## Against the Cleopatra design (b), keep the provenance and drop the vectors

Cleopatra's section D stores facts as rows with source message, valid-from and valid-to, a said/inferred/bought/edited tag, corrections that close the old row, locked user edits, a nightly merge job, a never-relearn marker on forget, and no pgvector unless tests show misses (`~/work/gulzar/cleopetra/docs/prd.md`).
My design shares its core: provenance on every record, closed validity intervals, corrections that supersede rather than overwrite, and vectors only if tests demand them.
It differs in three places.
First, Cleopatra has one time axis per fact and I need two, recorded and effective, plus a visibility axis.
Its valid-from and valid-to is not enough to answer "as known at T".
Second, its forget semantics (delete the row, leave a never-relearn marker) is the opposite of mine: here a revocation or withdrawal must stay in the store so earlier-T questions still answer correctly, and the guarantee is that it never reaches a model input at or after its effective time.
The never-relearn marker is the same idea, a marker that survives, but I implement it as a time-stamped event rather than a deleted row.
Third, its nightly merge job and the `readPlans` model call that proposes memory candidates put a model in the write path, which I avoid.
My fold is deterministic and runs at load.
Cleopatra is also a long-lived per-user store on Postgres, while mine is a one-day, in-memory fold, so a Postgres store buys nothing here unless the web app needs persistence across restarts.
If so, SQLite with a unique key on (org, task_id) is the stdlib route.

## Conclusion

The question is not which memory product to use.
It is which parts of memory must be exact.
Almost everything the challenge grades is bookkeeping: versions, windows, grants and counters.
Code does that exactly, and every memory framework does it worst.
The model's value is in reading messy email text and explaining it, so its input should be small, dated and already filtered.

Three things remain unproven and I should settle them first.
1.
The fallback rule between recorded and effective versions.
2.
The meaning of "one reminder across questions", order-independent derivation versus first-claim state.
3.
Which fields are hashed.

No model-specific temporal numbers were found, so the built design leaves every date, bound and figure to code.
The model only words the fact lines, under a guard that checks them.
Several 2026 preprints cited here were read at abstract level only (MemStrata, Engram, Ghost Echoes, STALE, MEME, StaleBench).
Vendor figures are cited only to show they disagree, so none should justify a number in a decision.
