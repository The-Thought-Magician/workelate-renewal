# Deterministic, non-LLM temporal memory for an agent (event sourcing, bi-temporal, incremental views)

Scope note: sources fetched were primary docs (XTDB, Datomic, Salsa, Fowler, Python docs, DBSP abstract, SQL:2011 summary, Differential Dataflow README, Anthropic tool-design post). Several pages were summarised by a fetch tool, so quotes are paraphrase-level. Design sections are inference unless cited. No code was run.

## 1. Event sourcing and CQRS: log, projections, snapshots, replay, idempotency

### Takeaway
Keep the JSONL as the append-only source of truth and derive every read model (ledger, per-key version lists, grants) by a pure fold over events. Idempotency is your own job: key each event by a content hash and dedupe at apply time, because replay and at-least-once delivery will repeat events.

### Cited Findings
- State can be discarded and rebuilt by re-running events; replay also gives temporal queries (state at a past time). Source: [Fowler, Event Sourcing](https://martinfowler.com/eaaDev/EventSourcing.html)
- Replaying everything is slow, so a snapshot of derived state is cached and only later events are replayed. Source: [Fowler](https://martinfowler.com/eaaDev/EventSourcing.html)
- Wrong past events can be fixed by reversing them and later events and replaying the corrected one (retroactive events); Fowler treats this briefly. Source: [Fowler](https://martinfowler.com/eaaDev/EventSourcing.html)
- Replay re-triggers external side effects; Fowler advises wrapping external systems in a Gateway that is disabled during replay, and recording external query responses for replay. Source: [Fowler](https://martinfowler.com/eaaDev/EventSourcing.html)
- Fowler's article does not name idempotency; the Gateway is its nearest idea. Source: [Fowler](https://martinfowler.com/eaaDev/EventSourcing.html)
- Vercel Queues docs (skill listing) describe at-least-once delivery with idempotency keys as the standard pairing; not independently fetched.

### Inferences
- Event ID = sha256 of canonical JSON (sorted keys, no whitespace) of the event minus transport fields. A `seen` set of IDs makes apply idempotent. Exactly-once effect = at-least-once input + idempotent apply.
- Reminder ledger: dict keyed `(org, task_id)` -> reminder. Applying a "create reminder" event is `setdefault`; the replayed duplicate is a no-op. Decide up front whether a close event keeps the ledger entry (closed state) so a later replay cannot reopen it. Order by (at, seq) so the fold is deterministic.
- CQRS here: write side = parse, validate, hash, dedupe, append to per-key lists. Read side = pure functions `f(state, org, viewer, task, T)`. No side effects, so no Gateway needed; keep it that way (no clocks, no randomness, no set-iteration order in output).
- Snapshots are probably unnecessary: one day of data, ~3k docs, ~3.3k emails fits in memory and one fold is cheap. Build once, share across 1,200 questions.

### Gaps
- No source found for content-hash event IDs specifically; Greg Young's writing was not fetched.
- Exactly-once semantics literature (Kafka, etc.) not fetched.

## 2. Bi-temporal modelling and as-of reads in memory

### Takeaway
Two time axes: recorded time (`at`, transaction/system time) and `effective` (valid time), plus `access_ends` as a visibility bound. "As of T, as known at T" = latest version with `at <= T` for each key, then filter by `effective <= T < access_ends` and grants. Sorted per-key lists with bisect give O(log n) lookup.

### Cited Findings
- XTDB rows carry `_system_from/_system_to/_valid_from/_valid_to`, each a closed-open period (start included, end excluded). Source: [XTDB key concepts](https://docs.xtdb.com/concepts/key-concepts.html)
- System time is automatic audit history; valid time is user-managed (backfill, out-of-order updates); updates are non-destructive. Source: [XTDB](https://docs.xtdb.com/concepts/key-concepts.html)
- XTDB follows Snodgrass and Jensen (1994), which informed SQL:2011, and enforces `WITHOUT OVERLAPS` so bitemporal rectangles do not overlap. Source: [XTDB](https://docs.xtdb.com/concepts/key-concepts.html)
- SQL:2011: periods use closed-open semantics; application-time periods via `PERIOD FOR`; system-versioned tables via `WITH SYSTEM VERSIONING`; `FOR SYSTEM_TIME AS OF` for time-slice; both can combine into bitemporal tables. Source: [SQL:2011 (Wikipedia)](https://en.wikipedia.org/wiki/SQL:2011) (secondary source)
- Datomic `as-of` hides transactions after a point; `since` shows only later datoms; `history` includes retractions and cannot build entities; `d/filter` can hide sensitive datoms. Source: [Datomic filters](https://docs.datomic.com/reference/filters.html)
- `bisect_right(a, x)` returns the point after equal entries (so `a[ip-1]` is the last item `<= x`); `bisect_left` before. `key=` exists only from 3.10; the key is not applied to `x`. `insort` is O(n) due to list insert. Source: [Python bisect](https://docs.python.org/3/library/bisect.html)
- Python 3.9's last release shown is 3.9.25 (Oct 2025) and 3.9 is not in the active table; latest stable listed is 3.15.3. Source: [python.org downloads](https://www.python.org/downloads/)

### Inferences
- The task's "start inclusive, end exclusive" matches closed-open. Visible iff `start <= T < end`. `bisect_right(times, T) - 1` gives the last start `<= T`; use `bisect_left`-style logic for exclusive end checks.
- Because the target is 3.9+, `key=` is unavailable: keep parallel lists `times[k]` (sorted floats or ints, epoch seconds) and `versions[k]`. Convert ISO timestamps to ints once at load; string compare works only if all formats are identical UTC.
- Per-key structure: `versions[doc_id] = (at_list, rec_list)`. For "known at T" pick the last record with `at <= T`; then check `effective <= T` and `T < access_ends`. Careful case: the latest recorded version may not be effective yet while an older recorded one is. Decide per the spec whether to fall back to the previous version (valid-time semantics: choose, among records with `at <= T`, the one with greatest `effective <= T`, tie-break by `at`). Verify against the exercise rules; this is the main correctness risk.
- Interval trees are only needed for stabbing queries over many arbitrary intervals (for example "which grants are active at T" across many principals). Cheaper here: per (org, viewer, resource) sorted event list of grant/revoke, bisect on T, last event decides (revoke exclusive: at revoke time `T >= revoke_at` means not visible).
- Insertion: bulk load, then sort once (`list.sort`, stable), rather than `insort` per event.

### Gaps
- No source consulted for XTDB `FOR VALID_TIME AS OF` syntax (XTDB page did not give it).
- Interval-tree libraries (for example `intervaltree`) not evaluated; likely unneeded, third-party.

## 3. Incremental view maintenance and dependency tracking

### Takeaway
Do not run a dataflow engine. Copy the principle: memoize each answer with the set of record keys it read, keep a reverse index record -> questions, and on one changed record invalidate and recompute only those questions (with early cutoff if the new answer hashes the same).

### Cited Findings
- Differential Dataflow: you add or remove records; it reports only resulting output changes. Updates are `(data, time, diff)` with diff +1/-1, so a change is a removal plus an addition; batching lowers per-update cost. Source: [Differential Dataflow](https://github.com/TimelyDataflow/differential-dataflow)
- DBSP (Budiu, McSherry, Ryzhyk, Tannen): a language and general algorithm for incremental view maintenance of arbitrary programs, covering relational queries, aggregation, recursion and streaming. Source: [arXiv 2203.16684](https://arxiv.org/abs/2203.16684)
- Salsa caches tracked function results; while a function runs it records which inputs it reads; on rerun it checks whether those inputs changed ("red-green"); functions must be deterministic functions of inputs; inputs change only outside computations; a tracked field whose value did not change does not trigger re-execution of functions that read only that field. Source: [Salsa overview](https://salsa-rs.github.io/salsa/overview.html)
- The fetched Salsa page did not describe revisions, early cutoff or backdating in detail (see Gaps).

### Inferences
- Minimal Python design (stdlib): `read(key)` wrapper appends the key to a per-question `deps` set. Cache `answers[qid] = (hash, deps)`. Reverse index `rdeps[key] -> set(qid)`. On change of record R: `dirty = rdeps[key(R)]`, recompute those only, compare output hash for cutoff. Also track "negative" dependencies: a question that looked up `versions[k]` at time T depends on k even when nothing was visible, and on the grants of (org, viewer). Depend on the key (document id, task ledger entry, grant list), not on the individual version, unless you also store which version was read. The finer option: question depends on (key, chosen version index); a new record with `at > T` for that key cannot change an as-of-T answer, so skip it. That is a cheap exact filter: invalidate only if `new_at <= T` or `new_effective/access_ends` affects the window.
- Time-bounded questions make most future-dated edits irrelevant, a bigger win than generic IVM.
- Order effects: if the changed record has a lower `at` than existing ones, re-sort that key's list only.
- DBSP/Feldera/Materialize are overkill (separate runtime, memory); their useful idea is delta = signed changes, which maps to "replace record = remove old + add new".

### Gaps
- Materialize and Feldera docs were not fetched.
- Adapton paper not consulted; Salsa early cutoff/backdating details not confirmed from the fetched page.

## 4. Pairing LLM agents with a deterministic state layer; provenance; redaction

### Takeaway
The model should never see anything the viewer cannot see at T. Compute visibility in code, hand the model only filtered facts with record IDs, and have it write prose; verify cited IDs against the returned set.

### Cited Findings
- Anthropic frames tools as a contract between deterministic software and non-deterministic agents; return high-signal, context-relevant results, use pagination/truncation, give actionable errors; evaluate across many tasks. Source: [Anthropic, Writing tools for agents](https://www.anthropic.com/engineering/writing-tools-for-agents)
- Datomic `d/filter` hides sensitive datoms behind a filtered database value so query logic is reusable. Source: [Datomic filters](https://docs.datomic.com/reference/filters.html)

### Inferences
- Pattern: one `as_of_view(org, viewer, T)` object that every tool call goes through (like a filtered DB value). No tool can reach the raw store. Facts returned carry `record_id`, `at`, source. The final answer's citations are checked as subset of the returned IDs.
- If answers are graded by exact hash, compute the answer deterministically in code and use the model only where free text is not hashed, or have it choose among precomputed candidates; otherwise nondeterminism breaks hash matching. Not confirmed from the task statement; check what is hashed.
- Trace/log must be written from the filtered view only; build the trace from the same object as the prompt.

### Gaps
- No primary source fetched on "tools return facts, model writes prose" beyond the Anthropic post; no provenance-tracking literature (W3C PROV, etc.) consulted.

## 5. Privacy-preserving design: read path vs write path, tombstones, caches

### Takeaway
Filter at the read path keyed on (org, viewer, T); never cache anything un-keyed by those or by T. Keep revoked data in the store (you need it for earlier-T questions) but never let it enter a cache keyed too coarsely, a prompt or a trace.

### Cited Findings
- Datomic `history`/`since` caveats and `filter` show filtering is a view over an immutable log, not deletion. Source: [Datomic filters](https://docs.datomic.com/reference/filters.html)
- XTDB updates are non-destructive; old versions stay in system time. Source: [XTDB](https://docs.xtdb.com/concepts/key-concepts.html)

### Inferences
- Write-path filtering (dropping revoked data on ingest) would break as-of questions at times before the revocation, so it is wrong here. Use read-path filtering plus tombstone-like events (revocation = event with an `at`; exclusive end).
- Cache key must include (org, viewer, task, T); better, cache only org-agnostic, T-agnostic structures (sorted lists) and recompute visibility per question. Memoised answers store only post-filter output and a dependency set; the dependency set holds IDs, never content.
- Leak test: for each question, assert no record with `at > T`, revoked, or other-org ID appears in the answer, trace or prompt string (scan for known IDs).
- Dedupe the "future" case on load: records with `at > T` for any question are hidden per question, not globally.

### Gaps
- No standards or papers on revocation-aware caching were found or fetched.

## 6. Measuring peak memory and time fairly in Python

### Takeaway
Use `resource.getrusage(RUSAGE_SELF).ru_maxrss` (KB on Linux) or `/usr/bin/time -v` for the process peak the judges likely see; use tracemalloc only to attribute Python allocations, and not during timed runs.

### Cited Findings
- `ru_maxrss` is the maximum resident set size; the Python page gives no unit, the Linux `getrusage(2)` man page (cited by that page) gives kilobytes; macOS reports bytes. Source: [Python resource](https://docs.python.org/3/library/resource.html)
- tracemalloc traces only Python-allocated blocks after `start()`; `get_traced_memory()` returns (current, peak) in bytes; `reset_peak()` exists since 3.9; `get_tracemalloc_memory()` reports the tracer's own footprint; more frames raise overhead. Source: [Python tracemalloc](https://docs.python.org/3/library/tracemalloc.html)

### Inferences
- ru_maxrss is a high-water mark for the whole process including interpreter, imports and freed-but-retained arena memory; it never decreases, so measure each variant in a fresh process. tracemalloc misses non-Python allocations and slows runs, so do not time with it on.
- Time with `time.perf_counter()` (wall) and `time.process_time()` (CPU); run several repeats, take the median; separate load, build, and per-question phases. For "cost of re-answering after one record changes", time only the invalidate+recompute step against a full rerun.
- `/usr/bin/time -v` reports "Maximum resident set size (kbytes)"; not fetched here, from general knowledge.
- Memory savers: `__slots__` or tuples instead of dicts per record, intern repeated strings (`sys.intern`), ints for timestamps, store ids not bodies, free raw JSON lines after parse, avoid per-question copies of lists (return indices).

### Gaps
- No fair-benchmark methodology source fetched (for example pyperf docs); `/usr/bin/time -v` not verified in this session.

## Concrete design sketch (inference, ties sections together)
1. Load: stream JSONL; hash each canonical event; skip seen IDs; append to per-key lists; sort once by `(time, seq)`.
2. Store: `docs[id]` -> parallel `ats`, `recs`; `grants[(org, viewer, resource)]` -> sorted events; `ledger[(org, task)]`; `handoffs`, `signoffs`, `emails[thread]` -> sorted by time with delivery-state events folded the same way.
3. Query `answer(q)`: through a single `View(org, viewer, T)` that applies `start <= T < end`, grants, and policy; every read logs `(key, version_idx)` into `deps`.
4. Cache: `answers[qid] = (output_hash, deps)`; `rdeps` reverse index.
5. Update(record): dedupe by hash; insert into its key's list; `dirty = {q for q in rdeps[key] if q.T >= new.at}` plus questions whose negative lookups on that key could change; recompute; stop propagation when hash unchanged.
6. LLM, if used, only sees `View` outputs with record IDs; citations validated.

Open design risks to verify against the exercise: valid-time fallback rule (section 2), whether close events keep the ledger entry (section 1), what exactly is hashed (section 4).
