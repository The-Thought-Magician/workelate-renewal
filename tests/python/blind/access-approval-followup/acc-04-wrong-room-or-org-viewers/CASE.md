# acc-04-wrong-room-or-org-viewers

Grants in another room, another org, none at all, or revoked here but granted elsewhere.
- `ok`: Control: viewer with a grant in the task's room gets a full answer.
- `room`: Only grant is for a different room; the task's room has no entry for this viewer, so null. 'Look up the task ... to identify its room. Read the latest access entry for this viewer in that room.'
- `org`: The only grant row carries another org (same room id and viewer); orgs are separate, so null. 'Use the trusted org and viewer ... All subsequent records must belong to the same org and room.'
- `none`: Viewer has no access entry at all, so null. 'Without a current grant return null for all five groups.'
- `mix`: Revoked in the task's room while a later grant exists in another room; the room-specific latest entry is the revoke, so null.
