# Memory optimisation research

Scope: `python3 run.py <folder>` (batch) and the long-lived stdlib server.
This is a measurement snapshot.
Partition-at-a-time loading from a byte-offset index (`renewal/index.py`) and the capped caches it recommends are now built, and the numbers in SUBMISSION.md are the current ones.
Engine measured at main commit `0627698` (with `renewal/text.py`).
Python 3.14, Linux, standard library only, code must stay 3.9-compatible.
Peak RSS is `/usr/bin/time -v` "Maximum resident set size", median of 5 runs.
Every prototype below produced byte-identical output at 1,000 and 10,000 people, and the 10,000 prototype passed `check.py` (PASS, 6005/6005).
Prototypes lived in a scratch copy and were not committed.
No engine file was changed.
Timing noise is about plus or minus 0.03 s at 10k, so time deltas under 0.03 s are noise.

## Headline

| | 1,000 people | 10,000 people |
|---|---|---|
| Baseline `run.py` | 24.8 MiB, 0.06 s | 56.7 MiB, 0.28 to 0.31 s |
| Best batch prototype (c3: offsets index, one partition at a time, lean imports) | 13.8 MiB, 0.04 s | 19.5 MiB, 0.23 s |
| Interpreter floor, `python3 -c pass` | 9.6 MiB | 9.6 MiB |
| Floor with the imports the engine needs (json, re, fractions, datetime, time, array, collections) | about 12 MiB | about 12 MiB |

The 10,000 run drops 37 MiB (65 percent) and gets faster, not slower.
The remaining gap above the floor at 10k is about 7 MiB: the offset index, the staff offset map, 1,201 parsed questions, the output strings and one partition.

## 1. Where memory goes (baseline, 10,000 people)

Floor and imports (median of 5, isolated flag where noted):

| Item | Peak RSS | Cost over floor |
|---|---|---|
| `python3 -c pass` | 9.6 MiB | 0 |
| `python3 -S -c pass` | 8.2 MiB | -1.4 (skips `site`) |
| `import hashlib` | 14.4 | +4.9 (loads OpenSSL libcrypto) |
| `import json` | 11.1 | +1.7 |
| `import re` | 10.9 | +1.4 |
| `import fractions` | 11.1 | +1.6 |
| `import argparse` | 11.3 | +1.8 |
| `import pathlib` | 11.5 | +2.0 |
| `import typing` | 10.9 | +1.4 |
| `import datetime`, `time`, `mmap`, `zlib` | 9.4 to 9.6 | about 0 |
| `import array` / `collections` | 10.2 / 10.1 | +0.8 / +0.6 |
| All imports the baseline uses | 17.5 | +7.9 |

So 8 MiB of the 56.7 MiB is import cost, and 4.9 MiB of that is `hashlib`, which only the optional `--cache` path uses.

`tracemalloc` by table (10,000 people, MiB of Python objects): the raw text of all lines is 6.6 MiB, the parsed dicts are 25.4 MiB, and the stamped copies add 11.3 MiB (they share the parsed strings but add a new dict and ints).

| Table | Rows | Raw text | Parsed dicts | Stamped copy |
|---|---|---|---|---|
| staff | 10,000 | 1.71 | 7.84 | 4.80 |
| documents | 3,075 | 1.97 | 6.01 | 1.66 |
| mail | 3,288 | 1.43 | 5.62 | 1.68 |
| chat | 1,650 | 0.45 | 1.62 | 0.84 |
| signoffs | 1,339 | 0.26 | 1.23 | 0.68 |
| questions | 1,201 | 0.28 | 1.06 | 0.61 |
| the other five | 1,941 | 0.48 | 2.05 | 0.98 |

Other `tracemalloc` figures: indexes 1.35 MiB, answers list 1.92 MiB, serialized output 0.79 MiB (770,661 bytes), peak traced 37 MiB at 10k (3.7 MiB at 1k).
These were taken on the engine just before `text.py` was added.
The new engine's batch RSS is the same to 0.3 MiB.
Findings: staff is 10,000 rows (one third of all records) but the rules read only `email` from it, and long text (document text, mail body, chat text) is only 1.6 MiB as str objects, so long text is not the main cost in this data.
The cost is the number of dict objects, held all at once.
Each partition needs only about 65 rows, so holding all 13,000 records is the waste.

