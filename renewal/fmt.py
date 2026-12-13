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
