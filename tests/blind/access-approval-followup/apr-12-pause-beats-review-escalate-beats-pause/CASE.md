# apr-12-pause-beats-review-escalate-beats-pause

Order of the next-action table: escalate, then pause, then review_price.
- `a`: Both approvals valid but a pause is in force: pause_contact wins over review_price. 'Choose the first applicable action in the table.'
- `b`: At exactly the 17:00 cut-off with no receipt the state is expired and the action is escalate, which ranks above pause_contact. No live reminder, so reminder none and ring null.