Peak RSS stays high after objects are freed: after `run()` returned, in-process RSS was 52.0 MiB with answers kept, 43.0 MiB after `del` and `gc.collect()`, and 42.2 MiB after `malloc_trim(0)`, against 18.9 MiB at start.
CPython's small-object allocator returns an arena to the OS only when the whole arena is empty, so fragmented arenas stay resident.
That is why lowering the peak (never allocating it) is the only reliable method.
Freeing early does not give RSS back.

## 2. Technique table (each applied alone to the baseline)

"Saved" is baseline minus variant, in MiB of peak RSS.
Time column is wall time change.
"noise" means within plus or minus 0.03 s.

| # | Technique | 1k saved | 1k time | 10k saved | 10k time | Notes |
|---|---|---|---|---|---|---|
| 1 | Two-pass offsets, one partition at a time | 5.0 | -0.02 s | 31.0 | -0.02 s | biggest win, see section 4 |
| 2 | Lazy `import hashlib` (only in the `--cache` path) | 4.7 | noise | 4.5 | noise | one-line move |
| 3 | No `argparse`/`pathlib` (manual `sys.argv`, `os.path`) | 3.3 | -0.01 s | 3.0 | -0.03 s | also faster start-up |
| 4 | Drop unused fields (staff name/role/active, document title/author/docket, mail thread/subject, task title/summary/origin) | 0.6 | noise | 4.9 | noise | engine-coupled, see risks |
| 5 | `sys.intern` on org, room, kind, status, delivery, state, decision | 0.2 | noise | 2.1 | noise | small, safe |
| 6 | Stream answers, no `results` dict or answers list | 0.2 | noise | 1.8 | +0.02 s | cannot combine with `--cache` as written |
| 7 | Remove `typing` at runtime (`from __future__ import annotations`, `namedtuple`) | 0.7 | noise | 0.4 | noise | large diff for small gain |
| 8 | Stamp in place instead of `dict(record, ...)` | 0.1 | noise | 0.1 | noise | no gain, tables are stamped one at a time |
| 9 | `gc.disable()` at start | 0 | noise | 0 | -0.03 s | no RSS effect, possible small speed gain |
| 10 | Read bytes, `json.loads(bytes)` | 0 | noise | 0 | noise | no effect |
| 11 | `mmap` the files | 0 | noise | -0.1 | noise | pages count toward RSS, no effect |
| 12 | `PYTHONMALLOC=malloc` (env) | -0.6 | noise | -6.2 | +0.1 s | worse and slower |
| 13 | `MALLOC_ARENA_MAX=1`, `-X frozen_modules=off` | 0 | noise | 0 | noise | no effect |
| 14 | `python3 -S` | 0.2 | noise | 0.1 | noise | cannot be set by the caller anyway |
| 15 | `python3 -I -S` | n/a | n/a | n/a | n/a | breaks `import renewal` (no script dir on `sys.path`), empty output, floor 8.2 MiB |

Not prototyped, estimated from the table above: replacing `Fraction` with integer arithmetic saves about 1.6 MiB of import cost but risks the exact rounding rules, so it is not recommended.
`tuple`, `NamedTuple` or `__slots__` records instead of dicts would cut per-row memory by about half, but the rules index rows by name in many places, so every rule would change.
The partition approach already removes the need.
`gc.freeze()` is documented for fork copy-on-write sharing, not for lowering one process's RSS (measured effect in the server below: none).

## 3. Cumulative ladders (peak MiB / wall s)

Without partitioning (small wins only):

| Step | 1k | 10k |
|---|---|---|
| n0 baseline | 24.8 / 0.06 | 56.7 / 0.28 |
| n1 + lazy hashlib | 20.1 / 0.06 | 52.2 / 0.25 |
| n2 + no argparse/pathlib | 16.9 / 0.04 | 49.0 / 0.24 |
| n3 + no typing | 15.9 / 0.04 | 48.0 / 0.25 |
| n4 + drop fields, intern, in-place stamp | 15.3 / 0.03 | 43.0 / 0.24 |
| n5 + stream output | 15.2 / 0.05 | 41.2 / 0.27 |
| n6 + `gc.disable` | 15.3 / 0.03 | 41.4 / 0.26 |

