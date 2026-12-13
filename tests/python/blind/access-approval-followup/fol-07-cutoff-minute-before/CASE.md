# fol-07-cutoff-minute-before

Delivery one minute before the cut-off (stated in UTC) counts as late; the state is visible exactly then.
- `a`: Cut-off 11:30Z is 17:00 IST. At 16:58 the message is not yet available: past the 15:30 due, before cut-off, so overdue; reminder matches (dev, 15:15), keep. 'open through the due time, then overdue'.
- `b`: Delivered 16:59 < cut-off and after the promise: late, closed; live reminder cancelled, ring null.
