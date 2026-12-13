# fol-08-delivered-at-cutoff

A message delivered exactly at the cut-off is too late; the state expires at the cut-off.
- `a`: Before the cut-off, no receipt: overdue, request_hold, keep.
- `b`: The 17:00 delivery does not qualify ('strictly before the cut-off'), and at 17:00 the state is expired: escalate, cancel the live reminder, ring null. 'The booking cut-off is exclusive.'
- `c`: Same later: still expired and escalate.
