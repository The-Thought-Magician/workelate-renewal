# fol-13-due-in-other-offset-and-reminder-ledger

Due and reminder times in UTC offsets compare as instants; ledger is the latest reminder by time.
- `a`: Task due 09:45Z = 15:15 IST. Reminder time is due minus 15 = 15:00 IST. Open r2 is 09:30Z = 15:00 IST for the same owner: keep. r1 is closed and older; ledger is r2.
- `b`: Delivery 09:46Z = 15:16 IST, after the 15:15 promise: late; live reminder cancelled; ring null.
