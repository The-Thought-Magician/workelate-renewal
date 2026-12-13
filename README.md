# WorkElate Renewal agent

An assistant for the WorkElate challenge "Are the 12 buses booked?".
It answers time-stamped procurement questions from JSONL event logs and explains each answer with record IDs.

The agent reads the event logs through one read path, computes the five answer groups in code, and writes a JSONL answer file that the challenge checker accepts.
A chat route can also explain an answer in words with a model; every figure, record ID and person name in that text is checked against the computed facts, and a failing text is replaced by the plain facts.
Tests pass on Python 3.9, 3.12 and 3.14.

## Layout

| Path | What it holds |
| --- | --- |
| `run.py` | Prints one JSON answer per question for a data folder. |
| `demo.py` | Shows one answer, one task replay or one live event as readable text. |
| `server.py` | The local JSON server: `/answer`, `/chat`, `/record`, `/event`, `/questions` and `/tasks`. |
| `bench.py` | Fills the timing table on this machine. |
| `bench_model.py` | An optional comparison: Gemini answers the whole pilot in one Batch API request. Not run yet. |
| `renewal/` | The agent code: loading and indexing, the rules, evidence, tools, fact lines, the guard and the model call. |
| `api/` | The Vercel Python function that serves the same routes. |
| `web/` | The Next.js page that talks to the API. |
| `tests/` | The unit tests. |
| `out/` | The committed outputs: `pilot.jsonl` for 1,000 people and `rollout.jsonl` for 10,000. |
| `docs/` | The architecture diagram, the plan page and the memory research. |
| `challenge/` | The participant kit, unchanged: story, case file, data guide, starter, checker and data for 1,000 and 10,000 people. |

## Run

Use Python 3.9 or later and the standard library only.

```sh
python3 run.py challenge/data/1000/renewal > out/pilot.jsonl
python3 demo.py challenge/data/1000/renewal --question x29e267e6f08b
python3 demo.py challenge/data/1000/renewal --replay <task id>
python3 server.py --port 8080
python3 -m unittest tests.test_engine tests.test_mutations tests.test_evidence tests.test_agent tests.test_live_claude tests.test_vercel tests.test_bench_model
python3 bench.py --runs 5 --sizes 1000 10000
```

`run.py` prints one JSON answer per question and needs only the data folder.
It reads the folder through a byte-offset index, one partition at a time, and `--baseline` runs the unindexed scan with byte-identical output.
`demo.py` shows one answer or one task replay as readable text; nothing is sent or booked.
`server.py` is the local JSON server.
`bench.py` fills the timing table on this machine.

## Hosted API

`api/index.py` serves the same routes as a Vercel Python function; `vercel.json` sends every path to it.
Deploy from the repo root.

| Route | Access | What it does |
| --- | --- | --- |
| `GET /health` | Public | Returns `{"ok": true}`. |
| `GET /questions?size=1000` or `10000` | Public | Returns every question of that size as `{id, org, viewer, task, at, text, task_title, asker_name}` in file order; the title and the asker's staff name are null when unknown. It makes no model call. |
| `GET /tasks?size=1000` or `10000` | Public | Returns one `{id, org, title, owner_name, due, questions, lot, desk, city, outcome}` per task that has questions; `outcome` is `{reserved, state, action}` at the latest question whose asker can see the task (state and action are null when none can), and `city` is null when the agreement title names none. The outcomes are computed once per process. It makes no model call. |
| `POST /answer` | Public | Returns the five groups, drafts, evidence and `people` (staff ID to name for the staff the answer names) and `approval_detail` (policy limits, quote revision, and each sign-off's signer and decision). Takes `question` (an id) or `org`, `viewer`, `task`, `at`. It makes no model call. |
| `POST /chat` | Needs header `X-Renewal-Key` | Explains the answer in words with the model, then checks the text. Takes `question` or `org`, `viewer`, `task`, `at`, plus `message`. |
| `POST /record` | Needs header `X-Renewal-Key` | Returns one record the question's viewer can see at the question's clock (or the name of a staff member the answer names), as `{ok, visible, table, record}`, or `{visible: false}`. Takes `size`, `question` and `id`. It makes no model call. |
| `POST /timeline` | Needs header `X-Renewal-Key` | The owner's view of one task: every record of the task's room as `{id, table, lane, at, kind, summary, visible, why}` in time order (`visible` says whether the question's as-of View shows it; `why` is `future`, `not in force` or `access` when it does not), at most 300 rows with the full `count`, and `markers` `{promise_due, cutoff, stops}` where each stop is `{id, at, viewer, name, allowed}`. Lanes are `supplier`, `approvals`, `followup` and `reminders`. It includes records the asker cannot see. Takes `size` and `question`. It makes no model call. |
| `POST /event` | Off | Always returns 403 when hosted. |

Set these environment variables on Vercel:

| Variable | Purpose |
| --- | --- |
| `GEMINI_API_KEY` | Key for the model behind `/chat`. |
| `RENEWAL_CHAT_KEY` | The value callers must send in `X-Renewal-Key` for `/chat` and `/record`. If unset, they return 403; a wrong or missing key returns 401. |
| `RENEWAL_DAILY_USD` | Daily model spend cap in US dollars; the default is 0.50. |

The function keeps its state and cost log under the temp directory, so the cap counts per running instance.
Callers are rate limited by the first address in `X-Forwarded-For`.

## Check an output file

Run from `challenge/` with Python 3.9 or later:

```sh
python3 starter.py data/1000/renewal > pilot.jsonl
python3 check.py renewal 1000 pilot.jsonl
```

The starter writes only question IDs, so the checker reports zero points until the agent exists.
