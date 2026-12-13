# acc-05-task-in-other-org

Task only in another org, a nonexistent task, and a task id that exists in two orgs.
- `only_zz`: Task row exists only in org ZZ (viewer has a ZZ grant); the question org is BL, so the task is unknown and null. 'Look up the task within the same org.'
- `ghost`: Task id exists nowhere, so null.
- `clash`: Same task id exists in both orgs. Only the BL row, BL owner and BL records count; the ZZ HOLD mail and ZZ due time must not leak. Expected is the plain open answer.
