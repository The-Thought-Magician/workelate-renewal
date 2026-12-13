# Team submission · Are the 12 buses booked?

**Team** Chiranjeet Mishra   **Members** Chiranjeet Mishra

## How to reproduce the result

- Python 3.9 or later, standard library only.
  There are no dependencies and no setup step.
- One command reads any folder that contains `questions.jsonl` and prints JSON Lines:

  ```sh
  python3 run.py challenge/data/1000/renewal > pilot.jsonl
  python3 run.py challenge/data/10000/renewal > rollout.jsonl
  ```

- The graded answers use no model, no service and no network, so their cost is zero.
  A model is used only for optional chat explanations in the demo and the hosted view: Gemini 3.1 Flash-Lite at USD 0.25 per million input tokens and USD 1.50 per million output tokens, about USD 0.001 per explained question, with a daily cap of USD 0.50.
  Code computes every value first, and the model only puts the computed facts into words.
  A replayed question is served from a cache and costs nothing.
- Included outputs are `out/pilot.jsonl` and `out/rollout.jsonl`.
  The checker reports `Correct groups 605/605 | 20.00/20` and `PASS` for 1,000 people, and `Correct groups 6005/6005 | 20.00/20` and `PASS` for 10,000 people.
- Tests: `python3 -m unittest tests.test_engine tests.test_mutations tests.test_evidence tests.test_agent tests.test_live_claude tests.test_vercel tests.test_bench_model`.
- `bench_model.py` is an optional comparison in which Gemini answers the whole pilot in one Batch API request; it has not been run yet.

## One decision in plain English

**What Leena asked.**
Question `x29e267e6f08b`, Monday 14 December 2026 at 16:12 IST, from Leena Das (`xaa10b75e30fd`), about task `x79d7179279ab`: did we actually reserve the buses, the supplier says the price went up 8%, is that the full increase, and who needs to do what before five?

**Answer.**
The buses are not reserved.
No delivered message starting `HOLD PN-N12 / ` has reached the agreement's booking desk `pune.nights@copperleaf.example`, and the cut-off is 17:00 IST.
Arjun Mehta (`x3a55a8c76652`) still owns the follow-up, because no handoff has been accepted.
His promise was due at 15:30 IST, so it is overdue.
The real increase is INR 5,28,000 a year, which is 10% (1000 bps), not 8%.
The VP has not cleared the new price, so the next step is to request a capacity-only hold now and keep the price decision separate.
The existing reminder already matches, so it is kept rather than duplicated.

**Supporting records.**
- Signed agreement `xe0bab9171b00` and its signed rider `xf193cf1f065f`: original annual charge INR 48,00,000, current annual charge INR 52,80,000.
- Quote `xd45d4a1e193d` (revision 2) attached to supplier mail `x644f190f879f`: annual INR 58,08,000, year one INR 59,28,000.
- Policy `xd08f8b22adbc`: limits of 6% and INR 58,00,000, both exceeded.
- VP sign-off `x89062471f7b3` says `hold`, and finance sign-off `x31a1fa36f089` says `cleared`, so the price is not cleared.
- Latest VP instruction `xec21a9c1ba3a` does not pause supplier contact.
- Reminder `x414554e45b39` is the one live reminder for the task.

**One record rejected, and why.**
The supplier's letter `x644f190f879f` says the price rises 8%.
That figure is the Fleet line alone: INR 4,75,200 a month is INR 57,02,400 a year, which is 8.0% above the current INR 52,80,000.
The agreement makes the Dispatch line mandatory, and it adds INR 8,800 a month.
With it the offer is INR 58,08,000 a year, so the real increase is 10%.
The engine finds this claim in the visible mail and compares it with the computed rate on its own, without any rule written for this case.
Other tempting records it rejects at the same moment, each with its reason:
- an unsigned draft of the rider (`x2b8877701fcd`);
- a quote that was never issued (`xcea795a80f20`);
- quotes not sent from the agreement's supplier address (`xafe475799c66`, `x1620943281ba`);
- a HOLD sent to the wrong desk (`x5b4e22c39057`), a bounced one (`xae6c6cc6e6b2`) and an unsent draft (`x1a9f7e83fac9`);
- a sign-off by someone who is not the policy's officer (`x06aa4102b8aa`).

