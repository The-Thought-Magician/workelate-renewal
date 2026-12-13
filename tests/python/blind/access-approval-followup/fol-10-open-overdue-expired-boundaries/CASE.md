# fol-10-open-overdue-expired-boundaries

No receipt: open through the due minute, overdue after, expired at the cut-off.
- `a`: AMBIGUOUS: at exactly the due minute. Reading 1 (used): 'open through the due time' includes the due minute, so open. Reading 2: end times are exclusive, so overdue.
- `b`: One minute after due: overdue. Action request_hold; reminder time 15:15 has passed, still reported with create.
- `c`: One minute before the cut-off: overdue.
- `d`: At the cut-off with no receipt: expired, escalate, ring null, no live reminder so none.
