# apr-10-chat-link-and-pause-replaced

Only chats from the policy VP linked to the task count; a later instruction replaces a pause.
- `a`: m1 begins 'Pause supplier contact' and is linked to the task: paused. m2 is linked to the contract document, not the task, and is ignored. next is pause_contact.
- `b`: m3, a later message from the same VP on the same task, replaces the pause: paused false, instruction m3.
- `c`: m4 pauses again; m5 is in another room and must be ignored (it would otherwise lift the pause). 'A message beginning Pause supplier contact sets paused until a later instruction from the same VP on the same task replaces it.'
