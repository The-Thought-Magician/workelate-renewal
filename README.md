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
| `docs/plan/` | The plan page published as a claude.ai artifact, with its copy of the diagram. |
| `docs/research/agent-memory.md` | Which memory design the agent should use, with the four research notes it draws on in `agent-memory-notes/`. |

## Check an output file

Run from `challenge/` with Python 3.9 or later:

```sh
python3 starter.py data/1000/renewal > pilot.jsonl
python3 check.py renewal 1000 pilot.jsonl
```

The starter writes only question IDs, so the checker reports zero points until the agent exists.