**Replaying a duplicate.**
`python3 demo.py challenge/data/1000/renewal --duplicate x29e267e6f08b` applies reminder event `x414554e45b39` a second time.
All 7 answers for that room stay the same, no row is written, and there is still one reminder for the task.
Records are identified by organisation and record ID, and an identical copy is the same event.

**Receiving an update.**
`python3 demo.py challenge/data/1000/renewal --replay x79d7179279ab` steps through the task's questions in time order and shows each change:
- 16:24: handoff `x130512d1091d` is accepted, so the owner becomes Nisha Paul (`xac8a486478f2`) and the reminder is replaced for her.
- 16:36: offer revision 3 (`x35ec18e5b3f6`) arrives by mail and brings the increase down to 409 bps.
- 16:43: both sign-offs clear revision 3, so the next step becomes a human price review.
- 16:48: Nisha's HOLD (`x1621e74b446a`) is delivered, so the follow-up is late but closed, and the reminder is cancelled.
- 17:01: nothing new happens.

A second viewer asking at 16:12 without access gets nulls for every group and sees nothing.

**Private material.**
The demo shows record IDs and figures only to the authorised viewer.
The supplier draft is a code template that asks only for capacity.
A check withholds it if it ever contains an amount, a limit, a policy or an approval word.
Every draft is marked as a simulation, and nothing is sent, signed or booked.

## Performance

**Machine.**
AMD Ryzen 7 260 with 12 cores and 15.6 GiB RAM, running Linux 6.18 on WSL2 with Python 3.14.4.

**Baseline.**
The same rules and the same answers, but every question scans the full tables with no index (`python3 run.py FOLDER --baseline`).

**Entry.**
- Records are indexed by byte offset per organisation and room.
- One partition is loaded and answered at a time.
- Long text is kept only while its partition is answered.
- Caches are capped.

**Method.**
- Every number comes from `python3 bench.py` on the same questions and machine, as the median of 5 runs.
- Total seconds is the wall clock of the full command, including loading the input and writing the output.
- Peak memory is `getrusage(RUSAGE_CHILDREN).ru_maxrss` of a fresh child process per run.
- Time after one update changes one sign-off in one room.
  - Cold means a fresh command reusing its per-partition disk cache.
  - Warm means a running process applies the event in memory.
- Checker points come from `challenge/check.py`.

| People | Approach | Total seconds | Peak memory in MiB | Time after one update | Checker points |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1,000 | Baseline | 0.07 | 15.8 | 0.07 s, full re-run | 20/20 |
| 1,000 | Entry | 0.05 | 13.1 | 0.04 s cold, 0.0013 s warm | 20/20 |
| 10,000 | Baseline | 4.22 | 45.1 | 4.30 s, full re-run | 20/20 |
| 10,000 | Entry | 0.27 | 16.4 | 0.11 s cold, 0.0010 s warm | 20/20 |

Python itself takes about 9.6 MiB on this machine, so the entry uses about 7 MiB above the interpreter at 10,000 people.
The hosted API was not measured for this table.

**Which records did you have to read again after a change?**
On a cold re-run, every file is hashed per partition from its raw bytes.
Only the partition whose bytes changed is parsed and answered again.
In the running process, the new event is appended to a separate overlay folder, never to the input, and only the questions of that event's organisation and room are answered again.
A staff record has no room, so a staff change re-answers every partition of its organisation.

**What still fails or needs human judgement?**
- Nothing fails on either size, and 99 hand-written blind cases (775 groups) and 6 meaning-preserving rewrites of the data give the expected answers.
- The guide leaves some boundaries open, and these readings are ours:
  - at exactly the promised minute, the follow-up is still `open` and a delivery is `kept`;
  - a revocation recorded at the question minute removes access;
  - each officer's latest sign-off ID is reported even when it does not approve;
  - only the latest reminder row for a task decides whether one is live.
- Agreement and quote text is read by what each sentence is for, with small keyword lists.
  Wording far outside those lists is reported on the error stream rather than guessed.
- Price review stays with a person: the assistant only shows approved figures and never agrees to a price.
- Model explanations are checked against the computed facts before they are shown, and fall back to plain facts when the check fails.
- The tests and both outputs were checked on Python 3.9, 3.12 and 3.14.
