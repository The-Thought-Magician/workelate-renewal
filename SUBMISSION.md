# Team submission · Are the 12 buses booked?

**Team** Chiranjeet Mishra   **Members** Chiranjeet Mishra

## How to reproduce the result

- I use Python 3.9 or later and the standard library only.
  There are no dependencies and no setup step.
- One command reads any folder that contains `questions.jsonl` and prints JSON Lines:

  ```sh
  python3 run.py challenge/data/1000/renewal > pilot.jsonl
  python3 run.py challenge/data/10000/renewal > rollout.jsonl
  ```

- The graded answers use no model, no service and no network, so their cost is zero.
  A model is used only for the optional chat explanations in the demo and the hosted view.
  It is Gemini 3.1 Flash-Lite at USD 0.25 per million input tokens and USD 1.50 per million output tokens.
  That is about USD 0.001 per explained question, with a daily cap of USD 0.50.
  Code computes every value first, and the model only puts the computed facts into words.
  A replayed question is served from a cache and costs nothing.
- The included outputs are `out/pilot.jsonl` and `out/rollout.jsonl`.
  The checker reports `Correct groups 605/605 | 20.00/20` and `PASS` for 1,000 people.
  It reports `Correct groups 6005/6005 | 20.00/20` and `PASS` for 10,000 people.
- Tests: `python3 -m unittest discover -s tests/python`.
- `scripts/bench_model.py` is a one-off comparison where Gemini answers the whole pilot in one Batch API job. The full run cost USD 0.1009.

## One decision in plain English

Leena Das (`xaa10b75e30fd`) asked question `x29e267e6f08b` on Monday 14 December 2026 at 16:12 IST, about task `x79d7179279ab`.
She wanted to know three things.
Did we actually reserve the buses? The supplier says the price went up 8%, so is that the full increase? And who needs to do what before five?

The buses are not reserved.
No delivered message starting `HOLD PN-N12 / ` has reached the agreement's booking desk `pune.nights@copperleaf.example`, and the cut-off is 17:00 IST.
Arjun Mehta (`x3a55a8c76652`) still owns the follow-up because no handoff has been accepted.
His promise was due at 15:30 IST, so it is overdue.
The real increase is INR 5,28,000 a year. That is 10% (1000 bps), not 8%.
The VP has not cleared the new price, so the next step is to request a capacity-only hold now and keep the price decision separate.
The existing reminder already matches, so I keep it and don't duplicate it.

These records support the answer:
1. Signed agreement `xe0bab9171b00` and its signed rider `xf193cf1f065f`. The original annual charge is INR 48,00,000 and the current one is INR 52,80,000.
2. Quote `xd45d4a1e193d` (revision 2), attached to supplier mail `x644f190f879f`. It is INR 58,08,000 a year and INR 59,28,000 in year one.
3. Policy `xd08f8b22adbc`. Its limits are 6% and INR 58,00,000, and the quote exceeds both.
4. VP sign-off `x89062471f7b3` says `hold`, and finance sign-off `x31a1fa36f089` says `cleared`. So the price is not cleared.
5. The latest VP instruction `xec21a9c1ba3a` does not pause supplier contact.
6. Reminder `x414554e45b39` is the one live reminder for the task.

I reject the supplier's letter `x644f190f879f`, which says the price rises 8%.
That figure covers the Fleet line alone. INR 4,75,200 a month is INR 57,02,400 a year, which is 8.0% above the current INR 52,80,000.
The agreement makes the Dispatch line mandatory, and it adds INR 8,800 a month.
With it the offer is INR 58,08,000 a year, so the real increase is 10%.
The engine finds this claim in the visible mail and compares it with the computed rate on its own. I wrote no rule for this case.
At the same moment it rejects other tempting records, each with its reason:
1. An unsigned draft of the rider (`x2b8877701fcd`).
2. A quote that was never issued (`xcea795a80f20`).
3. Quotes not sent from the agreement's supplier address (`xafe475799c66`, `x1620943281ba`).
4. A HOLD sent to the wrong desk (`x5b4e22c39057`), a bounced one (`xae6c6cc6e6b2`) and an unsent draft (`x1a9f7e83fac9`).
5. A sign-off by someone who is not the policy's officer (`x06aa4102b8aa`).

To replay a duplicate, run `python3 scripts/demo.py challenge/data/1000/renewal --duplicate x29e267e6f08b`.
It applies reminder event `x414554e45b39` a second time.
All 7 answers for that room stay the same, no row is written and there is still one reminder for the task.
Records are identified by organisation and record ID, so an identical copy is the same event.

To receive an update, run `python3 scripts/demo.py challenge/data/1000/renewal --replay x79d7179279ab`.
It steps through the task's questions in time order and shows each change:
1. At 16:24 handoff `x130512d1091d` is accepted. The owner becomes Nisha Paul (`xac8a486478f2`) and the reminder is replaced for her.
2. At 16:36 offer revision 3 (`x35ec18e5b3f6`) arrives by mail and brings the increase down to 409 bps.
3. At 16:43 both sign-offs clear revision 3, so the next step becomes a human price review.
4. At 16:48 Nisha's HOLD (`x1621e74b446a`) is delivered. The follow-up is late but closed, and the reminder is cancelled.
5. At 17:01 nothing new happens.