With the partitioned design (same small wins stacked on it):

| Step | 1k | 10k |
|---|---|---|
| c0 partitioned only (imports `engine`, so still loads hashlib) | 19.8 / 0.04 | 25.7 / 0.26 |
| c1 + lazy hashlib | 15.2 / 0.04 | 21.1 / 0.26 |
| c2 + no argparse/pathlib | 14.6 / 0.04 | 20.5 / 0.24 |
| c3 + no typing (best) | 13.8 / 0.04 | 19.5 / 0.23 |
| c4 + drop fields, intern | 13.7 / 0.04 | 19.4 / 0.23 |
| c6 + `gc.disable` | 13.8 / 0.04 | 19.4 / 0.25 |

Once partitioned, dropping fields, interning and streaming give nothing measurable (at most 0.1 MiB), because only one room of about 65 rows is ever parsed.

## 4. The partitioned design that was prototyped

Pass 1 reads each table once as bytes and, per line, takes `id`, `org` and `room` with a regex on the line head (`{"id":"..","org":"..","room":".."`), with a full `json.loads` fallback when a line does not start that way (different key order, escapes).
It keeps only, per (org, room) and table, two `array` objects: file order `n` and byte offset.
It keeps a set of `hash((org, id))` per table to detect repeats cheaply.
If any repeat shows up, that one table falls back to the engine's own full parse, `stamp` and `dedupe`, so duplicate rules, counts and "later copy wins" stay exact.
`tasks` (400 rows) are loaded whole because every question needs its room from them.
`staff` is an offset map (`org NUL id` to `n * 2^40 + offset`), and a staff row is read by seek only when a rule asks for an email.
Questions are parsed, grouped by (org, room), and each group is answered after loading just that room's rows into a small `Store`.
`rules.py`, `text.py` and `view.py` are unchanged.
Only `load`/`engine` wiring changes.
Answers are kept as serialized strings in question order and printed in order, so output order is unchanged.
Measured peak is one room plus the index, not all rooms.

Duplicate test: a copy of the 1,000 folder with appended exact repeats, later and earlier copies, a row moved to another room, a staff email change, a blank line and reversed key order produced identical output and identical stats ("duplicates dropped 15 (differing 10)") from baseline and prototype.

