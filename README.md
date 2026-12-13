# WorkElate Renewal agent

An assistant for the WorkElate challenge "Are the 12 buses booked?".
It answers time-stamped procurement questions from JSONL event logs and explains each answer with record IDs.

The agent is not built yet.
This repo holds the challenge kit, the design and the research behind it.

## Layout

| Path | What it holds |
| --- | --- |
| `challenge/` | The participant kit, unchanged: story, case file, data guide, starter, checker and data for 1,000 and 10,000 people. |
| `docs/architecture/` | The architecture diagram. `architecture.py` draws `architecture.html`; the PNG is exported from it. |
| `docs/plan/` | The plan page published as an artifact, with its copy of the diagram. |
| `docs/research/agent-memory.md` | Which memory design the agent should use, with the four research notes it draws on in `agent-memory-notes/`. |

## Run

Use Python 3.9 or later and the standard library only.

```sh
python3 run.py challenge/data/1000/renewal > out/pilot.jsonl
python3 demo.py challenge/data/1000/renewal --question x29e267e6f08b
python3 demo.py challenge/data/1000/renewal --replay <task id>
python3 server.py --port 8080
python3 -m unittest tests.test_engine tests.test_mutations tests.test_evidence tests.test_agent tests.test_live_claude tests.test_vercel
python3 bench.py --runs 5 --sizes 1000 10000
```

`run.py` prints one JSON answer per question and needs only the data folder.
`demo.py` shows one answer or one task replay as readable text; nothing is sent or booked.
`server.py` is the local JSON server.
`bench.py` fills the timing table on this machine.

## Hosted API

`api/index.py` serves the same routes as a Vercel Python function; `vercel.json` sends every path to it.
Deploy from the repo root.

| Route | Access | What it does |
| --- | --- | --- |
| `GET /health` | Public | Returns `{"ok": true}`. |
| `GET /questions?size=1000` or `10000` | Public | Returns every question of that size as `{id, org, viewer, task, at, text}` in file order. It makes no model call. |
| `POST /answer` | Public | Returns the five groups, drafts and evidence. Takes `question` (an id) or `org`, `viewer`, `task`, `at`. It makes no model call. |
| `POST /chat` | Needs header `X-Renewal-Key` | Explains the answer in words with the model, then checks the text. Takes `question` or `org`, `viewer`, `task`, `at`, plus `message`. |
| `POST /event` | Off | Always returns 403 when hosted. |

Set these environment variables on Vercel:

| Variable | Purpose |
| --- | --- |
| `GEMINI_API_KEY` | Key for the model behind `/chat`. |
| `RENEWAL_CHAT_KEY` | The value callers must send in `X-Renewal-Key`. If unset, `/chat` returns 403; a wrong or missing key returns 401. |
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
