# WorkElate Renewal agent

A 90-second voice note about the project is in [docs/voice/voice-note.mp3](docs/voice/voice-note.mp3), with its script in [docs/voice/script.txt](docs/voice/script.txt). The voice is generated with Gemini text-to-speech from my own script.

My design page is here: https://claude.ai/artifact/22njiesBwqunxx7byJLxve

The live view is at https://workelate-view-2a12b2.vercel.app and the password is `6jmJ3wM6jQCcQUp3vt6Aph73`.
The public API is at https://workelate-renewal-api.vercel.app (try `/health`).
My research on how WorkElate's Chief agent should handle memory is here: https://claude.ai/artifact/5KxcVpNBtNunueTcgr7Me2

I built this for the WorkElate challenge "Are the 12 buses booked?".
It answers time-stamped procurement questions from JSONL event logs and explains each answer with record IDs.

The agent reads the event logs through one read path, computes the five answer groups in code and writes a JSONL file that the challenge checker accepts.
A chat route can also explain an answer in words with a model.
Every figure, record ID and person name in that text is checked against the computed facts.
If a text fails the check, the plain facts replace it.
The tests pass on Python 3.9, 3.12 and 3.14.

## Layout

| Path | What it holds |
| --- | --- |
| `run.py` | Prints one JSON answer per question for a data folder. This is the graded command. |
| `scripts/demo.py` | Shows one answer, one task replay or one live event as readable text. |
| `scripts/bench.py` | Fills the timing table on this machine. |
| `scripts/bench_model.py` | A one-off comparison where Gemini answers the whole pilot in one Batch API job. It scores 0.40/20, and SUBMISSION has the details. |
| `renewal/` | The agent code: loading and indexing, the rules, evidence, tools, fact lines, the guard and the model call. |
| `renewal/server.py` | The local JSON server: `/answer`, `/chat`, `/record`, `/event`, `/questions` and `/tasks`. |
| `api/` | The Vercel Python function that serves the same routes. |
| `web/` | The Next.js page that talks to the API. |
| `tests/` | The Python unit tests in `tests/python/`, with the hand-written blind cases and the mutation tests. |
| `out/` | The committed outputs: `pilot.jsonl` for 1,000 people and `rollout.jsonl` for 10,000. |
| `docs/` | The architecture diagram, my design page in `docs/design/` and the memory research. |
| `challenge/` | The organisers' kit, unchanged: story, case file, data guide, starter, checker and data for 1,000 and 10,000 people. |

## Run

Use Python 3.9 or later. It needs the standard library only.
Run every command from the repo root.

```sh
python3 run.py challenge/data/1000/renewal > out/pilot.jsonl
python3 run.py challenge/data/1000/renewal --agent-count
python3 run.py challenge/data/1000/renewal --agent > out/pilot-agent.jsonl
python3 scripts/demo.py challenge/data/1000/renewal --question x29e267e6f08b
python3 scripts/demo.py challenge/data/1000/renewal --replay <task id>
python3 -m renewal.server --port 8080
python3 -m unittest discover -s tests/python
python3 scripts/bench.py --runs 5 --sizes 1000 10000
```

`run.py` prints one JSON answer per question and needs only the data folder.
It reads the folder through a byte-offset index, one partition at a time.
`--baseline` runs the unindexed scan with byte-identical output.
`--agent` sends every question through a model in two Gemini Batch jobs, one tool call and one plain reply each, and still prints the same answers, while the replies go to `out/agent-replies.jsonl` (change it with `--replies`) and `--agent-count` prints the projected cost without generating anything.
`scripts/demo.py` shows one answer or one task replay as readable text. Nothing is sent or booked.
`renewal/server.py` is the local JSON server.
`scripts/bench.py` fills the timing table on this machine.
GitHub runs the tests, both outputs and the checker on every push.

## Hosted API

`api/index.py` serves the same routes as a Vercel Python function, and `vercel.json` sends every path to it.
Deploy from the repo root.

| Route | Access | What it does |
| --- | --- | --- |
| `GET /health` | Public | Returns `{"ok": true}`. |
| `GET /questions?size=1000` or `10000` | Public | Returns every question of that size as `{id, org, viewer, task, at, text, task_title, asker_name}` in file order. The title and the asker's staff name are null when unknown. It makes no model call. |
| `GET /tasks?size=1000` or `10000` | Public | Returns one `{id, org, title, owner_name, due, questions, lot, desk, city, outcome}` per task that has questions. `outcome` is `{reserved, state, action}` at the latest question whose asker can see the task. State and action are null when none can. `city` is null when the agreement title names none. The outcomes are computed once per process. It makes no model call. |
| `POST /answer` | Public | Returns the five groups, drafts, evidence, `people` (staff ID to name for the staff the answer names) and `approval_detail` (policy limits, quote revision, and each sign-off's signer and decision). Takes `question` (an id) or `org`, `viewer`, `task`, `at`. It makes no model call. |
| `POST /chat` | Needs header `X-Renewal-Key` | Explains the answer in words with the model, then checks the text. Takes `question` or `org`, `viewer`, `task`, `at`, plus `message`. |
| `POST /record` | Needs header `X-Renewal-Key` | Returns one record the question's viewer can see at the question's clock (or the name of a staff member the answer names), as `{ok, visible, table, record}`, or `{visible: false}`. Takes `size`, `question` and `id`. It makes no model call. |
| `POST /timeline` | Needs header `X-Renewal-Key` | The owner's view of one task. It returns every record of the task's room as `{id, table, lane, at, kind, summary, visible, why}` in time order. `visible` says whether the question's as-of View shows the record, and `why` is `future`, `not in force` or `access` when it does not. It returns at most 300 rows with the full `count`, and `markers` `{promise_due, cutoff, stops}` where each stop is `{id, at, viewer, name, allowed}`. Lanes are `supplier`, `approvals`, `followup` and `reminders`. It includes records the asker cannot see. Takes `size` and `question`. It makes no model call. |
| `POST /event` | Off | Always returns 403 when hosted. |

Set these environment variables on Vercel:

| Variable | Purpose |
| --- | --- |
| `GEMINI_API_KEY` | Key for the model behind `/chat`. |
| `RENEWAL_CHAT_KEY` | The value callers must send in `X-Renewal-Key` for `/chat`, `/record` and `/timeline`. If it is unset, they return 403. A wrong or missing key returns 401. |
| `RENEWAL_DAILY_USD` | Daily model spend cap in US dollars. The default is 0.50. |

The function keeps its state and cost log under the temp directory, so the cap counts per running instance.
Callers are rate limited by the first address in `X-Forwarded-For`.

## Check an output file

Run this from the repo root with Python 3.9 or later:

```sh
python3 run.py challenge/data/1000/renewal > pilot.jsonl
python3 challenge/check.py renewal 1000 pilot.jsonl
```

The organisers' starter writes only question IDs, so it scores zero points. My agent scores 20/20.