Speed: the same parse work is done once, `stamp` runs only on rows of rooms that have questions, and the cache-free path skips 13,000 dict copies.
Measured 0.04 s vs 0.06 s at 1k, 0.23 to 0.26 s vs 0.28 to 0.31 s at 10k.
Cost: pass 1 touches every line with a regex and `bytes.strip`, and each room costs about 65 seeks.
`--cache` needs one extra step to keep working: hash the raw lines per partition while indexing (plus the org's staff lines), instead of `json.dumps(sort_keys)` over parsed rows.
`--baseline` (full scan per question) is an unindexed reference and should keep the old loader.

## 5. The long-lived server

### What was measured

Prototype in scratch: `Compact` engine (the offset index above, answers cached per partition in an LRU capped at 64 partitions, events appended as one JSON line to the table file and indexed by offset, cached answers for that partition dropped) against `Raw` (the baseline's loaded tables and indexes, all answers cached, re-answer the partition on each event).
The event stream was 20,000 cloned rows (mail, chat, signoffs, handoffs, reminders, access) with new ids and random times.
Correctness: after the same events, `Raw`, `Compact`, and the batch `run.py` on the event-appended folder produced the same answers (same digest at both sizes).
RSS below is current RSS after `gc.collect()`.
The harness's own `hashlib` import (+5 MiB) is excluded from "idle" and included in "final".

| Server state | Size | Idle after load | Peak in full answer pass | After 5,000 / 20,000 events | Growth |
|---|---|---|---|---|---|
| Raw (all records in memory) | 1k | 17.1 | 17.2 | 25.5 / 49.3 | about 1.6 KB per event, unbounded |
| Raw | 10k | 48.1 | 48.2 | 57.5 / 81.3 | about 1.6 KB per event, unbounded |
| Compact, on-demand (lazy) | 1k | 14.1 | 15.0 | 15.2 / 15.5 | about 0.07 KB per event |
| Compact, on-demand (lazy) | 10k | 18.1 | 21.6 | 21.8 / 22.0 | about 0.01 KB per event |
| Compact, eager full pass at start | 10k | 20.5 | 21.5 | 21.8 / 22.0 | same |

Growth of Compact is the offset arrays only (two `array` entries per event, about 12 bytes).
It is bounded by data on disk, not by traffic.
Raw growth is the full stamped dict plus strings per event.
Event throughput: Compact 38,000 to 40,000 events per second (it only appends and invalidates).
Raw 500 per second at 1k and 2,100 per second at 10k because it re-answers the partition eagerly and a partition grows with events.
Compact pays that cost on the next read instead: a cold partition costs about 3 ms (load about 65 rows, answer about 6 questions).
A full pass over 200 cold partitions took 0.62 s.
Keep the answer cache cap at or above the number of hot partitions.
With cap 64 below 200 partitions an eager full pass thrashes (the pass recomputed 136 partitions).

### Server framework and imports (median of 5, `python3 -I`, over a 9.5 MiB floor)

| Module | RSS | Cost |
|---|---|---|
| `socketserver` | 11.2 | +1.8 |
| `http.server` | 18.1 | +8.7 |
| `wsgiref.simple_server` | 18.5 | +9.0 (it imports `http.server`) |
| `asyncio` | 19.6 | +10.1 |
| `http.client` | 16.1 | +6.7 |
| `urllib.request` | 20.3 | +10.8 |
| `ssl` | 14.4 | +4.9 |
| `logging` | 13.7 | +4.3 |
| `hashlib` | 14.4 | +4.9 |
| `sqlite3`, `shutil`, `dataclasses` | 11.3, 12.2, 12.3 | +1.9, +2.7, +2.9 |

Measured server processes (10,000 folder, `Compact` lazy, 1,500 GETs then 2,000 POST events then 1,500 GETs):

| Framework | Idle | After all requests | Requests per second | Events per second |
|---|---|---|---|---|
| `socketserver.TCPServer` with a 20-line handler | 17.5 | 20.5 | 1,115 | 3,303 |
| `http.server.HTTPServer` (single thread) | 24.4 | 27.3 | 1,055 | 2,906 |
| `http.server.ThreadingHTTPServer` | 24.6 | 27.6 | 653 | 1,627 |
| `wsgiref.simple_server` | 25.2 | 28.1 | 1,050 | 2,377 |

Findings:
- `http.server` and `wsgiref` cost about 7 MiB more than a hand-rolled `socketserver` handler, and `ThreadingHTTPServer` is slower per request for no benefit at this load.
- A minimal `socketserver` handler needs care for HTTP/1.1 (the prototype closes the connection per response), request size limits and timeouts.
  If the owner prefers `http.server`, use plain `HTTPServer` (not threading), because the engine is single-writer anyway.
- `ssl`, `urllib.request`, `http.client` and `logging` cost 4 to 11 MiB. import them inside the function that makes a model call, and keep that function out of the serving process's start-up path.
  Once imported they stay resident (modules are not unloaded), so a rarely used model call can still cost +10 MiB at its first use.
Running model calls in a short-lived child process (`subprocess`, which returns the memory to the OS) is the only way to keep the server at its idle size.
- RSS after load plus 3 MiB for a warm cache is the practical steady state.
  After 5,000 more events the process stayed within 0.3 MiB.

### Other server factors

| Factor | Measurement | Recommendation |
|---|---|---|
| Unbounded `lru_cache(maxsize=None)` in `renewal/text.py` (`charges`, `source_terms`) | 864 + 200 entries and 0.84 MiB live after one 10k pass, keys hold the full text strings, so it grows with every new document in a server and never shrinks | set `maxsize` to a few thousand, or call `cache_clear()` after each partition is answered, this is the only unbounded cache found in the engine |
| Answer cache as one JSON file loaded whole (`--cache`) | `answers.json` 0.79 MiB on disk, `json.loads` of it holds 2.7 MiB live and peaks 3.6 MiB, one partition entry is 4.2 KB on disk and 16 KB live | one file per partition (`<org>_<room>.json`), read on demand into the capped LRU |
| Model-explanation cache | not measured at this commit (no model client in this tree then, `renewal/llm.py` now holds an LRU plus a disk cache for Gemini 3.1 Flash-Lite explanations) | same rule: per-partition file on disk plus an LRU with a size cap, never one dict that grows |
| Per-IP rate-limit state | plain dict, 100,000 IPs: 17.8 MiB, `OrderedDict` capped at 4,096 entries with oldest-first eviction: 1.0 MiB | cap the dict and evict by oldest, store only (last time, count), expire entries older than the window |
| Long text (document text, mail body, chat text) | 1.6 MiB as str objects at 10k (0.96 + 0.49 + 0.17) | already out of memory in the partitioned design (rows are parsed per partition, then dropped), for evidence requests, read the line by its stored offset, storing only extracted terms would save at most 1.6 MiB and bakes engine knowledge into the loader, so it is not recommended |
| Loading only the requested company size | at one size the offset index is 1.4 MiB over floor at 1k and 4.5 MiB at 10k (lazy) | key everything by data folder and build the index on first request for that folder, never preload both sizes, and cap the number of resident indexes |
| `gc` settings | server run with gc on, off and `gc.freeze()` after load: RSS 22.0 MiB in all three, speed within noise | leave gc on (default), `gc.freeze` helps only forked workers |
| `PYTHONMALLOC=malloc` | 22.5 vs 22.0 MiB steady, 18.8 vs 18.1 idle, slower | do not use |
| RSS after freeing | batch in-process: 52.0 to 43.0 to 42.2 MiB (`malloc_trim`) against 18.9 at start | peaks are permanent, design so the peak is small (partition at a time, capped caches), do not rely on freeing |

## 6. Ranked recommended plan

1.
Partition-at-a-time loading from a byte-offset index (section 4).
   Saves 5.0 MiB at 1k and 31.0 MiB at 10k, and is slightly faster.
   Keep the engine rules unchanged.
   Keep the full-parse dedupe fallback so repeats stay exact.
2.
Make imports lazy or lighter, in this order: `hashlib` (4.5 to 4.7 MiB, only for `--cache`), `argparse` and `pathlib` (3.0 to 3.3 MiB. use `sys.argv` and `os.path`, import `pathlib` only in the cache branch), `typing` at runtime (0.4 to 1.0 MiB, optional).
   Together 8 to 9 MiB at both sizes, no speed cost, faster start-up.
3.
Server state: use the compact index and answers in a capped LRU (idle 18 MiB at 10k and flat over 20,000 events, against 48 MiB growing 1.6 KB per event).
   Append events to the table file and index their offset.
   Invalidate only that partition's cached answers.
   Re-answer on the next read (or eagerly, about 3 ms).
4.
Replace `http.server` or `wsgiref` with a minimal `socketserver` handler, or at least plain `HTTPServer`, for about 7 MiB. import `ssl`, `urllib` and any model client only inside the call that needs them, or in a short-lived child process.
5.
Bound every cache: cap the two `lru_cache(maxsize=None)` in `text.py`, store answer and model caches per partition on disk plus an LRU, and cap per-IP rate-limit state with expiry (17.8 MiB down to 1.0 MiB at 100,000 IPs).
6.
Optional, only if the batch run stays on the old loader: drop unused fields (4.9 MiB at 10k), `sys.intern` (2.1 MiB), stream output (1.8 MiB).
   They give nothing on top of item 1.
7.
Do not bother: `gc.disable`/`gc.freeze`, reading bytes, `mmap`, in-place stamping, `PYTHONMALLOC`, `MALLOC_ARENA_MAX`, `-X frozen_modules`.
   None moved RSS by more than 0.1 MiB, and `PYTHONMALLOC=malloc` cost 6 MiB.

## 7. What cannot be removed (the floor)

- `python3 -c pass` is 9.6 MiB (8.2 MiB with `-S`, but `-S` and `-I` cannot be chosen by a caller who runs `python3 run.py`, and `-I` breaks `import renewal`).
- The imports the engine truly needs add about 2.5 MiB (`json` 1.7, `re` 1.4, `fractions` 1.6, `array` 0.8, `collections` 0.6, shared pieces overlap), so the practical floor is about 12 MiB.
- Measured best batch run is 13.8 MiB at 1k and 19.5 MiB at 10k, so only 2 MiB (1k) and 7 MiB (10k) are above the floor.
- A server adds its network layer on top: 1.8 MiB for `socketserver`, 8.7 MiB for `http.server`.

## 8. Risks for correctness

- Isolation by org and room: the index key is (org, room).
  `tasks` are keyed (org, id), and staff are keyed by `org NUL id`.
  A row whose `org` or `room` cannot be read from the line head goes through the full-parse fallback, never guessed.
  The partition loader must never read a row outside the asked (org, room), and a unit test should assert that rows of another org with the same id and room are invisible.
- As-of reads: unchanged, because `seen()` and `in_force()` still run on the same stamped rows in the same `_n` order.
  Offsets are stored in file order and rows are re-read in that order, so `_n` ties break the same.
  Do not reorder rows by time when building the arrays.
- Dedupe: the engine dedupes by (org, id), and the same id may sit in two rooms of one org.
  The prototype's hash set detects any repeat anywhere in a table and then uses the engine's own `dedupe` for that whole table, so the result is exact.
  A hash collision only causes the slow path, never a wrong answer.
  A new event with an existing (org, id) in the server must go through the same rule (later `at` wins, file order breaks ties), which the offset-append design does not yet do: the prototype only handles new ids.
  Decide the event rule before building it.
- Staff rows read by offset keep their file-order `_n`, packed as `n * 2^40 + offset`, so the row is identical to the baseline's.
  The packing overflows above 1 TiB of file, and `array('I')` above 4 billion lines.
  Neither is a concern at this scale.
- Binary line splitting treats only `\n` as a line end, while text mode also splits on a lone `\r`.
  A raw carriage return cannot appear inside a JSON string, so only malformed files could differ.
- Dropping fields is coupled to the rules: any new rule that reads `title`, `subject`, `name` or `role` breaks silently.
  That is another reason to prefer partition loading over field dropping.
- `text.py` writes warnings to stderr from inside cached functions.
  Capping or clearing the cache makes a warning repeat.
  Output on stdout is unchanged.
- A server that appends to the table file needs a single writer, an `fsync` policy, and a torn-line check at start-up (ignore a final line without a newline), or a crash leaves a half line that breaks the next scan.
- The prototype did not implement `--cache` or `--baseline`.
  The hashing change in section 4 is untested.
- Another agent is editing `renewal/`.
  The prototype reuses `stamp`, `dedupe`, `answer`, `partition_of` and `Store` unchanged, so changes to their signatures need a matching change in the loader.

## 9. Sources

- Python docs, `gc` (`gc.disable`, `gc.freeze`, fork copy-on-write purpose): https://docs.python.org/3/library/gc.html
- Python docs, command line (`-S`, `-I`, `-X importtime`, `PYTHONMALLOC`): https://docs.python.org/3/using/cmdline.html
- Python docs, `tracemalloc`: https://docs.python.org/3/library/tracemalloc.html
- Python docs, `sys.intern`: https://docs.python.org/3/library/sys.html#sys.intern
- Python docs, `json` (`object_pairs_hook`, bytes input): https://docs.python.org/3/library/json.html
- Python docs, `mmap`: https://docs.python.org/3/library/mmap.html
- Python docs, `__slots__`: https://docs.python.org/3/reference/datamodel.html#slots
- Python docs, memory management and allocators: https://docs.python.org/3/c-api/memory.html
- Python docs, `functools.lru_cache` (`maxsize=None` is unbounded): https://docs.python.org/3/library/functools.html#functools.lru_cache
- CPython small-object allocator (arenas are freed only when empty): https://github.com/python/cpython/blob/main/Objects/obmalloc.c
- Instagram Engineering, "Dismissing Python Garbage Collection at Instagram": https://instagram-engineering.com/dismissing-python-garbage-collection-at-instagram-4dca40b29172 (the original URL redirects.
  The page was not read in this session, so its claims are not used above)
- glibc `malloc_trim` manual: https://man7.org/linux/man-pages/man3/malloc_trim.3.html
- Python docs, `socketserver`, `http.server`, `wsgiref`: https://docs.python.org/3/library/socketserver.html, https://docs.python.org/3/library/http.server.html, https://docs.python.org/3/library/wsgiref.html

Only the `gc` and command-line pages were read during this work.
The other links are cited from memory of their content and were not re-read.
All numbers in the tables are measurements from this machine, not from those sources.
