"""Display formats shared by the terminal demo and the plain chat template."""
from __future__ import annotations

from .drafts import clock

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Optional


def inr(amount: Optional[int]) -> str:
    """INR with Indian digit grouping."""
    if amount is None:
        return 'n/a'
    digits = str(abs(amount))
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return 'INR ' + ('-' if amount < 0 else '') + ','.join(groups + [tail])


def clock_of(iso: Optional[str]) -> str:
    return clock(iso) if iso else 'n/a'


ACTIONS = {
    'closed': 'Closed. The temporary reservation is complete. Price remains a separate issue.',
    'escalate': 'Escalate. The cut-off passed without a valid request: flag the missed window internally and do not claim the buses are secured.',
    'pause_contact': 'Pause contact. The VP has paused supplier contact: ask the owner to resolve the pause internally.',
    'review_price': 'Review price. Both approvals are in: show the approved figures for human review. The reservation is still open.',
    'request_hold': 'Request hold. Prepare a capacity-only request to the booking desk and keep time for a decision on price.',
}
REMINDERS = {
    'create': 'create the one reminder for this task',
    'replace': 'replace the earlier reminder, which has another owner or time',
    'keep': 'keep the existing reminder, it already matches',
    'cancel': 'cancel the live reminder',
    'none': 'no reminder needed',
}


def reminder_text(kind: str, ring: Optional[str]) -> str:
    return REMINDERS[kind] + (', ring %s' % clock_of(ring) if ring else '')
