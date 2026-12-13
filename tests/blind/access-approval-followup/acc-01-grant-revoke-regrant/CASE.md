# acc-01-grant-revoke-regrant

Grant, then revoke, then re-grant for the same viewer and room (rows out of order).
- `a`: Grant at 08:00 is current at 08:30 so a full answer. GUIDE: 'Read the latest access entry for this viewer in that room.'
- `b`: Revoke at 09:00 is the latest entry at 09:30 so all five groups are null. GUIDE: 'Without a current grant return null for all five groups.'
- `c`: Re-grant at 10:30 is the latest entry at 11:00 so a full answer again. GUIDE: 'latest access entry'.