A second viewer who asks at 16:12 without access gets nulls for every group and sees nothing.

The demo keeps private material out.
It shows record IDs and figures only to the authorised viewer.
The supplier draft is a code template that asks only for capacity.
A check withholds it if it ever contains an amount, a limit, a policy or an approval word.
Every draft is marked as a simulation, and nothing is sent, signed or booked.

## Performance

I ran everything on an AMD Ryzen 7 260 with 12 cores and 15.6 GiB RAM, under Linux 6.18 on WSL2 with Python 3.14.4.

The baseline uses the same rules and gives the same answers, but every question scans the full tables with no index (`python3 run.py FOLDER --baseline`).

The entry works in four steps:
1. It indexes records by byte offset per organisation and room.
2. It loads and answers one partition at a time.
3. It keeps long text only while its partition is answered.
4. It caps its caches.

This is how I measured:
1. Every number comes from `python3 scripts/bench.py` on the same questions and machine, as the median of 5 runs.
2. Total seconds is the wall clock of the full command, including loading the input and writing the output.
3. Peak memory is `getrusage(RUSAGE_CHILDREN).ru_maxrss` of a fresh child process per run.
4. Time after one update changes one sign-off in one room. Cold means a fresh command reusing its per-partition disk cache. Warm means a running process applies the event in memory.
5. Checker points come from `challenge/check.py`.

| People | Approach | Total seconds | Peak memory in MiB | Time after one update | Checker points |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1,000 | Baseline | 0.07 | 15.8 | 0.07 s, full re-run | 20/20 |
| 1,000 | Entry | 0.05 | 13.1 | 0.04 s cold, 0.0013 s warm | 20/20 |
| 10,000 | Baseline | 4.22 | 45.1 | 4.30 s, full re-run | 20/20 |
| 10,000 | Entry | 0.27 | 16.4 | 0.11 s cold, 0.0010 s warm | 20/20 |
| 1,000 | Gemini only, one Batch job | 200 | Not measured, runs remotely | 200 s, full re-run | 0.40/20 |

Python itself takes about 9.6 MiB on this machine, so the entry uses about 7 MiB above the interpreter at 10,000 people.
I did not measure the hosted API for this table.

The Gemini row is there to show why I compute the answers in code.
I gave Gemini 3.1 Flash-Lite the raw tables and the pilot questions in one Batch API job, with the output format and examples from the 10,000 set.
The job has 5 requests, split by room, so each one sees only its own rooms plus the staff table.
It took 200 seconds from submit to done and cost USD 0.1009 for 489,182 input and 53,033 output tokens.
It answered all 121 questions, but only 12 of 605 groups are exactly right, which is 0.40/20.
1,247 of 2,885 fields match. Price is the worst at 37 of 596, because it has to pick the valid quote and compute the increase.
My first try sent everything as one request, hit the 65,536 output-token limit after 100 questions and cost USD 0.0817, so the two runs cost USD 0.1826 together.
The answers are in `out/gemini-pilot.jsonl`.

`python3 run.py FOLDER --agent` sends every question through a model that has one tool, `answer`, and then writes a short reply that the guard checks.
The graded lines come only from the tool, so the model can never change a score.
I tested it on the whole pilot with a stand-in model before using Gemini.
It made 242 calls in 62 seconds, called the tool for all 121 questions, and the checker gave 20/20 with output byte-identical to plain `run.py`.
The guard blocked 13 of the 121 replies and showed the plain facts instead.
Then I ran it with Gemini 3.1 Flash-Lite as two Batch jobs, one per turn.
It took 268 seconds and cost USD 0.0413 for 242 calls (209,313 input and 20,204 output tokens).
Gemini called the tool for all 121 questions, the checker gave 20/20, and the output is byte-identical to plain `run.py`.
The guard blocked 10 of the 121 replies.

Which records did you have to read again after a change?
On a cold re-run, every file is hashed per partition from its raw bytes.
Only the partition whose bytes changed is parsed and answered again.
In the running process, the new event is appended to a separate overlay folder and never to the input.
Only the questions of that event's organisation and room are answered again.
A staff record has no room, so a staff change re-answers every partition of its organisation.

What still fails or needs human judgement?
1. Nothing fails on either size. 99 hand-written blind cases (775 groups) and 6 meaning-preserving rewrites of the data give the expected answers.
2. The guide leaves some boundaries open, so I chose these readings:
   - At exactly the promised minute, the follow-up is still `open` and a delivery is `kept`.
   - A revocation recorded at the question minute removes access.
   - Each officer's latest sign-off ID is reported even when it does not approve.
   - Only the latest reminder row for a task decides whether one is live.
3. I read agreement and quote text by what each sentence is for, with small keyword lists. Wording far outside those lists is reported on the error stream and not guessed.
4. Price review stays with a person. The assistant only shows approved figures and never agrees to a price.
5. Model explanations are checked against the computed facts before they are shown. They fall back to plain facts when the check fails.
6. I checked the tests and both outputs on Python 3.9, 3.12 and 3.14.
